"""The accepted changes and the days of work in /developers, read from GitHub."""

from datetime import datetime, timedelta
from io import StringIO
from unittest.mock import patch

import requests
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from . import code_activity, site_content, system_status
from .ai.client import AIQuotaExceeded, AIResult
from .models import CodeActivity, SiteContent, SiteSettings

REPOSITORY = 'Krumqnkata/pgknma-platform'


def commit(moment):
    return {'commit': {'committer': {'date': moment}}}


def change(number, title, merged_at, author='Krumqnkata'):
    return {
        'number': number, 'title': title, 'body': f'Какво прави {number}', 'user': {'login': author} if author else None,
        'pull_request': {'merged_at': merged_at},
    }


class GitHub:
    """Answers like GitHub and remembers what it was asked for."""

    def __init__(self, commits=(), changes=(), languages=None):
        self.commits, self.changes, self.languages, self.asked = list(commits), list(changes), languages or {'Python': 300, 'CSS': 100}, []

    def __call__(self, path, **params):
        self.asked.append((path, params))
        if path == 'search/issues':
            return {'total_count': 20, 'items': self.changes}
        if path.endswith('/languages'):
            return self.languages
        if path.endswith('/commits'):
            start = (params['page'] - 1) * params['per_page']
            return self.commits[start:start + params['per_page']]
        return {'additions': 5, 'deletions': 2, 'changed_files': 1}

    def paths(self):
        return [path.removeprefix(f'repos/{REPOSITORY}/') for path, _ in self.asked]


class CodeActivityTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        SiteSettings.objects.update_or_create(pk=1, defaults={'enable_ai': False})

    def read(self, github, **options):
        with patch.object(code_activity, '_ask', github):
            return code_activity.refresh(now=self.now, **options)

    def team(self, **changes):
        SiteContent.objects.update_or_create(name='team', defaults={'changes': changes})

    def test_days_are_counted_in_the_time_of_the_school_from_all_pages(self):
        github = GitHub(commits=[commit('2026-12-24T22:30:00Z')] * 100 + [commit('2026-12-24T10:00:00Z')])
        self.assertEqual(self.read(github), 'промени 101, приети заявки 20.')
        self.assertEqual(CodeActivity.objects.get().data['days'], {'2026-12-25': 100, '2026-12-24': 1})
        self.assertEqual(github.paths().count('commits'), 2)

    def test_the_next_reading_asks_only_for_what_is_new(self):
        self.read(GitHub(commits=[commit('2026-12-24T10:00:00Z'), commit('2026-12-23T10:00:00Z')], changes=[change(7, 'Едно', '2026-12-24T10:00:00Z')]))
        self.assertEqual(self.read(GitHub()), 'прочетено е преди по-малко от половин час.')
        self.now += timedelta(hours=1)
        github = GitHub(commits=[commit('2026-12-24T10:00:00Z')] * 3, changes=[change(8, 'Две', '2026-12-24T12:00:00Z'), change(7, 'Едно', '2026-12-24T10:00:00Z')])
        self.read(github)
        self.assertEqual(github.asked[0][1]['since'], '2026-12-23T22:00:00Z')  # midnight in Sofia
        self.assertEqual(github.paths(), ['commits', 'search/issues', 'pulls/8', 'languages'])
        self.assertEqual(CodeActivity.objects.get().data['days'], {'2026-12-23': 1, '2026-12-24': 3})

    def test_changes_are_ordered_by_the_day_they_were_accepted(self):
        opened = [change(number, f'Промяна {number}', f'2026-12-{day:02}T10:00:00Z') for number, day in ((30, 11), (29, 20), (28, 12), (27, 13), (26, 14), (25, 15), (24, 16))]
        self.read(GitHub(changes=[*opened, change(1, 'Без автор', '2026-12-22T10:00:00Z', author='')]))
        shown = code_activity.public()['changes']
        self.assertEqual([row['number'] for row in shown], [1, 29, 24, 25, 26, 27])
        self.assertEqual(shown[0]['author'], '')
        self.assertEqual({key: shown[1][key] for key in ('added', 'removed', 'files', 'translated')}, {'added': 5, 'removed': 2, 'files': 1, 'translated': False})

    def test_only_accepted_changes_by_people_are_asked_for(self):
        github = GitHub()
        self.read(github)
        asked = dict(github.asked)['search/issues']['q']
        self.assertIn('is:merged', asked)
        self.assertIn('-author:app/dependabot', asked)

    def test_the_page_gets_a_year_from_a_monday(self):
        today = timezone.localdate()
        self.read(GitHub(commits=[commit(timezone.make_aware(datetime(today.year, today.month, today.day, 12)).isoformat())], languages={'Python': 600, 'CSS': 300, 'HTML': 100}))
        shown = code_activity.public()
        first = datetime.fromisoformat(shown['from']).date()
        self.assertEqual(first.weekday(), 0)
        self.assertEqual(first + timedelta(days=len(shown['days']) - 1), today)
        self.assertGreater(len(shown['days']), 52 * 7)
        self.assertEqual((shown['days'][-1], sum(shown['days']), shown['commits'], shown['days_of_work']), (1, 1, 1, 1))
        self.assertEqual(shown['languages'], [{'name': 'Python', 'share': 60.0}, {'name': 'CSS', 'share': 30.0}, {'name': 'HTML', 'share': 10.0}])

    def test_a_fault_at_github_leaves_the_last_good_answer(self):
        self.read(GitHub(commits=[commit('2026-12-24T10:00:00Z')]))
        good, first_reading = code_activity.public(), self.now
        for status, words in ((404, 'няма публично хранилище с това име.'), (403, 'GitHub ни ограничи за малко.'), (502, 'GitHub не отговаря.')):
            answer = requests.Response()
            answer.status_code = status
            with self.subTest(status=status), patch.object(code_activity, '_ask', side_effect=requests.HTTPError(response=answer)), self.assertLogs(code_activity.logger, 'WARNING'):
                self.assertEqual(code_activity.refresh(now=self.now, force=True), words)
        with patch.object(code_activity, '_ask', return_value={'message': 'нещо друго'}), self.assertLogs(code_activity.logger, 'WARNING'):
            self.assertIn('различен', code_activity.refresh(now=self.now, force=True))
        self.assertEqual(code_activity.public(), good)
        self.assertEqual(CodeActivity.objects.get().read_at, first_reading)

    def test_the_real_request_carries_no_key(self):
        answer = requests.Response()
        answer.status_code, answer._content = 200, b'{"Python": 1}'
        with patch.object(code_activity.requests, 'get', return_value=answer) as asked:
            self.assertEqual(code_activity._ask('repos/a/b/languages', page=1), {'Python': 1})
        self.assertEqual(asked.call_args.args, ('https://api.github.com/repos/a/b/languages',))
        self.assertNotIn('Authorization', asked.call_args.kwargs['headers'])
        self.assertEqual(asked.call_args.kwargs['timeout'], code_activity.REQUEST_TIMEOUT)

    # ---------- titles in Bulgarian ----------

    def translate(self, titles, answers, **options):
        github = GitHub(changes=[change(number, title, f'2026-12-{number:02}T10:00:00Z') for number, title in enumerate(titles, 1)])
        with (
            patch.object(code_activity.config, 'model_ready', return_value=True),
            patch.object(code_activity, 'run_chat', side_effect=[answer if isinstance(answer, Exception) else AIResult(answer, 'модел') for answer in answers]) as asked,
        ):
            SiteSettings.objects.filter(pk=1).update(enable_ai=True)
            self.read(github, force=True, **options)
        return {row['number']: row['title'] for row in code_activity.public()['changes']}, asked

    def test_english_titles_are_translated_once(self):
        shown, asked = self.translate(['Add videos', 'По-ясен админ'], ['„Добавихме видеа.“\nОще нещо'])
        self.assertEqual(shown, {1: 'Добавихме видеа', 2: 'По-ясен админ'})
        self.assertIn('Какво прави 1', asked.call_args.kwargs['messages'][1]['content'])
        self.assertTrue(code_activity.public()['changes'][1]['translated'])
        shown, asked = self.translate(['Add videos', 'По-ясен админ'], [])
        self.assertEqual((shown[1], asked.call_count), ('Добавихме видеа', 0))

    def test_a_new_title_is_translated_again(self):
        self.translate(['Add videos'], ['Добавихме видеа'])
        shown, _ = self.translate(['Add films'], ['Добавихме филми'])
        self.assertEqual(shown, {1: 'Добавихме филми'})

    def test_a_bad_translation_is_not_shown_and_not_asked_for_forever(self):
        for _ in range(code_activity.MOST_TRIES):
            shown, asked = self.translate(['Add videos'], ['I cannot help with that'])
            self.assertEqual((shown, asked.call_count), ({1: 'Add videos'}, 1))
        _, asked = self.translate(['Add videos'], [])
        self.assertEqual(asked.call_count, 0)

    def test_without_the_ai_the_titles_stay_as_they_are(self):
        with self.assertLogs(code_activity.logger, 'WARNING'):
            shown, _ = self.translate(['Add videos', 'Add films'], [AIQuotaExceeded('край')])
        self.assertEqual(shown, {1: 'Add videos', 2: 'Add films'})

    def test_translations_can_be_switched_off(self):
        self.translate(['Add videos'], ['Добавихме видеа'])
        self.team(code_bulgarian=False)
        self.assertEqual([(row['title'], row['translated']) for row in code_activity.public()['changes']], [('Add videos', False)])

    # ---------- the switch, the address and the screen ----------

    def test_nothing_is_read_or_shown_when_it_is_off(self):
        self.read(GitHub())
        self.team(code_show=False)
        github = GitHub()
        self.assertIn('изключено', self.read(github, force=True))
        self.assertEqual((github.asked, code_activity.public()), ([], {}))

    def test_the_address_is_open_and_empty_before_the_first_reading(self):
        self.assertEqual(self.client.get('/api/code-activity/').json(), {})
        self.read(GitHub(commits=[commit('2026-12-24T10:00:00Z')]))
        self.assertEqual(self.client.get('/api/code-activity/').json()['repository'], REPOSITORY)

    def test_the_whole_address_of_the_repository_is_accepted(self):
        team = site_content.load('team')
        for typed in (REPOSITORY, f'https://github.com/{REPOSITORY}', f'https://github.com/{REPOSITORY}.git', f'github.com/{REPOSITORY}/'):
            with self.subTest(typed=typed):
                cleaned, errors = site_content.clean_document('team', {**team, 'code_repository': typed})
                self.assertEqual((cleaned['code_repository'], errors), (REPOSITORY, {}))
        for typed in ('pgknma-platform', 'https://pgknma.space/news', 'a/b/c', 'a/..', 'Крум/сайт'):
            with self.subTest(typed=typed):
                self.assertIn('code_repository', site_content.clean_document('team', {**team, 'code_repository': typed})[1])

    def test_the_regular_job_reads_it(self):
        out = StringIO()
        with patch.object(code_activity, '_ask', GitHub()):
            call_command('run_ai_tasks', only='code', stdout=out)
        self.assertIn('code: промени 0, приети заявки 20.', out.getvalue())

    def test_the_state_of_the_system_warns_after_a_whole_day(self):
        def state():
            return system_status.code_from_github(None, self.now)
        self.assertEqual(state()['tone'], system_status.INFO)
        self.read(GitHub())
        self.assertEqual(state()['tone'], system_status.OK)
        CodeActivity.objects.update(error='GitHub не отговаря')
        self.assertEqual(state()['tone'], system_status.OK)
        self.now += timedelta(days=2)
        self.assertEqual(state()['tone'], system_status.WARN)
        self.assertIn('GitHub не отговаря', state()['text'])
        self.team(code_show=False)
        self.assertEqual(state()['tone'], system_status.INFO)
