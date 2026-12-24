"""The statistics of the site: what is recorded, the daily sums and the pages in the admin."""

from datetime import datetime, timedelta
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import Permission, User
from django.core.cache import cache
from django.core.management import call_command
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from . import visit_stats, weekly_story
from .admin_statistics import first_week, nice_top
from .ai.client import AIResult
from .models import DailyTotal, PageView, Posts, PrivacyPolicy, SiteAction, SiteSettings, TeamChatMessage, VisitorSalt
from .stats_insights import insights
from .visit_stats import Period, browser_of, device_of, keep_totals, source_of

PHONE = 'Mozilla/5.0 (Linux; Android 15; SM-A546B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Mobile Safari/537.36'
IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.0 Mobile/15E148 Safari/604.1'
LAPTOP = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36 Edg/142.0'
IN_INSTAGRAM = f'{IPHONE} Instagram 400.0'


class RecordingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.post = Posts.objects.create(title='Публикация', hook='h', content='c', published=True, allowed=True)

    def send(self, name, data, agent=PHONE, **extra):
        return self.client.post(reverse(f'analytics-{name}'), data, content_type='application/json', HTTP_USER_AGENT=agent, **extra)

    def view(self, path='/', agent=PHONE, **data):
        response = self.send('page-view', {'path': path, **data}, agent)
        self.assertEqual(response.status_code, 201)
        return response.json()['token']

    def test_a_visit_says_nothing_about_the_person(self):
        self.view(f'/post/{self.post.pk}', entry=True, referrer='https://l.instagram.com/?u=secret')
        view = PageView.objects.get()
        self.assertEqual((view.post, view.source, view.device, view.browser, view.entry), (self.post, 'instagram', 'phone', 'chrome', True))
        self.assertNotIn('user', {field.name for field in PageView._meta.get_fields()})
        for value in vars(view).values():
            self.assertNotIn('127.0.0.1', str(value))
            self.assertNotIn('secret', str(value))
            self.assertNotIn('Android', str(value))

    def test_different_people_are_counted_within_one_day_only(self):
        for agent in (PHONE, PHONE, LAPTOP):
            self.view(agent=agent)
        codes = list(PageView.objects.order_by('pk').values_list('visitor', flat=True))
        self.assertEqual((codes[0], len(set(codes))), (codes[1], 2))
        request = RequestFactory().get('/', HTTP_USER_AGENT=PHONE)
        tomorrow = visit_stats.visitor_code(request, timezone.localdate() + timedelta(days=1))
        self.assertNotEqual(tomorrow, codes[0])
        self.assertEqual(VisitorSalt.objects.count(), 1)  # the secret of today is gone

    def test_reading_time_only_grows_and_needs_the_right_token(self):
        token = self.view(f'/post/{self.post.pk}')
        for seconds, read in ((20, 40), (75, 95), (30, 50)):
            self.assertEqual(self.send('progress', {'token': token, 'seconds': seconds, 'read_percent': read}).status_code, 204)
        view = PageView.objects.get()
        self.assertEqual((view.seconds, view.read_percent), (75, 95))
        self.send('progress', {'token': f'{view.pk}:x:y', 'seconds': 900})
        self.send('progress', {'token': token, 'seconds': 80_000})
        view.refresh_from_db()
        self.assertEqual(view.seconds, visit_stats.LONGEST_SECONDS)

    def test_robots_the_school_screen_and_names_are_not_recorded(self):
        for agent in ('', 'Googlebot/2.1', 'Mozilla/5.0 HeadlessChrome/142'):
            self.assertIsNone(self.view(agent=agent))
        self.assertIsNone(self.view('/tv'))
        self.assertFalse(PageView.objects.exists())
        self.view('/users/ivan_11a')
        self.assertEqual(PageView.objects.get().path, '/users/*')

    def test_actions(self):
        self.send('action', {'kind': 'share', 'post': self.post.pk, 'detail': 'Viber'})
        self.send('action', {'kind': 'share', 'detail': '<script>'})
        self.send('action', {'kind': 'search', 'detail': '  Коледен   БАЛ '})
        self.send('action', {'kind': 'search', 'detail': 'ivan@example.com'})
        self.send('action', {'kind': 'search_empty', 'detail': '0888 123 456'})
        self.send('action', {'kind': 'search', 'detail': 'бот'}, agent='Googlebot/2.1')
        self.assertEqual(self.send('action', {'kind': 'друго'}).status_code, 400)
        self.assertEqual(
            list(SiteAction.objects.order_by('pk').values_list('kind', 'detail', 'post')),
            [('share', 'viber', self.post.pk), ('share', 'other', None), ('search', 'коледен бал', None), ('search', '', None), ('search_empty', '', None)],
        )

    def test_where_from_and_with_what(self):
        for referrer, campaign, agent, expected in (
            ('https://www.google.com/', '', PHONE, 'google'), ('https://gemini.google.com/app', '', PHONE, 'ai'),
            ('', '', IN_INSTAGRAM, 'instagram'), ('', 'tiktok_bio', PHONE, 'tiktok'), ('https://nmg.bg/x?y=1', '', PHONE, 'nmg.bg'),
            ('https://pgknma.space/news', '', PHONE, 'direct'), ('https://www.pgknma.com/', '', PHONE, 'school'),
            ('https://notgoogle.com/', '', PHONE, 'notgoogle.com'), ('javascript:alert(1)', '', PHONE, 'direct'), ('', '', '', 'direct'),
        ):
            self.assertEqual(source_of(referrer, campaign, agent, 'pgknma.space'), expected, referrer)
        self.assertEqual([device_of(agent) for agent in (PHONE, IPHONE, LAPTOP, 'iPad')], ['phone', 'phone', 'computer', 'tablet'])
        self.assertEqual([browser_of(agent) for agent in (PHONE, IPHONE, LAPTOP, IN_INSTAGRAM)], ['chrome', 'safari', 'edge', 'app'])


