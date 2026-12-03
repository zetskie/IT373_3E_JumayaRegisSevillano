from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AccountTests(TestCase):
    def register_data(self, **overrides):
        data = {
            'username': 'newuser',
            'first_name': 'New',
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
        self.assertIn('_auth_user_id', self.client.session)

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user('first', 'new@example.com', 'x-pass-12345')
        response = self.client.post(reverse('accounts:register'), self.register_data())
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='newuser').exists())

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
