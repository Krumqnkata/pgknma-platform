from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.formats import date_format

from .models import Changelog, Event, Mission, Notification, PollQuestion, Posts
from .notification_categories import (
    CONTENT_CHANGELOG,
    CONTENT_EVENT,
    CONTENT_POLL,
    CONTENT_POST,
    EVENT_REMINDER,
    MISSION_AVAILABLE,
)
from .notification_sources import notification_source_defaults
from .notification_retention import default_notification_expiry


def create_notification_once(
    *,
    key,
    text,
    category,
    action_url,
    user=None,
    audience=None,
    source=None,
    source_policy=Notification.SourcePolicy.DETACH,
):
    defaults = {
        'text': text,
        'category': category,
        'action_url': action_url,
        'user': user,
        'audience': audience or Notification.Audience.PUBLIC,
        'enabled': True,
        'expires_at': default_notification_expiry(category, source=source),
    }
    defaults.update(notification_source_defaults(source, source_policy))
    notification, created = Notification.objects.get_or_create(
        deduplication_key=key,
        defaults=defaults,
    )
    if not created and source is not None and notification.source_content_type_id is None:
        source_fields = notification_source_defaults(source, source_policy)
        for field_name, value in source_fields.items():
            setattr(notification, field_name, value)
        notification.save(update_fields=tuple(source_fields))
    return notification, created


def notify_post_if_due(post_id, *, now=None):
    now = now or timezone.now()
    with transaction.atomic():
        post = Posts.objects.select_for_update().filter(pk=post_id).first()
        if (
            post is None
            or post.publication_notified_at
            or not post.published
            or not post.allowed
            or (post.published_at and post.published_at > now)
        ):
            return None
        notification, _ = create_notification_once(
            key=f'post-published:{post.pk}',
            text=f'Нова публикация: {post.title}',
            category=CONTENT_POST,
            action_url=f'/post/{post.pk}',
            source=post,
            source_policy=Notification.SourcePolicy.DEACTIVATE,
        )
        Posts.objects.filter(pk=post.pk).update(publication_notified_at=now)
        return notification


def event_moment(event, start=None, *, now=None):
    """„12 януари в 18:00“; with `now` also „днес“ and „утре“. Without the hour for something that lasts the whole day."""
    local = timezone.localtime(start or event.start_datetime)
    today = timezone.localdate(now)
    day = date_format(local, 'j E' if local.year == today.year else 'j E Y').lower()
    if now is not None:
        day = {0: 'днес', 1: 'утре'}.get((local.date() - today).days, f'на {day}')
    return f'{day} в {local:%H:%M}' if (local.hour, local.minute) != (0, 0) else day


CALM = timedelta(minutes=15)  # what is corrected right after it was announced worries nobody


def notify_event_change(event, before, *, now=None):
    """An announced event is moved, cancelled, or will take place after all."""
    now = now or timezone.now()
    announced = event.publication_notified_at
    if not (event.published and before['published']) or not announced or announced > now - CALM or event.auto_key:
        return None
    if (event.end_datetime or event.start_datetime) <= now:
        return None
    when, was = event_moment(event), event_moment(event, before['start_datetime'])
    policy = Notification.SourcePolicy.DEACTIVATE
    if event.cancelled and not before['cancelled']:
        # It stays also when somebody hides the event afterwards.
        text, kind, policy = f'Отменено: „{event.title}“ на {was} няма да се проведе.', 'cancelled', Notification.SourcePolicy.DETACH
    elif event.cancelled:
        return None
    elif before['cancelled']:
        text, kind = f'„{event.title}“ все пак ще се проведе: {when}, {event.location}.', 'again'
    elif before['start_datetime'] != event.start_datetime:
        text, kind = f'Преместено: „{event.title}“ вече е на {when}, {event.location}. Беше на {was}.', 'moved'
    elif before['location'] != event.location:
        text, kind = f'Ново място: „{event.title}“ на {when} ще бъде в „{event.location}“.', 'place'
    else:
        return None
    return create_notification_once(
        key=f'event-{kind}:{event.pk}:{now:%Y%m%d%H%M%S}', text=text, category=CONTENT_EVENT, action_url=f'/events?event={event.pk}', source=event, source_policy=policy,
    )[0]


