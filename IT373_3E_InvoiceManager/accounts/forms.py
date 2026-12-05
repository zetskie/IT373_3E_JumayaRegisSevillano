import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

User = get_user_model()
PERSON_NAME = re.compile(r"[A-Za-z][A-Za-z .'\-]{0,149}")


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


class LoginForm(BootstrapMixin, AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'That username and password do not match. Check both and try again.',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'maxlength': '150',
            'pattern': r'[A-Za-z0-9@.+_\-]+',
            'autocomplete': 'username',
            'placeholder': 'Username',
            'title': 'Letters, numbers, and @ . + - _ only.',
        })
        self.fields['password'].widget.attrs.update({
            'maxlength': '128',
            'autocomplete': 'current-password',
            'placeholder': 'Password',
        })

    def clean_username(self):
        username = (self.cleaned_data.get('username') or '').strip()
        if not username:
            raise forms.ValidationError('Enter your username.')
        if len(username) > 150 or not re.fullmatch(r'[A-Za-z0-9@.+_-]+', username):
            raise forms.ValidationError(
                'Username can only contain letters, numbers, and @ . + - _.'
            )
        return username

    def clean_password(self):
        password = self.cleaned_data.get('password') or ''
        if not password.strip():
            raise forms.ValidationError('Enter your password.')
        if len(password) > 128:
            raise forms.ValidationError('Password cannot be longer than 128 characters.')
        return password


class RegisterForm(BootstrapMixin, UserCreationForm):
    first_name = forms.CharField(
        max_length=150,
        label='First name',
        error_messages={'required': 'Enter your first name.'},
    )
    last_name = forms.CharField(
        max_length=150,
        label='Last name',
        error_messages={'required': 'Enter your last name.'},
    )
    email = forms.EmailField(
        label='Email address',
        error_messages={'invalid': 'Enter a valid email address, such as name@example.com.'},
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'minlength': '3',
            'maxlength': '150',
            'pattern': r'[A-Za-z0-9@.+_\-]{3,150}',
            'autocomplete': 'username',
            'placeholder': 'maria',
            'title': '3 to 150 characters: letters, numbers, and @ . + - _.',
        })
        self.fields['first_name'].widget.attrs.update({
            'maxlength': '150',
            'pattern': r"[A-Za-z][A-Za-z .'\-]{0,149}",
            'autocomplete': 'given-name',
            'placeholder': 'Maria',
            'title': 'Letters, spaces, hyphens, and apostrophes only.',
        })
        self.fields['last_name'].widget.attrs.update({
            'maxlength': '150',
            'pattern': r"[A-Za-z][A-Za-z .'\-]{0,149}",
            'autocomplete': 'family-name',
            'placeholder': 'Santos',
            'title': 'Letters, spaces, hyphens, and apostrophes only.',
        })
        self.fields['email'].widget.attrs.update({
            'autocomplete': 'email',
            'placeholder': 'maria@example.com',
        })
        self.fields['password1'].widget.attrs.update({
            'minlength': '8',
            'maxlength': '128',
            'autocomplete': 'new-password',
        })
        self.fields['password2'].widget.attrs.update({
            'minlength': '8',
            'maxlength': '128',
            'autocomplete': 'new-password',
        })
        self.fields['password1'].help_text = (
            'At least 8 characters. Do not use a common password or only numbers.'
        )

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if not re.fullmatch(r'[A-Za-z0-9@.+_-]{3,150}', username):
            raise forms.ValidationError(
                'Username must be 3 to 150 characters: letters, numbers, and @ . + - _ only.'
            )
        if username.isdigit():
            raise forms.ValidationError('Username cannot be only numbers.')
        return username

    def clean_first_name(self):
        return _person_name(self.cleaned_data.get('first_name'), 'first name', required=True)

    def clean_last_name(self):
        return _person_name(self.cleaned_data.get('last_name'), 'last name', required=True)

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            raise forms.ValidationError('Enter a valid email address, such as name@example.com.')
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email


class ProfileForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email')
        widgets = {
            'first_name': forms.TextInput(attrs={
                'maxlength': '150',
                'pattern': r"[A-Za-z][A-Za-z .'\-]{0,149}",
                'title': 'Letters, spaces, hyphens, and apostrophes only.',
                'autocomplete': 'given-name',
            }),
            'last_name': forms.TextInput(attrs={
                'maxlength': '150',
                'pattern': r"[A-Za-z][A-Za-z .'\-]{0,149}",
                'title': 'Letters, spaces, hyphens, and apostrophes only. Leave blank if you have no last name.',
                'autocomplete': 'family-name',
            }),
            'email': forms.EmailInput(attrs={
                'autocomplete': 'email',
                'placeholder': 'name@example.com',
            }),
        }

    def clean_first_name(self):
        return _person_name(self.cleaned_data.get('first_name'), 'first name')

    def clean_last_name(self):
        return _person_name(self.cleaned_data.get('last_name'), 'last name')

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise forms.ValidationError('Enter an email address.')
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            raise forms.ValidationError('Enter a valid email address, such as name@example.com.')
        taken = User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError('Another account already uses this email.')
        return email


def _person_name(value, label, required=False):
    value = ' '.join((value or '').split())
    if not value:
        if required:
            raise forms.ValidationError(f'Enter a {label}.')
        return ''
    if not PERSON_NAME.fullmatch(value):
        raise forms.ValidationError(
            f'The {label} can only contain letters, spaces, hyphens, and apostrophes.'
        )
    return value