class SumsTests(TestCase):
    def setUp(self):
        self.now = timezone.make_aware(datetime(2026, 12, 21, 9, 0))  # a Monday
        self.post = Posts.objects.create(title='Най-четената', hook='h', content='c', published=True, allowed=True)

    def visit(self, days, hour=20, **fields):
        view = PageView.objects.create(**{'path': '/', 'visitor': 'a', 'entry': True, 'source': 'instagram', 'device': 'phone', 'browser': 'chrome', **fields})
        moment = timezone.make_aware(datetime.combine(timezone.localdate(self.now) - timedelta(days=days), datetime.min.time())) + timedelta(hours=hour)
        PageView.objects.filter(pk=view.pk).update(created_at=moment)

    def last_week(self):
        for days in range(1, 8):
            for person in range(6):
                self.visit(days, visitor=str(person), post=self.post, path='/post/1', seconds=60, read_percent=100 if person < 3 else 30)

    def test_sums_stay_after_the_visits_are_deleted(self):
        self.last_week()
        self.visit(5, path='/users/ivan')  # recorded before the names were left out
        first, last = timezone.localdate(self.now) - timedelta(days=7), timezone.localdate(self.now) - timedelta(days=1)
        self.assertEqual(keep_totals(self.now), 7)
        self.assertEqual(keep_totals(self.now), 0)
        before = Period(first, last, self.now)
        PageView.objects.all().delete()
        after = Period(first, last, self.now)
        for period in (before, after):
            self.assertEqual(period['views'], 43)
            self.assertEqual((period.visitors_a_day, period.average_seconds, period.finished_percent), (6, 60, 50))
            self.assertEqual(period.posts('post_views'), {self.post.pk: 42})
            self.assertEqual(period.split('source'), [('instagram', 43)])
            self.assertEqual(period.by_hour[0, 20], 6)
        self.assertFalse(DailyTotal.objects.filter(key__contains='ivan').exists())

    def test_today_is_counted_live_and_yesterday_waits_for_late_reports(self):
        self.visit(0, hour=1)
        self.visit(1, hour=23)
        night = timezone.make_aware(datetime(2026, 12, 21, 1, 30))
        self.assertEqual(keep_totals(night), 0)
        today = timezone.localdate(self.now)
        with patch('blog.visit_stats.timezone.now', return_value=night):
            self.assertEqual(Period(today - timedelta(days=1), today, night)['views'], 2)
        self.assertEqual(keep_totals(self.now), 1)
        self.assertEqual(Period(today - timedelta(days=1), today, self.now)['views'], 2)

    def test_the_daily_cleanup_sums_before_it_deletes(self):
        self.now = timezone.now()
        self.visit(100)
        VisitorSalt.objects.create(day=timezone.localdate() - timedelta(days=1), value='x')
        call_command('cleanup_personal_data', verbosity=0)
        self.assertFalse(PageView.objects.exists() or VisitorSalt.objects.exists())
        self.assertEqual(DailyTotal.objects.get(metric='views', value=1).day, timezone.localdate() - timedelta(days=100))

    def test_conclusions_need_enough_visits(self):
        today = timezone.localdate(self.now)
        self.visit(1)
        keep_totals(self.now)
        self.assertEqual(insights(Period(today - timedelta(days=7), today, self.now)), [])

    def test_the_story_comes_once_on_monday_with_true_numbers(self):
        self.last_week()
        SiteSettings.objects.get_or_create(pk=1)
        with patch.object(weekly_story, 'advice', return_value='Публикувайте вечер.'):
            self.assertIsNone(weekly_story.weekly_story(self.now - timedelta(hours=2)))
            self.assertIsNone(weekly_story.weekly_story(self.now + timedelta(days=1)))
            weekly_story.weekly_story(self.now)
            weekly_story.weekly_story(self.now + timedelta(hours=1))
        text = TeamChatMessage.objects.get().text
        for part in ('14.12 – 20.12.2026', '42 отваряния', '„Най-четената“ (42)', 'Дочетени до края: 50%', 'Instagram 100%', 'Публикувайте вечер.'):
            self.assertIn(part, text)

        SiteSettings.objects.update(team_chat_notify_weekly_stats=False)
        TeamChatMessage.objects.all().delete()
        weekly_story.weekly_story(self.now)
        self.assertFalse(TeamChatMessage.objects.exists())

    def test_an_invented_number_from_the_ai_is_thrown_away(self):
        SiteSettings.objects.update_or_create(pk=1, defaults={'enable_ai': True})
        with patch.object(weekly_story.config, 'model_ready', return_value=True), patch.object(weekly_story, 'run_chat') as run_chat:
            for answer, expected in (('Имате 42 отваряния, браво.', 'Имате 42 отваряния, браво.'), ('Пуснете 5 видеа.', ''), ('а' * 900, '')):
                run_chat.return_value = AIResult(text=answer, model='x')
                self.assertEqual(weekly_story.advice(['42 отваряния на страници']), expected)


