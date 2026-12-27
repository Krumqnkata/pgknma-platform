"""Places, systems, filters, journeys, health, alerts, questions in words and the monthly report."""

import json
from datetime import date, datetime, timedelta
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import Permission, User
from django.core.cache import cache
from django.db.models import Max
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import policy_publishing, stats_questions
from .ai.client import AIResult, AIUnavailable
from .models import DailyTotal, PageView, Posts, PrivacyPolicy, SiteAction, SiteSettings, TeamChatMessage, TermsOfService
from .site_alerts import site_alerts
from .stats_health import health
from .stats_journeys import funnels, journey
from .stats_map import dots
from .stats_report import month_days
from .test_visit_stats import IPHONE, LAPTOP, PHONE
from .visit_places import system_of
from .visit_stats import Period, keep_totals

PAGES = ('changelist', 'now', 'live', 'journeys', 'health', 'ask', 'report')


def views(count, *, days_ago=0, same_person=False, **data):
    """`count` opened pages, each by another person."""
    moment = timezone.now() - timedelta(days=days_ago)
    start, last = PageView.objects.count(), PageView.objects.aggregate(last=Max('pk'))['last'] or 0
    PageView.objects.bulk_create([
        PageView(**{'path': '/', 'visitor': f'v{start + (0 if same_person else index):015}', 'device': 'phone', 'browser': 'chrome', **data}) for index in range(count)
    ])
    PageView.objects.filter(pk__gt=last).update(created_at=moment)  # MySQL does not say the numbers of the new ones


