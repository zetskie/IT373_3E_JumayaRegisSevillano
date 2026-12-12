"""Load demo accounts, customers and invoices.

Usage:  python manage.py seed_data
Safe to run more than once: it does nothing if the demo data already exists.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from billing.models import Customer, Invoice, InvoiceItem

User = get_user_model()

CUSTOMERS = {
    'maria': [
        ('Visayas Coffee Roasters', 'orders@visayascoffee.example.com', '0917 555 0101', 'Mango Avenue, Cebu City'),
        ('Dela Cruz Hardware', 'billing@delacruzhw.example.com', '0918 555 0102', 'Colon Street, Cebu City'),
        ('Santos Family Dental Clinic', 'frontdesk@santosdental.example.com', '0920 555 0103', 'Lahug, Cebu City'),
        ('Bayanihan Printing Services', 'hello@bayanihanprint.example.com', '0921 555 0104', 'Mandaue City, Cebu'),
        ('Island Breeze Resort', 'accounts@islandbreeze.example.com', '0922 555 0105', 'Moalboal, Cebu'),
        ('Reyes Tutorial Center', 'reyes.tutorial@example.com', '0923 555 0106', 'Talisay City, Cebu'),
        ('Lapu Fresh Seafood Market', 'sales@lapufresh.example.com', '0927 555 0107', 'Lapu-Lapu City, Cebu'),
        ('GreenLeaf Organic Store', 'info@greenleaf.example.com', '0928 555 0108', 'Banilad, Cebu City'),
    ],
    'juan': [
        ('Torres Auto Repair', 'torres.auto@example.com', '0930 555 0201', 'Pardo, Cebu City'),
        ('Sunrise Bakery', 'sunrise.bakery@example.com', '0931 555 0202', 'Minglanilla, Cebu'),
        ('Digital Wave Internet Cafe', 'digitalwave@example.com', '0932 555 0203', 'Consolacion, Cebu'),
        ('Abella Event Styling', 'abella.events@example.com', '0933 555 0204', 'Mabolo, Cebu City'),
    ],
}

# (customer index, days since issue, payment terms in days, status, tax %, items)
INVOICES = {
    'maria': [
        (0, 75, 30, 'paid', 12, [('Roasted beans 1kg (house blend)', 20, '420.00', 'KG'), ('Delivery fee', 1, '250.00')]),
        (1, 60, 15, 'paid', 12, [('Cement 40kg bag', 30, '285.00', 'PCS'), ('Hollow blocks', 200, '14.50', 'PCS')]),
        (2, 45, 30, 'paid', 0, [('Clinic brochure design', 1, '3500.00'), ('Printing 500 pcs', 500, '8.40', 'PCS')]),
        (3, 40, 14, 'overdue', 12, [('Tarpaulin 4x6 ft', 3, '1200.00', 'PCS'), ('Business cards (box of 500)', 2, '650.00', 'BOX')]),
        (4, 35, 30, 'unpaid', 12, [('Linen laundry service (weekly)', 4, '2800.00')]),
        (5, 30, 15, 'overdue', 0, [('Review module printing', 40, '85.00', 'PCS')]),
        (6, 25, 7, 'paid', 0, [('Weekly fish supply', 4, '3150.00', 'KG')]),
        (7, 20, 30, 'unpaid', 12, [('Shelf signage set', 1, '1850.00', 'SET'), ('Eco bags (printed)', 100, '28.00', 'PCS')]),
        (0, 14, 30, 'unpaid', 12, [('Roasted beans 1kg (house blend)', 15, '420.00', 'KG')]),
        (1, 10, 15, 'unpaid', 12, [('PVC pipe 2 inch', 25, '195.00', 'PCS'), ('Paint 4L white', 24, '195.00', 'L')]),
        (2, 5, 30, 'draft', 0, [('Appointment reminder cards', 300, '3.50', 'PCS')]),
        (4, 3, 30, 'draft', 12, [('Staff uniform embroidery', 12, '450.00', 'PCS')]),
        (6, 2, 7, 'unpaid', 0, [('Weekly fish supply', 4, '3250.00', 'KG')]),
    ],
    'juan': [
        (0, 50, 30, 'paid', 12, [('Brake pad replacement', 2, '1800.00', 'PCS'), ('Labor', '1.50', '1000.00', 'HR')]),
        (1, 28, 14, 'overdue', 0, [('Birthday cakes (order of 6)', 6, '650.00', 'PCS')]),
        (2, 18, 30, 'unpaid', 12, [('Network cabling', 50, '130.00', 'M'), ('Wi-Fi router setup', 2, '600.00', 'HR')]),
        (3, 6, 30, 'draft', 0, [('Balloon arch package', 1, '5500.00', 'SET'), ('Table centerpieces', 10, '350.00', 'PCS')]),
    ],
}


class Command(BaseCommand):
    help = 'Create demo users, customers and invoices for the presentation.'

    @transaction.atomic
    def handle(self, *args, **options):
        self._ensure_admin()
        if Invoice.objects.exists():
            self.stdout.write('Demo data already loaded. Admin login: admin / admin')
            return

        maria = self._user('maria', 'Maria', 'Santos', 'maria@example.com', 'Maria@12345')
        juan = self._user('juan', 'Juan', 'Dela Cruz', 'juan@example.com', 'Juan@12345')
        owners = {'maria': maria, 'juan': juan}

        today = timezone.localdate()
        invoice_total = 0
        for key, owner in owners.items():
            customers = [
                Customer.objects.create(owner=owner, name=n, email=e, phone=p, address=a)
                for n, e, p, a in CUSTOMERS[key]
            ]
            for index, days_ago, terms, status, tax, items in INVOICES[key]:
                issue = today - timedelta(days=days_ago)
                invoice = Invoice.objects.create(
                    customer=customers[index],
                    issue_date=issue,
                    due_date=issue + timedelta(days=terms),
                    status=status,
                    tax_rate=Decimal(tax),
                    notes='Thank you for your business. Payment is due by the date shown.',
                )
                for item_data in items:
                    description, qty, price = item_data[:3]
                    unit = item_data[3] if len(item_data) > 3 else ''
                    InvoiceItem.objects.create(
                        invoice=invoice,
                        description=description,
                        quantity=Decimal(qty),
                        unit=unit,
                        unit_price=Decimal(price),
                    )
                invoice_total += 1

        self.stdout.write(self.style.SUCCESS(
            f'Loaded 3 accounts, {Customer.objects.count()} customers and {invoice_total} invoices.'
        ))
        self.stdout.write('Logins: admin / admin, maria / Maria@12345, juan / Juan@12345')

    def _ensure_admin(self):
        """Always keep a staff account at admin / admin for the local demo."""
        user, _created = User.objects.get_or_create(
            username='admin',
            defaults={
                'first_name': 'Admin',
                'last_name': 'Account',
                'email': 'admin@example.com',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        user.first_name = user.first_name or 'Admin'
        user.last_name = user.last_name or 'Account'
        user.email = user.email or 'admin@example.com'
        user.is_staff = True
        user.is_superuser = True
        user.set_password('admin')
        user.save()
        return user

    def _user(self, username, first, last, email, password, staff=False):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                'first_name': first,
                'last_name': last,
                'email': email,
                'is_staff': staff,
                'is_superuser': staff,
            },
        )
        if created:
            user.set_password(password)
            user.save()
        return user
