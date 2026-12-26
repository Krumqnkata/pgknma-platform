"""The texts before the last changes: kept by themselves, opened in the form, back only with „Запази“."""

import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from . import old_texts, site_content, site_pages
from .data_retention import cleanup_personal_data
from .models import OldText, Posts, SiteContent, SitePage
from .test_built_in_pages import ITSELF, TEXT, Base


class OldTextsTests(Base):
    def setUp(self):
        super().setUp()
        self.boss = User.objects.get(username='shef')
        self.post = Posts.objects.create(title='Първо заглавие', hook='Кратко', content='Едно две три', author=self.boss, published=True, allowed=True)

    def change_post(self, **values):
        for name, value in values.items():
            setattr(self.post, name, value)
        self.post.changed_by = self.boss
        self.post.save()

    # ---------- keeping ----------

    def test_only_what_was_replaced_is_kept_and_only_when_it_is_different(self):
        self.change_post(content='Едно две')
        self.change_post(published=False)
        self.post.save(update_fields=['published'])
        [kept] = OldText.objects.all()
        self.assertEqual((kept.target, kept.parts, kept.replaced_by), (f'post:{self.post.pk}', {'content': 'Едно две три'}, self.boss))

    def test_the_last_ten_stay(self):
        for number in range(old_texts.KEPT + 3):
            self.change_post(title=f'Заглавие {number}')
        kept = OldText.objects.filter(target=f'post:{self.post.pk}')
        self.assertEqual(kept.count(), old_texts.KEPT)
        self.assertEqual(kept.first().parts, {'title': 'Заглавие 11'})

    def test_one_press_in_a_screen_is_one_change(self):
        url = reverse('admin:blog_sitepage_built_in', args=('developers',))
        config = self.config(url)
        team = config['documents'][0]['data']
        answer = self.save(url, title='Екипът', blocks=[TEXT, ITSELF], docs={'team': {**team, 'join_title': 'Ела при нас'}})
        self.assertEqual(answer.status_code, 200, answer.content)
        [kept] = OldText.objects.all()
        self.assertEqual(kept.target, 'site:/developers')
        self.assertEqual(set(kept.parts), {'pages.title', 'blocks', 'team.join_title'})
        self.assertIn('Предишни текстове', answer.json()['old'])

    def test_a_change_in_one_page_is_not_in_the_list_of_another(self):
        self.save(title='Какво ново')
        self.assertEqual([row['what'] for row in old_texts.changes_of('site:/news')], ['Заглавие на страницата'])
        self.assertEqual(old_texts.changes_of('site:/events'), [])

    def test_what_is_deleted_for_good_leaves_no_texts(self):
        page = SitePage.objects.create(title='Прием', slug='priem', blocks=[])
        page.title = 'Прием 2027'
        page.save()
        self.change_post(title='Друго')
        self.post.delete()
        page.delete()
        self.assertFalse(OldText.objects.exists())

    def test_the_texts_go_after_ninety_days(self):
        self.change_post(title='Друго')
        self.assertEqual(cleanup_personal_data(days=90, now=timezone.now() + timedelta(days=89))['old_texts'], 0)
        self.assertEqual(cleanup_personal_data(days=90, now=timezone.now() + timedelta(days=91))['old_texts'], 1)
        self.assertFalse(OldText.objects.exists())

    # ---------- the list and the form ----------

    def test_the_list_says_who_when_and_what(self):
        self.change_post(content='Едно пет три', title='Второ заглавие')
        self.change_post(content='Едно пет три четири')
        newest, oldest = old_texts.changes_of(f'post:{self.post.pk}')
        self.assertEqual((newest['what'], newest['gone'], newest['came'], newest['who']), ('Текст', '', 'четири', 'shef'))
        self.assertEqual((oldest['what'], oldest['gone'], oldest['came']), ('Заглавие, Текст', 'Първо две', 'Второ пет'))

    def test_an_old_post_is_only_opened_and_is_back_after_saving(self):
        self.change_post(title='Второ заглавие')
        self.change_post(content='Съвсем друго')
        first = OldText.objects.last()
        url = reverse('admin:blog_posts_change', args=(self.post.pk,))
        opened = self.client.get(f'{url}?before={first.pk}')
        form = opened.context['adminform'].form
        self.assertEqual((form.initial['title'], form.initial['content']), ('Първо заглавие', 'Едно две три'))
        self.assertEqual(opened.context['preview_post']['title'], 'Първо заглавие')
        self.assertContains(opened, 'На сайта още е новият текст')
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'Второ заглавие')
        self.assertNotContains(self.client.get(url), 'На сайта още е новият текст')
        self.assertContains(self.client.get(url), f'?before={first.pk}')

    def test_a_screen_opens_as_it_was_before_a_change(self):
        self.save(title='Едно')
        self.save(title='Две', blocks=[TEXT, ITSELF])
        first, second = OldText.objects.order_by('pk')
        self.assertEqual({key: self.config()[key] for key in ('unsaved',)}, {'unsaved': False})
        shown = self.config(f'{self.url}?before={second.pk}')
        self.assertEqual((shown['data']['title'], shown['data']['blocks'], shown['unsaved']), ('Едно', [ITSELF], True))
        self.assertEqual(self.config(f'{self.url}?before={first.pk}')['data']['title'], site_content.DEFAULTS['pages']['/news']['title'])
        self.assertEqual(self.config(f'{self.url}?before=99999')['unsaved'], False)
        self.assertEqual(self.config(f'{self.url}?before=x')['data']['title'], 'Две')
        self.assertEqual(site_content.load('pages')['/news']['title'], 'Две')

    def test_a_document_and_a_page_of_the_team_open_as_before_too(self):
        menus = site_content.load('menus')
        site_content.save('menus', {**menus, 'quick': []}, self.boss)
        opened = self.config(f"{reverse('admin:blog_sitecontent_edit', args=('menus',))}?before={OldText.objects.get().pk}")
        self.assertEqual((opened['data']['quick'], opened['unsaved']), (menus['quick'], True))
        page = site_pages.keep(SitePage(), {'title': 'Прием', 'slug': 'priem', 'text': 'Старо', 'blocks': []}, self.boss)
        site_pages.keep(page, {'text': 'Ново'}, self.boss)
        opened = self.config(f"{reverse('admin:blog_sitepage_change', args=(page.pk,))}?before={OldText.objects.get(target=f'page:{page.pk}').pk}")
        self.assertEqual((opened['data']['text'], opened['data']['slug']), ('Старо', 'priem'))

    def test_the_change_of_another_thing_cannot_be_opened_here(self):
        self.change_post(title='Друго')
        self.assertFalse(self.config(f'{self.url}?before={OldText.objects.get().pk}')['unsaved'])

    # ---------- the pencil ----------

    def pencil(self, user=None):
        client = APIClient()
        client.force_authenticate(user or self.boss)
        return client

    def earlier(self, target, path, user=None):
        return self.pencil(user).get('/api/pencil/', {'target': target, 'path': json.dumps(path)})

    def test_the_pencil_keeps_what_it_replaces_and_shows_it(self):
        client = self.pencil()
        for before, value in (('Едно две три', 'Едно'), ('Едно', 'Две'), ('Две', 'Едно две три')):
            answer = client.post('/api/pencil/', {'target': f'post:{self.post.pk}', 'path': ['content'], 'before': before, 'value': value}, format='json')
            self.assertEqual((answer.status_code, answer.json()['value']), (200, value))
        self.assertEqual([(row['text'], row['who']) for row in self.earlier(f'post:{self.post.pk}', ['content']).json()], [('Две', 'shef'), ('Едно', 'shef')])

    def test_the_pencil_says_what_was_changed_in_a_long_text(self):
        client = self.pencil()
        for before, value in (('Едно две три', 'Едно две три четири'), ('Едно две три четири', 'Едно пет три четири')):
            client.post('/api/pencil/', {'target': f'post:{self.post.pk}', 'path': ['content'], 'before': before, 'value': value}, format='json')
        self.assertEqual([(row['gone'], row['came']) for row in self.earlier(f'post:{self.post.pk}', ['content']).json()], [('две', 'пет'), ('', 'четири')])

    def test_the_pencil_finds_a_text_inside_a_list_and_in_a_page_of_the_site(self):
        question = site_content.load('faq')['questions'][1]['question']
        client = self.pencil()
        client.post('/api/pencil/', {'target': 'content:faq', 'path': ['questions', 1, 'question'], 'before': question, 'value': 'Нов въпрос?'}, format='json')
        self.assertEqual([row['text'] for row in self.earlier('content:faq', ['questions', 1, 'question']).json()], [question])
        title = site_content.load('pages')['/events']['title']
        client.post('/api/pencil/', {'target': 'content:pages', 'path': ['/events', 'title'], 'before': title, 'value': 'Календар'}, format='json')
        self.assertEqual([row['text'] for row in self.earlier('content:pages', ['/events', 'title']).json()], [title])
        self.assertEqual(SiteContent.objects.get(pk='pages').changes, {'/events': {'title': 'Календар'}})

    def test_only_who_may_change_a_text_may_see_the_earlier_ones(self):
        self.change_post(title='Друго')
        visitor, author = User.objects.create_user('uchenik'), User.objects.create_user('avtor', is_staff=True)
        for user, target, path in ((visitor, f'post:{self.post.pk}', ['title']), (author, f'post:{self.post.pk}', ['title']), (author, 'content:faq', ['title']), (author, 'page:1', ['title'])):
            self.assertIn(self.earlier(target, path, user).status_code, (403, 404), target)
        self.assertEqual(self.earlier('content:faq', ['nyama']).json(), [])
        self.assertEqual(self.earlier('drugo:1', ['title']).status_code, 400)
        self.assertEqual(self.earlier(f'post:{self.post.pk}', 'title').status_code, 403)
        plain = self.client.get(reverse('admin:blog_sitepage_built_in', args=('news',)))
        self.assertEqual(plain.status_code, 200)
