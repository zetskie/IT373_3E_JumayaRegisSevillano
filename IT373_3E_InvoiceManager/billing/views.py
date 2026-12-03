from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import CustomerForm, InvoiceForm, InvoiceItemFormSet
from .models import Customer, Invoice

PER_PAGE = 8


def scoped(queryset, user):
    """Roles and permissions.

    Admin (staff) users see everything. Regular users only ever see rows they
    own, so asking for somebody else's record gives a 404 page.
    """
    if user.is_staff:
        return queryset
    return queryset.filter(owner=user)


def paginate(request, queryset):
    """Return (page, querystring-without-page) for the pagination links."""
    page = Paginator(queryset, PER_PAGE).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return page, params.urlencode()


# ---------------------------------------------------------------- home
def home(request):
    if request.user.is_authenticated:
        return redirect('billing:dashboard')
    return render(request, 'billing/home.html')


@login_required
def dashboard(request):
    Invoice.mark_overdue()
    invoices = list(
        scoped(
            Invoice.objects.select_related('customer', 'owner').prefetch_related('items'),
            request.user,
        )
    )
    rows = []
    for value, label in Invoice.Status.choices:
        group = [inv for inv in invoices if inv.status == value]
        rows.append({
            'key': value,
            'label': label,
            'count': len(group),
            'amount': sum((inv.total for inv in group), Decimal('0.00')),
            'badge': Invoice.BADGES[value],
        })
    outstanding = sum(
        (row['amount'] for row in rows if row['key'] in ('unpaid', 'overdue')),
        Decimal('0.00'),
    )
    overdue_amount = next((row['amount'] for row in rows if row['key'] == 'overdue'), Decimal('0.00'))
    unpaid_amount = next((row['amount'] for row in rows if row['key'] == 'unpaid'), Decimal('0.00'))
    paid_amount = next((row['amount'] for row in rows if row['key'] == 'paid'), Decimal('0.00'))
    today = timezone.localdate()
    soon = today + timedelta(days=30)
    due_soon = [
        inv for inv in invoices
        if inv.status in ('unpaid', 'overdue') and inv.due_date and today <= inv.due_date <= soon
    ]
    due_soon_amount = sum((inv.total for inv in due_soon), Decimal('0.00'))
    unpaid_invoices = [inv for inv in invoices if inv.status in ('unpaid', 'overdue')]
    paid_invoices = [inv for inv in invoices if inv.status == 'paid']
    pay_days = []
    for inv in paid_invoices:
        paid_on = timezone.localtime(inv.updated_at).date()
        pay_days.append(max(0, (paid_on - inv.issue_date).days))
    avg_days_to_pay = round(sum(pay_days) / len(pay_days)) if pay_days else 0
    snapshot = unpaid_invoices[0] if unpaid_invoices else (invoices[0] if invoices else None)
    context = {
        'rows': rows,
        'outstanding': outstanding,
        'overdue_amount': overdue_amount,
        'unpaid_amount': unpaid_amount,
        'paid_amount': paid_amount,
        'due_soon_amount': due_soon_amount,
        'avg_days_to_pay': avg_days_to_pay,
        'unpaid_invoices': unpaid_invoices[:6],
        'snapshot': snapshot,
        'invoice_count': len(invoices),
        'customer_count': scoped(Customer.objects.all(), request.user).count(),
        'recent': invoices[:5],
        'chart_data': {
            'labels': [row['label'] for row in rows],
            'counts': [row['count'] for row in rows],
        },
    }
    return render(request, 'billing/dashboard.html', context)


# ----------------------------------------------------------- customers
@login_required
def customer_list(request):
    query = request.GET.get('q', '').strip()
    customers = scoped(
        Customer.objects.select_related('owner').annotate(invoice_count=Count('invoices')),
        request.user,
    )
    if query:
        customers = customers.filter(
            Q(name__icontains=query) | Q(email__icontains=query) | Q(phone__icontains=query)
        )
    page, querystring = paginate(request, customers)
    return render(request, 'billing/customer_list.html', {
        'page_obj': page, 'querystring': querystring, 'q': query,
    })


@login_required
def customer_create(request):
    if request.method == 'POST':
        form = CustomerForm(request.POST)
        if form.is_valid():
            customer = form.save(commit=False)
            customer.owner = request.user
            customer.save()
            messages.success(request, f'Customer "{customer.name}" was added.')
            return redirect('billing:customer_detail', pk=customer.pk)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = CustomerForm()
    return render(request, 'billing/customer_form.html', {'form': form, 'title': 'Add customer'})


@login_required
def customer_detail(request, pk):
    customer = get_object_or_404(scoped(Customer.objects.all(), request.user), pk=pk)
    invoices = customer.invoices.prefetch_related('items')
    return render(request, 'billing/customer_detail.html', {
        'customer': customer, 'invoices': invoices,
    })


