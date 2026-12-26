from datetime import timedelta

from django.db import migrations, models
from django.utils import timezone


def old_letters_are_done(apps, schema_editor):
    """Until now a letter „waited“ for a week; only the newer ones start as waiting."""
    apps.get_model('blog', 'ContactSubmission').objects.filter(submitted_at__lt=timezone.now() - timedelta(days=7)).update(handled=True)


class Migration(migrations.Migration):

    dependencies = [
        ('blog', '0113_admin_full_menu'),
    ]

    operations = [
        migrations.AddField(
            model_name='contactsubmission',
            name='handled',
            field=models.BooleanField(default=False, help_text='Някой го е прочел и е отговорил, ако е трябвало.', verbose_name='Готово'),
        ),
        migrations.RunPython(old_letters_are_done, migrations.RunPython.noop),
    ]
