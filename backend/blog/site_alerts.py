"""A message in the staff team chat when something unusual happens on the site: a post that
suddenly everybody reads, pages that break, or something that has stopped on the server.

What broke is not repeated in the chat: the text comes from the browsers of visitors, so anybody
could put words in it. It is in „Здраве и скорост“. The same goes for the server: the whole team
reads the chat, so it has only our own words, and the details are in „Състояние на системата“.
"""

import logging
from collections import Counter
from datetime import timedelta
from statistics import median

from django.db.models import Count, Max, Q
from django.utils import timezone

from . import system_status
from .models import DailyTotal, PageView, Posts, SiteAction, SiteSettings, SystemTrouble
from .stats_insights import number
from .team_chat_bot import SITE_ALERTS, TROUBLES, _already_posted_prefix, _enabled, post

logger = logging.getLogger(__name__)
CROWD_HOURS, CROWD = 3, 30  # hours, and the fewest people that are worth a message
QUIET_POST, QUIET_PROBLEM = timedelta(days=7), timedelta(days=1)  # not again for the same thing
PROBLEMS = (  # (kind, how many in one hour, what to say)
    (SiteAction.Kind.ERROR, 15, '⚠️ Страниците дават грешки на посетителите'),
    (SiteAction.Kind.NOT_FOUND, 25, '⚠️ Много хора попадат на липсваща страница'),
    (SiteAction.Kind.BROKEN, 20, '⚠️ Има снимки, които не се зареждат'),
)

LASTS = timedelta(minutes=10)  # a hiccup is not worth a message, and neither is a short recovery
SAID_AGAIN = timedelta(days=7)
WATCHED = (  # (the check in system_status.py, how long it may last, what to say, what to say when it is over)
    ('email', LASTS, 'Последният имейл от сайта не тръгна. Без имейл новите хора не могат да потвърдят профила си. Виж защо и прати пробен от „Настройки“ → „Имейли“.', 'Имейлите от сайта пак тръгват.'),
    ('notifications_timer', LASTS, 'Таймерът за известия спря. Докато не тръгне, няма известия и напомняния за събития. Трябва човек с достъп до сървъра.', 'Таймерът за известия пак работи.'),
    ('ai_timer', LASTS, 'Автоматичните задачи не минават: анкети, ваканции, резюмета и проверка на новото. Виж „Начало“ → „Състояние на системата“.', 'Автоматичните задачи пак минават.'),
    ('cleanup_timer', LASTS, 'Нощното изтриване на стари лични данни не мина. Виж „Начало“ → „Състояние на системата“.', 'Старите лични данни пак се изтриват.'),
    ('video_queue', LASTS, 'Видео не се обработи и не се вижда в сайта. Виж „Видеа към публикации“.', 'Всички видеа са обработени.'),
    ('disk', LASTS, 'Мястото на сървъра свършва. Ако свърши, няма да се качват снимки и видеа, а после ще спре и сайтът.', 'На сървъра пак има място.'),
    ('memory_and_load', timedelta(minutes=30), 'Сървърът е претоварен от половин час. Сайтът може да се отваря бавно.', 'Сървърът вече не е претоварен.'),
    ('cache_store', LASTS, 'Кешът на сървъра не работи. Сайтът е по-бавен и част от ограниченията не важат. Трябва човек с достъп до сървъра.', 'Кешът на сървъра пак работи.'),
    ('ai', LASTS, 'ИИ е включен, но няма работещ модел. Виж „ИИ“ → „Настройки на ИИ“.', 'ИИ пак има работещ модел.'),
    # A used up daily limit comes back on its own, so only a whole day counts.
    ('ai_providers', timedelta(days=1), 'Доставчик на ИИ не е отговорил нито веднъж от един ден. Виж „ИИ“ → „ИИ доставчици и модели“.', 'Доставчиците на ИИ пак отговарят.'),
)


def _usual_best(now):
    """How many times the most read post is opened on an ordinary day."""
    days = DailyTotal.objects.filter(metric='post_views', day__gte=timezone.localdate(now) - timedelta(days=30))
    best = list(days.values('day').annotate(best=Max('value')).values_list('best', flat=True))
    return median(best) if best else 0


def _popular_post(now):
    crowd = (
        PageView.objects.filter(created_at__gte=now - timedelta(hours=CROWD_HOURS), created_at__lte=now, post__isnull=False)
        .exclude(visitor='').values('post').annotate(people=Count('visitor', distinct=True)).order_by('-people').first()
    )
    if not crowd or crowd['people'] < max(CROWD, 1.5 * _usual_best(now)):
        return
    popular = Posts.objects.filter(pk=crowd['post']).first()
    marker = f'🔥 Публикация гръмна: „{popular.title}“' if popular else ''
    if popular and not _already_posted_prefix(marker, now - QUIET_POST):
        post(
            f'{marker}. {number(crowd["people"])} души за последните {CROWD_HOURS} часа, повече от обичайното за цял ден. '
            'Добър момент да я споделите и другаде.',
            switch=SITE_ALERTS, attach=popular,
        )


def _problems(now):
    seen = Counter(
        SiteAction.objects.filter(created_at__gte=now - timedelta(hours=1), created_at__lte=now, kind__in=[kind for kind, _, _ in PROBLEMS])
        .values_list('kind', flat=True)
    )
    for kind, limit, text in PROBLEMS:
        if seen[kind] >= limit and not _already_posted_prefix(text, now - QUIET_PROBLEM):
            post(f'{text}: {number(seen[kind])} пъти за последния час. Подробности има в „Статистика → Здраве и скорост“.', switch=SITE_ALERTS)


def site_alerts(now=None):
    """Called by the timer every five minutes. Never breaks the caller."""
    now = now or timezone.now()
    try:
        if _enabled(SITE_ALERTS):
            _popular_post(now)
            _problems(now)
    except Exception:  # noqa: BLE001 - the timer also sends the notifications
        logger.exception('Could not check the site for unusual events.')


# ---------- What has stopped on the server ----------

def _is_bad(name, site_settings, now):
    found = getattr(system_status, name)(site_settings, now)
    return any(item['tone'] == system_status.WARN for item in (found if isinstance(found, list) else [found] if found else ()))


def _follow(name, may_last, trouble, over, is_bad, now):
    """Two timers may look at the same moment. The one that changes the row says it."""
    kept = SystemTrouble.objects.filter(pk=name)
    if is_bad:
        SystemTrouble.objects.get_or_create(pk=name, defaults={'since': now})
        kept.exclude(good_since=None).update(good_since=None)
        if kept.filter(Q(told_at=None) | Q(told_at__lte=now - SAID_AGAIN), since__lte=now - may_last).update(told_at=now):
            post(f'⚠️ {trouble}', switch=TROUBLES)
        return
    kept.filter(told_at=None).delete()  # nobody has heard of it
    kept.filter(good_since=None).update(good_since=now)
    if kept.filter(good_since__lte=now - LASTS).delete()[0]:
        post(f'✅ {over}', switch=TROUBLES)


def system_troubles(now=None):
    """Called by both timers, so that each one notices when the other stops. Never breaks the caller."""
    now = now or timezone.now()
    try:
        if not _enabled(TROUBLES):
            return
        site_settings = SiteSettings.objects.get_or_create(pk=1)[0]
    except Exception:  # noqa: BLE001 - the timers have other work, too
        logger.exception('Could not check what has stopped on the server.')
        return
    for name, *about in WATCHED:
        try:
            _follow(name, *about, _is_bad(name, site_settings, now), now)
        except Exception:  # noqa: BLE001 - the other checks still run
            logger.exception('Could not check „%s“ for the team chat.', name)
