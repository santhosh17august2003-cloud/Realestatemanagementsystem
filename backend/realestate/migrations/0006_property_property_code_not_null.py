from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('realestate', '0005_property_property_code'),
    ]

    operations = [
        migrations.AlterField(
            model_name='property',
            name='property_code',
            field=models.CharField(editable=False, max_length=32, unique=True),
        ),
    ]
