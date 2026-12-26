"""Accounts that their owners stopped before `stopped_at` existed. They are hidden and come back with a sign-in too."""

from django.db import migrations


def remember(apps, schema_editor):
    Session, Notification = apps.get_model('blog', 'BlogLoginSession'), apps.get_model('blog', 'Notification')
    LogEntry = apps.get_model('admin', 'LogEntry')
    for profile in apps.get_model('blog', 'UserProfile').objects.filter(user__is_active=False, stopped_at__isnull=True):
        # Only the button in the profile has left these two signs.
        session = Session.objects.filter(user_id=profile.user_id, revoked_reason='account_deactivated').order_by('-revoked_at').first()
        message = Notification.objects.filter(deduplication_key__startswith=f'account-deactivated:{profile.user_id}:').order_by('-pk').first()
        when = session.revoked_at if session else message.created_at if message else None
        # When the team has changed the account after that, the team decides.
        if when and not LogEntry.objects.filter(content_type__app_label='auth', content_type__model='user', object_id=str(profile.user_id), action_time__gt=when).exists():
            profile.stopped_at = when
            profile.save(update_fields=['stopped_at'])


class Migration(migrations.Migration):

    dependencies = [('blog', '0117_leaving_accounts'), ('admin', '0003_logentry_add_action_flag_choices'), ('auth', '0012_alter_user_first_name_max_length')]

    operations = [migrations.RunPython(remember, migrations.RunPython.noop)]
