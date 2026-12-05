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
    list_display = ('number', 'customer', 'owner', 'issue_date', 'due_date', 'status', 'total_amount')
    search_fields = ('number', 'customer__name')
    list_filter = ('status', 'issue_date', 'owner')
    readonly_fields = ('number',)
    inlines = [InvoiceItemInline]

    @admin.display(description='Total')
    def total_amount(self, obj):
        return f'{obj.total:,.2f}'


@admin.register(InvoiceItem)
class InvoiceItemAdmin(admin.ModelAdmin):
    list_display = ('invoice', 'description', 'quantity', 'unit_price')
    search_fields = ('description', 'invoice__number')
    list_filter = ('invoice__status',)
