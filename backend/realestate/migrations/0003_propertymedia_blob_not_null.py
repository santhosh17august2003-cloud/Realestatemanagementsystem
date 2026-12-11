from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('realestate', '0002_adminsetupstate_remove_propertymedia_file_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='propertymedia',
            name='blob',
            field=models.BinaryField(),
        ),
        migrations.AlterField(
            model_name='propertymedia',
            name='content_type',
            field=models.CharField(max_length=150),
        ),
        migrations.AlterField(
            model_name='propertymedia',
            name='file_name',
            field=models.CharField(max_length=255),
        ),
    ]
