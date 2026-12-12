import re
from decimal import Decimal

from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone
import phonenumbers
from phonenumbers import NumberParseException, PhoneNumberFormat

from .models import Customer, Invoice, InvoiceItem

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'&()/+\-]{0,119}$")
CONTROL_CHARS = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
MAX_QUANTITY = Decimal('999999.99')
MAX_UNIT_PRICE = Decimal('9999999.99')
MAX_LINE_TOTAL = Decimal('9999999999.99')


class BootstrapMixin:
    """Add Bootstrap 5 CSS classes to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css = 'form-check-input'
            elif isinstance(widget, forms.Select):
                css = 'form-select'
            else:
                css = 'form-control'
            widget.attrs['class'] = (widget.attrs.get('class', '') + ' ' + css).strip()


class CustomerForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Customer
        fields = ['name', 'email', 'phone', 'address']
        labels = {'name': 'Company Name'}
        widgets = {
            'name': forms.TextInput(attrs={
                'maxlength': '120',
                'minlength': '2',
                'placeholder': 'Acme Trading',
                'pattern': r"[A-Za-z0-9][A-Za-z0-9 .,'&()/+\-]{1,119}",
                'title': 'At least 2 characters: letters, numbers, and basic punctuation.',
            }),
            'email': forms.EmailInput(attrs={'placeholder': 'name@example.com', 'maxlength': '254'}),
            'phone': forms.TextInput(attrs={
                'placeholder': '09171234567 or +639171234567',
                'inputmode': 'tel',
                'maxlength': '30',
                'pattern': r'[0-9+\-().\s]{7,30}',
                'title': 'Optional. Enter a valid Philippine phone number.',
            }),
            'address': forms.Textarea(attrs={
                'rows': 3,
                'minlength': '3',
                'maxlength': '500',
                'title': 'Optional. At least 3 characters when you fill it in.',
            }),
        }
        help_texts = {
            'phone': 'Optional. Use local format (09...) or international format (+63...).',
            'email': 'Optional. Each of your customers needs a different email.',
            'address': 'Optional. At least 3 characters when you fill it in.',
        }
        error_messages = {
            'name': {'required': 'Enter the company name.'},
            'email': {'invalid': 'Enter a valid email address, such as name@example.com.'},
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields['phone_country'] = forms.ChoiceField(
            label='Phone country',
            choices=(('PH', 'Philippines (+63)'),),
            initial='PH',
        )
        self.fields['phone_country'].widget.attrs['class'] = 'form-select'
        self.order_fields(['name', 'email', 'phone_country', 'phone', 'address'])

    def _owner(self):
        if self.instance.pk:
            return self.instance.owner
        return self.user

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        if len(name) < 2:
            raise forms.ValidationError('Customer name must have at least 2 characters.')
        if not NAME_PATTERN.fullmatch(name):
            raise forms.ValidationError(
                'Use letters, numbers, and basic punctuation only (no symbols like @ or #).'
            )
        owner = self._owner()
        if owner is not None:
            taken = Customer.objects.filter(owner=owner, name__iexact=name)
            if self.instance.pk:
                taken = taken.exclude(pk=self.instance.pk)
            if taken.exists():
                raise forms.ValidationError('You already have a customer with this name.')
        return name

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            return ''
        owner = self._owner()
        if owner is not None:
            taken = Customer.objects.filter(owner=owner, email__iexact=email)
            if self.instance.pk:
                taken = taken.exclude(pk=self.instance.pk)
            if taken.exists():
                raise forms.ValidationError('You already have a customer with this email.')
        return email

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        if not phone:
            return ''
        if not re.fullmatch(r'[0-9+\-().\s]+', phone):
            raise forms.ValidationError(
                'Enter a valid Philippine phone number (for example, 09171234567 or +639171234567).'
            )
        region = self.cleaned_data.get('phone_country', 'PH')
        try:
            parsed = phonenumbers.parse(phone, region)
        except NumberParseException:
            raise forms.ValidationError(
                'Enter a valid Philippine phone number (for example, 09171234567 or +639171234567).'
            )
        if not phonenumbers.is_valid_number_for_region(parsed, region):
            raise forms.ValidationError(
                'Enter a valid Philippine phone number (for example, 09171234567 or +639171234567).'
            )
        normalized = phonenumbers.format_number(parsed, PhoneNumberFormat.E164)
        owner = self._owner()
        if owner is not None:
            others = Customer.objects.filter(owner=owner).exclude(phone='')
            if self.instance.pk:
                others = others.exclude(pk=self.instance.pk)
            for other in others.only('phone'):
                try:
                    existing = phonenumbers.parse(other.phone, region)
                except NumberParseException:
                    continue
                if (
                    phonenumbers.is_valid_number(existing)
                    and phonenumbers.format_number(existing, PhoneNumberFormat.E164) == normalized
                ):
                    raise forms.ValidationError('You already have a customer with this phone number.')
        return normalized

    def clean_address(self):
        address = self.cleaned_data.get('address', '').strip()
        if CONTROL_CHARS.search(address):
            raise forms.ValidationError('Address contains characters that are not allowed.')
        if address and len(address) < 3:
            raise forms.ValidationError('Address must be at least 3 characters, or leave it blank.')
        if len(address) > 500:
            raise forms.ValidationError('Address cannot be longer than 500 characters.')
        return address


class InvoiceForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['customer', 'issue_date', 'due_date', 'status', 'tax_rate', 'notes']
        widgets = {
            'issue_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'due_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'tax_rate': forms.NumberInput(attrs={'step': '0.01', 'min': '0', 'max': '100'}),
            'notes': forms.Textarea(attrs={'rows': 3, 'maxlength': '1000'}),
        }
        help_texts = {
            'issue_date': 'Cannot be more than 10 years ago or more than 1 year ahead.',
            'status': 'Unpaid invoices past their due date are shown as Overdue automatically.',
            'tax_rate': 'A percentage from 0 to 100, with at most 2 decimal places.',
        }
        error_messages = {
            'customer': {
                'required': 'Select a customer for this invoice.',
                'invalid_choice': 'Select a customer from the list.',
            },
            'issue_date': {'required': 'Enter the issue date.', 'invalid': 'Enter a valid issue date.'},
            'due_date': {'required': 'Enter the due date.', 'invalid': 'Enter a valid due date.'},
            'tax_rate': {
                'invalid': 'Enter a tax rate using numbers only.',
                'max_decimal_places': 'Tax rate can have at most 2 decimal places.',
                'max_digits': 'Tax rate is too large.',
            },
        }

    def __init__(self, *args, user=None, customer_owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        customers = Customer.objects.select_related('owner')
        if self.instance.pk:
            customers = customers.filter(owner=self.instance.customer.owner)
        elif user is not None and user.is_staff:
            customers = customers.filter(owner=customer_owner) if customer_owner else customers.none()
        elif user is not None:
            customers = customers.filter(owner=user)
        self.fields['customer'].queryset = customers
        self.fields['customer'].empty_label = 'Select a customer'
        self.fields['customer'].label_from_instance = (
            lambda customer: f'{customer.name} ({customer.owner.get_full_name() or customer.owner.username})'
            if user is not None and user.is_staff else customer.name
        )

    def clean_issue_date(self):
        issue = self.cleaned_data.get('issue_date')
        if not issue:
            return issue
        today = timezone.localdate()
        if issue < _shift_years(today, -10):
            raise forms.ValidationError('The issue date cannot be more than 10 years ago.')
        if issue > _shift_years(today, 1):
            raise forms.ValidationError('The issue date cannot be more than one year from today.')
        return issue

    def clean_status(self):
        status = self.cleaned_data.get('status')
        if status not in Invoice.Status.values:
            raise forms.ValidationError('Select a valid status.')
        return status

    def clean_tax_rate(self):
        rate = self.cleaned_data.get('tax_rate')
        if rate is None:
            return rate
        if _too_many_places(rate):
            raise forms.ValidationError('Tax rate can have at most 2 decimal places.')
        if rate < Decimal('0') or rate > Decimal('100'):
            raise forms.ValidationError('Tax rate must be between 0 and 100.')
        return rate

    def clean_notes(self):
        notes = self.cleaned_data.get('notes', '').strip()
        if CONTROL_CHARS.search(notes):
            raise forms.ValidationError('Notes contain characters that are not allowed.')
        if len(notes) > 1000:
            raise forms.ValidationError('Notes cannot be longer than 1000 characters.')
        return notes

    def clean(self):
        cleaned = super().clean()
        issue, due = cleaned.get('issue_date'), cleaned.get('due_date')
        if issue and due and due < issue:
            self.add_error('due_date', 'The due date cannot be earlier than the issue date.')
        if issue and due and (due - issue).days > 3650:
            self.add_error('due_date', 'The due date cannot be more than 10 years after the issue date.')
        return cleaned


class InvoiceItemForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = InvoiceItem
        fields = ['description', 'quantity', 'unit', 'unit_price']
        widgets = {
            'description': forms.TextInput(attrs={
                'placeholder': 'Item or service',
                'maxlength': '200',
            }),
            'quantity': forms.NumberInput(attrs={'step': '0.01', 'min': '0.01', 'max': '999999.99', 'inputmode': 'decimal'}),
            'unit': forms.Select(),
            'unit_price': forms.NumberInput(attrs={'step': '0.01', 'min': '0', 'max': '9999999.99'}),
        }
        error_messages = {
            'description': {
                'required': 'Enter a description for this line.',
                'max_length': 'Description cannot be longer than 200 characters.',
            },
            'quantity': {
                'required': 'Enter a quantity.',
                'invalid': 'Enter a quantity using numbers only.',
                'max_decimal_places': 'Quantity can have at most 2 decimal places.',
            },
            'unit': {'max_length': 'Unit cannot be longer than 20 characters.'},
            'unit_price': {
                'required': 'Enter a unit price.',
                'invalid': 'Enter a unit price using numbers only.',
                'max_decimal_places': 'Unit price can have at most 2 decimal places.',
            },
        }

    def clean_description(self):
        description = ' '.join(self.cleaned_data.get('description', '').split())
        if len(description) < 2:
            raise forms.ValidationError('Describe the item in at least 2 characters.')
        if len(description) > 200:
            raise forms.ValidationError('Description cannot be longer than 200 characters.')
        if not re.search(r'[A-Za-z0-9]', description):
            raise forms.ValidationError('Include at least one letter or number in the description.')
        return description

    def clean_quantity(self):
        quantity = self.cleaned_data.get('quantity')
        if quantity is None:
            return quantity
        if _too_many_places(quantity):
            raise forms.ValidationError('Quantity can have at most 2 decimal places.')
        if quantity < Decimal('0.01'):
            raise forms.ValidationError('Quantity must be at least 0.01.')
        if quantity > MAX_QUANTITY:
            raise forms.ValidationError('Quantity cannot be higher than 999,999.99.')
        return quantity

    def clean_unit(self):
        unit = self.cleaned_data.get('unit', '').strip().upper()
        return unit

    def clean_unit_price(self):
        price = self.cleaned_data.get('unit_price')
        if price is None:
            return price
        if _too_many_places(price):
            raise forms.ValidationError('Unit price can have at most 2 decimal places.')
        if price < Decimal('0'):
            raise forms.ValidationError('Unit price cannot be negative.')
        if price > MAX_UNIT_PRICE:
            raise forms.ValidationError('Unit price cannot be higher than 9,999,999.99.')
        return price

    def clean(self):
        cleaned = super().clean()
        quantity, price = cleaned.get('quantity'), cleaned.get('unit_price')
        unit = cleaned.get('unit', '')
        if quantity is not None and unit in ('', 'PCS') and quantity != quantity.to_integral_value():
            self.add_error('quantity', 'Pieces and no unit require a whole-number quantity.')
        if quantity is not None and price is not None and quantity * price > MAX_LINE_TOTAL:
            self.add_error('quantity', 'This line total is too large. Lower the quantity or the price.')
        return cleaned


def _shift_years(day, years):
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def _too_many_places(value):
    exponent = value.as_tuple().exponent
    return isinstance(exponent, int) and exponent < -2


# The prefix of this formset is "items" (the related_name of the foreign key).
InvoiceItemFormSet = inlineformset_factory(
    Invoice,
    InvoiceItem,
    form=InvoiceItemForm,
    extra=0,
    min_num=1,
    validate_min=True,
    can_delete=True,
)
