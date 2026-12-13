from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('realestate', '0014_retain_commission_bond_history'),
    ]

    operations = [
        migrations.AlterField(
            model_name='commission',
            name='seller_payout_status',
            field=models.CharField(choices=[('due', 'Due'), ('paid', 'Paid'), ('waived', 'Waived')], db_index=True, default='due', max_length=8),
        ),
        migrations.AlterField(
            model_name='property',
            name='status',
            field=models.CharField(choices=[('pending', 'Pending'), ('approved', 'Approved'), ('rejected', 'Rejected'), ('sold', 'Sold'), ('rented', 'Rented'), ('archived', 'Archived')], default='pending', max_length=10),
        ),
        migrations.AlterField(
            model_name='propertystatushistory',
            name='status',
            field=models.CharField(choices=[('pending', 'Pending'), ('approved', 'Approved'), ('rejected', 'Rejected'), ('sold', 'Sold'), ('rented', 'Rented'), ('archived', 'Archived')], max_length=10),
        ),
    ]
