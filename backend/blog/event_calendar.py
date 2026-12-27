"""The events for a calendar on a phone or a computer (iCalendar, RFC 5545): one as a file, or all of them as an address to subscribe to."""

from datetime import UTC, timedelta

from django.conf import settings
from django.utils import timezone

from . import site_content
from .ai.summaries import markdown_to_text
from .models import Event

ALONE = timedelta(hours=1)  # for an event without an end
KEPT = timedelta(days=366)  # how long the past ones stay in a subscribed calendar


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


def _event_lines(event, now):
    address = f'{settings.PUBLIC_SITE_URL}/events?event={event.pk}'
    start, end = timezone.localtime(event.start_datetime), timezone.localtime(event.end_datetime) if event.end_datetime else None
    if event.has_hours:
        times = [f'DTSTART:{start.astimezone(UTC):%Y%m%dT%H%M%SZ}', f'DTEND:{(end or start + ALONE).astimezone(UTC):%Y%m%dT%H%M%SZ}']
    else:  # whole days; the end is the day after the last one
        times = [f'DTSTART;VALUE=DATE:{start:%Y%m%d}', f'DTEND;VALUE=DATE:{max(end or start, start) + timedelta(days=1):%Y%m%d}', 'TRANSP:TRANSPARENT']  # a vacation does not make anybody busy
    return [
        'BEGIN:VEVENT', f'UID:event-{event.pk}@pgknma.space', f'DTSTAMP:{now.astimezone(UTC):%Y%m%dT%H%M%SZ}', *times,
        f'SUMMARY:{_escaped(event.shown_title)}', f'LOCATION:{_escaped(event.location)}',
        f'DESCRIPTION:{_escaped(f"{markdown_to_text(event.description)[:1500]}\n\n{address}")}', f'URL:{address}',
        f'STATUS:{"CANCELLED" if event.cancelled else "CONFIRMED"}', 'END:VEVENT',
    ]


def _calendar(about, events):
    now = timezone.now()
    lines = [
        'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//PGKNMA Blog//Calendar//BG', 'METHOD:PUBLISH', *about,
        *(line for event in events for line in _event_lines(event, now)), 'END:VCALENDAR',
    ]
    return '\r\n'.join(map(_folded, lines)) + '\r\n'


def calendar_file(event):
    return _calendar((), (event,))


def whole_calendar():
    """All events under one address. A calendar that is subscribed reads it again every few hours, so a moved event moves there too."""
    name = _escaped(f'{site_content.load("pages")["/events"]["name"]}, ПГКНМА')
    events = Event.objects.filter(published=True, start_datetime__gte=timezone.now() - KEPT).order_by('start_datetime', 'pk')
    return _calendar((f'NAME:{name}', f'X-WR-CALNAME:{name}', 'X-WR-TIMEZONE:Europe/Sofia', 'REFRESH-INTERVAL;VALUE=DURATION:PT6H', 'X-PUBLISHED-TTL:PT6H'), events)
