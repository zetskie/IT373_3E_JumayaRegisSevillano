from django.db import migrations, models


def copy_billing_details(apps, schema_editor):
    Invoice = apps.get_model('billing', 'Invoice')
    database = schema_editor.connection.alias
    invoices = Invoice.objects.using(database).select_related('customer').iterator()
    for invoice in invoices:
        customer = invoice.customer
        invoice.billing_name = customer.name
        invoice.billing_email = customer.email
        invoice.billing_address = customer.address
        invoice.save(
            using=database,
            update_fields=['billing_name', 'billing_email', 'billing_address'],
        )


class Migration(migrations.Migration):

    dependencies = [
        ('billing', '0002_rbac_role_groups'),
    ]

    operations = [
        migrations.AddField(
            model_name='invoice',
            name='billing_address',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='invoice',
            name='billing_email',
            field=models.EmailField(blank=True, max_length=254),
        ),
        migrations.AddField(
            model_name='invoice',
            name='billing_name',
            field=models.CharField(blank=True, max_length=120),
        ),
        migrations.RunPython(copy_billing_details, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name='invoice',
            name='owner',
        ),
    ]
