import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, DecimalField, ExpressionWrapper, F, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render, reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import CustomerForm, InvoiceForm, InvoiceItemFormSet
from .models import Customer, Invoice, InvoiceItem

User = get_user_model()

PER_PAGE = 8
QUERY_LIMIT = 80
MONEY_LIMIT = Decimal('999999999.99')
USERNAME_PATTERN = re.compile(r'[A-Za-z0-9@.+_-]+')
CUSTOMER_SEARCH_FIELDS = {
    'name': ('name',),
    'email': ('email',),
    'phone': ('phone',),
    'address': ('address',),
}
INVOICE_DUE_WINDOWS = {'past', 'week', 'month', 'later'}


def scoped(queryset, user):
    """Roles and permissions.

    Admin (staff) users see everything. Regular users only ever see rows they
    own, so asking for somebody else's record gives a 404 page.
    """
    if user.is_staff:
        return queryset
    if queryset.model is Invoice:
        return queryset.filter(customer__owner=user)
    return queryset.filter(owner=user)


def paginate(request, queryset):
    """Return (page, querystring-without-page) for the pagination links."""
    page = Paginator(queryset, PER_PAGE).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return page, params.urlencode()


def _text(request, name):
    return request.GET.get(name, '').strip()


def _search_text(request, name, warnings, label='Search'):
    value = _text(request, name)
    if len(value) > QUERY_LIMIT:
        warnings.append(f'{label} is limited to {QUERY_LIMIT} characters, so extra text was ignored.')
        value = value[:QUERY_LIMIT]
    return value


def _choice(request, name, allowed, warnings=None, label=''):
    value = _text(request, name)
    if not value:
        return ''
    if value in allowed:
        return value
    if warnings is not None and label:
        warnings.append(f'{label} is not a valid choice, so that filter was skipped.')
    return ''


def _date_param(request, name, warnings, label):
    raw = _text(request, name)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        warnings.append(f'{label} is not a valid date, so that filter was skipped.')
        return None


def _decimal_param(request, name, warnings, label):
    raw = _text(request, name)
    if not raw:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        warnings.append(f'{label} is not a valid amount, so that filter was skipped.')
        return None
    if value < 0:
        warnings.append(f'{label} cannot be negative, so that filter was skipped.')
        return None
    if value > MONEY_LIMIT:
        warnings.append(f'{label} is too large, so that filter was skipped.')
        return None
    return value


def _ordered_range(start, end, warnings, label):
    if start is not None and end is not None and start > end:
        warnings.append(f'{label} starts after it ends, so that range was skipped.')
        return None, None
    return start, end


def _directed(keys, order):
    """Flip a default ordering when the user picks the other direction."""
    if order not in ('asc', 'desc'):
        return keys
    natural_desc = keys[0].startswith('-')
    if (order == 'desc') == natural_desc:
        return keys
    return [key[1:] if key.startswith('-') else f'-{key}' for key in keys]


def _owner_param(request, warnings):
    if not request.user.is_staff:
        return ''
    owner = _search_text(request, 'owner', warnings, 'Owner')
    if owner and not USERNAME_PATTERN.fullmatch(owner):
        warnings.append('Owner search can only use letters, numbers, and @ . + - _.')
        return ''
    return owner


def _customer_search(field, query):
    names = CUSTOMER_SEARCH_FIELDS.get(field, ('name', 'email', 'phone', 'address'))
    lookup = Q()
    for name in names:
        lookup |= Q(**{f'{name}__icontains': query})
    return lookup


def _invoice_search(field, query):
    if field == 'number':
        return Q(number__icontains=query)
    if field == 'customer':
        return Q(billing_name__icontains=query)
    if field == 'notes':
        return Q(notes__icontains=query)
    if field == 'item':
        return Q(items__description__icontains=query)
    return (
        Q(number__icontains=query)
        | Q(billing_name__icontains=query)
        | Q(billing_email__icontains=query)
        | Q(notes__icontains=query)
        | Q(items__description__icontains=query)
    )