@login_required
def customer_update(request, pk):
    customer = get_object_or_404(scoped(Customer.objects.all(), request.user), pk=pk)
    if request.method == 'POST':
        form = CustomerForm(request.POST, instance=customer)
        if form.is_valid():
            form.save()
            messages.success(request, f'Customer "{customer.name}" was updated.')
            return redirect('billing:customer_detail', pk=customer.pk)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = CustomerForm(instance=customer)
    return render(request, 'billing/customer_form.html', {
        'form': form, 'title': 'Edit customer', 'customer': customer,
    })


@login_required
def customer_delete(request, pk):
    customer = get_object_or_404(scoped(Customer.objects.all(), request.user), pk=pk)
    has_invoices = customer.invoices.exists()
    if request.method == 'POST':
        if has_invoices:
            messages.error(
                request,
                'This customer still has invoices. Delete or reassign them first.',
            )
            return redirect('billing:customer_detail', pk=customer.pk)
        name = customer.name
        customer.delete()
        messages.success(request, f'Customer "{name}" was deleted.')
        return redirect('billing:customer_list')
    return render(request, 'billing/customer_confirm_delete.html', {
        'customer': customer, 'has_invoices': has_invoices,
    })


# ------------------------------------------------------------ invoices
@login_required
def invoice_list(request):
    """Invoice history with search, status filter and pagination."""
    Invoice.mark_overdue()
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '')
    invoices = scoped(
        Invoice.objects.select_related('customer', 'owner').prefetch_related('items'),
        request.user,
    )
    if query:
        invoices = invoices.filter(
            Q(number__icontains=query) | Q(customer__name__icontains=query)
        )
    if status in Invoice.Status.values:
        invoices = invoices.filter(status=status)
    page, querystring = paginate(request, invoices)
    return render(request, 'billing/invoice_list.html', {
        'page_obj': page,
        'querystring': querystring,
        'q': query,
        'status': status,
        'statuses': Invoice.Status.choices,
    })


@login_required
def invoice_create(request):
    if request.method == 'POST':
        form = InvoiceForm(request.POST, user=request.user)
        formset = InvoiceItemFormSet(request.POST, instance=Invoice())
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                invoice = form.save(commit=False)
                invoice.owner = request.user
                invoice.save()
                formset.instance = invoice
                formset.save()
            messages.success(request, f'Invoice {invoice.number} was created.')
            return redirect('billing:invoice_detail', pk=invoice.pk)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = InvoiceForm(user=request.user)
        formset = InvoiceItemFormSet(instance=Invoice())
    return render(request, 'billing/invoice_form.html', {
        'form': form, 'formset': formset, 'title': 'New invoice',
    })


@login_required
def invoice_detail(request, pk):
    Invoice.mark_overdue()
    invoice = get_object_or_404(
        scoped(
            Invoice.objects.select_related('customer', 'owner').prefetch_related('items'),
            request.user,
        ),
        pk=pk,
    )
    return render(request, 'billing/invoice_detail.html', {'invoice': invoice})


@login_required
def invoice_update(request, pk):
    invoice = get_object_or_404(scoped(Invoice.objects.all(), request.user), pk=pk)
    if request.method == 'POST':
        form = InvoiceForm(request.POST, instance=invoice, user=request.user)
        formset = InvoiceItemFormSet(request.POST, instance=invoice)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                form.save()
                formset.save()
            messages.success(request, f'Invoice {invoice.number} was updated.')
            return redirect('billing:invoice_detail', pk=invoice.pk)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = InvoiceForm(instance=invoice, user=request.user)
        formset = InvoiceItemFormSet(instance=invoice)
    return render(request, 'billing/invoice_form.html', {
        'form': form, 'formset': formset, 'invoice': invoice,
        'title': f'Edit invoice {invoice.number}',
    })


@login_required
def invoice_delete(request, pk):
    invoice = get_object_or_404(scoped(Invoice.objects.all(), request.user), pk=pk)
    if request.method == 'POST':
        number = invoice.number
        invoice.delete()
        messages.success(request, f'Invoice {number} was deleted.')
        return redirect('billing:invoice_list')
    return render(request, 'billing/invoice_confirm_delete.html', {'invoice': invoice})


@login_required
@require_POST
def invoice_status(request, pk):
    """Quick status change (for example Mark as paid) from the detail page."""
    invoice = get_object_or_404(scoped(Invoice.objects.all(), request.user), pk=pk)
    new_status = request.POST.get('status')
    if new_status not in Invoice.Status.values:
        messages.error(request, 'That status is not valid.')
    else:
        invoice.status = new_status
        invoice.save()
        messages.success(
            request, f'Invoice {invoice.number} is now {invoice.get_status_display().lower()}.'
        )
    return redirect('billing:invoice_detail', pk=invoice.pk)
