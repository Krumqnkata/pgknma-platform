from django.db import migrations, models
from django.db.models import Value
from django.db.models.functions import Replace


def one_full_stop(apps, schema_editor):
    """„заповед № РД09-3345/31.08.2026 г..“ in the vacations made from the page of the ministry (school_calendar.py)."""
    events = apps.get_model('blog', 'Event').objects.filter(auto_key__startswith='mon:', description__contains=' г..\n')
    events.update(description=Replace('description', Value(' г..\n'), Value(' г.\n')))


class Migration(migrations.Migration):

    dependencies = [
        ('blog', '0122_mail_settings'),
    ]

    operations = [
        migrations.CreateModel(
            name='SystemTrouble',
            fields=[
                ('name', models.CharField(max_length=30, primary_key=True, serialize=False, verbose_name='Какво')),
                ('since', models.DateTimeField(verbose_name='От кога')),
                ('told_at', models.DateTimeField(blank=True, null=True, verbose_name='Казано в чата на')),
                ('good_since', models.DateTimeField(blank=True, null=True, verbose_name='Наред от')),
            ],
            options={
                'verbose_name': 'Спряло на сървъра',
                'verbose_name_plural': 'Спряло на сървъра',
                'default_permissions': (),
            },
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='team_chat_notify_troubles',
            field=models.BooleanField(db_default=True, default=True, help_text='Когато имейлите не тръгват, автоматична задача спре, мястото на диска свършва или ИИ не отговаря, и пак, когато се оправи. Ако спре целият сървър, няма кой да пише.', verbose_name='Екипен чат: нещо спря на сървъра'),
        ),
        migrations.RunPython(one_full_stop, migrations.RunPython.noop, elidable=True),
    ]
