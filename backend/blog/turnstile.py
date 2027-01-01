"""Asks Cloudflare whether the visitor is a person (Turnstile): sign-in, registration, the AI assistant and the
valentines after many wrong codes."""

import logging
import re
from functools import lru_cache
from pathlib import Path

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

OK, REFUSED, UNAVAILABLE, NOT_SET = 'ok', 'refused', 'unavailable', 'not_set'


def ask_turnstile(token, remote_ip=None):
    secret_key = (getattr(settings, 'TURNSTILE_SECRET_KEY', '') or '').strip()
    if not secret_key:
        return NOT_SET
    if not token:
        return REFUSED
    payload = {'secret': secret_key, 'response': token}
    if remote_ip:
        payload['remoteip'] = remote_ip
    try:
        response = requests.post(settings.TURNSTILE_VERIFY_URL, data=payload, timeout=5)
        response.raise_for_status()
        return OK if response.json().get('success') else REFUSED
    except (requests.RequestException, ValueError):
        logger.warning('Turnstile verification request failed.')
        return UNAVAILABLE


def verify_turnstile(token, remote_ip=None):
    """Return True only when Cloudflare confirms the token."""
    return ask_turnstile(token, remote_ip) == OK


def site_key():
    """The public key of the widget, for the pages that Django draws itself (the valentines).

    It is the key the site was built with (VITE_TURNSTILE_SITE_KEY, written into index.html), so it is set in one
    place; TURNSTILE_SITE_KEY in .env wins, for a server without the built site.
    """
    configured = (getattr(settings, 'TURNSTILE_SITE_KEY', '') or '').strip()
    if configured:
        return configured
    try:
        index = Path(settings.FRONTEND_INDEX_PATH)
        return _key_in(str(index), index.stat().st_mtime_ns)
    except (OSError, TypeError):
        return ''


@lru_cache(maxsize=2)
def _key_in(path, changed_at):
    # Without the variable Vite leaves „%VITE_TURNSTILE_SITE_KEY%“ as it is.
    found = re.search(r'<meta\s+name="turnstile-site-key"\s+content="([^"%<>]+)"', Path(path).read_text(encoding='utf-8'))
    return found.group(1).strip() if found else ''
