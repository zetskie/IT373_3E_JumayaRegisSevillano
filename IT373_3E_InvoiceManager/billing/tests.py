from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Customer, Invoice, InvoiceItem

User = get_user_model()
PASSWORD = 'pass12345!'


def invoice_post_data(customer, **overrides):
    today = timezone.localdate()
    data = {
        'customer': customer.pk,
        'issue_date': today.isoformat(),
        'due_date': (today + timedelta(days=7)).isoformat(),
        'status': 'draft',
        'tax_rate': '10',
        'notes': '',
        'items-TOTAL_FORMS': '1',
        'items-INITIAL_FORMS': '0',
        'items-MIN_NUM_FORMS': '1',
        'items-MAX_NUM_FORMS': '1000',
        'items-0-description': 'Design work',
        'items-0-quantity': '3',
        'items-0-unit_price': '100',
    }
    data.update(overrides)
    return data


class BillingTestCase(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user('alice', 'alice@example.com', PASSWORD)
        self.bob = User.objects.create_user('bob', 'bob@example.com', PASSWORD)
        self.boss = User.objects.create_user('boss', 'boss@example.com', PASSWORD, is_staff=True)
        self.customer = Customer.objects.create(owner=self.alice, name='Acme Trading')
        today = timezone.localdate()
        self.invoice = Invoice.objects.create(
            owner=self.alice,
            customer=self.customer,
            issue_date=today,
            due_date=today + timedelta(days=14),
            status='unpaid',
            tax_rate=Decimal('12'),
        )
        InvoiceItem.objects.create(
            invoice=self.invoice, description='Consulting', quantity=Decimal('2'), unit_price=Decimal('100')
        )
        InvoiceItem.objects.create(
            invoice=self.invoice, description='Materials', quantity=Decimal('1'), unit_price=Decimal('50.50')
        )

    def login(self, user):
        self.client.login(username=user.username, password=PASSWORD)


class ModelTests(BillingTestCase):
    def test_totals_are_calculated(self):
        self.assertEqual(self.invoice.subtotal, Decimal('250.50'))
        self.assertEqual(self.invoice.tax_amount, Decimal('30.06'))
        self.assertEqual(self.invoice.total, Decimal('280.56'))

    def test_invoice_number_is_generated(self):
        self.assertEqual(self.invoice.number, f'INV-{self.invoice.pk:05d}')

    def test_customer_initials(self):
        self.assertEqual(self.customer.initials, 'AT')

    def test_unpaid_past_due_is_saved_as_overdue(self):
        today = timezone.localdate()
        invoice = Invoice.objects.create(
            owner=self.alice,
            customer=self.customer,
            issue_date=today - timedelta(days=30),
            due_date=today - timedelta(days=1),
            status='unpaid',
        )
        self.assertEqual(invoice.status, 'overdue')

    def test_mark_overdue_updates_old_invoices(self):
        Invoice.objects.filter(pk=self.invoice.pk).update(
            due_date=timezone.localdate() - timedelta(days=2)
        )
        Invoice.mark_overdue()
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, 'overdue')

    def test_paid_invoice_stays_paid_after_due_date(self):
        Invoice.objects.filter(pk=self.invoice.pk).update(
            status='paid', due_date=timezone.localdate() - timedelta(days=2)
        )
        Invoice.mark_overdue()
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, 'paid')


