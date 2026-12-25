"""The pages that the site has anyway, changed from „Страници“, and robots.txt."""

import json
import tempfile
from pathlib import Path

from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from . import site_content, site_pages
from .models import FormAnswer, SiteContent, SitePage

ITSELF = {'type': 'itself'}
BUTTON = {'type': 'button', 'label': 'Прати новина', 'link': '/contact'}
TEXT = {'type': 'text', 'text': 'Имаш новина от *роботиката*?'}


class Base(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('shef'))
        self.url = reverse('admin:blog_sitepage_built_in', args=('news',))

    def config(self, url=None):
        return self.client.get(url or self.url).context['config']

    def save(self, url=None, version=None, **changes):
        url = url or self.url
        config = self.config(url)
        data = {**config['data'], **changes}
        return self.client.post(url, json.dumps({'data': data, 'version': config['version'] if version is None else version}), content_type='application/json')


class BuiltInPageTests(Base):
    def test_every_page_of_the_site_can_be_opened_from_the_list(self):
        page = self.client.get(reverse('admin:blog_sitepage_changelist'))
        special = self.client.get(reverse('admin:blog_sitecontent_special'))
        for address in site_content.DEFAULTS['pages']:
            url = reverse('admin:blog_sitepage_built_in', args=(site_pages.built_in_slug(address),))
            if address in ('/tv', '/easter-egg'):
                self.assertContains(special, reverse('admin:blog_sitecontent_edit', args=({'/tv': 'tv', '/easter-egg': 'patron'}[address],)))
            else:
                self.assertContains(page, f'href="{url}"', msg_prefix=address)
            self.assertEqual(self.config(url)['built_in'], address)
        self.assertEqual(self.client.get(reverse('admin:blog_sitepage_built_in', args=('nyama',))).status_code, 404)

    def test_texts_and_blocks_reach_the_site(self):
        answer = self.save(title='Какво *ново*', blocks=[TEXT, ITSELF, BUTTON])
        self.assertEqual(answer.status_code, 200, answer.content)
        content = self.client.get('/api/site-content/').json()
        self.assertEqual(content['changes']['pages'], {'/news': {'title': 'Какво *ново*'}})
        self.assertEqual(content['around'], ['/news'])
        page = self.client.get('/api/pages/news/').json()
        self.assertEqual((page['path'], [block['type'] for block in page['blocks']]), ('/news', ['text', 'itself', 'button']))
        news = next(row for row in self.client.get(reverse('admin:blog_sitepage_changelist')).context['pages'] if row['path'] == '/news')
        self.assertEqual((news['changed'], news['who'].username), (True, 'shef'))
        self.assertIn('роботиката', json.dumps(self.client.get('/api/search/', {'q': 'роботиката'}).json(), ensure_ascii=False))

    def test_the_version_changes_so_open_pages_take_the_blocks(self):
        before = site_content.version()
        self.save(blocks=[ITSELF, BUTTON])
        after = site_content.version()
        self.assertNotEqual(before, after)
        self.assertEqual(after, site_content.public_content()['version'])
        self.save(blocks=[ITSELF])
        self.assertNotIn('around', site_content.public_content())
        self.assertNotEqual(after, site_content.version())

    def test_it_is_not_a_page_of_its_own(self):
        self.save(blocks=[ITSELF, BUTTON])
        self.assertFalse(SitePage.objects.live().exists())
        page = SitePage.objects.get(built_in='/news')
        self.assertEqual(self.client.get('/sitemap/').content.decode().count('/news<'), 1)
        self.assertRedirects(self.client.get(reverse('admin:blog_sitepage_change', args=(page.pk,))), self.url)
        self.assertNotContains(self.client.get(reverse('admin:blog_sitepage_changelist')), f'/admin/blog/sitepage/{page.pk}/change/')

    def test_the_page_itself_cannot_be_lost(self):
        for blocks in ([BUTTON], [ITSELF, ITSELF], [ITSELF, {'type': 'nyama'}], None):
            self.assertEqual(self.save(blocks=blocks).status_code, 400, blocks)
        # A page of the team has no such block.
        self.assertIn('blocks', site_pages.clean_page({'title': 'А', 'slug': 'a-1', 'blocks': [ITSELF], 'art': 'document'})[1])
        self.assertFalse(SitePage.objects.exists())

    def test_pages_without_room_for_blocks_change_only_their_texts(self):
        url = reverse('admin:blog_sitepage_built_in', args=('login',))
        self.assertFalse(self.config(url)['with_blocks'])
        self.assertEqual(self.save(url, name='Влез', blocks=[ITSELF, BUTTON]).status_code, 200)
        self.assertEqual(site_content.load('pages')['/login']['name'], 'Влез')
        self.assertFalse(SitePage.objects.exists())

    def test_a_form_on_an_existing_page_takes_answers(self):
        form = {
            'type': 'form', 'key': 'a' * 8, 'title': 'Запиши се', 'text': '', 'button': 'Запиши ме', 'thanks': 'Готово', 'closes': '', 'who': 'all', 'keep': '30', 'most': '',
            'questions': [{'key': 'b' * 8, 'label': 'Име', 'kind': 'short', 'options': [], 'required': True}],
        }
        home = reverse('admin:blog_sitepage_built_in', args=('home',))
        answer = self.save(home, blocks=[ITSELF, form])
        self.assertEqual(answer.status_code, 200, answer.content)
        key = SitePage.objects.get(built_in='/').blocks[1]
        sent = self.client.post(f'/api/pages/home/form/{key["key"]}/', {'answers': {key['questions'][0]['key']: 'Ани'}}, content_type='application/json')
        self.assertEqual(sent.status_code, 201, sent.content)
        self.assertEqual(FormAnswer.objects.get().page.path, '/')
        self.assertTrue(self.config(home)['answers_url'])

    def test_the_second_of_two_people_is_told(self):
        old = self.config()['version']
        self.save(text='Първата промяна')
        answer = self.save(version=old, text='Втората промяна')
        self.assertEqual(answer.status_code, 400)
        self.assertEqual(site_content.load('pages')['/news']['text'], 'Първата промяна')
        # Somebody else's change of another page is no reason to stop.
        now = self.config()['version']
        self.save(reverse('admin:blog_sitepage_built_in', args=('faq',)), name='Въпроси')
        self.assertEqual(self.save(version=now, text='Моята').status_code, 200)

    def test_only_who_may_change_both_texts_and_pages(self):
        writer = User.objects.create_user('pisar', is_staff=True)
        writer.user_permissions.set(Permission.objects.filter(codename__in=('view_sitepage', 'change_sitepage')))
        self.client.force_login(writer)
        self.assertFalse(self.config()['can_change'])
        self.assertEqual(self.save(title='Х').status_code, 403)
        self.client.force_login(User.objects.create_user('gost', is_staff=True))
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_the_pencil_works_on_an_added_block(self):
        self.save(blocks=[TEXT, ITSELF])
        page = SitePage.objects.get(built_in='/news')
        site = APIClient()
        site.force_authenticate(User.objects.get(username='shef'))
        answer = site.post('/api/pencil/', {'target': f'page:{page.pk}', 'path': ['blocks', 0, 'text'], 'before': TEXT['text'], 'value': 'Нов текст'}, format='json')
        page.refresh_from_db()
        self.assertEqual((answer.status_code, page.blocks), (200, [{'type': 'text', 'text': 'Нов текст'}, ITSELF]))

    def test_the_first_drawing_already_has_the_blocks(self):
        self.save(blocks=[ITSELF, BUTTON])
        with tempfile.TemporaryDirectory() as folder:
            index = Path(folder) / 'index.html'
            index.write_text('<html><head></head><body><div id="root"></div></body></html>', encoding='utf-8')
            with self.settings(FRONTEND_INDEX_PATH=index):
                self.assertContains(self.client.get('/news'), 'id="site-around"')
                self.assertNotContains(self.client.get('/contact'), 'id="site-around"')


