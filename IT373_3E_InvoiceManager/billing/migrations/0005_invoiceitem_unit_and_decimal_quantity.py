import django.core.validators
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('billing', '0004_invoiceitem_quantity_integer'),
    ]

    operations = [
        migrations.AddField(
            model_name='invoiceitem',
            name='unit',
            field=models.CharField(blank=True, max_length=20),
        ),
        migrations.AlterField(
            model_name='invoiceitem',
            name='quantity',
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal('1.00'),
                max_digits=8,
                validators=[
                    django.core.validators.MinValueValidator(Decimal('0.01')),
                    django.core.validators.MaxValueValidator(Decimal('999999.99')),
                ],
            ),
        ),
    ]
