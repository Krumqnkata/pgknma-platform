"""Asks Cloudflare whether the visitor is a person (Turnstile): sign-in, registration and the AI assistant."""

import logging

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
