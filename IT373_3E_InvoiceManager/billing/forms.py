from django import forms
from django.forms import inlineformset_factory

from .models import Customer, Invoice, InvoiceItem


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
        widgets = {'address': forms.Textarea(attrs={'rows': 3})}

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if len(name) < 2:
            raise forms.ValidationError('Customer name must have at least 2 characters.')
        return name


class InvoiceForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['customer', 'issue_date', 'due_date', 'status', 'tax_rate', 'notes']
        widgets = {
            'issue_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'due_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'tax_rate': forms.NumberInput(attrs={'step': '0.01', 'min': '0', 'max': '100'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }
        help_texts = {
            'status': 'Unpaid invoices past their due date are shown as Overdue automatically.',
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        customers = Customer.objects.all()
        # Regular users can only bill their own customers.
        if user is not None and not user.is_staff:
            customers = customers.filter(owner=user)
        self.fields['customer'].queryset = customers
        self.fields['customer'].empty_label = 'Select a customer'

    def clean(self):
        cleaned = super().clean()
        issue, due = cleaned.get('issue_date'), cleaned.get('due_date')
        if issue and due and due < issue:
            self.add_error('due_date', 'The due date cannot be earlier than the issue date.')
        return cleaned


class InvoiceItemForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = InvoiceItem
        fields = ['description', 'quantity', 'unit_price']
        widgets = {
            'description': forms.TextInput(attrs={'placeholder': 'Item or service'}),
            'quantity': forms.NumberInput(attrs={'step': '0.01', 'min': '0.01'}),
            'unit_price': forms.NumberInput(attrs={'step': '0.01', 'min': '0'}),
        }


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
