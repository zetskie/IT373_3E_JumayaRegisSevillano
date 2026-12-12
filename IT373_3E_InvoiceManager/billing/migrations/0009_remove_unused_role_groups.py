from django.db import migrations


ROLE_GROUPS = ('Accountant', 'Auditor', 'Clerk')


def remove_unassigned_role_groups(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    database = schema_editor.connection.alias

    for group in Group.objects.using(database).filter(name__in=ROLE_GROUPS):
        if not group.user_set.using(database).exists():
            group.delete(using=database)


def restore_role_groups(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    database = schema_editor.connection.alias

    for name in ROLE_GROUPS:
        Group.objects.using(database).get_or_create(name=name)


class Migration(migrations.Migration):

    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
        ('billing', '0008_alter_invoiceitem_unit'),
    ]

    operations = [
        migrations.RunPython(remove_unassigned_role_groups, restore_role_groups),
    ]