class RecordingTests(TestCase):
    def setUp(self):
        cache.clear()

    def send(self, name, data, **extra):
        return self.client.post(reverse(f'analytics-{name}'), data, content_type='application/json', **{'HTTP_USER_AGENT': PHONE, **extra})

    def view(self, **data):
        extra = {key: data.pop(key) for key in list(data) if key.isupper() or key == 'HTTP_USER_AGENT'}
        self.token = self.send('page-view', {'path': '/', **data}, **extra).json()['token']
        return PageView.objects.latest('pk')

    def test_the_place_and_the_operator_without_the_address(self):
        with patch('blog.visit_places.lookup_network_operator', return_value=('Vivacom Bulgaria EAD', 8866)):
            view = self.view(HTTP_CF_IPCOUNTRY='BG', HTTP_CF_IPCITY='Stara Zagora', REMOTE_ADDR='203.0.113.77')
        self.assertEqual((view.country, view.city, view.operator, view.system), ('BG', 'Stara Zagora', 'Vivacom', 'android'))
        self.assertFalse([value for value in vars(view).values() if '203.0.113' in str(value)])
        view = self.view(HTTP_CF_IPCOUNTRY='XX', HTTP_CF_IPCITY='<b>x</b>')
        self.assertEqual((view.country, view.city, view.operator), ('', '', ''))

    def test_names_with_other_letters(self):
        view = self.view(HTTP_CF_IPCITY='Köln'.encode().decode('latin-1'))
        self.assertEqual(view.city, 'Köln')

    def test_systems(self):
        found = [system_of(agent) for agent in (PHONE, IPHONE, LAPTOP, 'Mozilla/5.0 (X11; CrOS x86_64)', 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15)', 'x')]
        self.assertEqual(found, ['android', 'ios', 'windows', 'chromeos', 'macos', 'other'])

    def test_the_page_before_it_has_no_names(self):
        self.assertEqual(self.view(path='/news', previous='/weekly-poll').previous, '/weekly-poll')
        self.assertEqual(self.view(path='/news', previous='https://example.com/a').previous, '')
        self.assertNotIn('ivan', self.view(path='/news', previous='/users/ivan').previous)

    def test_progress_of_a_form_and_the_first_load(self):
        view = self.view(path='/weekly-poll')
        for stage, load in ((1, 1800), (2, 9000), (0, None)):
            self.assertEqual(self.send('progress', {'token': self.token, 'seconds': 5, 'stage': stage, 'load_ms': load}).status_code, 204)
        view.refresh_from_db()
        self.assertEqual((view.stage, view.load_ms), (2, 1800))

    def test_problems_keep_only_addresses_of_the_site(self):
        for kind, detail in (('not_found', '/stara?name=ivan'), ('broken', 'https://example.com/a.jpg'), ('error', 'TypeError:  x is\nundefined')):
            self.send('action', {'kind': kind, 'detail': detail})
        self.assertEqual(list(SiteAction.objects.order_by('pk').values_list('kind', 'detail')), [('not_found', '/stara'), ('broken', ''), ('error', 'TypeError: x is undefined')])


class GroupTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('boss', 'b@example.com', 'x'))
        self.today = timezone.localdate()

    def page(self, name='changelist', **params):
        return self.client.get(reverse(f'admin:blog_pageview_{name}'), params)

    def test_one_person_who_comes_every_day_stays_hidden(self):
        for days_ago in range(1, 11):
            views(1, days_ago=days_ago, city='Radnevo')
        views(6, days_ago=2, city='Stara Zagora')
        keep_totals()
        for filters in (None, {'device': 'phone'}):  # from the sums and from the visits themselves
            period = Period(self.today - timedelta(days=29), self.today, filters=filters)
            self.assertEqual(period.groups('city'), [('Stara Zagora', 6), ('', 10)])
        page = self.page()
        self.assertContains(page, 'Стара Загора')
        self.assertNotContains(page, 'Раднево')
        self.assertContains(self.page(city='Radnevo'), 'Твърде малко хора')
        self.assertNotIn('Radnevo', self.page('live').content.decode())

    def test_a_filter_counts_only_these_people(self):
        views(6, city='Stara Zagora', system='android', entry=True, source='instagram')
        views(7, city='Sofia', system='ios')
        views(1, same_person=True, visitor='v000000000000000', city='Stara Zagora', path='/news')
        self.assertEqual(Period(self.today, self.today, filters={'city': 'Sofia'})['views'], 7)
        # A source chooses the whole visits of these people, not only their first page.
        self.assertEqual(Period(self.today, self.today, filters={'source': 'instagram'})['views'], 7)
        page = self.page(city='Stara Zagora', system='android', days='365')
        self.assertContains(page, 'Махни филтъра', count=2)
        self.assertEqual(page.context['days'], 30)  # the visits themselves are not there for a year

    def test_the_map(self):
        found = {dot['key']: dot for dot in dots([('Stara Zagora', 100), ('Kazanlak', 5), ('Berlin', 50)])}
        self.assertEqual(set(found), {'Stara Zagora', 'Kazanlak'})
        self.assertGreater(found['Stara Zagora']['r'], found['Kazanlak']['r'])
        self.assertTrue(0 < found['Stara Zagora']['x'] < 1000 and 0 < found['Stara Zagora']['y'] < 660)

    def test_every_page_needs_the_right_and_opens_empty(self):
        for name in PAGES:
            self.assertEqual(self.page(name).status_code, 200, name)
        helper = User.objects.create_user('helper', password='x', is_staff=True)
        self.client.force_login(helper)
        for name in PAGES:
            self.assertEqual(self.page(name).status_code, 403, name)
        helper.user_permissions.add(Permission.objects.get(codename='view_pageview'))
        self.assertEqual(self.page('live').status_code, 200)

    def test_live(self):
        views(5, days_ago=2, city='Stara Zagora')  # yesterday is not summed in the first hours after midnight
        keep_totals()
        views(2, city='Stara Zagora', path='/news')
        views(1, city='Radnevo', path='/faq')
        state = self.page('now').json()
        self.assertEqual((state['now'], state['cities'], state['minutes'][-1]), (3, ['Stara Zagora'], 3))
        self.assertEqual(state['pages'][0]['value'], 2)

    def test_where_people_go_and_what_they_finish(self):
        views(4, path='/weekly-poll', stage=0, previous='/')
        views(3, path='/weekly-poll', stage=1, entry=True, source='instagram')
        views(3, path='/weekly-poll', stage=2)
        views(5, path='/news', previous='/weekly-poll')
        poll = funnels(7)[0]
        self.assertEqual([(step['value'], step['percent']) for step in poll['steps']], [('10', 100), ('6', 60), ('3', 30)])
        self.assertEqual(poll['lost'], 50)
        path = journey('/weekly-poll', 7)
        self.assertEqual((path['after'][0]['value'], path['left'], path['known']), ('5', 50, 7))
        self.assertContains(self.page('journeys', page='/weekly-poll'), 'Седмична анкета')

    def test_health(self):
        views(8, load_ms=1200, system='ios')
        views(4, load_ms=5000, system='android', path='/gallery')
        SiteAction.objects.create(kind='error', detail='<script>alert(1)</script>')
        found = health(7)
        self.assertEqual((found['speed'], found['tone'], found['fast']), ('5,0 сек', 'bad', 67))
        self.assertEqual([row['name'] for row in found['systems']], ['iPhone (iOS)'])  # four phones are too few to judge
        self.assertContains(self.page('health'), '&lt;script&gt;alert(1)')


