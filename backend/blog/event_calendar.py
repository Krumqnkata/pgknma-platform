"""One event as a file for a calendar on a phone or a computer (iCalendar, RFC 5545)."""

from datetime import UTC, timedelta

from django.conf import settings
from django.utils import timezone

from .ai.summaries import markdown_to_text

ALONE = timedelta(hours=1)  # for an event without an end


def _escaped(text):
    for sign in ('\\', ';', ','):
        text = text.replace(sign, f'\\{sign}')
    return text.replace('\r', '').replace('\n', '\\n')


def _folded(line):
    """At most 75 bytes on a line; what follows starts with a space. A letter is never cut in two."""
    parts, now = [], ''
    for letter in line:
        if len((now + letter).encode()) > 74:
            parts.append(now)
            now = ''
        now += letter
    return '\r\n '.join([*parts, now])


def calendar_file(event):
    address = f'{settings.PUBLIC_SITE_URL}/events?event={event.pk}'
    start, end = timezone.localtime(event.start_datetime), timezone.localtime(event.end_datetime) if event.end_datetime else None
    if event.has_hours:
        times = [f'DTSTART:{start.astimezone(UTC):%Y%m%dT%H%M%SZ}', f'DTEND:{(end or start + ALONE).astimezone(UTC):%Y%m%dT%H%M%SZ}']
    else:  # whole days; the end is the day after the last one
        times = [f'DTSTART;VALUE=DATE:{start:%Y%m%d}', f'DTEND;VALUE=DATE:{max(end or start, start) + timedelta(days=1):%Y%m%d}']
    lines = [
        'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//PGKNMA Blog//Calendar//BG', 'METHOD:PUBLISH', 'BEGIN:VEVENT',
        f'UID:event-{event.pk}@pgknma.space', f'DTSTAMP:{timezone.now().astimezone(UTC):%Y%m%dT%H%M%SZ}', *times,
        f'SUMMARY:{_escaped(event.title)}', f'LOCATION:{_escaped(event.location)}',
        f'DESCRIPTION:{_escaped(f"{markdown_to_text(event.description)[:1500]}\n\n{address}")}', f'URL:{address}',
        f'STATUS:{"CANCELLED" if event.cancelled else "CONFIRMED"}', 'END:VEVENT', 'END:VCALENDAR',
    ]
    return '\r\n'.join(map(_folded, lines)) + '\r\n'
