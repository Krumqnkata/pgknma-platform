"""Refused sign-ins go to the server's log, so somebody trying passwords can be noticed."""

import logging

from django.contrib.auth import user_login_failed
from django.dispatch import receiver

from .network import get_client_ip

logger = logging.getLogger('blog.login')


@receiver(user_login_failed, dispatch_uid='blog.log_refused_login')
def log_refused_login(sender, request=None, **kwargs):
    # Not the name: people sometimes type the password in its place.
    request = getattr(request, '_request', request)
    logger.warning(
        'Отказан вход: %s от %s',
        getattr(request, 'path', '?'),
        (get_client_ip(request) if request is not None else None) or '?',
    )