class RobotsTests(Base):
    def setUp(self):
        super().setUp()
        self.url = reverse('admin:blog_sitecontent_edit', args=('robots',))

    def test_the_file_is_what_the_admin_says(self):
        first = self.client.get('/robots.txt')
        self.assertEqual(first['Content-Type'], 'text/plain; charset=utf-8')
        self.assertContains(first, 'Sitemap: https://pgknma.space/sitemap/')
        text = 'User-agent: *\nDisallow: /games/   # без игрите\n\n#   рисунка\nSitemap: https://pgknma.space/sitemap/'
        self.assertEqual(self.save(text=text).status_code, 200)
        self.assertEqual(self.client.get('/robots.txt').content.decode().strip(), text)
        self.assertNotIn('robots', self.client.get('/api/site-content/').json()['changes'])

    def test_a_line_that_would_hide_the_site_is_refused(self):
        for text, words in {
            'User-agent: *\nDisallow: /': 'Ред 2 скрива целия сайт',
            'User-agent: BadBot\nUser-agent: Googlebot\nDisallow: /*': 'Ред 3 скрива целия сайт',
            'Disallow: /games/': 'преди първото',
            'User-agent: *\nDisallow: games': 'започва с /',
            'User-agent: *\nне чети игрите': 'Ред 2 не е правило',
            'Sitemap: /sitemap/': 'https://',
        }.items():
            answer = self.save(text=text)
            self.assertEqual(answer.status_code, 400, text)
            self.assertIn(words, answer.json()['errors']['text'])
        self.assertFalse(SiteContent.objects.filter(pk='robots').exists())
        # One bad robot may be sent away.
        self.assertEqual(self.save(text='User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nAllow: /').status_code, 200)
