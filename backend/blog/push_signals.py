from datetime import timedelta

from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from .models import Notification, PushDelivery
from .push import (
    send_notification_push,
    snapshot_notification_deliveries,
    web_push_is_configured,
)


def _is_switched_on_for_the_first_time(notification):
    """Prepared switched off and shown later: for the readers it is new, so their phones get it too."""
    return (
        getattr(notification, '_was_off', False)
        and notification.created_at >= timezone.now() - timedelta(days=30)
        and not PushDelivery.objects.filter(notification=notification).exists()
    )


@receiver(pre_save, sender=Notification, dispatch_uid='blog.remember_hidden_notification')
def remember_hidden_notification(sender, instance, **kwargs):
    instance._was_off = bool(instance.pk) and Notification.objects.filter(pk=instance.pk, enabled=False).exists()


@receiver(post_save, sender=Notification, dispatch_uid='blog.send_new_notification_push')
def send_new_notification_push(sender, instance, created, **kwargs):
    if instance.enabled and web_push_is_configured() and (created or _is_switched_on_for_the_first_time(instance)):
        # Recipient rows are created inside the same transaction as the
        # notification. A later retry therefore cannot discover new devices.
        snapshot_notification_deliveries(instance.pk)
        transaction.on_commit(lambda: send_notification_push(instance.pk))