def annotate_invoice_total(queryset):
    """Attach computed_total (subtotal plus tax) without changing stored rows."""
    line = ExpressionWrapper(
        F('quantity') * F('unit_price'),
        output_field=DecimalField(max_digits=14, decimal_places=2),
    )
    item_sum = (
        InvoiceItem.objects.filter(invoice=OuterRef('pk'))
        .values('invoice')
        .annotate(total=Sum(line))
        .values('total')[:1]
    )
    money = DecimalField(max_digits=14, decimal_places=2)
    queryset = queryset.annotate(
        line_sum=Coalesce(
            Subquery(item_sum, output_field=money),
            Value(Decimal('0.00')),
            output_field=money,
        )
    )
    return queryset.annotate(
        computed_total=ExpressionWrapper(
            F('line_sum') * (Value(Decimal('1')) + F('tax_rate') / Value(Decimal('100'))),
            output_field=DecimalField(max_digits=16, decimal_places=4),
        )
    )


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
            Invoice.objects.select_related('customer__owner').prefetch_related('items'),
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
    warnings = []
    query = _search_text(request, 'q', warnings)
    field = _choice(
        request, 'field', set(CUSTOMER_SEARCH_FIELDS), warnings, 'Search field',
    )
    invoices = _choice(request, 'invoices', {'yes', 'no'}, warnings, 'Invoice filter')
    contact = _choice(
        request, 'contact', {'email', 'phone', 'no_email', 'no_phone'}, warnings, 'Contact filter',
    )
    sort = _choice(request, 'sort', {'name', 'newest', 'invoices'}, warnings, 'Sort') or 'name'
    order = _choice(request, 'order', {'asc', 'desc'}, warnings, 'Sort direction')
    owner = _owner_param(request, warnings)
    has_address = _choice(request, 'has_address', {'yes', 'no'}, warnings, 'Address filter')
    created_from = _date_param(request, 'created_from', warnings, 'Added from')
    created_to = _date_param(request, 'created_to', warnings, 'Added to')
    created_from, created_to = _ordered_range(
        created_from, created_to, warnings, 'The added-date range',
    )
    customers = scoped(
        Customer.objects.select_related('owner').annotate(invoice_count=Count('invoices')),
        request.user,
    )
    if query:
        customers = customers.filter(_customer_search(field, query))
    if invoices == 'yes':
        customers = customers.filter(invoice_count__gt=0)
    elif invoices == 'no':
        customers = customers.filter(invoice_count=0)
    if contact == 'email':
        customers = customers.exclude(email='')
    elif contact == 'phone':
        customers = customers.exclude(phone='')
    elif contact == 'no_email':
        customers = customers.filter(email='')
    elif contact == 'no_phone':
        customers = customers.filter(phone='')
    if has_address == 'yes':
        customers = customers.exclude(address='')
    elif has_address == 'no':
        customers = customers.filter(address='')
    if owner:
        customers = customers.filter(owner__username__icontains=owner)
    if created_from:
        customers = customers.filter(created_at__date__gte=created_from)
    if created_to:
        customers = customers.filter(created_at__date__lte=created_to)
    ordering = {
        'name': ['name'],
        'newest': ['-created_at'],
        'invoices': ['-invoice_count', 'name'],
    }
    customers = customers.order_by(*_directed(ordering[sort], order))
    page, querystring = paginate(request, customers)
    filters_open = bool(
        invoices or contact or has_address or owner or created_from or created_to
    )
    return render(request, 'billing/customer_list.html', {
        'page_obj': page,
        'querystring': querystring,
        'q': query,
        'field': field,
        'invoices': invoices,
        'contact': contact,
        'sort': sort,
        'order': order,
        'owner': owner,
        'has_address': has_address,
        'created_from': created_from.isoformat() if created_from else '',
        'created_to': created_to.isoformat() if created_to else '',
        'filter_warnings': warnings,
        'filters_open': bool(
            invoices or contact or has_address or owner or created_from or created_to
        ),
        'filters_active': bool(
            query or field or invoices or contact or has_address or owner
            or created_from or created_to or order or sort != 'name'
        ),
    })


