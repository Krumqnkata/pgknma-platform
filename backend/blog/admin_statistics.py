"""„Статистика“ in the admin: the visits as analysis, not as a list of rows."""

from collections import Counter
from datetime import timedelta
from urllib.parse import urlencode
from statistics import median

from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone

from .models import DailyTotal, PageView, Posts, SiteAction
from .stats_insights import (
    ON_WEEKDAYS, WEEKDAYS, best_time, change, duration, insights, number, percent, published_posts, reading, searches,
    source_name,
)
from .stats_groups import FILTERS, SHARES
from .stats_health import health
from .stats_journeys import funnels, journey, pages_to_choose
from .stats_map import OUTLINE, SIZE, dots
from .stats_pages import page_name, page_names
from .stats_questions import EXAMPLES, MAX_QUESTION, CannotAnswer, ask
from .stats_report import month_days, month_name, report_months, school_life
from .visit_places import SMALL_GROUP
from .visit_stats import RAW_DAYS, Period, keep_totals

PERIODS = ((7, '7 дни'), (30, '30 дни'), (90, '90 дни'), (365, 'Година'))
WEEKLY_FROM = 120  # a longer line is drawn by weeks
NOW_MINUTES = 5

SOURCE_ICONS = {
    'instagram': 'photo_camera', 'tiktok': 'music_note', 'facebook': 'thumb_up', 'google': 'search', 'search': 'search',
    'youtube': 'smart_display', 'viber': 'chat', 'school': 'school', 'ai': 'auto_awesome', 'direct': 'link',
}


def clock(seconds):
    """„1:47 мин“, short enough for a column on a phone."""
    return f'{int(seconds) // 60}:{int(seconds) % 60:02} мин'


