"""Every Monday: last week of the site in a few lines, in the staff team chat.

The numbers and the conclusions come from the sums (stats_insights.py). The AI, when it is on,
only adds advice, and it gets public titles and totals, never what somebody searched for.
"""

import logging
import re
from datetime import timedelta

from django.utils import timezone

from .ai import config, prompts
from .ai.client import AIError, run_chat
from .models import Posts
from .stats_insights import ENOUGH, change, duration, insights, number, percent, source_name
from .team_chat_bot import DIGEST_HOUR, WEEKLY_STATS, _already_posted_prefix, _enabled, post
from .visit_stats import Period, keep_totals

logger = logging.getLogger(__name__)
MAX_ADVICE = 500
_NUMBER = re.compile(r'\d+')


def facts(week, before):
    """The lines of the message, without the conclusions."""
    lines = [f'{number(week["views"])} отваряния на страници']
    step = change(week['views'], before['views']) if before['views'] >= ENOUGH else None
    if step is not None:
        lines[0] += f' ({step:+d}% спрямо предишната седмица)'
    if week.visitors_a_day:
        lines.append(f'Средно по {number(week.visitors_a_day)} различни хора на ден')
    opened = week.posts('post_views')
    titles = Posts.objects.in_bulk(opened)
    top = [post for post in sorted(opened, key=opened.get, reverse=True) if post in titles][:3]
    if top:
        lines.append('Най-четени: ' + ', '.join(f'„{titles[post].title}“ ({number(opened[post])})' for post in top))
    if week.finished_percent is not None:
        lines.append(f'Дочетени до края: {week.finished_percent}%, средно {duration(week.average_seconds)} на страница')
    sources = [(key, value) for key, value in week.split('source') if key != 'direct'][:3]
    if sources and week['visits'] >= ENOUGH:
        lines.append('Дойдоха от: ' + ', '.join(f'{source_name(key)} {percent(value, week["visits"])}%' for key, value in sources))
    return lines


def advice(lines):
    """Two or three sentences from the AI, or ''. An answer with a number that is not in the
    facts is thrown away: the chat must never show an invented statistic."""
    settings = config.get_site_settings()
    model = config.public_model(settings)
    if not settings.enable_ai or not config.model_ready(model):
        return ''
    given = '\n'.join(f'- {line}' for line in lines)
    try:
        text = run_chat(
            model=model, max_tokens=300, temperature=0.4,
            messages=[{'role': 'system', 'content': prompts.WEEKLY_STORY_SYSTEM}, {'role': 'user', 'content': given}],
        ).text
    except AIError:
        return ''
    text = ' '.join(text.replace('**', '').split())
    if not text or len(text) > MAX_ADVICE or not set(_NUMBER.findall(text)) <= set(_NUMBER.findall(given)):
        return ''
    return text


def weekly_story(now=None):
    """Called by the timer every five minutes; posts once, on Monday after 8:00."""
    now = timezone.localtime(now or timezone.now())
    if now.weekday() != 0 or now.hour < DIGEST_HOUR or not _enabled(WEEKLY_STATS):
        return None
    first = now.date() - timedelta(days=7)
    last = first + timedelta(days=6)
    marker = f'📈 Сайтът миналата седмица ({first:%d.%m} – {last:%d.%m.%Y})'
    if _already_posted_prefix(marker):
        return None
    try:
        keep_totals(now)
        week, before = Period(first, last, now), Period(first - timedelta(days=7), first - timedelta(days=1), now)
        if not week['views']:
            return None
        lines = facts(week, before)
        said = [item for item in insights(week, None) if item.icon != 'login']  # the sources are in the facts
        public = [item.text for item in said if item.icon != 'search_off']
        text = '\n'.join([marker, *(f'• {line}' for line in lines)])
        if said:
            text += '\n\n' + '\n'.join(f'👉 {item.text}' for item in said[:3])
        tips = advice([*lines, *public])
        if tips:
            text += f'\n\n💡 Идея от ИИ: {tips}'
        return post(f'{text}\n\nВсичко е в „Статистика“ в менюто.', switch=WEEKLY_STATS)
    except Exception:  # noqa: BLE001 - the timer also sends the notifications
        logger.exception('Could not write the weekly story of the site.')
        return None