@login_required
def customer_create(request):
    owner_id = request.POST.get('owner_id') if request.method == 'POST' else request.GET.get('owner_id')
    customer_owner = request.user
    if request.user.is_staff and owner_id:
        customer_owner = get_object_or_404(User, pk=owner_id)
    return_to_invoice = (
        request.POST.get('return_to_invoice') == '1'
        if request.method == 'POST'
        else request.GET.get('return_to_invoice') == '1'
    )
    if request.method == 'POST':
        form = CustomerForm(request.POST, user=customer_owner)
        if form.is_valid():
            customer = form.save(commit=False)
            customer.owner = customer_owner
            customer.save()
            messages.success(request, f'Customer "{customer.name}" was added.')
            if return_to_invoice:
                return redirect(f"{reverse('billing:invoice_create')}?owner_id={customer_owner.pk}")
            return redirect('billing:customer_detail', pk=customer.pk)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = CustomerForm(user=customer_owner)
    back_url = reverse('billing:customer_list')
    if return_to_invoice:
        back_url = f"{reverse('billing:invoice_create')}?owner_id={customer_owner.pk}"
    return render(request, 'billing/customer_form.html', {
        'form': form,
        'title': 'Add customer',
        'customer_owner': customer_owner if request.user.is_staff else None,
        'owner_id': customer_owner.pk if request.user.is_staff else '',
        'return_to_invoice': return_to_invoice,
        'back_url': back_url,
    })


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
        form = CustomerForm(request.POST, instance=customer, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f'Customer "{customer.name}" was updated.')
            return redirect('billing:customer_detail', pk=customer.pk)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = CustomerForm(instance=customer, user=request.user)
    return render(request, 'billing/customer_form.html', {
        'form': form, 'title': 'Edit customer', 'customer': customer,
        'back_url': reverse('billing:customer_list'),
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
    """Invoice history with search, filters and pagination."""
    Invoice.mark_overdue()
    warnings = []
    query = _search_text(request, 'q', warnings)
    field = _choice(
        request, 'field', {'number', 'customer', 'notes', 'item'}, warnings, 'Search field',
    )
    status = _choice(request, 'status', set(Invoice.Status.values), warnings, 'Status')
    sort = _choice(request, 'sort', {'newest', 'oldest', 'due', 'amount'}, warnings, 'Sort') or 'newest'
    order = _choice(request, 'order', {'asc', 'desc'}, warnings, 'Sort direction')
    due_window = _choice(request, 'due_window', INVOICE_DUE_WINDOWS, warnings, 'Due window')
    tax = _choice(request, 'tax', {'yes', 'no'}, warnings, 'Tax filter')
    customer_name = _search_text(request, 'customer', warnings, 'Company name')
    owner = _owner_param(request, warnings)
    selected_owner = None
    if request.user.is_staff and owner:
        selected_owner = User.objects.filter(username__iexact=owner).first()
    issued_from = _date_param(request, 'issued_from', warnings, 'Issued from')
    issued_to = _date_param(request, 'issued_to', warnings, 'Issued to')
    due_from = _date_param(request, 'due_from', warnings, 'Due from')
    due_to = _date_param(request, 'due_to', warnings, 'Due to')
    issued_from, issued_to = _ordered_range(
        issued_from, issued_to, warnings, 'The issue-date range',
    )
    due_from, due_to = _ordered_range(due_from, due_to, warnings, 'The due-date range')
    min_total = _decimal_param(request, 'min_total', warnings, 'Minimum total')
    max_total = _decimal_param(request, 'max_total', warnings, 'Maximum total')
    min_total, max_total = _ordered_range(
        min_total, max_total, warnings, 'The total range',
    )

    invoices = scoped(
        Invoice.objects.select_related('customer__owner').prefetch_related('items'),
        request.user,
    )
    if query:
        invoices = invoices.filter(_invoice_search(field, query)).distinct()
    if status:
        invoices = invoices.filter(status=status)
    if customer_name:
        invoices = invoices.filter(billing_name__icontains=customer_name)
    if owner:
        invoices = invoices.filter(customer__owner__username__icontains=owner)
    today = timezone.localdate()
    if due_window == 'past':
        invoices = invoices.filter(due_date__lt=today)
    elif due_window == 'week':
        invoices = invoices.filter(due_date__gte=today, due_date__lte=today + timedelta(days=7))
    elif due_window == 'month':
        invoices = invoices.filter(due_date__gte=today, due_date__lte=today + timedelta(days=30))
    elif due_window == 'later':
        invoices = invoices.filter(due_date__gt=today + timedelta(days=30))
    if tax == 'yes':
        invoices = invoices.filter(tax_rate__gt=0)
    elif tax == 'no':
        invoices = invoices.filter(tax_rate=0)
    if issued_from:
        invoices = invoices.filter(issue_date__gte=issued_from)
    if issued_to:
        invoices = invoices.filter(issue_date__lte=issued_to)
    if due_from:
        invoices = invoices.filter(due_date__gte=due_from)
    if due_to:
        invoices = invoices.filter(due_date__lte=due_to)
    if min_total is not None or max_total is not None or sort == 'amount':
        invoices = annotate_invoice_total(invoices)
    if min_total is not None:
        invoices = invoices.filter(computed_total__gte=min_total)
    if max_total is not None:
        invoices = invoices.filter(computed_total__lte=max_total)
    ordering = {
        'newest': ['-issue_date', '-id'],
        'oldest': ['issue_date', 'id'],
        'due': ['due_date', 'id'],
        'amount': ['-computed_total', '-id'],
    }
    invoices = invoices.order_by(*_directed(ordering[sort], order))
    page, querystring = paginate(request, invoices)
    filters_open = any([
        customer_name, owner, due_window, tax,
        issued_from, issued_to, due_from, due_to,
        min_total is not None, max_total is not None,
    ])
    filters_active = any([
        query, field, status, order, filters_open, sort != 'newest',
    ])
    return render(request, 'billing/invoice_list.html', {
        'page_obj': page,
        'querystring': querystring,
        'q': query,
        'field': field,
        'status': status,
        'statuses': Invoice.Status.choices,
        'customer_name': customer_name,
        'sort': sort,
        'order': order,
        'due_window': due_window,
        'tax': tax,
        'owner': owner,
        'selected_owner_id': selected_owner.pk if selected_owner else '',
        'issued_from': issued_from.isoformat() if issued_from else '',
        'issued_to': issued_to.isoformat() if issued_to else '',
        'due_from': due_from.isoformat() if due_from else '',
        'due_to': due_to.isoformat() if due_to else '',
        'min_total': f'{min_total}' if min_total is not None else '',
        'max_total': f'{max_total}' if max_total is not None else '',
        'filter_warnings': warnings,
        'filters_open': filters_open,
        'filters_active': filters_active,
    })


@login_required
def invoice_create(request):
    owner_id = request.POST.get('owner_id') if request.method == 'POST' else request.GET.get('owner_id')
    customer_owner = request.user
    if request.user.is_staff and owner_id:
        customer_owner = get_object_or_404(User, pk=owner_id)
    selected_customer = None
    if request.method == 'GET' and request.GET.get('customer_id'):
        customers = scoped(
            Customer.objects.select_related('owner'),
            request.user,
        )
        if request.user.is_staff and owner_id:
            customers = customers.filter(owner_id=owner_id)
        selected_customer = get_object_or_404(
            customers, pk=request.GET['customer_id'],
        )
        if request.user.is_staff:
            customer_owner = selected_customer.owner
            owner_id = str(customer_owner.pk)
    users = User.objects.order_by('username') if request.user.is_staff else ()
    if request.method == 'POST':
        form = InvoiceForm(
            request.POST, user=request.user, customer_owner=customer_owner if request.user.is_staff else None,
        )
        formset = InvoiceItemFormSet(request.POST, instance=Invoice())
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                invoice = form.save(commit=False)
                invoice.save()
                formset.instance = invoice
                formset.save()
            messages.success(request, f'Invoice {invoice.number} was created.')
            return redirect('billing:invoice_detail', pk=invoice.pk)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = InvoiceForm(
            user=request.user, customer_owner=customer_owner if request.user.is_staff else None,
            initial={'customer': selected_customer.pk} if selected_customer else None,
        )
        formset = InvoiceItemFormSet(instance=Invoice())
    return render(request, 'billing/invoice_form.html', {
        'form': form,
        'formset': formset,
        'title': 'New invoice',
        'users': users,
        'customer_owner': customer_owner if request.user.is_staff and owner_id else None,
        'owner_id': customer_owner.pk if request.user.is_staff and owner_id else '',
    })


@login_required
def invoice_detail(request, pk):
    Invoice.mark_overdue()
    invoice = get_object_or_404(
        scoped(
            Invoice.objects.select_related('customer__owner').prefetch_related('items'),
            request.user,
        ),
        pk=pk,
    )
    return render(request, 'billing/invoice_detail.html', {'invoice': invoice})


@login_required
def invoice_update(request, pk):
    invoice = get_object_or_404(scoped(Invoice.objects.all(), request.user), pk=pk)
    if request.method == 'POST':
        form = InvoiceForm(
            request.POST, instance=invoice, user=request.user,
            customer_owner=invoice.customer.owner,
        )
        formset = InvoiceItemFormSet(request.POST, instance=invoice)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                form.save()
                formset.save()
            messages.success(request, f'Invoice {invoice.number} was updated.')
            return redirect('billing:invoice_detail', pk=invoice.pk)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = InvoiceForm(
            instance=invoice, user=request.user, customer_owner=invoice.customer.owner,
        )
        formset = InvoiceItemFormSet(instance=invoice)
    return render(request, 'billing/invoice_form.html', {
        'form': form, 'formset': formset, 'invoice': invoice,
        'title': f'Edit invoice {invoice.number}',
        'customer_owner': invoice.customer.owner if request.user.is_staff else None,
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
