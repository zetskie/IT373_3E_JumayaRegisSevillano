from functools import wraps

from django.core.exceptions import PermissionDenied

ACCOUNTANT = 'Accountant'
AUDITOR = 'Auditor'
CLERK = 'Clerk'
ASSIGNABLE_ROLES = (ACCOUNTANT, AUDITOR, CLERK)


def assigned_roles(user):
    if not user.is_authenticated:
        return frozenset()
    cached = getattr(user, '_invoice_manager_roles', None)
    if cached is None:
        cached = frozenset(
            user.groups.filter(name__in=ASSIGNABLE_ROLES).values_list('name', flat=True)
        )
        user._invoice_manager_roles = cached
    return cached


def is_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def role_label(user):
    if is_admin(user):
        return 'Admin'
    roles = assigned_roles(user)
    return ' + '.join(role for role in ASSIGNABLE_ROLES if role in roles) or 'User'


def can_view_all_records(user):
    return is_admin(user) or bool(assigned_roles(user) & {ACCOUNTANT, AUDITOR})


def can_edit_records(user):
    return user.is_authenticated and AUDITOR not in assigned_roles(user)


def can_delete_records(user):
    if is_admin(user):
        return True
    return not assigned_roles(user) & {ACCOUNTANT, AUDITOR, CLERK}


def can_change_invoice_status(user):
    if is_admin(user):
        return True
    return not assigned_roles(user) & {AUDITOR, CLERK}


def role_context(request):
    user = request.user
    return {
        'role_label': role_label(user),
        'is_admin_role': is_admin(user),
        'can_view_all_records': can_view_all_records(user),
        'can_create_records': can_edit_records(user),
        'can_edit_records': can_edit_records(user),
        'can_delete_records': can_delete_records(user),
        'can_change_invoice_status': can_change_invoice_status(user),
    }


def role_permission_required(permission):
    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            if not permission(request.user):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return wrapped
    return decorator