class AlertTests(TestCase):
    def test_a_popular_post_is_announced_once(self):
        post = Posts.objects.create(title='Златни медали', hook='h', content='c', published=True, allowed=True)
        DailyTotal.objects.create(day=timezone.localdate() - timedelta(days=1), metric='post_views', object_id=post.pk, value=12)
        views(20, post=post, path=f'/post/{post.pk}')
        site_alerts()
        self.assertFalse(TeamChatMessage.objects.exists())
        views(15, post=post, path=f'/post/{post.pk}')
        site_alerts()
        site_alerts(timezone.now() + timedelta(minutes=5))
        self.assertIn('„Златни медали“. 35 души', TeamChatMessage.objects.get().text)

    def test_one_person_who_refreshes_is_not_a_crowd(self):
        post = Posts.objects.create(title='Пост', hook='h', content='c', published=True, allowed=True)
        views(60, same_person=True, post=post)
        site_alerts()
        self.assertFalse(TeamChatMessage.objects.exists())

    def test_problems_without_the_words_from_the_browser(self):
        SiteAction.objects.bulk_create(SiteAction(kind='error', detail='Влез в evil.example') for _ in range(15))
        SiteSettings.objects.update_or_create(pk=1, defaults={'team_chat_notify_site_alerts': False})
        site_alerts()
        self.assertFalse(TeamChatMessage.objects.exists())
        SiteSettings.objects.filter(pk=1).update(team_chat_notify_site_alerts=True)
        site_alerts()
        site_alerts()
        text = TeamChatMessage.objects.get().text
        self.assertIn('15 пъти', text)
        self.assertNotIn('evil', text)


class QuestionTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('boss', 'b@example.com', 'x'))
        SiteSettings.objects.update_or_create(pk=1, defaults={'enable_ai': True})
        views(6, city='Stara Zagora', entry=True, source='instagram')
        views(6, city='Sofia', entry=True, source='google')
        views(1, city='Radnevo')

    def ask(self, *answers, question='Откъде идват хората?', ready=True):
        said = [AIResult(text=item if isinstance(item, str) else json.dumps(item), model='m') for item in answers]
        with patch.object(stats_questions, 'run_chat', side_effect=said) as chat, patch.object(stats_questions.config, 'model_ready', return_value=ready):
            page = self.client.post(reverse('admin:blog_pageview_ask'), {'question': question})
        self.chat = chat
        return page

    def test_the_numbers_come_from_the_site(self):
        page = self.ask({'what': 'source', 'filters': {'city': 'Стара Загора'}}, 'Всички 6 са от Instagram.')
        self.assertEqual(page.context['answer']['text'], 'Всички 6 са от Instagram.')
        self.assertEqual([(row['name'], row['value']) for row in page.context['answer']['rows']], [('Instagram', '6 (100%)')])
        self.assertContains(page, 'Град: Стара Загора')

    def test_an_invented_number_is_replaced(self):
        page = self.ask({'what': 'city'}, 'Дойдоха 250 души от София.')
        self.assertNotIn('250', page.context['answer']['text'])
        self.assertTrue(page.context['answer']['text'].startswith('Най-много: '))

    def test_small_groups_never_reach_the_ai_and_are_refused(self):
        page = self.ask({'what': 'source', 'filters': {'city': 'Radnevo'}})
        self.assertContains(page, 'няма достатъчно посещения')
        self.assertNotIn('Radnevo', str(self.chat.call_args_list))

    def test_what_people_searched_for_stays_here(self):
        SiteAction.objects.create(kind='search', detail='Иван Петров')
        page = self.ask({'what': 'searches'})
        self.assertContains(page, 'Иван Петров')
        self.assertEqual(self.chat.call_count, 1)

    def test_other_questions_nonsense_and_no_ai(self):
        self.assertContains(self.ask({'what': 'none'}), 'Това не е въпрос за посещенията')
        self.assertContains(self.ask('здравей'), 'Не разбрах въпроса')
        self.assertContains(self.ask(ready=False), 'изключен')
        with patch.object(stats_questions, 'run_chat', side_effect=AIUnavailable('Няма връзка.')), patch.object(stats_questions.config, 'model_ready', return_value=True):
            self.assertContains(self.client.post(reverse('admin:blog_pageview_ask'), {'question': 'Колко хора?'}), 'ИИ не отговори')

    def test_only_small_groups_say_so_plainly(self):
        PageView.objects.all().delete()
        views(2, system='ios')
        for what in ('system', 'device'):
            PageView.objects.update(device='tablet')
            self.assertContains(self.ask({'what': what}), 'всички групи са под 5 души')
        views(6, system='android')
        rows = [row['name'] for row in self.ask({'what': 'device'}, 'Повечето са на телефон.').context['answer']['rows']]
        self.assertEqual(rows, ['Телефон', 'Други', 'Система: Android', 'Други'])

    def test_every_answer_can_be_counted(self):
        for what in stats_questions.ANSWERS:
            page = self.ask({'what': what, 'from': 'безсмислица', 'to': '2199-01-01'}, 'Добре.')
            self.assertTrue(page.context['answer'] or page.context['problem'], what)