class AccessTests(BillingTestCase):
    def test_login_required(self):
        response = self.client.get(reverse('billing:invoice_list'))
        self.assertRedirects(
            response, f"{reverse('accounts:login')}?next={reverse('billing:invoice_list')}"
        )

    def test_owner_can_view_invoice(self):
        self.login(self.alice)
        response = self.client.get(reverse('billing:invoice_detail', args=[self.invoice.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.invoice.number)

    def test_other_user_cannot_see_edit_or_delete(self):
        self.login(self.bob)
        pk = self.invoice.pk
        self.assertEqual(self.client.get(reverse('billing:invoice_detail', args=[pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('billing:invoice_update', args=[pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('billing:invoice_delete', args=[pk])).status_code, 404)
        self.assertEqual(
            self.client.get(reverse('billing:customer_detail', args=[self.customer.pk])).status_code, 404
        )
        self.assertTrue(Invoice.objects.filter(pk=pk).exists())

    def test_other_user_list_is_empty(self):
        self.login(self.bob)
        response = self.client.get(reverse('billing:invoice_list'))
        self.assertEqual(len(response.context['page_obj']), 0)

    def test_admin_can_see_everything(self):
        self.login(self.boss)
        response = self.client.get(reverse('billing:invoice_detail', args=[self.invoice.pk]))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse('billing:invoice_list'))
        self.assertEqual(len(response.context['page_obj']), 1)


class CustomerCrudTests(BillingTestCase):
    def test_create_customer(self):
        self.login(self.bob)
        response = self.client.post(
            reverse('billing:customer_create'),
            {'name': 'New Client', 'email': 'new@example.com', 'phone': '123', 'address': 'Cebu'},
        )
        customer = Customer.objects.get(name='New Client')
        self.assertEqual(customer.owner, self.bob)
        self.assertRedirects(response, reverse('billing:customer_detail', args=[customer.pk]))

    def test_update_customer(self):
        self.login(self.alice)
        self.client.post(
            reverse('billing:customer_update', args=[self.customer.pk]),
            {'name': 'Acme Renamed', 'email': '', 'phone': '', 'address': ''},
        )
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.name, 'Acme Renamed')

    def test_delete_customer_with_invoices_is_blocked(self):
        self.login(self.alice)
        self.client.post(reverse('billing:customer_delete', args=[self.customer.pk]))
        self.assertTrue(Customer.objects.filter(pk=self.customer.pk).exists())

    def test_delete_customer_without_invoices(self):
        self.login(self.bob)
        customer = Customer.objects.create(owner=self.bob, name='Temporary')
        self.client.post(reverse('billing:customer_delete', args=[customer.pk]))
        self.assertFalse(Customer.objects.filter(pk=customer.pk).exists())

    def test_search_and_pagination(self):
        for i in range(10):
            Customer.objects.create(owner=self.alice, name=f'Client {i:02d}')
        self.login(self.alice)
        page1 = self.client.get(reverse('billing:customer_list'))
        self.assertEqual(len(page1.context['page_obj']), 8)
        page2 = self.client.get(reverse('billing:customer_list'), {'page': 2})
        self.assertEqual(len(page2.context['page_obj']), 3)
        found = self.client.get(reverse('billing:customer_list'), {'q': 'Client 07'})
        self.assertEqual(len(found.context['page_obj']), 1)


class InvoiceCrudTests(BillingTestCase):
    def test_create_invoice_with_line_items(self):
        self.login(self.alice)
        response = self.client.post(
            reverse('billing:invoice_create'), invoice_post_data(self.customer)
        )
        invoice = Invoice.objects.exclude(pk=self.invoice.pk).get()
        self.assertRedirects(response, reverse('billing:invoice_detail', args=[invoice.pk]))
        self.assertEqual(invoice.owner, self.alice)
        self.assertEqual(invoice.subtotal, Decimal('300.00'))
        self.assertEqual(invoice.total, Decimal('330.00'))

    def test_due_date_before_issue_date_is_rejected(self):
        self.login(self.alice)
        today = timezone.localdate()
        data = invoice_post_data(self.customer, due_date=(today - timedelta(days=3)).isoformat())
        response = self.client.post(reverse('billing:invoice_create'), data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Invoice.objects.count(), 1)

    def test_invoice_needs_at_least_one_line_item(self):
        self.login(self.alice)
        data = invoice_post_data(self.customer)
        data['items-0-DELETE'] = 'on'
        response = self.client.post(reverse('billing:invoice_create'), data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Invoice.objects.count(), 1)

    def test_user_cannot_bill_someone_elses_customer(self):
        self.login(self.bob)
        response = self.client.post(
            reverse('billing:invoice_create'), invoice_post_data(self.customer)
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Invoice.objects.count(), 1)

    def test_mark_invoice_as_paid(self):
        self.login(self.alice)
        self.client.post(
            reverse('billing:invoice_status', args=[self.invoice.pk]), {'status': 'paid'}
        )
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, 'paid')

    def test_invalid_status_is_ignored(self):
        self.login(self.alice)
        self.client.post(
            reverse('billing:invoice_status', args=[self.invoice.pk]), {'status': 'bogus'}
        )
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, 'unpaid')

    def test_delete_invoice(self):
        self.login(self.alice)
        self.client.post(reverse('billing:invoice_delete', args=[self.invoice.pk]))
        self.assertFalse(Invoice.objects.filter(pk=self.invoice.pk).exists())

    def test_status_filter_and_search(self):
        today = timezone.localdate()
        paid = Invoice.objects.create(
            owner=self.alice, customer=self.customer, issue_date=today,
            due_date=today + timedelta(days=5), status='paid',
        )
        InvoiceItem.objects.create(invoice=paid, description='x', quantity=1, unit_price=10)
        self.login(self.alice)
        response = self.client.get(reverse('billing:invoice_list'), {'status': 'paid'})
        self.assertEqual([i.pk for i in response.context['page_obj']], [paid.pk])
        response = self.client.get(reverse('billing:invoice_list'), {'q': 'Acme'})
        self.assertEqual(len(response.context['page_obj']), 2)

    def test_dashboard_loads(self):
        self.login(self.alice)
        response = self.client.get(reverse('billing:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['invoice_count'], 1)
