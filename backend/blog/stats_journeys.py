"""Where people go: the pages before and after a page, and how many finish what they start."""

from collections import Counter
from datetime import timedelta

from django.utils import timezone

from .models import PageView
from .stats_insights import number, percent, source_name
from .stats_pages import GOALS, page_names


def _since(days):
    return timezone.now() - timedelta(days=days)


def _rows(counter, whole, name, limit=6):
    top = max(counter.values(), default=0)
    return [
        {'name': name(key), 'key': key, 'value': number(value), 'share': percent(value, whole), 'width': percent(value, top)}
        for key, value in counter.most_common(limit)
    ]


def pages_to_choose(days, limit=30):
    """The most opened pages with their names, for the menu."""
    views = Counter(PageView.objects.filter(created_at__gte=_since(days)).values_list('path', flat=True))
    top = [path for path, _ in views.most_common(limit)]
    names = page_names(top)
    return [(path, names[path]) for path in top]


def journey(page, days):
    """What was before `page` and what came after it, in the same visits."""
    views = PageView.objects.filter(created_at__gte=_since(days))
    here = views.filter(path=page)
    opened = here.count()
    before, sources = Counter(), Counter()
    for previous, entry, source in here.values_list('previous', 'entry', 'source'):
        if entry:
            sources[source] += 1
        elif previous and previous != page:
            before[previous] += 1
    after = Counter(path for path in views.filter(previous=page).values_list('path', flat=True) if path != page)
    names = page_names({page, *before, *after})
    known = sum(before.values()) + sum(sources.values())
    return {
        'name': names[page], 'opened': number(opened), 'known': known,
        'before': _rows(before, known, names.get), 'sources': _rows(sources, known, source_name, 4),
        'after': _rows(after, opened, names.get), 'left': percent(max(opened - sum(after.values()), 0), opened),
    }


def funnels(days):
    """[{'name', 'steps': [(text, value, percent of the first)]}] for the pages with something to finish."""
    views = PageView.objects.filter(created_at__gte=_since(days))
    found = []
    for path, (name, started, done) in GOALS.items():
        rows = views.filter(post__isnull=False) if path == '/post' else views.filter(path=path)
        stages = Counter(rows.values_list('stage', flat=True))
        opened, finished = sum(stages.values()), stages[2]
        begun = stages[1] + finished
        if not opened:
            continue
        steps = [('отвориха страницата', opened), (started, begun), (done, finished)]
        found.append({
            'name': name, 'steps': [{'name': text, 'value': number(value), 'percent': percent(value, opened)} for text, value in steps],
            # Where most people stop is what is worth changing first.
            'lost': percent(begun - finished, begun) if begun >= 5 else None,
        })
    return found