class ReportTests(TestCase):
    def test_the_same_days_of_the_month_before(self):
        with patch('blog.stats_report.timezone.localdate', return_value=date(2027, 3, 30)):
            self.assertEqual(month_days(date(2027, 3, 1)), (date(2027, 3, 1), date(2027, 3, 30), date(2027, 2, 1), date(2027, 2, 28)))
            self.assertEqual(month_days(date(2027, 2, 1))[1:], (date(2027, 2, 28), date(2027, 1, 1), date(2027, 1, 31)))

    def test_the_sheet(self):
        self.client.force_login(User.objects.create_superuser('boss', 'b@example.com', 'x'))
        Posts.objects.create(title='Новина', hook='h', content='c', published=True, allowed=True)
        SiteAction.objects.create(kind='search_empty', detail='Тайна дума')
        SiteAction.objects.create(kind='search_empty', detail='Тайна дума')
        views(25)
        page = self.client.get(reverse('admin:blog_pageview_report'))
        self.assertContains(page, 'Запази като PDF')
        self.assertContains(page, 'публикации')
        self.assertNotContains(page, 'Тайна дума')
        self.assertEqual(self.client.get(reverse('admin:blog_pageview_report'), {'month': 'x'}).status_code, 200)
        self.assertIsInstance(page.context['first'], date)
        self.assertNotIsInstance(page.context['first'], datetime)


class PolicyTests(TestCase):
    def test_a_new_text_is_published_once_and_only_after_the_known_one(self):
        PrivacyPolicy.objects.create(content='Променена в админа')
        policy_publishing.publish_policy(apps, policy_publishing.fingerprint('Старата'))
        self.assertEqual(PrivacyPolicy.objects.count(), 1)
        for _ in range(2):
            policy_publishing.publish_policy(apps, policy_publishing.fingerprint('Променена в админа  \r\n'))
        self.assertEqual(PrivacyPolicy.objects.count(), 2)
        text = PrivacyPolicy.objects.order_by('-date').first().content
        for words in ('операционната система', 'приблизителните държава и град', 'мобилния или интернет оператора', 'поне 5 души', 'Спиране и изтриване на профила'):
            self.assertIn(words, text)
        with patch.object(policy_publishing, 'LEGAL', policy_publishing.LEGAL / 'missing'), self.assertRaises(FileNotFoundError):
            policy_publishing.publish_policy(apps, policy_publishing.fingerprint(text))

    def test_the_terms_are_published_in_the_same_way(self):
        TermsOfService.objects.create(content='Стари условия')
        policy_publishing.publish_terms(apps, policy_publishing.fingerprint('Стари условия'))
        self.assertIn('изтрива окончателно след 30 дни', TermsOfService.objects.order_by('-date').first().content)
