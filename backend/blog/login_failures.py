"""Refused sign-ins go to the server's log, so somebody trying passwords can be noticed.

The admin also stops taking passwords for a while: from an address after too many wrong ones, and for a
name after fewer, because somebody may try one name from many addresses. Only the sign-in of the admin
counts here; the sign-in of the site has its own limit (DEFAULT_THROTTLE_RATES['login']), and pupils who
mistype it at school must not close the admin for the teachers in the same network. Signing in with Google
still works while the passwords wait.
"""

import hashlib
import logging

from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import user_login_failed
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.dispatch import receiver

from .network import get_client_ip

logger = logging.getLogger('blog.login')

ADMIN_PAUSE_SECONDS = 15 * 60
ADMIN_TRIES_PER_ADDRESS = 20
ADMIN_TRIES_PER_NAME = 10
ADMIN_PAUSE_MESSAGE = 'Твърде много грешни пароли. Опитайте пак след 15 минути или влезте с Google.'


def _admin_keys(request, username):
    name = hashlib.sha256(str(username or '').strip().casefold().encode()).hexdigest()[:32]
    return (
        (f'admin-login:address:{get_client_ip(request) or "?"}', ADMIN_TRIES_PER_ADDRESS),
        (f'admin-login:name:{name}', ADMIN_TRIES_PER_NAME),
    )


def _is_admin_sign_in(request):
    return request is not None and getattr(request, 'path', '').startswith('/admin/')


def admin_sign_in_waits(request, username):
    return any((cache.get(key) or 0) >= limit for key, limit in _admin_keys(request, username))


@receiver(user_login_failed, dispatch_uid='blog.log_refused_login')
def log_refused_login(sender, request=None, credentials=None, **kwargs):
    # Not the name: people sometimes type the password in its place.
    request = getattr(request, '_request', request)
    logger.warning(
        'Отказан вход: %s от %s',
        getattr(request, 'path', '?'),
        (get_client_ip(request) if request is not None else None) or '?',
    )
    if _is_admin_sign_in(request):
        for key, _limit in _admin_keys(request, (credentials or {}).get('username')):
            if not cache.add(key, 1, ADMIN_PAUSE_SECONDS):
                try:
                    cache.incr(key)
                except ValueError:  # it ran out between the two calls
                    cache.add(key, 1, ADMIN_PAUSE_SECONDS)


class LimitedAdminAuthenticationForm(AdminAuthenticationForm):
    """The login form of the admin, which first asks whether passwords are taken now at all."""

    def clean(self):
        if admin_sign_in_waits(self.request, self.data.get('username')):
            raise ValidationError(ADMIN_PAUSE_MESSAGE, code='too_many')
        return super().clean()