def nice_top(value):
    """The end of the axis: a round number that divides by four."""
    if value <= 4:
        return 4
    step = 10 ** (len(str(int(value))) - 1)
    for part in (1, 1.2, 1.6, 2, 2.4, 3.2, 4, 6, 8, 10):
        top = step * part
        if top >= value and top % 4 == 0:
            return int(top)
    return int(-(-value // 4) * 4)


def bars(rows, name=str, icon=None, limit=8, link=None):
    """Rows for a ranked list with bars; the longest bar is the largest value."""
    whole, top = sum(value for _, value in rows), max((value for _, value in rows), default=0)
    return [
        {
            'name': name(key) if key else 'Други', 'value': number(value), 'share': percent(value, whole), 'width': percent(value, top),
            'icon': icon(key) if icon and key else '', 'link': link(key) if link and key else '',
        }
        for key, value in rows[:limit]
    ]


def line(values):
    """SVG points in a 100×100 box, the newest on the right."""
    step = 100 / max(len(values) - 1, 1)
    return [(round(index * step, 3), value) for index, value in enumerate(values)]


def trend(period, before=None, only_post=None):
    """The chart of the visits: this period, the one before it, and the posts that came out."""
    days = list(period.by_day)
    values = [period.by_day[day] for day in days]
    previous = list(before.by_day.values()) if before is not None and before['views'] else []
    # The line starts where the counting starts: a zero there would be a lie.
    unknown = days.index(min(period.known)) if period.known else 0
    days, values, previous = days[unknown:], values[unknown:], previous[unknown:]
    out = published_posts(period.first, period.last) if only_post is None else {}
    size = 7 if len(days) > WEEKLY_FROM else 1
    points = []
    for start in range(0, len(days), size):
        part = days[start:start + size]
        points.append({
            'label': f'{WEEKDAYS[part[0].weekday()]}, {part[0]:%d.%m.%Y}' if size == 1 else f'{part[0]:%d.%m} – {part[-1]:%d.%m.%Y}',
            'short': f'{part[0]:%d.%m}',
            'value': sum(values[start:start + size]),
            'before': sum(previous[start:start + size]) if previous else None,
            'posts': [post.title for day in part for post in out.get(day, [])][:4],
        })
    if days[-1] == timezone.localdate():
        points[-1]['label'] += ' (още не е свършил)' if size == 1 else ' (още не е свършила)'
    top = nice_top(max((max(point['value'], point['before'] or 0) for point in points), default=0))

    def path_of(name):
        return ' '.join(f'{x},{round(100 - 100 * value / top, 2)}' for x, value in line([point[name] for point in points]))

    every = max(1, round(len(points) / 7))
    for (x, value), point in zip(line([point['value'] for point in points]), points):
        point['x'], point['y'] = x, round(100 - 100 * value / top, 2)
    return {
        'points': points, 'now': path_of('value'), 'before': path_of('before') if previous else '',
        'grid': [{'y': 100 - part * 25, 'text': number(top * part // 4)} for part in range(5)],
        'ticks': [point for index, point in enumerate(points) if index % every == 0 and point['x'] <= 96],
        'weekly': size > 1,
    }


def heat(period):
    """Weekday × hour. The night is one column: there is almost nobody."""
    columns = [('0–6', range(0, 6))] + [(str(hour), range(hour, hour + 1)) for hour in range(6, 24)]
    grid = [[sum(period.by_hour[day, hour] for hour in hours) for _, hours in columns] for day in range(7)]
    top = max(max(row) for row in grid)
    if not top:
        return None
    best = best_time(period)
    return {
        'columns': [name for name, _ in columns],
        'rows': [
            {
                'name': WEEKDAYS[day], 'short': ('пн', 'вт', 'ср', 'чт', 'пт', 'сб', 'нд')[day],
                'cells': [
                    {
                        'value': value, 'level': -(-5 * value // top),
                        'best': bool(best and best[0] == day and set(hours) & {best[1], best[1] + 1}),
                        'tip': f'{WEEKDAYS[day]}, {name} ч.: {number(value)}',
                    }
                    for value, (name, hours) in zip(row, columns)
                ],
            }
            for day, row in enumerate(grid)
        ],
        'best': f'{ON_WEEKDAYS[best[0]]} между {best[1]} и {best[1] + 2} ч.' if best else '',
    }


def tile(label, value, now=None, before=None, hint=''):
    step = change(now, before) if now is not None and before else None
    return {'label': label, 'value': value, 'step': step, 'hint': hint}


def summary(period, before):
    old = before if len(before.known) >= len(before.by_day) * 0.6 else None  # half a period cannot be compared
    return [
        tile('Отворени страници', number(period['views']), period['views'], old and old['views']),
        tile(
            'Различни хора на ден', number(period.visitors_a_day) if period.visitors_a_day else '—',
            period.visitors_a_day, old and old.visitors_a_day, 'Средно. Приблизително: броим устройства, без да ги помним.',
        ),
        tile(
            'Време на страница', duration(period.average_seconds), period.average_seconds, old and old.average_seconds,
            'Само докато страницата се вижда на екрана.',
        ),
        tile(
            'Дочитат до края', f'{period.finished_percent}%' if period.finished_percent is not None else '—',
            period.finished_percent, old and old.finished_percent, 'От хората, отворили публикация.',
        ),
    ]


def post_rows(period, limit=10):
    opened = period.posts('post_views')
    posts = Posts.objects.in_bulk(opened)
    seconds, timed, read = period.posts('post_seconds'), period.posts('post_timed'), reading(period)
    ranked = [post for post in sorted(opened, key=lambda post: (-opened[post], -post)) if post in posts][:limit]
    top = max((opened[post] for post in ranked), default=0)
    return [
        {
            'post': posts[post], 'views': number(opened[post]), 'width': percent(opened[post], top), 'read': read.get(post),
            'time': clock(seconds[post] / timed[post]) if timed.get(post) else '—',
        }
        for post in ranked
    ]


def done(period, post=0):
    """What people did: shares, videos, galleries, searches."""
    def count(kind):
        if post:
            return period.sums['action', kind, post]
        return sum(value for (name, key, _), value in period.sums.items() if name == 'action' and key == kind)

    kinds = SiteAction.Kind
    ends = count(kinds.VIDEO_END)
    watched = period.sums['video_percent', '', post] if post else sum(period.posts('video_percent').values())
    items = [
        ('share', 'Споделяния', count(kinds.SHARE), ''),
        ('play_circle', 'Пуснати видеа', count(kinds.VIDEO), f'Гледат средно {round(watched / ends)}% от видеото' if ends else ''),
        ('photo_library', 'Отворени галерии', count(kinds.GALLERY), ''),
    ]
    if not post:
        items.append(('search', 'Търсения', count(kinds.SEARCH) + count(kinds.SEARCH_EMPTY), ''))
    return [{'icon': icon, 'label': label, 'value': number(value), 'hint': hint} for icon, label, value, hint in items]


def records():
    """The best of all time, from the days that are kept forever."""
    found = []
    views = DailyTotal.objects.filter(metric='views')
    day = views.order_by('-value', 'day').first()
    if day and day.value:
        found.append(('emoji_events', 'Рекорден ден', f'{number(day.value)} отваряния', f'{WEEKDAYS[day.day.weekday()]}, {day.day:%d.%m.%Y}'))
    crowd = DailyTotal.objects.filter(metric='visitors').order_by('-value', 'day').first()
    if crowd:
        found.append(('groups', 'Най-много хора за ден', number(crowd.value), f'{crowd.day:%d.%m.%Y}'))
    for row in DailyTotal.objects.filter(metric='post_views').values('object_id').annotate(total=Sum('value')).order_by('-total')[:5]:
        post = Posts.objects.filter(pk=row['object_id']).first()
        if post:
            found.append(('auto_awesome', 'Най-четена досега', f'{number(row["total"])} отваряния', post.title))
            break
    return [{'icon': icon, 'label': label, 'value': value, 'hint': hint} for icon, label, value, hint in found]


def chosen_filters(params):
    return {key: params[key][:80] for key in FILTERS if params.get(key)}


def address(days, filters, **changes):
    """The same page with another period or filter; None removes one."""
    wanted = {**filters, **changes}
    return '?' + urlencode({'days': days, **{key: value for key, value in wanted.items() if value}})


def people_now():
    since = timezone.now() - timedelta(minutes=NOW_MINUTES)
    return PageView.objects.filter(created_at__gte=since).exclude(visitor='').values('visitor').distinct().count()


def live():
    """What is happening in the last minutes. Pages and places are separate lists: nobody can
    see which place reads which page."""
    now = timezone.now()
    recent = PageView.objects.filter(created_at__gte=now - timedelta(minutes=NOW_MINUTES))
    pages = Counter(recent.values_list('path', flat=True))
    names = page_names(pages)
    half_hour = [0] * 30
    for moment in PageView.objects.filter(created_at__gte=now - timedelta(minutes=30)).values_list('created_at', flat=True):
        half_hour[29 - min(29, int((now - moment).total_seconds() // 60))] += 1
    # A city shines only when enough people come from it anyway.
    known = set(DailyTotal.objects.filter(
        metric='city', day__gte=timezone.localdate() - timedelta(days=30), value__gte=SMALL_GROUP,
    ).values_list('key', flat=True))
    return {
        'now': people_now(),
        'pages': [{'name': names[path], 'value': value} for path, value in pages.most_common(8)],
        'cities': sorted(set(recent.exclude(city='').values_list('city', flat=True)) & known),
        'minutes': half_hour,
    }


def first_week(post, today):
    """How the first seven days compare with the usual for the other posts: 2.0 = twice as many."""
    known = DailyTotal.objects.filter(metric='views').order_by('day').values_list('day', flat=True).first()
    if known is None:
        return None
    starts = {
        pk: timezone.localdate(published or created)
        for pk, published, created in Posts.objects.filter(published=True, allowed=True).values_list('pk', 'published_at', 'created_at')
    }
    starts = {pk: day for pk, day in starts.items() if day >= known and day + timedelta(days=7) <= today}
    if post.pk not in starts:
        return None
    weeks = dict.fromkeys(starts, 0)
    for pk, day, value in DailyTotal.objects.filter(metric='post_views', object_id__in=starts).values_list('object_id', 'day', 'value'):
        weeks[pk] += value if day < starts[pk] + timedelta(days=7) else 0
    others = [value for pk, value in weeks.items() if pk != post.pk and value]
    usual = median(others) if len(others) >= 4 else 0
    return round(weeks[post.pk] / usual, 1) if usual else None


def measured_since():
    """The first day with the new measurements; the older visits have only a page and a time."""
    return PageView.objects.filter(entry=True).order_by('created_at').values_list('created_at', flat=True).first()


class StatisticsAdminMixin:
    """Replaces the list of visits. A single visit cannot be opened: it is not interesting to anyone."""

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path('now/', view(self.now_view), name='blog_pageview_now'),
            path('live/', view(self.live_view), name='blog_pageview_live'),
            path('journeys/', view(self.journeys_view), name='blog_pageview_journeys'),
            path('ask/', view(self.ask_view), name='blog_pageview_ask'),
            path('report/', view(self.report_view), name='blog_pageview_report'),
            path('health/', view(self.health_view), name='blog_pageview_health'),
            path('post/<int:pk>/', view(self.post_view), name='blog_pageview_post'),
        ] + super().get_urls()

    def _open(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        request.current_app = self.admin_site.name

    def _page(self, request, template, **context):
        return TemplateResponse(request, template, {
            **self.admin_site.each_context(request), 'now': people_now(), **context,
        })

    def changelist_view(self, request, extra_context=None):
        self._open(request)
        keep_totals()
        filters = chosen_filters(request.GET)
        periods = [row for row in PERIODS if not filters or row[0] <= RAW_DAYS]
        days = next((days for days, _ in periods if request.GET.get('days') == str(days)), 30)
        today = timezone.localdate()
        first = today - timedelta(days=days - 1)
        period = Period(first, today, filters=filters)
        shown = [
            {'title': FILTERS[key][0], 'name': FILTERS[key][1](value), 'remove': address(days, filters, **{key: None})}
            for key, value in filters.items()
        ]
        common = {
            'title': 'Статистика', 'content_title': 'Статистика', 'days': days, 'filters': shown,
            'period_links': [(name, address(value, filters), value == days) for value, name in periods],
        }
        if filters and period.too_few:
            return self._page(request, 'admin/statistics/index.html', too_few=SMALL_GROUP, **common)

        before = Period(first - timedelta(days=days), first - timedelta(days=1), filters=filters)
        since = measured_since()

        def people(metric, icon=None, limit=8):
            """A list whose rows choose only these people; small groups are together in „Други“."""
            return bars(period.groups(metric), FILTERS[metric][1], icon, limit, None if metric in filters else lambda key: address(days, filters, **{metric: key}))

        return self._page(
            request, 'admin/statistics/index.html', **common,
            tiles=summary(period, before), chart=trend(period, before), words=[] if filters else insights(period, before)[:6], heat=heat(period),
            sources=people('source', lambda key: SOURCE_ICONS.get(key, 'public')) if filters else bars(
                period.split('source'), source_name, lambda key: SOURCE_ICONS.get(key, 'public'), link=lambda key: address(days, filters, source=key),
            ),
            posts=post_rows(period), pages=bars(period.split('page'), page_name),
            devices=people('device', lambda key: {'phone': 'smartphone', 'tablet': 'tablet'}.get(key, 'computer')),
            systems=people('system'), browsers=people('browser', limit=6), operators=people('operator'),
            cities=people('city', limit=10), countries=people('country', limit=6),
            map={'outline': OUTLINE, 'size': SIZE, 'dots': dots(period.groups('city'))},
            done=done(period), shares=bars(period.split('share'), lambda key: SHARES.get(key, key)),
            searched=searches(first, today, SiteAction.Kind.SEARCH), missing=searches(first, today, SiteAction.Kind.SEARCH_EMPTY),
            records=records(), since=since, since_matters=bool(since and timezone.localdate(since) > first),
        )

    def live_view(self, request):
        self._open(request)
        cities = Period(timezone.localdate() - timedelta(days=29), timezone.localdate()).groups('city')
        return self._page(
            request, 'admin/statistics/live.html', title='На живо', content_title='На живо', live=live(),
            map={'outline': OUTLINE, 'size': SIZE, 'dots': dots(cities)},
        )

    def journeys_view(self, request):
        self._open(request)
        days = next((days for days, _ in PERIODS[:3] if request.GET.get('days') == str(days)), 30)
        choices = pages_to_choose(days)
        page = request.GET.get('page') or (choices[0][0] if choices else '/')
        return self._page(
            request, 'admin/statistics/journeys.html', title='Пътища и фунии', content_title='Пътища и фунии', days=days,
            period_links=[(name, f'?{urlencode({"days": value, "page": page})}', value == days) for value, name in PERIODS[:3]],
            funnels=funnels(days), choices=choices, chosen=page, journey=journey(page, days),
        )

    def health_view(self, request):
        self._open(request)
        days = 7 if request.GET.get('days') == '7' else 30
        return self._page(
            request, 'admin/statistics/health.html', title='Здраве и скорост', content_title='Здраве и скорост', days=days,
            period_links=[(name, f'?days={value}', value == days) for value, name in PERIODS[:2]], health=health(days),
        )

    def post_view(self, request, pk):
        self._open(request)
        post = get_object_or_404(Posts, pk=pk)
        keep_totals()
        today, out = timezone.localdate(), timezone.localdate(post.published_at or post.created_at)
        known = DailyTotal.objects.filter(metric='post_views', object_id=pk).order_by('day').values_list('day', flat=True).first()
        first = max(min(out, today), min(known or today, today)) if out <= today else today
        first = min(first, today - timedelta(days=6))
        period = Period(first, today)
        opened = dict.fromkeys(period.by_day, 0)
        for day, value in DailyTotal.objects.filter(metric='post_views', object_id=pk, day__gte=first).values_list('day', 'value'):
            opened[day] = value
        missing = period.sums['post_views', '', pk] - sum(opened.values())
        opened[today] += max(missing, 0)  # today is not among the kept days yet
        period.by_day = opened
        read = period.sums['post_read', '', pk]
        depth = [('Отвориха я', 100)] + [
            (name, percent(period.sums['post_depth', key, pk], read)) for key, name in (('25', 'Четвърт'), ('50', 'Половина'), ('75', 'Три четвърти'), ('90', 'До края'))
        ]
        timed = period.sums['post_timed', '', pk]
        times = first_week(post, today)
        return self._page(
            request, 'admin/statistics/post.html', title=f'Анализ: {post.title}', content_title='Анализ на публикация', post=post, out=out,
            chart=trend(period, only_post=post), first=first, times=str(times).replace('.', ',') if times else '', times_up=bool(times and times >= 1),
            tiles=[
                tile('Отваряния', number(period.sums['post_views', '', pk])),
                tile('Дочитат до края', f'{depth[-1][1]}%' if read else '—'),
                tile('Време за четене', duration(period.sums['post_seconds', '', pk] / timed) if timed else '—'),
                tile('Коментари', number(post.comments_set.count())),
            ],
            depth=[{'name': name, 'value': value} for name, value in depth] if read else [],
            sources=bars(period.split('post_source', pk), source_name, lambda key: SOURCE_ICONS.get(key, 'public')),
            done=done(period, pk),
        )

    def ask_view(self, request):
        self._open(request)
        question, answer, problem = request.POST.get('question', ''), None, ''
        if request.method == 'POST':
            try:
                answer = ask(question)
            except CannotAnswer as exc:
                problem = str(exc)
        return self._page(
            request, 'admin/statistics/ask.html', title='Попитай статистиката', content_title='Попитай статистиката',
            question=question[:MAX_QUESTION], answer=answer, problem=problem, examples=EXAMPLES, longest=MAX_QUESTION,
        )

    def report_view(self, request):
        self._open(request)
        keep_totals()
        months = report_months()
        month = next((day for day, _ in months if f'{day:%Y-%m}' == request.GET.get('month')), months[0][0])
        first, last, old_first, old_last = month_days(month)
        period, before = Period(first, last), Period(old_first, old_last)
        return self._page(
            request, 'admin/statistics/report.html', title=f'Месечен отчет: {month_name(month)}', content_title='Месечен отчет',
            months=months, month=month, name=month_name(month), first=first, last=last, before_name=month_name(old_first).lower(),
            unfinished=last == timezone.localdate(), empty=not period['views'], tiles=summary(period, before), chart=trend(period, before),
            # What people type in the search is not for a paper that goes around.
            words=[item for item in insights(period, before) if item.icon != 'search_off'][:5],
            posts=post_rows(period, 8), sources=bars(period.split('source'), source_name, limit=6), devices=bars(period.groups('device'), FILTERS['device'][1]),
            cities=bars(period.groups('city'), FILTERS['city'][1], limit=6), life=school_life(first, last),
        )

    def now_view(self, request):
        self._open(request)
        return JsonResponse(live())

    def change_view(self, request, object_id, form_url='', extra_context=None):
        return redirect(reverse('admin:blog_pageview_changelist'))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
