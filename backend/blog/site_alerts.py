"""A message in the staff team chat when something unusual happens on the site: a post that
suddenly everybody reads, or pages that break.

What broke is not repeated in the chat: the text comes from the browsers of visitors, so anybody
could put words in it. It is in „Здраве и скорост“.
"""

import logging
from collections import Counter
from datetime import timedelta
from statistics import median

from django.db.models import Count, Max
from django.utils import timezone

from .models import DailyTotal, PageView, Posts, SiteAction
from .stats_insights import number
from .team_chat_bot import SITE_ALERTS, _already_posted_prefix, _enabled, post

logger = logging.getLogger(__name__)
CROWD_HOURS, CROWD = 3, 30  # hours, and the fewest people that are worth a message
QUIET_POST, QUIET_PROBLEM = timedelta(days=7), timedelta(days=1)  # not again for the same thing
PROBLEMS = (  # (kind, how many in one hour, what to say)
    (SiteAction.Kind.ERROR, 15, '⚠️ Страниците дават грешки на посетителите'),
    (SiteAction.Kind.NOT_FOUND, 25, '⚠️ Много хора попадат на липсваща страница'),
    (SiteAction.Kind.BROKEN, 20, '⚠️ Има снимки, които не се зареждат'),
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
