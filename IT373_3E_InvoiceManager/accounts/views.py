from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from billing.models import Customer, Invoice

from .forms import ProfileForm, RegisterForm


def register(request):
    """Create a regular (non-admin) account and log the person in."""
    if request.user.is_authenticated:
        return redirect('billing:dashboard')
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f'Welcome, {user.first_name}! Your account has been created.')
            return redirect('billing:dashboard')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = RegisterForm()
    return render(request, 'accounts/register.html', {'form': form})


@login_required
def profile(request):
    """Show the account details and let the person update them."""
    if request.method == 'POST':
        form = ProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile has been updated.')
            return redirect('accounts:profile')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = ProfileForm(instance=request.user)
    if request.user.is_staff:
        customers, invoices = Customer.objects.all(), Invoice.objects.all()
    else:
        customers = Customer.objects.filter(owner=request.user)
        invoices = Invoice.objects.filter(customer__owner=request.user)
    context = {
        'form': form,
        'customer_count': customers.count(),
        'invoice_count': invoices.count(),
    }
    return render(request, 'accounts/profile.html', context)
