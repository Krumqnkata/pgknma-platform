"""„Попитай статистиката“: a question in words, an answer with the real numbers.

The AI only chooses what to look up. The numbers are counted here, and a sentence of the AI with
a number that is not among them is replaced by our own.
"""

import json
import re
from datetime import date, timedelta

from django.utils import timezone

from .ai import config, prompts
from .ai.client import AIError, run_chat
from .models import Posts, SiteAction
from .stats_groups import FILTERS, SHARES
from .stats_health import health
from .stats_insights import ON_WEEKDAYS, WEEKDAYS, best_time, duration, number, percent, reading, searches, source_name
from .stats_journeys import funnels
from .stats_pages import page_name
from .visit_places import SMALL_GROUP
from .visit_stats import RAW_DAYS, Period, keep_totals

EXAMPLES = (
    'Кой ден беше най-силен този месец?', 'Кои публикации дочитат най-много?', 'Откъде идват хората от Стара Загора?',
    'В колко часа да пуснем публикация?', 'Колко от започналите анкетата гласуват?', 'С какъв телефон влизат най-често?',
)
MAX_QUESTION, MAX_ANSWER = 300, 500
_NUMBER = re.compile(r'\d+(?:[.,]\d+)?')
_SPACE_IN_NUMBER = re.compile(r'(?<=\d)[\s\u00a0\u202f](?=\d{3}(?!\d))')


class CannotAnswer(Exception):
    """Its text is shown to the person who asked."""


def _numbers(text):
    text = _SPACE_IN_NUMBER.sub('', text)
    return {*_NUMBER.findall(text), *re.findall(r'\d+', text)}  # „22.12“ is also „22 декември“


def _choices(today):
    """The groups that may be asked about: never one that is too small to be shown."""
    period = Period(today - timedelta(days=29), today)
    return {
        field: {key: name(key) for key, _ in (period.split('source') if field == 'source' else period.groups(field)) if key}
        for field, (_, name) in FILTERS.items()
    }


def _day(value, other):
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return other


def plan(question, today, model):
    """{'what', 'first', 'last', 'filters'} for the question; only values that we know."""
    choices = _choices(today)
    known = '\n'.join(f'{field}: ' + ', '.join(f'{key} ({name})' if key != name else key for key, name in values.items()) for field, values in choices.items() if values)
    text = run_chat(
        model=model, max_tokens=300, temperature=0,
        messages=[
            {'role': 'system', 'content': prompts.STATS_PLAN_SYSTEM},
            {'role': 'user', 'content': f'Днес е {today:%Y-%m-%d}, {WEEKDAYS[today.weekday()]}.\nВъзможни стойности за filters:\n{known}\n\nВъпрос: {question}'},
        ],
    ).text
    found = re.search(r'\{.*\}', text, re.DOTALL)
    try:
        wanted = json.loads(found.group(0)) if found else {}
    except ValueError:
        wanted = {}
    what = wanted.get('what')
    if what == 'none':
        raise CannotAnswer('Това не е въпрос за посещенията на сайта. Попитай например за хора, публикации, градове или часове.')
    if what not in ANSWERS:
        raise CannotAnswer('Не разбрах въпроса. Опитай с по-прости думи или избери някой от примерите.')
    asked = wanted.get('filters') if isinstance(wanted.get('filters'), dict) else {}
    filters = {}
    for field, value in asked.items():
        values = choices.get(field, {})
        key = next((key for key, name in values.items() if str(value).casefold() in (key.casefold(), name.casefold())), None)
        if key is None:
            raise CannotAnswer(f'За „{str(value)[:40]}“ няма достатъчно посещения, за да се покажат числа.')
        filters[field] = key
    # The funnels and the speed are counted back from today.
    last = today if what in ('funnels', 'speed') else min(_day(wanted.get('to'), today), today)
    first = min(_day(wanted.get('from'), last - timedelta(days=29)), last)
    # The visits themselves, needed for the filters, are kept for 90 days; the sums forever.
    first = max(first, today - timedelta(days=RAW_DAYS - 1 if filters else 3 * 365))
    return {'what': what, 'first': first, 'last': max(first, last), 'filters': filters}


