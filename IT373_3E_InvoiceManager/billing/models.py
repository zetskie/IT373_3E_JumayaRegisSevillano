from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
import phonenumbers

TWO_PLACES = Decimal('0.01')


def name_initials(name):
    parts = [part for part in (name or '').split() if part]
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    return ((name or '')[:2] or '?').upper()


class Customer(models.Model):
    """A person or business that receives invoices."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='customers'
    )
    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('billing:customer_detail', args=[self.pk])

    @property
    def formatted_phone(self):
        if not self.phone:
            return ''
        try:
            parsed = phonenumbers.parse(self.phone, 'PH')
        except phonenumbers.NumberParseException:
            return self.phone
        if not phonenumbers.is_valid_number_for_region(parsed, 'PH'):
            return self.phone
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.NATIONAL)

    @property
    def initials(self):
        return name_initials(self.name)


class Invoice(models.Model):
    """An invoice with line items, a tax rate and a status."""

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        UNPAID = 'unpaid', 'Unpaid'
        PAID = 'paid', 'Paid'
        OVERDUE = 'overdue', 'Overdue'

    # Bootstrap badge colour for each status.
    BADGES = {
        'draft': 'text-bg-secondary',
        'unpaid': 'text-bg-warning',
        'paid': 'text-bg-success',
        'overdue': 'text-bg-danger',
    }

    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name='invoices'
    )
    number = models.CharField(
        max_length=20, unique=True, null=True, blank=True, editable=False
    )
    # Copied from the customer when the invoice is created, while it is still a
    # draft, and again if the billed customer changes. Later customer edits do
    # not rewrite issued invoices.
    billing_name = models.CharField(max_length=120, blank=True)
    billing_email = models.EmailField(blank=True)
    billing_address = models.TextField(blank=True)
    issue_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.DRAFT
    )
    tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        help_text='Tax rate in percent (0 to 100). Entered by you; not an official tax calculation.',
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-issue_date', '-id']

    def __str__(self):
        return self.number or 'New invoice'

    def get_absolute_url(self):
        return reverse('billing:invoice_detail', args=[self.pk])

    @property
    def billed_name(self):
        return self.billing_name

    @property
    def billed_initials(self):
        return name_initials(self.billed_name)

    def _copy_billing_from_customer(self):
        """Freeze the bill-to details stored on this invoice."""
        if not self.customer_id:
            return
        previous_customer_id = None
        if self.pk:
            previous_customer_id = (
                Invoice.objects.filter(pk=self.pk).values_list('customer_id', flat=True).first()
            )
        customer_changed = previous_customer_id != self.customer_id
        if self.billing_name and not customer_changed and self.status != self.Status.DRAFT:
            return
        customer = self.customer
        self.billing_name = customer.name
        self.billing_email = customer.email
        self.billing_address = customer.address

    # ----- calculations -------------------------------------------------
    @property
    def subtotal(self):
        total = sum((item.line_total for item in self.items.all()), Decimal('0.00'))
        return total.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    @property
    def tax_amount(self):
        amount = self.subtotal * (self.tax_rate or Decimal('0')) / Decimal('100')
        return amount.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    @property
    def total(self):
        return self.subtotal + self.tax_amount

    @property
    def badge_class(self):
        return self.BADGES.get(self.status, 'text-bg-secondary')

    @property
    def days_overdue(self):
        if self.status != self.Status.OVERDUE or not self.due_date:
            return 0
        return max(0, (timezone.localdate() - self.due_date).days)

    @property
    def days_until_due(self):
        if not self.due_date:
            return 0
        return (self.due_date - timezone.localdate()).days

    # ----- status handling ----------------------------------------------
    def _normalise_status(self):
        """Unpaid invoices past their due date become overdue (and back)."""
        if not self.due_date:
            return
        today = timezone.localdate()
        if self.status == self.Status.UNPAID and self.due_date < today:
            self.status = self.Status.OVERDUE
        elif self.status == self.Status.OVERDUE and self.due_date >= today:
            self.status = self.Status.UNPAID

    @classmethod
    def mark_overdue(cls):
        """Bring stored statuses up to date with today's date."""
        today = timezone.localdate()
        cls.objects.filter(status=cls.Status.UNPAID, due_date__lt=today).update(
            status=cls.Status.OVERDUE
        )
        cls.objects.filter(status=cls.Status.OVERDUE, due_date__gte=today).update(
            status=cls.Status.UNPAID
        )

    def save(self, *args, **kwargs):
        self._normalise_status()
        self._copy_billing_from_customer()
        super().save(*args, **kwargs)
        if not self.number:
            self.number = f'INV-{self.pk:05d}'
            Invoice.objects.filter(pk=self.pk).update(number=self.number)


class InvoiceItem(models.Model):
    """One line on an invoice."""

    UNIT_CHOICES = (
        ('', 'No unit (whole quantity)'),
        ('BOX', 'Boxes (BOX)'),
        ('CM', 'Centimeters (CM)'),
        ('DAY', 'Days (DAY)'),
        ('G', 'Grams (G)'),
        ('HR', 'Hours (HR)'),
        ('KG', 'Kilograms (KG)'),
        ('L', 'Liters (L)'),
        ('M', 'Meters (M)'),
        ('ML', 'Milliliters (ML)'),
        ('OZ', 'Ounces (OZ)'),
        ('PACK', 'Packs (PACK)'),
        ('PCS', 'Pieces (PCS)'),
        ('LB', 'Pounds (LB)'),
        ('SET', 'Sets (SET)'),
    )

    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name='items'
    )
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal('1.00'),
        validators=[
            MinValueValidator(Decimal('0.01')),
            MaxValueValidator(Decimal('999999.99')),
        ],
    )
    unit = models.CharField(max_length=20, blank=True, choices=UNIT_CHOICES, default='')
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0'))],
    )

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.description} x {self.quantity}'

    @property
    def line_total(self):
        return (self.quantity * self.unit_price).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
