from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('blog', '0112_guide_videos')]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='admin_full_menu',
            field=models.BooleanField(default=False, help_text='Избира се от човека най-долу в менюто.', verbose_name='Пълно меню в админ панела'),
        ),
    ]
