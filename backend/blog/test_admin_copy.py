"""„Направи копие“ opens a filled form and saves nothing by itself."""

from datetime import datetime, timedelta

from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .ai.polls import next_week_start, week_bounds
from .models import Category, Event, PollQuestion, Posts


def moment(*parts):
    return timezone.make_aware(datetime(*parts))


class CopyTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('copy-admin', 'copy@example.com', 'x'))

    def form(self, model, source):
        """The form that the button opens."""
        page = self.client.get(reverse(f'admin:blog_{model}_make_copy', args=(source.pk,)), follow=True)
        self.assertRedirects(page, f'{reverse(f"admin:blog_{model}_add")}?copy={source.pk}')
        self.assertContains(page, 'Това е копие и още не е записано')
        return page

    def test_post(self):
        category = Category.objects.create(full_name='Спорт', short_name='sport')
        post = Posts.objects.create(title='З' * 100, hook='Въведение', content='# Текст', published=True, allowed=True)
        post.categories.add(category)
        page = self.form('posts', post)
        values = page.context['adminform'].form.initial
        self.assertEqual((len(values['title']), values['title'][-7:]), (100, '(копие)'))
        self.assertEqual((values['hook'], values['content'], values['published']), ('Въведение', '# Текст', False))
        self.assertIn(category.pk, values['categories'])
        self.assertEqual(Posts.objects.count(), 1)

    def test_event_moves_to_a_coming_year(self):
        event = Event.objects.create(
            title='Ден на отворените врати', start_datetime=moment(2024, 2, 29, 10), end_datetime=moment(2024, 2, 29, 12),
            location='Училището', category='Academic', description='Елате', attendees_text='Всички', auto_key='holiday-1',
        )
        page = self.form('event', event)
        values = page.context['adminform'].form.initial
        self.assertGreater(values['start_datetime'], timezone.now())
        self.assertLess(values['start_datetime'], timezone.now() + timedelta(days=366))
        self.assertEqual((values['start_datetime'].hour, values['end_datetime'] - values['start_datetime']), (10, timedelta(hours=2)))
        self.assertEqual((values['location'], values['published']), ('Училището', False))
        self.assertNotIn('auto_key', values)
        self.assertEqual(Event.objects.count(), 1)

    def test_poll_with_answers_goes_to_the_first_free_week_and_can_be_saved(self):
        start, end = week_bounds(next_week_start())
        poll = PollQuestion.objects.create(title='Кой е създал Python?', start_date=start, end_date=end)
        poll.options.create(key='a', text='Гуидо', is_correct=True)
        poll.options.create(key='b', text='Линус')
        page = self.form('pollquestion', poll)
        form, answers = page.context['adminform'].form, page.context['inline_admin_formsets'][0].formset
        self.assertEqual(form.initial['start_date'], start + timedelta(days=7))
        self.assertEqual([row.initial.get('text') for row in answers.forms], ['Гуидо', 'Линус', None, None])

        first, last = timezone.localtime(form.initial['start_date']), timezone.localtime(form.initial['end_date'])
        response = self.client.post(f'{reverse("admin:blog_pollquestion_add")}?copy={poll.pk}', {
            'title': 'Кой е създал Python?', 'subtitle': '', 'task_description': '',
            'start_date_0': f'{first:%d.%m.%Y}', 'start_date_1': f'{first:%H:%M:%S}',
            'end_date_0': f'{last:%d.%m.%Y}', 'end_date_1': f'{last:%H:%M:%S}',
            'options-TOTAL_FORMS': 4, 'options-INITIAL_FORMS': 0, 'options-MIN_NUM_FORMS': 0, 'options-MAX_NUM_FORMS': 4,
            'options-0-text': 'Гуидо', 'options-0-is_correct': 'on', 'options-1-text': 'Линус', 'options-2-text': '', 'options-3-text': '',
        })
        self.assertEqual(response.status_code, 302)
        copy = PollQuestion.objects.exclude(pk=poll.pk).get()
        self.assertEqual(list(copy.options.values_list('text', 'is_correct')), [('Гуидо', True), ('Линус', False)])

    def test_nothing_foreign_can_be_read_through_the_address(self):
        secret = Posts.objects.create(title='Чужда чернова', hook='h', content='c')
        writer = User.objects.create_user('copy-writer', password='x', is_staff=True)
        writer.user_permissions.add(*Permission.objects.filter(content_type__app_label='blog', codename__in=('add_posts', 'view_posts', 'view_only_posts')))
        self.client.force_login(writer)
        for value in (secret.pk, '999999', 'abc', "1' or 1=1"):
            page = self.client.get(reverse('admin:blog_posts_add'), {'copy': value})
            self.assertEqual(page.status_code, 200)
            self.assertNotContains(page, 'Чужда чернова')
            self.assertNotContains(page, 'Това е копие')
        self.client.force_login(User.objects.create_user('copy-nobody', password='x', is_staff=True))
        self.assertEqual(self.client.get(reverse('admin:blog_posts_make_copy', args=(secret.pk,))).status_code, 403)