def notify_event_if_published(event_id, *, now=None):
    now = now or timezone.now()
    with transaction.atomic():
        event = Event.objects.select_for_update().filter(pk=event_id).first()
        if event is None or event.publication_notified_at or not event.published or event.cancelled:
            return None
        notification, _ = create_notification_once(
            key=f'event-published:{event.pk}',
            text=f'Ново събитие: „{event.title}“, {event_moment(event)}, {event.location}.',
            category=CONTENT_EVENT,
            action_url=f'/events?event={event.pk}',
            source=event,
            source_policy=Notification.SourcePolicy.DEACTIVATE,
        )
        Event.objects.filter(pk=event.pk).update(publication_notified_at=now)
        return notification


def notify_event_reminder_if_due(event_id, *, now=None, reminder_hours=24):
    now = now or timezone.now()
    reminder_until = now + timedelta(hours=reminder_hours)
    with transaction.atomic():
        event = Event.objects.select_for_update().filter(pk=event_id).first()
        if (
            event is None
            or event.reminder_notified_at
            or not event.published
            or event.cancelled
            or event.start_datetime <= now
            or event.start_datetime > reminder_until
            or (
                event.publication_notified_at
                and event.publication_notified_at > now - timedelta(hours=1)
            )
        ):
            return None
        notification, _ = create_notification_once(
            key=f'event-reminder:{event.pk}:{event.start_datetime:%Y%m%d%H%M}',  # a moved event has a new reminder
            text=f'Напомняне: „{event.title}“ е {event_moment(event, now=now)}, {event.location}.',
            category=EVENT_REMINDER,
            action_url=f'/events?event={event.pk}',
            source=event,
            source_policy=Notification.SourcePolicy.DEACTIVATE,
        )
        Event.objects.filter(pk=event.pk).update(reminder_notified_at=now)
        return notification


def notify_poll_if_active(poll_id, *, now=None):
    now = now or timezone.now()
    with transaction.atomic():
        poll = PollQuestion.objects.select_for_update().filter(pk=poll_id).first()
        if (
            poll is None
            or poll.activation_notified_at
            or poll.start_date > now
            or poll.end_date <= now
        ):
            return None
        notification, _ = create_notification_once(
            key=f'poll-active:{poll.pk}',
            text=f'Нова активна анкета: {poll.title}',
            category=CONTENT_POLL,
            action_url='/weekly-poll',
            source=poll,
            source_policy=Notification.SourcePolicy.DEACTIVATE,
        )
        PollQuestion.objects.filter(pk=poll.pk).update(activation_notified_at=now)
        return notification


def notify_changelog_if_active(changelog_id, *, now=None):
    now = now or timezone.now()
    with transaction.atomic():
        changelog = Changelog.objects.select_for_update().filter(pk=changelog_id).first()
        if (
            changelog is None
            or changelog.notification_notified_at
            or not changelog.is_active
        ):
            return None
        notification, _ = create_notification_once(
            key=f'changelog-published:{changelog.pk}',
            text='Публикувани са нови промени по сайта.',
            category=CONTENT_CHANGELOG,
            action_url='/changelog',
            source=changelog,
            source_policy=Notification.SourcePolicy.DEACTIVATE,
        )
        Changelog.objects.filter(pk=changelog.pk).update(notification_notified_at=now)
        return notification


def notify_mission_if_available(mission_id, *, now=None):
    now = now or timezone.now()
    with transaction.atomic():
        mission = Mission.objects.select_for_update().filter(pk=mission_id).first()
        if (
            mission is None
            or mission.availability_notified_at
            or not mission.active
            or mission.start_date > now
            or mission.end_date <= now
        ):
            return None
        notification, _ = create_notification_once(
            key=f'mission-available:{mission.pk}',
            text=f'Нова мисия с ограничен срок: {mission.title}',
            category=MISSION_AVAILABLE,
            action_url='/profile?tab=progress',
            audience=Notification.Audience.AUTHENTICATED,
            source=mission,
            source_policy=Notification.SourcePolicy.DEACTIVATE,
        )
        Mission.objects.filter(pk=mission.pk).update(availability_notified_at=now)
        return notification
