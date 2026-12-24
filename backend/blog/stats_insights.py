"""The statistics in words: what the numbers of a period say, without any AI."""

from collections import namedtuple
from datetime import timedelta
from statistics import median

from django.db.models import Q
from django.utils import timezone

from .models import Posts, SiteAction
from .visit_stats import SOURCES, day_bounds

Insight = namedtuple('Insight', 'icon text post', defaults=(None,))
WEEKDAYS = ('понеделник', 'вторник', 'сряда', 'четвъртък', 'петък', 'събота', 'неделя')
ON_WEEKDAYS = ('в понеделник', 'във вторник', 'в сряда', 'в четвъртък', 'в петък', 'в събота', 'в неделя')
ENOUGH = 20  # with fewer visits a percentage says nothing


def number(value):
    """1234 -> „1 234“, with a space that does not break."""
    return f'{value:,}'.replace(',', '\u00a0')


def duration(seconds):
    if seconds is None:
        return '—'
    minutes, rest = divmod(int(seconds), 60)
    return f'{minutes} мин {rest:02} сек' if minutes else f'{rest} сек'


def percent(part, whole):
    return round(100 * part / whole) if whole else 0


def change(now, before):
    return round(100 * (now - before) / before) if before else None


def source_name(key):
    return SOURCES.get(key, key)


def published_posts(first, last):
    """{day: [posts that came out on it]}"""
    start, end = day_bounds(first)[0], day_bounds(last)[1]
    days = {}
    for post in Posts.objects.filter(published=True, allowed=True).filter(
        Q(published_at__gte=start, published_at__lt=end) | Q(published_at__isnull=True, created_at__gte=start, created_at__lt=end)
    ).only('title', 'published_at', 'created_at'):
        days.setdefault(timezone.localdate(post.published_at or post.created_at), []).append(post)
    return days


def best_time(period):
    """(weekday, hour, views) of the two busiest hours in a row, or None."""
    blocks = {
        (day, hour): period.by_hour[day, hour] + period.by_hour[day, hour + 1] for day in range(7) for hour in range(23)
    }
    (day, hour), value = max(blocks.items(), key=lambda item: item[1])
    return (day, hour, value) if value >= 5 else None


def reading(period):
    """{post id: percent of the readers who reached the end}, only where enough have read."""
    ends = period.posts('post_depth', '90')
    return {post: percent(ends.get(post, 0), read) for post, read in period.posts('post_read').items() if read >= 5}


def searches(first, last, kind, limit=8):
    """What was searched for. From the actions themselves: the words are not kept in the sums."""
    words = {}
    for word in SiteAction.objects.filter(
        kind=kind, created_at__gte=day_bounds(first)[0], created_at__lt=day_bounds(last)[1],
    ).exclude(detail='').values_list('detail', flat=True):
        words[word] = words.get(word, 0) + 1
    return sorted(words.items(), key=lambda row: (-row[1], row[0]))[:limit]


def insights(period, before=None):
    """What is worth knowing about the period, the most useful first."""
    found, views = [], period['views']
    if views < ENOUGH:
        return found
    posts = Posts.objects.in_bulk([post for post in period.posts('post_views')])
    out = published_posts(period.first, period.last)

    busy = {day: value for day, value in period.by_day.items() if value}
    top_day = max(busy, key=busy.get)
    usual = median(busy.values())
    if len(busy) >= 4 and busy[top_day] >= 1.5 * usual:
        times = f'{busy[top_day] / usual:.1f}'.removesuffix('.0').replace('.', ',')
        text = (
            f'Най-силният ден беше {WEEKDAYS[top_day.weekday()]}, {top_day:%d.%m}: {number(busy[top_day])} отваряния, '
            f'{times} пъти обичайното.'
        )
        if out.get(top_day):
            text += f' Тогава излезе „{out[top_day][0].title}“.'
        found.append(Insight('local_fire_department', text, out[top_day][0] if out.get(top_day) else None))

    moment = best_time(period)
    if moment:
        day, hour, _ = moment
        found.append(Insight(
            'schedule',
            f'Най-много хора има {ON_WEEKDAYS[day]} между {hour} и {hour + 2} ч. Публикация малко преди това ще я видят най-много.',
        ))

    sources = [(key, value) for key, value in period.split('source') if key != 'direct']
    if sources and period['visits'] >= ENOUGH:
        key, value = sources[0]
        found.append(Insight('login', f'{source_name(key)} доведе най-много хора: {percent(value, period["visits"])}% от посещенията.'))

    read = {post: value for post, value in reading(period).items() if post in posts}
    opened = period.posts('post_views')
    if len(opened) >= 4:
        middle = median(opened.values())
        gems = [post for post, value in read.items() if value >= 60 and opened[post] < middle]
        if gems:
            post = max(gems, key=read.get)
            found.append(Insight(
                'diamond',
                f'Скрито съкровище: „{posts[post].title}“ я дочитат {read[post]}%, но са я отворили само {number(opened[post])} пъти. Струва си да я споделиш пак.',
                posts[post],
            ))
        dull = [post for post, value in read.items() if value <= 35 and opened[post] >= middle]
        if dull:
            post = min(dull, key=read.get)
            found.append(Insight(
                'content_cut',
                f'„{posts[post].title}“ я отварят, но само {read[post]}% стигат до края. По-кратко начало или снимка по-напред може да помогне.',
                posts[post],
            ))

    old_limit = timezone.now() - timedelta(days=60)
    lasting = [
        post for post in sorted(opened, key=opened.get, reverse=True)[:5]
        if post in posts and (posts[post].published_at or posts[post].created_at) < old_limit and opened[post] >= 10
    ]
    if lasting:
        post = posts[lasting[0]]
        found.append(Insight('history', f'„{post.title}“ е отпреди повече от два месеца, но още е сред най-четените.', post))

    missing = searches(period.first, period.last, SiteAction.Kind.SEARCH_EMPTY, 1)
    if missing and missing[0][1] >= 2:
        found.append(Insight('search_off', f'Търсят „{missing[0][0]}“ ({missing[0][1]} пъти), а в сайта няма нищо такова.'))

    phones, people = dict(period.split('device')).get('phone', 0), sum(value for _, value in period.split('device'))
    if people >= ENOUGH and percent(phones, people) >= 60:
        found.append(Insight('smartphone', f'{percent(phones, people)}% са на телефон. Гледай как стои публикацията там, преди да я пуснеш.'))

    if before is not None and before['views'] >= ENOUGH:
        step = change(views, before['views'])
        if step <= -25 or step >= 25:
            found.append(Insight(
                'trending_up' if step > 0 else 'trending_down',
                f'Отварянията са {"повече" if step > 0 else "по-малко"} с {abs(step)}% спрямо предишния период.',
            ))
    return found
