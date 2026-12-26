from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .automatic_notifications import (
    create_notification_once,
    notify_changelog_if_active,
    notify_event_change,
    notify_event_if_published,
    notify_mission_if_available,
    notify_poll_if_active,
    notify_post_if_due,
)
from .models import (
    BellSongSuggestion,
    Changelog,
    Comments,
    Event,
    MemeOfWeek,
    Mission,
    Notification,
    PollQuestion,
    Posts,
)
from .notification_categories import COMMENT_REPLY, SUBMISSION_STATUS
from .notification_sources import sync_notifications_for_source


@receiver(post_save, sender=Posts, dispatch_uid='blog.notify_first_post_publication')
def notify_first_post_publication(sender, instance, **kwargs):
    sync_notifications_for_source(instance)
    notify_post_if_due(instance.pk)


@receiver(post_save, sender=Event, dispatch_uid='blog.notify_first_event_publication')
def notify_first_event_publication(sender, instance, **kwargs):
    sync_notifications_for_source(instance)
    notify_event_if_published(instance.pk)
    before = instance.__dict__.pop('_before', None)
    if before:
        notify_event_change(instance, before)


@receiver(post_save, sender=PollQuestion, dispatch_uid='blog.notify_first_poll_activation')
def notify_first_poll_activation(sender, instance, **kwargs):
    sync_notifications_for_source(instance)
    notify_poll_if_active(instance.pk)


@receiver(post_save, sender=Mission, dispatch_uid='blog.notify_first_mission_availability')
def notify_first_mission_availability(sender, instance, **kwargs):
    sync_notifications_for_source(instance)
    notify_mission_if_available(instance.pk)


@receiver(post_save, sender=Changelog, dispatch_uid='blog.notify_first_changelog_publication')
def notify_first_changelog_publication(sender, instance, **kwargs):
    sync_notifications_for_source(instance)
    notify_changelog_if_active(instance.pk)


@receiver(post_save, sender=Comments, dispatch_uid='blog.notify_comment_reply')
def notify_comment_reply(sender, instance, created, **kwargs):
    if not created:
        return
    answered, post = instance.reply_to or instance.parent, instance.post
    author = instance.user.username if instance.user_id else 'Посетител'
    told = {instance.user_id}
    for key, user, text in (
        ('comment-reply', answered.user if answered else None, f'{author} отговори на Ваш коментар.'),
        ('comment-post', post.author, f'{author} коментира публикацията Ви „{post.title}“.'),
    ):
        if user is None or user.pk in told:
            continue
        told.add(user.pk)  # the author of the post, answered under it, gets one message
        create_notification_once(
            key=f'{key}:{instance.pk}',
            text=text,
            category=COMMENT_REPLY,
            action_url=f'/post/{instance.post_id}#comment-{instance.pk}',
            user=user,
            source=instance,
            source_policy=Notification.SourcePolicy.DETACH,
        )


@receiver(pre_save, sender=Event, dispatch_uid='blog.remind_again_for_a_moved_event')
def remind_again_for_a_moved_event(sender, instance, raw=False, **kwargs):
    if raw or not instance.pk or instance.auto_key:
        return
    instance._before = Event.objects.filter(pk=instance.pk).values('start_datetime', 'location', 'published', 'cancelled').first()
    if instance._before and instance._before['start_datetime'] != instance.start_datetime:
        instance.reminder_notified_at = None


def _remember_previous_status(sender, instance, **kwargs):
    if not instance.pk:
        instance._notification_previous_status = None
        return
    instance._notification_previous_status = sender.objects.filter(
        pk=instance.pk
    ).values_list('status', flat=True).first()


pre_save.connect(
    _remember_previous_status,
    sender=BellSongSuggestion,
    dispatch_uid='blog.remember_song_status_for_notification',
)
pre_save.connect(
    _remember_previous_status,
    sender=MemeOfWeek,
    dispatch_uid='blog.remember_meme_status_for_notification',
)


def _notify_submission_status(instance, *, kind, action_url):
    if not instance.user_id or instance.status not in ('approved', 'rejected'):
        return
    if getattr(instance, '_notification_previous_status', None) == instance.status:
        return
    status_text = 'одобрено' if instance.status == 'approved' else 'отхвърлено'
    if instance.status == 'rejected' and instance.refusal:
        status_text = f'{status_text}: {instance.refusal.rstrip(".")}'
    create_notification_once(
        key=f'{kind}-status:{instance.pk}:{instance.status}',
        text=f'Вашето предложение „{instance.title or kind}“ беше {status_text}.',
        category=SUBMISSION_STATUS,
        action_url=action_url,
        user=instance.user,
        source=instance,
        source_policy=Notification.SourcePolicy.DETACH,
    )


@receiver(post_save, sender=BellSongSuggestion, dispatch_uid='blog.notify_song_status')
def notify_song_status(sender, instance, **kwargs):
    _notify_submission_status(instance, kind='песен', action_url='/profile?tab=songs')


@receiver(post_save, sender=MemeOfWeek, dispatch_uid='blog.notify_meme_status')
def notify_meme_status(sender, instance, **kwargs):
    _notify_submission_status(instance, kind='меме', action_url='/profile?tab=memes')


@receiver(post_delete, sender=Posts, dispatch_uid='blog.unlink_post_notifications')
@receiver(post_delete, sender=Event, dispatch_uid='blog.unlink_event_notifications')
@receiver(post_delete, sender=PollQuestion, dispatch_uid='blog.unlink_poll_notifications')
@receiver(post_delete, sender=Mission, dispatch_uid='blog.unlink_mission_notifications')
@receiver(post_delete, sender=Changelog, dispatch_uid='blog.unlink_changelog_notifications')
@receiver(post_delete, sender=Comments, dispatch_uid='blog.unlink_comment_notifications')
@receiver(post_delete, sender=BellSongSuggestion, dispatch_uid='blog.unlink_song_notifications')
@receiver(post_delete, sender=MemeOfWeek, dispatch_uid='blog.unlink_meme_notifications')
def unlink_notifications_for_deleted_source(sender, instance, **kwargs):
    sync_notifications_for_source(instance, deleted=True)
