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

    def test_issued_invoice_keeps_bill_to_after_customer_edit(self):
        self.assertEqual(self.invoice.billing_name, 'Acme Trading')
        self.customer.name = 'Acme Renamed'
        self.customer.email = 'billing@acme.example'
        self.customer.address = 'Cebu City'
        self.customer.save()
        self.invoice.save()
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.billing_name, 'Acme Trading')
        self.assertEqual(self.invoice.billing_email, '')
        self.assertEqual(self.invoice.billing_address, '')

        self.invoice.status = 'draft'
        self.invoice.save()
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.billing_name, 'Acme Renamed')
        self.assertEqual(self.invoice.billing_email, 'billing@acme.example')
        self.assertEqual(self.invoice.billing_address, 'Cebu City')

    def test_invoice_list_and_detail_use_billing_snapshot(self):
        self.customer.name = 'Acme Renamed'
        self.customer.email = 'billing@acme.example'
        self.customer.address = 'Cebu City'
        self.customer.save()
        self.login(self.alice)

        for url in (
            reverse('billing:invoice_detail', args=[self.invoice.pk]),
            reverse('billing:invoice_list'),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'Acme Trading')
                self.assertNotContains(response, 'Acme Renamed')
                self.assertNotContains(response, 'billing@acme.example')
                self.assertNotContains(response, 'Cebu City')

        response = self.client.get(
            reverse('billing:invoice_list'),
            {'field': 'customer', 'q': 'Acme Renamed'},
        )
        self.assertEqual(len(response.context['page_obj']), 0)

    def test_customer_initials(self):
        self.assertEqual(self.customer.initials, 'AT')

    def test_customer_phone_is_formatted_for_display(self):
        for phone in ('09999999999', '+639999999999'):
            with self.subTest(phone=phone):
                self.customer.phone = phone
                self.assertEqual(self.customer.formatted_phone, '0999 999 9999')

        self.customer.phone = 'not a phone number'
        self.assertEqual(self.customer.formatted_phone, 'not a phone number')

    def test_unpaid_past_due_is_saved_as_overdue(self):
        today = timezone.localdate()
        invoice = Invoice.objects.create(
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
    def test_customer_phone_is_formatted_on_customer_and_invoice_pages(self):
        self.customer.phone = '+639999999999'
        self.customer.save()
        self.login(self.alice)

        for url in (
            reverse('billing:customer_list'),
            reverse('billing:customer_detail', args=[self.customer.pk]),
            reverse('billing:invoice_detail', args=[self.invoice.pk]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, '0999 999 9999')
                self.assertNotContains(response, '+639999999999')

    def test_create_customer(self):
        self.login(self.bob)
        response = self.client.post(
            reverse('billing:customer_create'),
            {
                'name': 'New Client', 'email': 'new@example.com', 'phone_country': 'PH',
                'phone': '09171234567', 'address': 'Cebu',
            },
        )
        customer = Customer.objects.get(name='New Client')
        self.assertEqual(customer.owner, self.bob)
        self.assertEqual(customer.phone, '+639171234567')
        self.assertRedirects(response, reverse('billing:customer_detail', args=[customer.pk]))

    def test_international_phone_number_is_accepted(self):
        self.login(self.bob)
        response = self.client.post(
            reverse('billing:customer_create'),
            {
                'name': 'International Format', 'email': '', 'phone_country': 'PH',
                'phone': '+639171234567', 'address': '',
            },
        )
        self.assertRedirects(
            response,
            reverse('billing:customer_detail', args=[Customer.objects.get(name='International Format').pk]),
        )

    def test_update_customer(self):
        self.login(self.alice)
        response = self.client.post(
            reverse('billing:customer_update', args=[self.customer.pk]),
            {
                'name': 'Acme Renamed', 'email': '', 'phone_country': 'PH',
                'phone': '', 'address': '',
            },
        )
        self.assertRedirects(
            response,
            reverse('billing:customer_detail', args=[self.customer.pk]),
        )
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.name, 'Acme Renamed')

    def test_customer_list_has_date_and_action_menu(self):
        self.login(self.alice)
        response = self.client.get(reverse('billing:customer_list'))
        self.assertContains(response, 'Date added')
        self.assertContains(response, 'View')
        self.assertContains(response, 'Edit')
        self.assertContains(response, 'Delete')

    def test_customer_edit_cancel_returns_to_customer_list(self):
        self.login(self.alice)
        response = self.client.get(
            reverse('billing:customer_update', args=[self.customer.pk])
        )
        self.assertContains(
            response,
            f'href="{reverse("billing:customer_list")}"',
        )
        self.assertContains(response, '>Cancel</a>')

    def test_customer_detail_has_back_to_customers(self):
        self.login(self.alice)
        response = self.client.get(
            reverse('billing:customer_detail', args=[self.customer.pk])
        )
        self.assertContains(response, 'Back to Customers')
        self.assertContains(
            response,
            f'href="{reverse("billing:customer_list")}"',
        )
        self.assertLess(
            response.content.index(
                b'class="customer-card-heading mb-0">Acme Trading</h1>'
            ),
            response.content.index(b'<h2 class="h5">Contact details</h2>'),
        )
        self.assertContains(
            response,
            f'?customer_id={self.customer.pk}',
        )
        invoice_form = self.client.get(
            reverse('billing:invoice_create'),
            {'customer_id': self.customer.pk},
        )
        self.assertEqual(
            invoice_form.context['form']['customer'].value(),
            self.customer.pk,
        )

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

    def test_short_phone_and_duplicate_name_are_rejected(self):
        self.login(self.alice)
        response = self.client.post(
            reverse('billing:customer_create'),
            {
                'name': 'acme trading', 'email': 'other@example.com',
                'phone_country': 'PH', 'phone': '123', 'address': '',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Customer.objects.filter(owner=self.alice).count(), 1)
        self.assertContains(response, 'already have a customer')
        self.assertContains(response, 'valid Philippine phone number')

    def test_foreign_phone_number_is_rejected_for_philippines_country(self):
        self.login(self.alice)
        response = self.client.post(
            reverse('billing:customer_create'),
            {
                'name': 'Other Shop', 'email': '', 'phone_country': 'PH',
                'phone': '+14155552671', 'address': '',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'valid Philippine phone number')
        self.assertFalse(Customer.objects.filter(name='Other Shop').exists())

    def test_customer_invoice_filter(self):
        Customer.objects.create(owner=self.alice, name='No Bills Yet')
        self.login(self.alice)
        response = self.client.get(reverse('billing:customer_list'), {'invoices': 'no'})
        names = [customer.name for customer in response.context['page_obj']]
        self.assertEqual(names, ['No Bills Yet'])

    def test_search_can_target_one_field(self):
        Customer.objects.create(
            owner=self.alice, name='Harbor Supplies', email='harbor@example.com', phone='09170001111',
        )
        self.login(self.alice)
        by_email = self.client.get(reverse('billing:customer_list'), {'field': 'email', 'q': 'harbor'})
        self.assertEqual([c.name for c in by_email.context['page_obj']], ['Harbor Supplies'])
        by_company_name = self.client.get(
            reverse('billing:customer_list'), {'field': 'name', 'q': 'Harbor'}
        )
        self.assertEqual([c.name for c in by_company_name.context['page_obj']], ['Harbor Supplies'])
        by_name = self.client.get(reverse('billing:customer_list'), {'field': 'name', 'q': 'harbor@example.com'})
        self.assertEqual(len(by_name.context['page_obj']), 0)
        self.assertContains(by_company_name, 'Company Name')

    def test_missing_email_filter(self):
        Customer.objects.create(owner=self.alice, name='Has Mail', email='mail@example.com')
        self.login(self.alice)
        response = self.client.get(reverse('billing:customer_list'), {'contact': 'no_email'})
        self.assertEqual([c.name for c in response.context['page_obj']], ['Acme Trading'])

    def test_duplicate_phone_and_short_address_are_rejected(self):
        self.customer.phone = '0917 123 4567'
        self.customer.save()
        self.login(self.alice)
        response = self.client.post(
            reverse('billing:customer_create'),
            {
                'name': 'Other Shop', 'email': '', 'phone_country': 'PH',
                'phone': '09171234567', 'address': 'A',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Customer.objects.filter(owner=self.alice).count(), 1)
        self.assertContains(response, 'phone number')
        self.assertContains(response, 'at least 3 characters')

    def test_removed_name_letter_filter_address_filter_and_sort_direction(self):
        Customer.objects.create(owner=self.alice, name='Zebra Shop', address='12 Main Road')
        self.login(self.alice)
        by_letter = self.client.get(reverse('billing:customer_list'), {'letter': 'Z'})
        self.assertEqual(
            [c.name for c in by_letter.context['page_obj']],
            ['Acme Trading', 'Zebra Shop'],
        )
        self.assertNotContains(by_letter, 'Name starts with')
        with_address = self.client.get(reverse('billing:customer_list'), {'has_address': 'yes'})
        self.assertEqual([c.name for c in with_address.context['page_obj']], ['Zebra Shop'])
        descending = self.client.get(reverse('billing:customer_list'), {'sort': 'name', 'order': 'desc'})
        self.assertEqual(
            [c.name for c in descending.context['page_obj']],
            ['Zebra Shop', 'Acme Trading'],
        )

    def test_added_date_range_filters(self):
        self.login(self.alice)
        today = timezone.localdate()
        Customer.objects.create(owner=self.alice, name='Future Customer')
        Customer.objects.filter(name='Future Customer').update(
            created_at=timezone.make_aware(
                timezone.datetime.combine(today + timedelta(days=1), timezone.datetime.min.time())
            )
        )
        response = self.client.get(
            reverse('billing:customer_list'),
            {'created_from': today.isoformat(), 'created_to': today.isoformat()},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual([customer.name for customer in response.context['page_obj']], ['Acme Trading'])


class InvoiceCrudTests(BillingTestCase):
    def test_create_invoice_with_line_items(self):
        self.login(self.alice)
        response = self.client.post(
            reverse('billing:invoice_create'), invoice_post_data(self.customer)
        )
        invoice = Invoice.objects.exclude(pk=self.invoice.pk).get()
        self.assertRedirects(response, reverse('billing:invoice_detail', args=[invoice.pk]))
        self.assertEqual(invoice.customer.owner, self.alice)
        self.assertEqual(invoice.billing_name, self.customer.name)
        self.assertEqual(invoice.billing_email, self.customer.email)
        self.assertEqual(invoice.billing_address, self.customer.address)
        self.assertEqual(invoice.subtotal, Decimal('300.00'))
        self.assertEqual(invoice.total, Decimal('330.00'))

    def test_invoice_quantity_is_whole_for_pieces(self):
        self.login(self.alice)
        data = invoice_post_data(
            self.customer,
            **{'items-0-quantity': '2.38', 'items-0-unit': 'PCS'},
        )
        response = self.client.post(reverse('billing:invoice_create'), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Pieces and no unit require a whole-number quantity')
        self.assertEqual(Invoice.objects.count(), 1)

    def test_invoice_quantity_is_whole_when_unit_is_blank(self):
        self.login(self.alice)
        data = invoice_post_data(
            self.customer,
            **{'items-0-quantity': '2.38', 'items-0-unit': ''},
        )
        response = self.client.post(reverse('billing:invoice_create'), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Pieces and no unit require a whole-number quantity')
        self.assertEqual(Invoice.objects.count(), 1)

    def test_invoice_quantity_accepts_decimal_with_unit(self):
        self.login(self.alice)
        data = invoice_post_data(
            self.customer,
            **{'items-0-quantity': '2.38', 'items-0-unit': 'KG'},
        )
        response = self.client.post(reverse('billing:invoice_create'), data)
        self.assertRedirects(
            response,
            reverse(
                'billing:invoice_detail',
                args=[Invoice.objects.exclude(pk=self.invoice.pk).get().pk],
            ),
        )
        item = InvoiceItem.objects.exclude(invoice=self.invoice).get()
        self.assertEqual(item.quantity, Decimal('2.38'))
        self.assertEqual(item.unit, 'KG')

    def test_invoice_detail_shows_unit_abbreviation_in_its_own_column(self):
        item = self.invoice.items.first()
        item.quantity = Decimal('2.38')
        item.unit = 'KG'
        item.save()
        self.login(self.alice)
        response = self.client.get(reverse('billing:invoice_detail', args=[self.invoice.pk]))
        self.assertContains(response, '<th>Unit</th>', html=True)
        self.assertRegex(
            response.content.decode(),
            r'<td class="text-end">2\.38</td>\s*<td>KG</td>\s*<td class="text-end">',
        )

    def test_unit_dropdown_has_common_measurements(self):
        self.login(self.alice)
        response = self.client.get(reverse('billing:invoice_create'))
        self.assertContains(response, 'No unit (whole quantity)')
        self.assertContains(response, 'Kilograms (KG)')
        self.assertContains(response, 'Pieces (PCS)')
        unit_field = response.context['formset'].empty_form['unit']
        self.assertEqual(unit_field.value(), '')
        labels = [label for _value, label in unit_field.field.choices]
        self.assertEqual(labels[0], 'No unit (whole quantity)')
        self.assertEqual(labels[1:], sorted(labels[1:], key=str.casefold))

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

    def test_admin_invoice_follows_selected_customer_owner(self):
        self.login(self.boss)
        response = self.client.post(
            reverse('billing:invoice_create'),
            invoice_post_data(self.customer, owner_id=str(self.alice.pk)),
        )
        invoice = Invoice.objects.exclude(pk=self.invoice.pk).get()
        self.assertRedirects(response, reverse('billing:invoice_detail', args=[invoice.pk]))
        self.assertEqual(invoice.customer.owner, self.alice)

        response = self.client.get(
            reverse('billing:invoice_list'), {'owner': self.alice.username}
        )
        self.assertContains(response, invoice.number)
        self.assertContains(response, self.alice.username)
        response = self.client.get(
            reverse('billing:invoice_list'), {'owner': self.boss.username}
        )
        self.assertNotContains(response, invoice.number)

        self.login(self.alice)
        response = self.client.get(reverse('billing:invoice_list'))
        self.assertContains(response, invoice.number)

    def test_admin_invoice_creation_is_scoped_to_selected_owner(self):
        other_customer = Customer.objects.create(owner=self.bob, name='Bob customer')
        self.login(self.boss)
        response = self.client.get(
            reverse('billing:invoice_create'),
            {'owner_id': self.alice.pk, 'customer_id': self.customer.pk},
        )
        self.assertEqual(
            list(response.context['form'].fields['customer'].queryset),
            [self.customer],
        )
        self.assertContains(response, 'Managing invoices for')
        self.assertContains(response, 'Add a customer for this user')
        self.assertEqual(
            response.context['form']['customer'].value(),
            self.customer.pk,
        )
        self.assertEqual(
            self.client.get(
                reverse('billing:invoice_create'),
                {'owner_id': self.alice.pk, 'customer_id': other_customer.pk},
            ).status_code,
            404,
        )
        unselected = self.client.get(reverse('billing:invoice_create'))
        self.assertContains(unselected, 'app-notice')

        invalid = self.client.post(
            reverse('billing:invoice_create'),
            invoice_post_data(other_customer, owner_id=str(self.alice.pk)),
        )
        self.assertEqual(invalid.status_code, 200)
        self.assertEqual(Invoice.objects.count(), 1)

    def test_admin_can_add_customer_for_selected_user_from_invoice_form(self):
        self.login(self.boss)
        form_response = self.client.get(
            reverse('billing:customer_create'),
            {'owner_id': self.alice.pk, 'return_to_invoice': '1'},
        )
        self.assertContains(form_response, 'app-notice')
        response = self.client.post(
            reverse('billing:customer_create'),
            {
                'owner_id': str(self.alice.pk),
                'return_to_invoice': '1',
                'name': 'Alice New Customer',
                'email': '',
                'phone_country': 'PH',
                'phone': '',
                'address': '',
            },
        )
        customer = Customer.objects.get(name='Alice New Customer')
        self.assertEqual(customer.owner, self.alice)
        self.assertRedirects(
            response,
            f"{reverse('billing:invoice_create')}?owner_id={self.alice.pk}",
        )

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

    def test_invoice_edit_cancel_and_back_links_use_invoice_list(self):
        self.login(self.alice)
        response = self.client.get(
            reverse('billing:invoice_update', args=[self.invoice.pk])
        )
        invoice_list_url = reverse('billing:invoice_list')
        self.assertContains(response, f'href="{invoice_list_url}"')
        self.assertContains(response, 'Back to Invoices')
        self.assertContains(response, '>Cancel</a>')

    def test_invoice_detail_has_consistent_back_and_action_menu(self):
        self.login(self.alice)
        response = self.client.get(
            reverse('billing:invoice_detail', args=[self.invoice.pk])
        )
        self.assertContains(response, 'Back to Invoices')
        self.assertContains(
            response,
            f'href="{reverse("billing:invoice_list")}"',
        )
        self.assertContains(response, 'actions-menu-btn')

    def test_invoice_list_uses_action_menu(self):
        self.login(self.alice)
        response = self.client.get(reverse('billing:invoice_list'))
        self.assertContains(response, 'actions-menu-btn')
        self.assertContains(response, '>View</a>')
        self.assertContains(response, '>Edit</a>')
        self.assertContains(response, '>Delete</a>')

    def test_delete_confirmation_cancel_returns_to_lists(self):
        self.login(self.alice)
        customer_response = self.client.get(
            reverse('billing:customer_delete', args=[self.customer.pk])
        )
        invoice_response = self.client.get(
            reverse('billing:invoice_delete', args=[self.invoice.pk])
        )
        self.assertContains(
            customer_response,
            f'href="{reverse("billing:customer_list")}"',
        )
        self.assertContains(
            invoice_response,
            f'href="{reverse("billing:invoice_list")}"',
        )

    def test_status_filter_and_search(self):
        today = timezone.localdate()
        paid = Invoice.objects.create(
            customer=self.customer, issue_date=today,
            due_date=today + timedelta(days=5), status='paid',
        )
        InvoiceItem.objects.create(invoice=paid, description='x', quantity=1, unit_price=10)
        self.login(self.alice)
        response = self.client.get(reverse('billing:invoice_list'), {'status': 'paid'})
        self.assertEqual([i.pk for i in response.context['page_obj']], [paid.pk])
        response = self.client.get(reverse('billing:invoice_list'), {'q': 'Acme'})
        self.assertEqual(len(response.context['page_obj']), 2)
        response = self.client.get(reverse('billing:invoice_list'), {
            'customer': 'Acme',
            'issued_from': today.isoformat(),
            'min_total': '200',
            'q': 'Consulting',
        })
        self.assertEqual([i.pk for i in response.context['page_obj']], [self.invoice.pk])
        self.assertContains(response, 'type="search" name="customer"')
        self.assertContains(response, 'placeholder="Search company name"')
        self.assertNotContains(response, '<select id="invoice-customer"')

    def test_search_field_due_window_and_removed_notes_filter(self):
        today = timezone.localdate()
        soon = Invoice.objects.create(
            customer=self.customer, issue_date=today,
            due_date=today + timedelta(days=3), status='unpaid', notes='Pay this week',
        )
        InvoiceItem.objects.create(
            invoice=soon, description='Rush delivery', quantity=1, unit_price=Decimal('40')
        )
        self.login(self.alice)
        by_item = self.client.get(reverse('billing:invoice_list'), {'field': 'item', 'q': 'Rush'})
        self.assertEqual([i.pk for i in by_item.context['page_obj']], [soon.pk])
        by_number = self.client.get(reverse('billing:invoice_list'), {'field': 'number', 'q': 'Rush'})
        self.assertEqual(len(by_number.context['page_obj']), 0)
        by_notes = self.client.get(reverse('billing:invoice_list'), {'field': 'notes', 'q': 'Pay this week'})
        self.assertEqual([i.pk for i in by_notes.context['page_obj']], [soon.pk])
        due_soon = self.client.get(reverse('billing:invoice_list'), {'due_window': 'week'})
        self.assertEqual([i.pk for i in due_soon.context['page_obj']], [soon.pk])
        notes_filter = self.client.get(reverse('billing:invoice_list'), {'has_notes': 'yes'})
        self.assertEqual(
            {i.pk for i in notes_filter.context['page_obj']},
            {self.invoice.pk, soon.pk},
        )
        self.assertNotContains(notes_filter, 'name="has_notes"')
        no_tax = self.client.get(reverse('billing:invoice_list'), {'tax': 'no'})
        self.assertEqual([i.pk for i in no_tax.context['page_obj']], [soon.pk])
        oldest_first = self.client.get(reverse('billing:invoice_list'), {'sort': 'newest', 'order': 'asc'})
        self.assertEqual(list(oldest_first.context['page_obj'])[0].pk, self.invoice.pk)

    def test_invalid_filters_are_reported_and_skipped(self):
        self.login(self.alice)
        response = self.client.get(reverse('billing:invoice_list'), {
            'issued_from': 'not-a-date',
            'min_total': '500',
            'max_total': '10',
            'status': 'bogus',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'not a valid date')
        self.assertContains(response, 'total range')
        self.assertContains(response, 'Status is not a valid choice')
        self.assertEqual(len(response.context['page_obj']), 1)

    def test_issue_date_and_symbol_only_item_are_rejected(self):
        self.login(self.alice)
        today = timezone.localdate()
        data = invoice_post_data(
            self.customer,
            issue_date=(today.replace(year=today.year - 11)).isoformat(),
            due_date=(today.replace(year=today.year - 11) + timedelta(days=5)).isoformat(),
        )
        data['items-0-description'] = '!!!'
        response = self.client.post(reverse('billing:invoice_create'), data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Invoice.objects.count(), 1)
        self.assertContains(response, '10 years')
        self.assertContains(response, 'letter or number')

    def test_negative_price_and_high_tax_are_rejected(self):
        self.login(self.alice)
        data = invoice_post_data(self.customer, tax_rate='150')
        data['items-0-unit_price'] = '-5'
        response = self.client.post(reverse('billing:invoice_create'), data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Invoice.objects.count(), 1)
        self.assertContains(response, 'between 0 and 100')
        self.assertContains(response, 'cannot be negative')

    def test_dashboard_loads(self):
        self.login(self.alice)
        response = self.client.get(reverse('billing:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['invoice_count'], 1)
        self.assertContains(response, 'data-dashboard-invoice')
        self.assertContains(response, f'data-number="{self.invoice.number}"')
        self.assertContains(response, 'data-status-label="Unpaid"')
        self.assertContains(response, 'aria-current="true"')
