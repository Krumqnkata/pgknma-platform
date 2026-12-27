"""Sends the letters of the site through Resend and remembers whether they go out.

The name and the addresses of the sender and the key are in the admin („Настройки“ → „Имейли“,
admin_mail.py). What is empty there comes from the settings of the server. The words are in letters.py.
"""

import logging
from dataclasses import dataclass
from datetime import UTC
from email.utils import parseaddr

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.db.models import F
from django.utils import timezone

from . import letters
from .ai.secrets import decrypt
from .models import MailSettings

logger = logging.getLogger(__name__)

RESEND = 'anymail.backends.resend.EmailBackend'

# Why a letter did not go. The pages of the site know these names.
DAILY_QUOTA_EXCEEDED = 'daily_quota_exceeded'
MONTHLY_QUOTA_EXCEEDED = 'monthly_quota_exceeded'
RATE_LIMIT_EXCEEDED = 'rate_limit_exceeded'
SERVICE_UNAVAILABLE = 'service_unavailable'
DELIVERY_FAILED = 'delivery_failed'


@dataclass(frozen=True)
class Trouble:
    code: str
    words: str  # for the team
    is_ours: bool = True  # not when only this one address is wrong


def trouble_of(exc):
    """What the answer of Resend means (https://resend.com/docs/api-reference/errors)."""
    status, response = getattr(exc, 'status_code', None), getattr(exc, 'response', None)
    try:
        payload = response.json()
    except (AttributeError, TypeError, ValueError):
        payload = {}
    payload = payload if isinstance(payload, dict) else {}
    said = ' '.join(str(value) for value in (*(payload.get(key) for key in ('name', 'type', 'code', 'message')), getattr(response, 'text', '')) if value).lower()

    if DAILY_QUOTA_EXCEEDED in said:
        return Trouble(DAILY_QUOTA_EXCEEDED, 'Дневният лимит на Resend е изчерпан. Подновява се през нощта, в 2 часа (лятото в 3).')
    if MONTHLY_QUOTA_EXCEEDED in said:
        return Trouble(MONTHLY_QUOTA_EXCEEDED, 'Месечният лимит на Resend е изчерпан.')
    if RATE_LIMIT_EXCEEDED in said or status == 429:
        return Trouble(RATE_LIMIT_EXCEEDED, 'Твърде много имейли наведнъж. След малко пак ще тръгват.')
    if status is None and response is None:
        return Trouble(DELIVERY_FAILED, 'Няма връзка с Resend.')
    if status is not None and status >= 500:
        return Trouble(SERVICE_UNAVAILABLE, 'Resend не работи в момента.')
    if status == 401 or 'api key' in said or 'api_key' in said:
        return Trouble(DELIVERY_FAILED, 'Resend не приема ключа.')
    if 'domain' in said and 'verif' in said or '`from`' in said:
        return Trouble(DELIVERY_FAILED, 'Resend не разрешава да се праща от този адрес.')
    if '`to`' in said:
        return Trouble(DELIVERY_FAILED, 'Адресът на получателя не е истински.', is_ours=False)
    return Trouble(DELIVERY_FAILED, f'Resend отказа имейла (код {status}).')


# ---------- Who sends ----------

def current():
    return MailSettings.objects.filter(pk=1).first() or MailSettings()


def sender_of(row):
    """(name, address), as people see them."""
    name, address = parseaddr(settings.DEFAULT_FROM_EMAIL)
    return row.sender_name or name, row.sender_address or address


def reply_to_of(row):
    return row.reply_to or settings.EMAIL_VERIFICATION_REPLY_TO


def leave_to_server(row):
    """What is the same as on the server stays empty, so that a change there still counts."""
    server = MailSettings()
    if row.sender_name == sender_of(server)[0]:
        row.sender_name = ''
    if row.sender_address == sender_of(server)[1]:
        row.sender_address = ''
    if row.reply_to == reply_to_of(server):
        row.reply_to = ''


def key_of(row):
    return decrypt(row.api_key_encrypted) or settings.RESEND_API_KEY


# ---------- Sending ----------

def send(kind, to, username, link, values=None):
    """Sends one of the letters at once. When it does not go, the error of the service goes on to the caller."""
    _post(*letters.write(kind, username, link, values), to)


def send_test(to, username, key=''):
    """„Работи ли?“ With `key` a new key is tried before it is kept."""
    from . import site_content

    values, words = {letters.NAME: username}, site_content.load('mail')
    _post(*letters.put_together(
        'Пробен имейл от ПГКНМА Блог', 'Имейлите тръгват', 'Щом четеш това, имейлите от сайта работят.\n\nПоискан е от „Настройки“ → „Имейли“ в админ панела.', '', '', values, words,
    ), to, key)


def _post(subject, html, text, to, key=''):
    row = current()
    own, (name, address) = key or decrypt(row.api_key_encrypted), sender_of(row)
    message = EmailMultiAlternatives(
        subject=subject, body=text, from_email=f'"{name}" <{address}>' if name else address, to=[to], reply_to=[reply_to_of(row)] if reply_to_of(row) else None,
        connection=get_connection(api_key=own) if own and settings.EMAIL_BACKEND == RESEND else get_connection(),
    )
    message.attach_alternative(html, 'text/html')
    try:
        message.send(fail_silently=False)
    except Exception as exc:
        trouble = trouble_of(exc)
        if trouble.is_ours and not key:
            _remember(last_error_at=timezone.now(), last_error=trouble.words)
        raise
    now = timezone.now()
    today = now.astimezone(UTC).date()  # Resend counts the days so
    if not MailSettings.objects.filter(pk=1, counted_on=today).update(sent_today=F('sent_today') + 1, last_sent_at=now):
        _remember(counted_on=today, sent_today=1, last_sent_at=now)


def _remember(**values):
    MailSettings.objects.get_or_create(pk=1)
    MailSettings.objects.filter(pk=1).update(**values)


def sent_today(row, now):
    return row.sent_today if row.counted_on == now.astimezone(UTC).date() else 0


def is_failing(row):
    """The last letter did not go."""
    return bool(row.last_error_at and (row.last_sent_at is None or row.last_error_at > row.last_sent_at))