class PolicyTests(TestCase):
    """The policy that describes the statistics is published by a migration."""

    migration = import_module('blog.migrations.0098_publish_privacy_policy')

    def test_it_continues_only_the_text_it_was_written_for(self):
        self.migration.publish(apps, None)
        self.assertFalse(PrivacyPolicy.objects.exists())  # a new site has no policy yet
        PrivacyPolicy.objects.create(content='Старият текст  \r\n')
        self.migration.publish(apps, None)
        self.assertEqual(PrivacyPolicy.objects.count(), 1)  # somebody has changed it in the admin

        with patch.object(self.migration, 'PREVIOUS', self.migration.fingerprint('Старият текст')):
            with patch.object(self.migration, 'FILE', Path('missing.md')), self.assertRaises(FileNotFoundError):
                self.migration.publish(apps, None)
            self.migration.publish(apps, None)
            self.migration.publish(apps, None)
        self.assertEqual(PrivacyPolicy.objects.count(), 2)
        self.assertIn('Статистика на посещенията', PrivacyPolicy.objects.order_by('-date').first().content)

    def test_the_text_goes_to_the_server_with_the_code(self):
        workflow = Path(self.migration.FILE).parents[2] / '.github' / 'workflows' / 'ci.yml'
        if workflow.exists():
            self.assertRegex(workflow.read_text(encoding='utf-8'), r'git archive HEAD:backend [^\n]*\blegal\b')


class StatisticsPageTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('stats-admin', 'stats@example.com', 'x'))
        self.url = reverse('admin:blog_pageview_changelist')
        self.post = Posts.objects.create(title='<b>Публикация</b>', hook='h', content='c', published=True, allowed=True)
        for index in range(30):
            PageView.objects.create(
                path=f'/post/{self.post.pk}', post=self.post, visitor=str(index), entry=True, source='nmg.bg', device='phone',
                browser='chrome', seconds=90, read_percent=100 if index < 12 else 60,
            )
        SiteAction.objects.create(kind='search_empty', detail='<i>стипендии</i>')
        SiteAction.objects.create(kind='search_empty', detail='<i>стипендии</i>')

    def test_the_page_shows_analysis_and_no_rows(self):
        for days in (7, 30, 90, 365, 'x'):
            page = self.client.get(self.url, {'days': days})
            self.assertEqual(page.status_code, 200)
        for text in ('Какво казват числата', 'Откъде идват', 'nmg.bg', '40%', '1 мин 30 сек', 'Кога са в сайта', '&lt;i&gt;стипендии&lt;/i&gt;'):
            self.assertContains(page, text)
        for text in ('result_list', '<b>Публикация</b>', '<i>стипендии</i>'):
            self.assertNotContains(page, text)

    def test_the_analysis_of_one_post(self):
        page = self.client.get(reverse('admin:blog_pageview_post', args=(self.post.pk,)))
        self.assertContains(page, 'Докъде четат')
        self.assertContains(page, '<b>40%</b>')
        self.assertContains(page, '<strong>30</strong>')
        self.assertRedirects(
            self.client.get(reverse('admin:blog_posts_open_statistics', args=(self.post.pk,))), reverse('admin:blog_pageview_post', args=(self.post.pk,)),
        )
        self.assertEqual(self.client.get(reverse('admin:blog_pageview_post', args=(999999,))).status_code, 404)

    def test_an_empty_site_and_one_visit_do_not_break_it(self):
        PageView.objects.all().delete()
        self.assertContains(self.client.get(self.url), 'Още няма посещения за този период.')
        self.assertEqual(self.client.get(reverse('admin:blog_pageview_post', args=(self.post.pk,))).status_code, 200)

    def test_who_may_see_it(self):
        self.assertEqual(self.client.get(reverse('admin:blog_pageview_now')).json(), {'now': 30})
        reader = User.objects.create_user('stats-reader', password='x', is_staff=True)
        self.client.force_login(reader)
        pages = (self.url, reverse('admin:blog_pageview_now'), reverse('admin:blog_pageview_post', args=(self.post.pk,)))
        for page in pages:
            self.assertEqual(self.client.get(page).status_code, 403)
        reader.user_permissions.add(Permission.objects.get(codename='view_pageview'))
        for page in pages:
            self.assertEqual(self.client.get(page).status_code, 200)

    def test_first_week_against_the_usual(self):
        today, start = timezone.localdate(), timezone.now() - timedelta(days=20)
        DailyTotal.objects.create(day=today - timedelta(days=40), metric='views', value=1)
        for index, views in enumerate((10, 20, 20, 30, 40)):
            post = Posts.objects.create(title=str(index), hook='h', content='c', published=True, allowed=True, published_at=start)
            DailyTotal.objects.create(day=timezone.localdate(start), metric='post_views', object_id=post.pk, value=views)
        self.assertEqual(first_week(post, today), 2.0)

    def test_the_axis_ends_with_a_round_number(self):
        for value, top in ((0, 4), (3, 4), (7, 8), (95, 100), (281, 320), (1300, 1600)):
            self.assertEqual(nice_top(value), top)