def _shares(rows, name):
    whole = sum(value for _, value in rows)
    return [(name(key) if key else 'Други', f'{number(value)} ({percent(value, whole)}%)', value) for key, value in rows[:8]]


def _titles(values, show):
    posts = Posts.objects.in_bulk(values)
    ranked = [post for post in sorted(values, key=lambda post: -values[post]) if post in posts][:8]
    return [(f'„{posts[post].title}“', show(values[post]), values[post]) for post in ranked]


def _views(period, days):
    rows = [('Отворени страници', number(period['views']), 0)]
    if period.visitors_a_day:
        rows.append(('Различни хора на ден (средно)', number(period.visitors_a_day), 0))
    if period.average_seconds:
        rows.append(('Време на страница (средно)', duration(period.average_seconds), 0))
    if period.finished_percent is not None:
        rows.append(('Дочитат публикациите до края', f'{period.finished_percent}%', 0))
    return rows


def _days(period, days):
    best = sorted(((day, value) for day, value in period.by_day.items() if value), key=lambda row: -row[1])[:7]
    return [(f'{WEEKDAYS[day.weekday()]}, {day:%d.%m.%Y}', f'{number(value)} отваряния', value) for day, value in best]


def _time(period, days):
    best, rows = best_time(period), []
    if best:
        rows.append((f'Най-много хора: {ON_WEEKDAYS[best[0]]} между {best[1]} и {best[1] + 2} ч.', f'{number(best[2])} отваряния', 0))
    by_day = {day: sum(period.by_hour[day, hour] for hour in range(24)) for day in range(7)}
    return rows + [(WEEKDAYS[day], f'{number(value)} отваряния', value) for day, value in sorted(by_day.items(), key=lambda row: -row[1]) if value]


def _actions(period, days):
    kinds = SiteAction.Kind
    names = ((kinds.SHARE, 'Споделяния'), (kinds.VIDEO, 'Пуснати видеа'), (kinds.GALLERY, 'Отворени галерии'), (kinds.SEARCH, 'Търсения'))
    counts = [(name, sum(value for (metric, key, _), value in period.sums.items() if metric == 'action' and key == kind)) for kind, name in names]
    return [(name, number(value), value) for name, value in counts] + [
        (f'Споделено през: {SHARES.get(key, key)}', number(value), value) for key, value in period.split('share')[:4]
    ]


def _searches(period, days):
    return [(f'„{word}“', f'{count} пъти', count) for word, count in searches(period.first, period.last, SiteAction.Kind.SEARCH)] + [
        (f'„{word}“ (няма резултат)', f'{count} пъти', count) for word, count in searches(period.first, period.last, SiteAction.Kind.SEARCH_EMPTY, 4)
    ]


def _funnels(period, days):
    return [
        (f'{funnel["name"]}: {step["name"]}', f'{step["value"]} ({step["percent"]}%)', 0) for funnel in funnels(days) for step in funnel['steps']
    ]


def _speed(period, days):
    found = health(days)
    if not found['speed']:
        return []
    return [('Трима от четирима чакат най-много', found['speed'], 0), ('Отваря се под 2,5 секунди', f'{found["fast"]}% от случаите', 0)] + [
        (row['name'], row['value'], 0) for row in [*found['systems'][:4], *found['pages'][:4]]
    ]


def _people(metric):
    return lambda period, days: _shares(period.groups(metric), FILTERS[metric][1])


def _devices(period, days):
    """„С какъв телефон“ may mean the device or its system, so the answer has both."""
    systems = _people('system')(period, days)
    return _people('device')(period, days) + [(f'Система: {name}' if name != 'Други' else name, value, size) for name, value, size in systems]


