from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AccountTests(TestCase):
    def register_data(self, **overrides):
        data = {
            'username': 'newuser',
            'first_name': 'New',
            'last_name': 'User',
            'email': 'new@example.com',
            'password1': 'Str0ng-pass-123',
            'password2': 'Str0ng-pass-123',
        }
        data.update(overrides)
        return data

    def test_register_creates_regular_user_and_logs_in(self):
        response = self.client.post(reverse('accounts:register'), self.register_data())
        self.assertRedirects(response, reverse('billing:dashboard'))
        user = User.objects.get(username='newuser')
        self.assertFalse(user.is_staff)
        self.assertEqual(user.last_name, 'User')
        self.assertIn('_auth_user_id', self.client.session)

    def test_registration_requires_last_name(self):
        response = self.client.post(
            reverse('accounts:register'), self.register_data(last_name='')
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Enter your last name.')
        self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user('first', 'new@example.com', 'x-pass-12345')
        response = self.client.post(reverse('accounts:register'), self.register_data())
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_invalid_first_name_is_rejected(self):
        response = self.client.post(reverse('accounts:register'), self.register_data(first_name='N3w'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_numeric_username_and_bad_email_are_rejected(self):
        response = self.client.post(
            reverse('accounts:register'),
            self.register_data(username='12345', email='not-an-email'),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='12345').exists())
        self.assertContains(response, 'valid email')

    def test_login_rejects_a_username_with_spaces(self):
        response = self.client.post(
            reverse('accounts:login'), {'username': 'bad name', 'password': 'x-pass-12345'}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'letters, numbers')

    def test_login_and_logout(self):
        User.objects.create_user('tester', 'tester@example.com', 'x-pass-12345')
        response = self.client.post(
            reverse('accounts:login'), {'username': 'tester', 'password': 'x-pass-12345'}
        )
        self.assertRedirects(response, reverse('billing:dashboard'))
        self.client.post(reverse('accounts:logout'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_profile_requires_login(self):
        response = self.client.get(reverse('accounts:profile'))
        self.assertEqual(response.status_code, 302)
