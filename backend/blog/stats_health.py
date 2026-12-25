"""How the site works for the people: how fast it opens for them and what breaks."""

from collections import Counter
from datetime import timedelta

from django.utils import timezone

from .models import PageView, SiteAction
from .stats_insights import number, percent
from .stats_pages import page_names
from .visit_places import system_name

GOOD_MS, SLOW_MS = 2500, 4000  # the limits of Google for the largest element of a page
ENOUGH = 5


def _seconds(milliseconds):
    return f'{milliseconds / 1000:.1f} сек'.replace('.', ',')


def _typical(values):
    """Three out of four people wait no longer than this."""
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * 0.75))]


def _tone(milliseconds):
    return 'good' if milliseconds <= GOOD_MS else 'slow' if milliseconds <= SLOW_MS else 'bad'


def _speed(groups, name, limit=6):
    rows = [(key, _typical(values), len(values)) for key, values in groups.items() if len(values) >= ENOUGH]
    rows.sort(key=lambda row: -row[1])
    top = max((value for _, value, _ in rows), default=0)
    return [
        {'name': name(key), 'value': _seconds(value), 'tone': _tone(value), 'width': percent(value, top), 'count': number(count)}
        for key, value, count in rows[:limit]
    ]


def health(days):
    since = timezone.now() - timedelta(days=days)
    by_page, by_system, times = {}, {}, []
    for path, system, value in PageView.objects.filter(created_at__gte=since, load_ms__isnull=False).values_list('path', 'system', 'load_ms'):
        times.append(value)
        by_page.setdefault(path, []).append(value)
        by_system.setdefault(system, []).append(value)
    names = page_names(by_page)
    problems = {}
    for kind in (SiteAction.Kind.ERROR, SiteAction.Kind.NOT_FOUND, SiteAction.Kind.BROKEN):
        rows = Counter(SiteAction.objects.filter(kind=kind, created_at__gte=since).exclude(detail='').values_list('detail', flat=True))
        problems[kind.value] = [{'name': key, 'value': number(value)} for key, value in rows.most_common(8)]
    speed = _typical(times) if len(times) >= ENOUGH else None
    return {
        'speed': _seconds(speed) if speed else None, 'tone': _tone(speed) if speed else '',
        'fast': percent(sum(value <= GOOD_MS for value in times), len(times)), 'count': number(len(times)),
        'systems': _speed(by_system, system_name), 'pages': _speed(by_page, names.get), 'problems': problems,
        'quiet': not any(problems.values()),
    }
