"""The content calendar, the live preview, Ctrl+K and the statistics chart."""

import json
from datetime import date, datetime, time, timedelta

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import Permission, User
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from .admin_search import search
from .models import Event, PageView, PollQuestion, Posts
from .templatetags.admin_dashboard import _visits_by_day
from .test_admin_ux_round3 import SuperuserTestCase


def moment(day, hour=10):
    return timezone.make_aware(datetime.combine(day, time(hour)))


class ContentCalendarTests(SuperuserTestCase):
    def setUp(self):
        super().setUp()
        self.today = timezone.localdate()
        self.soon = self.today + timedelta(days=3)

    def make_post(self, title, **extra):
        values = {'hook': 'h', 'content': 'c', 'published': True, 'allowed': True, 'author': User.objects.first(), **extra}
        return Posts.objects.create(title=title, **values)

    def move(self, kind, pk, day, **extra):
        return self.client.post(
            reverse('admin-content-calendar-move'),
            json.dumps({'kind': kind, 'id': pk, 'day': day.isoformat(), **extra}),
            content_type='application/json',
        )

    def staff(self, *permissions):
        user = User.objects.create_user('writer', password='x', is_staff=True)
        user.user_permissions.set(Permission.objects.filter(codename__in=permissions))
        self.client.force_login(user)
        return user

    def test_month_shows_posts_events_polls_and_drafts(self):
        self.make_post('Планирана новина', published_at=moment(self.soon))
        self.make_post('Чернова за робот', published=False)
        Event.objects.create(
            title='Среща на клуба', start_datetime=moment(self.soon, 15), location='x',
            category='Other', description='x', attendees_text='x',
        )
        PollQuestion.objects.create(title='Въпрос', start_date=moment(self.soon), end_date=moment(self.soon + timedelta(days=2)))
        page = self.client.get(reverse('admin-content-calendar'), {'month': self.soon.strftime('%Y-%m')})
        for title in ('Планирана новина', 'Чернова за робот', 'Среща на клуба', 'Въпрос'):
            self.assertContains(page, title)
        self.assertContains(self.client.get(reverse('admin-content-calendar'), {'view': 'feed'}), 'Планирана новина')

    def test_a_wrong_month_opens_the_current_one(self):
        self.assertEqual(self.client.get(reverse('admin-content-calendar'), {'month': 'x'}).status_code, 200)

    def test_planned_post_keeps_its_time_and_the_change_is_logged(self):
        post = self.make_post('Новина', published_at=moment(self.soon, 17))
        target = self.soon + timedelta(days=4)
        self.assertEqual(self.move('post', post.pk, target).status_code, 200)
        post.refresh_from_db()
        self.assertEqual(post.published_at, moment(target, 17))
        self.assertTrue(LogEntry.objects.filter(object_id=str(post.pk), action_flag=CHANGE).exists())

    def test_draft_comes_out_only_when_asked(self):
        post = self.make_post('Чернова', published=False)
        self.move('post', post.pk, self.soon, time='09:30')
        post.refresh_from_db()
        self.assertFalse(post.published)
        self.assertEqual(timezone.localtime(post.published_at).time(), time(9, 30))
        self.move('post', post.pk, self.soon, time='09:30', publish=True)
        post.refresh_from_db()
        self.assertTrue(post.published)

    def test_published_posts_and_past_days_do_not_move(self):
        live = self.make_post('Излязла', published_at=timezone.now() - timedelta(days=1))
        planned = self.make_post('Планирана', published_at=moment(self.soon))
        self.assertEqual(self.move('post', live.pk, self.soon).status_code, 400)
        answer = self.move('post', planned.pk, self.today - timedelta(days=1))
        self.assertEqual(answer.status_code, 400)
        self.assertIn('бъдещ', answer.json()['error'])

    def test_event_moves_with_its_length_but_holidays_stay(self):
        values = {'location': 'x', 'category': 'Other', 'description': 'x', 'attendees_text': 'x'}
        event = Event.objects.create(
            title='Среща', start_datetime=moment(self.soon, 15), end_datetime=moment(self.soon + timedelta(days=1), 17), **values,
        )
        holiday = Event.objects.create(title='Празник', start_datetime=moment(self.soon), auto_key='holiday:x', **values)
        target = self.soon + timedelta(days=7)
        self.assertEqual(self.move('event', event.pk, target).status_code, 200)
        event.refresh_from_db()
        self.assertEqual((event.start_datetime, event.end_datetime), (moment(target, 15), moment(target + timedelta(days=1), 17)))
        self.assertEqual(self.move('event', holiday.pk, target).status_code, 400)

    def test_wrong_requests_get_a_clear_answer(self):
        url = reverse('admin-content-calendar-move')
        for body in ('', '[]', '{"kind": "post"}', '{"kind": "post", "id": 1, "day": "31.12"}'):
            self.assertEqual(self.client.post(url, body, content_type='application/json').status_code, 400, body)
        self.assertEqual(self.move('poll', 1, self.soon).status_code, 400)
        self.assertEqual(self.move('post', 999999, self.soon).status_code, 400)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_rights_are_those_of_the_lists(self):
        other = self.make_post('Чужда планирана', published_at=moment(self.soon))
        user = self.staff('view_posts', 'change_posts')
        own = self.make_post('Моя планирана', published_at=moment(self.soon), author=user)
        page = self.client.get(reverse('admin-content-calendar'), {'month': self.soon.strftime('%Y-%m')})
        self.assertContains(page, 'Моя планирана')
        self.assertNotContains(page, 'Чужда планирана')
        self.assertEqual(self.move('post', other.pk, self.soon + timedelta(days=1)).status_code, 400)
        self.assertEqual(self.move('post', own.pk, self.soon + timedelta(days=1)).status_code, 200)

    def test_staff_without_content_rights_are_refused(self):
        self.staff('view_category')
        self.assertEqual(self.client.get(reverse('admin-content-calendar')).status_code, 403)
        self.assertNotContains(self.client.get(reverse('admin:index')), 'Календар на съдържанието')

    def test_visitors_go_to_the_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('admin-content-calendar')).status_code, 302)
        self.assertEqual(self.move('post', 1, self.soon).status_code, 302)


