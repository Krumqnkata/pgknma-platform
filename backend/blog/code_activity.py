"""„Какво се прави по сайта“ in /developers: the accepted changes and the days of work, read from GitHub.

The repository is public, so nothing secret is asked or kept. The server asks once in half an hour
(run_ai_tasks.py) and the visitors get what it kept: a fault at GitHub leaves the last good answer.
Only accepted changes are shown, because anybody may open a pull request there with any title.
"""

import logging
import re
from collections import Counter
from datetime import UTC, datetime, time, timedelta

import requests
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import site_content
from .ai import config, prompts
from .ai.client import AIError, run_chat
from .models import CodeActivity
from .school_calendar import USER_AGENT

logger = logging.getLogger(__name__)

API = 'https://api.github.com'
CHECK_INTERVAL = timedelta(minutes=30)
REQUEST_TIMEOUT = 15
SHOWN = 6
WEEKS = 53
LANGUAGES = 5
PAGE = 100
MOST_PAGES = 60
MAX_TITLE = 160
MAX_ABOUT = 1200  # of the description, for the one who translates the title
MOST_TRIES = 3  # to translate one title
_CYRILLIC = re.compile('[А-Яа-я]')


# ---------- Reading from GitHub ----------

def _ask(path, **params):
    response = requests.get(
        f'{API}/{path}', params=params, timeout=REQUEST_TIMEOUT,
        headers={'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': USER_AGENT},
    )
    response.raise_for_status()
    return response.json()


def _days(repository, kept):
    """{day: changes}. Of the kept days only the last may have got more since; the others are not asked for again."""
    last = max(kept, default='')
    since = {}
    if last:
        midnight = timezone.make_aware(datetime.combine(datetime.fromisoformat(last), time.min))
        since['since'] = f'{midnight.astimezone(UTC):%Y-%m-%dT%H:%M:%SZ}'
    found = Counter()
    for page in range(1, MOST_PAGES + 1):
        commits = _ask(f'repos/{repository}/commits', per_page=PAGE, page=page, **since)
        found.update(timezone.localdate(parse_datetime(row['commit']['committer']['date'])).isoformat() for row in commits)
        if len(commits) < PAGE:
            break
    return {**{day: count for day, count in kept.items() if day < last}, **{day: count for day, count in found.items() if day >= last}}


def _changes(repository, kept):
    """The last accepted changes, how many there are, and {number: description}. The size of a change is asked for once."""
    found = _ask('search/issues', q=f'repo:{repository} is:pr is:merged -author:app/dependabot', sort='created', order='desc', per_page=30)
    newest = sorted(found['items'], key=lambda item: item['pull_request']['merged_at'], reverse=True)[:SHOWN]
    rows = []
    for item in newest:
        row = kept.get(item['number'])
        if row is None:
            size = _ask(f'repos/{repository}/pulls/{item["number"]}')
            row = {
                'number': item['number'], 'author': (item['user'] or {}).get('login', ''), 'at': item['pull_request']['merged_at'],
                'added': size['additions'], 'removed': size['deletions'], 'files': size['changed_files'],
            }
        title = ' '.join(item['title'].split())[:MAX_TITLE]
        rows.append(row if row.get('title') == title else {**row, 'title': title, 'bulgarian': '', 'tries': 0})
    return rows, found['total_count'], {item['number']: (item.get('body') or '')[:MAX_ABOUT] for item in newest}


def _translate(rows, about):
    """Bulgarian titles for the English ones. Without an answer the page shows the title as it is."""
    site_settings = config.get_site_settings()
    model = config.public_model(site_settings)
    if not site_settings.enable_ai or not config.model_ready(model):
        return
    for row in rows:
        if row['bulgarian'] or row['tries'] >= MOST_TRIES or _CYRILLIC.search(row['title']):
            continue
        try:
            answer = run_chat(
                model=model, max_tokens=300, temperature=0.2,
                messages=[
                    {'role': 'system', 'content': prompts.CODE_TITLE_SYSTEM},
                    {'role': 'user', 'content': f'Заглавие: {row["title"]}\n\nОписание:\n{about.get(row["number"], "")}'},
                ],
            )
        except AIError as exc:
            logger.warning('No Bulgarian title for change %s: %s', row['number'], exc)
            return
        row['tries'] += 1
        title = answer.text.strip().split('\n')[0].strip(' "„“”.')
        if _CYRILLIC.search(title) and len(title) <= MAX_TITLE:
            row['bulgarian'] = title


def _problem(exc):
    status = getattr(getattr(exc, 'response', None), 'status_code', None)
    if status == 404:
        return 'няма публично хранилище с това име'
    if status in (403, 429):
        return 'GitHub ни ограничи за малко'
    return 'GitHub не отговаря' if isinstance(exc, requests.RequestException) else 'отговорът на GitHub е различен от очаквания'


def refresh(*, force=False, now=None):
    """The `code` task of run_ai_tasks.py. Returns a short report."""
    now = now or timezone.now()
    team = site_content.load('team')
    if not team['code_show']:
        return 'изключено от „Разработчици“ в админа.'
    row, _ = CodeActivity.objects.get_or_create(repository=team['code_repository'])
    if not force and row.checked_at and now - row.checked_at < CHECK_INTERVAL:
        return 'прочетено е преди по-малко от половин час.'
    row.checked_at = now
    try:
        days = _days(row.repository, row.data.get('days', {}))
        changes, merged, about = _changes(row.repository, {change['number']: change for change in row.data.get('changes', [])})
        languages = _ask(f'repos/{row.repository}/languages')
    except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
        logger.warning('GitHub: %s: %s', row.repository, exc)
        row.error = _problem(exc)
        row.save(update_fields=('checked_at', 'error'))
        return f'{row.error}.'
    row.data = {'days': days, 'changes': changes, 'merged': merged, 'languages': languages}
    row.read_at, row.error = now, ''
    row.save()
    if team['code_bulgarian']:
        _translate(changes, about)
        row.save(update_fields=('data',))
    return f'промени {sum(days.values())}, приети заявки {merged}.'


# ---------- For the page ----------

def public():
    """What the page shows; nothing when it is switched off or GitHub has not been read yet."""
    team = site_content.load('team')
    row = CodeActivity.objects.filter(pk=team['code_repository'], read_at__isnull=False).first() if team['code_show'] else None
    if row is None:
        return {}
    days, sizes = row.data['days'], row.data['languages']
    today = timezone.localdate()
    first = today - timedelta(days=today.weekday(), weeks=WEEKS - 1)
    total = sum(sizes.values()) or 1
    return {
        'repository': row.repository,
        'commits': sum(days.values()), 'merged': row.data['merged'], 'days_of_work': len(days),
        'from': first.isoformat(),
        'days': [days.get((first + timedelta(days=step)).isoformat(), 0) for step in range((today - first).days + 1)],
        'changes': [
            {
                **{key: change[key] for key in ('number', 'author', 'at', 'added', 'removed', 'files')},
                'title': (team['code_bulgarian'] and change['bulgarian']) or change['title'],
                'translated': bool(team['code_bulgarian'] and change['bulgarian']),
            }
            for change in row.data['changes']
        ],
        'languages': [
            {'name': name, 'share': round(size * 100 / total, 1)}
            for name, size in sorted(sizes.items(), key=lambda pair: -pair[1])[:LANGUAGES]
        ],
    }
