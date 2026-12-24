"""The list of posts as cards with covers or as a table."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from .models import Posts
from .test_admin_ux_round3 import SuperuserTestCase


class PostListTests(SuperuserTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse('admin:blog_posts_changelist')
        values = {'hook': 'h', 'content': 'c', 'published': True, 'allowed': True}
        self.live = Posts.objects.create(title='Излязла', banner='posts/1/banner/x "y".jpg', published_at=timezone.now(), **values)
        self.planned = Posts.objects.create(title='Бъдеща', published_at=timezone.now() + timedelta(days=2), **values)
        self.draft = Posts.objects.create(title='<b>Чернова</b>', hook='h', content='c')

    def test_cards_come_first_and_the_choice_is_kept(self):
        page = self.client.get(self.url)
        self.assertContains(page, ' pl-cards"')
        self.client.cookies['posts_view'] = 'table'
        page = self.client.get(self.url)
        self.assertNotContains(page, 'pl-cards"')
        self.assertContains(page, 'data-view="table" title="Таблица" aria-label="Таблица" aria-pressed="true"')

    def test_window_for_choosing_a_post_stays_a_table(self):
        page = self.client.get(self.url, {'_popup': '1'})
        self.assertNotContains(page, 'pl-cards"')
        self.assertNotContains(page, 'class="pl-view"')

    def test_cover_state_and_date(self):
        page = self.client.get(self.url)
        self.assertContains(page, 'loading="lazy"', count=1)
        self.assertNotContains(page, 'x "y".jpg')  # a strange file name cannot break the tag
        self.assertContains(page, 'Без корица', count=2)
        when = f'{timezone.localtime(self.planned.published_at):%d.%m.%Y %H:%M}'
        self.assertContains(page, f'Планирана <span class="pl-when">за {when}</span>')
        self.assertContains(page, 'class="pl-no-date"', count=1)
        self.assertNotContains(page, '<b>Чернова</b>')

    def test_title_still_opens_the_post_and_sorting_works(self):
        page = self.client.get(self.url)
        self.assertContains(page, '<th class="field-title')
        self.assertContains(page, f'/{self.live.pk}/change/')
        titles = [post.title for post in self.client.get(self.url, {'o': '-7'}).context['cl'].result_list if post.published]
        self.assertEqual(titles, ['Бъдеща', 'Излязла'])
