from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0002_alter_userpreferences_student_number'),
    ]

    operations = [
        migrations.AddField(
            model_name='userpreferences',
            name='vegan',
            field=models.BooleanField(default=False),
        ),
    ]