# what: (title, its rows, can it be asked for only some people, may the AI see the rows)
ANSWERS = {
    'views': ('Посещения', _views, True, True),
    'days': ('Най-силни дни', _days, True, True),
    'time': ('Кога влизат', _time, True, True),
    'posts': ('Най-четени публикации', lambda period, days: _titles(period.posts('post_views'), lambda value: f'{number(value)} отваряния'), True, True),
    'read': ('Най-дочитани публикации', lambda period, days: _titles(reading(period), lambda value: f'{value}% стигат до края'), True, True),
    'pages': ('Други страници', lambda period, days: _shares(period.split('page'), page_name), True, True),
    'source': ('Откъде идват', lambda period, days: _shares(period.split('source'), source_name), True, True),
    'actions': ('Какво правят', _actions, False, True),
    # What people type may have a name in it, so it does not go to the AI.
    'searches': ('Какво търсят', _searches, False, False),
    'funnels': ('Започнали и завършили', _funnels, False, True),
    'speed': ('Колко бързо се отваря', _speed, False, True),
    'city': ('Градове', _people('city'), True, True),
    'country': ('Държави', _people('country'), True, True),
    'operator': ('Мрежи и оператори', _people('operator'), True, True),
    'system': ('Операционни системи', _people('system'), True, True),
    'device': ('Устройства', _devices, True, True),
    'browser': ('Браузъри', _people('browser'), True, True),
}


def _sentence(question, title, when, rows, model):
    given = f'{title}, {when}:\n' + '\n'.join(f'- {name}: {value}' for name, value, _ in rows)
    try:
        text = run_chat(
            model=model, max_tokens=250, temperature=0.2,
            messages=[{'role': 'system', 'content': prompts.STATS_ANSWER_SYSTEM}, {'role': 'user', 'content': f'Въпрос: {question}\n\nЧисла:\n{given}'}],
        ).text
    except AIError:
        return ''
    text = ' '.join(text.replace('**', '').split())
    return text if text and len(text) <= MAX_ANSWER and _numbers(text) <= _numbers(given) else ''


def ask(question):
    """{'title', 'when', 'filters', 'text', 'rows'}; raises CannotAnswer with words for the person."""
    question = ' '.join(question.split())[:MAX_QUESTION]
    if len(question) < 4:
        raise CannotAnswer('Напиши въпрос, например „Кой ден беше най-силен?“.')
    settings = config.get_site_settings()
    model = config.public_model(settings)
    if not settings.enable_ai or not config.model_ready(model):
        raise CannotAnswer('Изкуственият интелект е изключен или няма настроен модел. Включва се от „Настройки на сайта → Изкуствен интелект“.')
    today = timezone.localdate()
    keep_totals()
    try:
        wanted = plan(question, today, model)
    except AIError as exc:
        raise CannotAnswer(f'ИИ не отговори: {exc} Всички числа са и в „Статистика“.') from exc
    title, count, some_people, for_ai = ANSWERS[wanted['what']]
    first, last, filters = wanted['first'], wanted['last'], wanted['filters'] if some_people else {}
    period = Period(first, last, filters=filters)
    if filters and period.too_few:
        raise CannotAnswer('За толкова малка група не показваме числа, за да не може да се познае отделен ученик.')
    rows = count(period, min(max((today - first).days + 1, 1), RAW_DAYS))
    when = f'{first:%d.%m.%Y}' if first == last else f'{first:%d.%m} – {last:%d.%m.%Y}'
    if {name for name, _, _ in rows} == {'Други'}:
        raise CannotAnswer(f'За {when} всички групи са под {SMALL_GROUP} души на ден, затова не ги показваме поотделно. Опитай пак, когато се съберат повече посещения.')
    if not rows or not (period['views'] or wanted['what'] == 'searches'):
        raise CannotAnswer(f'За {when} още няма достатъчно данни, за да отговоря.')
    top = max(value for _, _, value in rows)
    return {
        'title': title, 'when': when, 'filters': [f'{FILTERS[field][0]}: {FILTERS[field][1](key)}' for field, key in filters.items()],
        'text': (_sentence(question, title, when, rows, model) if for_ai else '') or f'{"Най-много: " if top else ""}{rows[0][0]}, {rows[0][1]}.',
        'rows': [{'name': name, 'value': value, 'width': percent(size, top) if top else 0} for name, value, size in rows],
    }
