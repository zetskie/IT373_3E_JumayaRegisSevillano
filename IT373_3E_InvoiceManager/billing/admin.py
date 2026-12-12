from django.contrib import admin

from .models import Customer, Invoice, InvoiceItem


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 1


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'formatted_phone', 'owner', 'created_at')
    search_fields = ('name', 'email', 'phone')
    list_filter = ('owner', 'created_at')

    @admin.display(description='Phone', ordering='phone')
    def formatted_phone(self, obj):
        return obj.formatted_phone


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = (
        'number', 'billing_name', 'customer', 'owner_name',
        'issue_date', 'due_date', 'status', 'total_amount',
    )
    search_fields = ('number', 'billing_name', 'customer__name')
    list_filter = ('status', 'issue_date', 'customer__owner')
    readonly_fields = ('number', 'billing_name', 'billing_email', 'billing_address')
    inlines = [InvoiceItemInline]

    @admin.display(description='Owner', ordering='customer__owner__username')
    def owner_name(self, obj):
        return obj.customer.owner

    @admin.display(description='Total')
    def total_amount(self, obj):
        return f'{obj.total:,.2f}'


@admin.register(InvoiceItem)
class InvoiceItemAdmin(admin.ModelAdmin):
    list_display = ('invoice', 'description', 'quantity', 'unit', 'unit_price')
    search_fields = ('description', 'unit', 'invoice__number')
    list_filter = ('unit', 'invoice__status')