class PreviewTests(SuperuserTestCase):
    def test_the_site_itself_is_next_to_the_form(self):
        # What is written in a text cannot run there: MarkdownRenderer.spec.tsx.
        page = self.client.get(reverse('admin:blog_posts_add'))
        self.assertContains(page, 'site_preview.js')
        self.assertContains(page, 'id="saved-post"')

    def test_login_page_opens(self):
        self.client.logout()
        self.assertContains(self.client.get(reverse('admin:login')), 'Вход в админ панела')


class SearchTests(SuperuserTestCase):
    def find(self, term, user=None):
        request = RequestFactory().get('/admin/search/')
        request.user = user or User.objects.filter(is_superuser=True).first()
        return [result.title for result in search(request, term)]

    def test_finds_actions_pages_and_records(self):
        Posts.objects.create(title='robotics day', hook='h', content='c')
        self.assertIn('Нова публикация', self.find('нова'))
        self.assertIn('Календар на съдържанието', self.find('календар на'))
        self.assertIn('robotics day', self.find('robotics'))
        self.assertEqual(self.find('r'), [])

    def test_nobody_finds_what_they_may_not_open(self):
        Posts.objects.create(title='robotics day', hook='h', content='c')
        user = User.objects.create_user('plain', is_staff=True)
        self.assertEqual(self.find('robotics', user), [])
        self.assertEqual(self.find('нова', user), [])


class VisitsChartTests(SuperuserTestCase):
    def test_visits_are_counted_by_local_day(self):
        today = timezone.localdate()
        midnight = timezone.make_aware(datetime.combine(today, time.min))
        for when in (midnight + timedelta(minutes=1), midnight - timedelta(minutes=1), midnight - timedelta(days=40)):
            view = PageView.objects.create(path='/')
            PageView.objects.filter(pk=view.pk).update(created_at=when)
        visits = _visits_by_day(midnight)
        self.assertEqual(len(visits), 30)
        self.assertEqual(visits[-1], (today, 1))
        self.assertEqual(visits[-2], (today - timedelta(days=1), 1))
        self.assertContains(self.client.get(reverse('admin:index')), 'data-type="bar"')
