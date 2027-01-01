"""„Сайт“ in the admin: texts, menus, pages from blocks, the page head, previews, the pencil and one sign-in."""

import json
import re
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from django.contrib.admin.models import LogEntry
from django.conf import settings as settings_module
from django.contrib.auth.models import Group, User
from django.core.files.base import ContentFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import site_content
from .models import BlogLoginSession, MediaItem, Posts, PostVideo, PreviewLink, SiteContent, SitePage, SiteSettings, UserProfile
from .site_pages import BLOCKS, FIELDS
from .site_templates import TEMPLATES, page_from

INDEX = '''<!doctype html><html lang="bg"><head><title>Общо</title>
<meta name="description" content="Общо"><meta name="robots" content="index, follow"><meta property="og:image" content="https://pgknma.space/old.jpg">
</head><body><div id="root"></div></body></html>'''


def person(name, role=None, **values):
    user = User.objects.create_user(name, f'{name}@example.com', 'A-strong-test-password-2026', **{'is_staff': bool(role), **values})
    UserProfile.objects.update_or_create(user=user, defaults={'email_verified': True})
    if role:
        user.groups.add(Group.objects.get(name=role))
    return user


class DescriptionTests(SimpleTestCase):
    def test_every_text_of_the_site_has_a_field_and_the_first_texts_are_valid(self):
        self.assertEqual(set(site_content.DOCUMENTS), set(site_content.DEFAULTS))
        for name in site_content.DOCUMENTS:
            default = site_content.DEFAULTS[name]
            if name != 'pages':
                self.assertEqual(set(site_content.fields_of(name)), set(default), name)
            cleaned, errors = site_content.clean_document(name, default)
            self.assertEqual(errors, {}, name)
            self.assertEqual(cleaned, default, name)

    def test_links_cannot_run_anything_or_hide_another_site(self):
        for link in ('/news', '/files/a.pdf', 'https://pgknma.com/priem', 'mailto:a@b.bg', 'tel:+359'):
            self.assertTrue(site_content.safe_link(link), link)
        for link in ('javascript:alert(1)', '//evil.example', '/\\evil.example', 'http://pgknma.com', 'https://a b', 'data:text/html,x', '', '/a"b'):
            self.assertFalse(site_content.safe_link(link), link)
        self.assertFalse(site_content.safe_link('mailto:a@b.bg', files=True))

    def test_the_drawings_are_exported_for_the_admin(self):
        folder = Path(__file__).resolve().parents[1] / 'static' / 'admin' / 'site_art'
        self.assertEqual({file.stem for file in folder.glob('*.svg')}, set(site_content.ART))


class ContentTests(TestCase):
    def setUp(self):
        self.boss = person('boss', 'Управление на сайта')
        self.client.force_login(self.boss)

    def edit(self, name, data, **extra):
        return self.client.post(reverse('admin:blog_sitecontent_edit', args=(name,)), json.dumps({'data': data, **extra}), content_type='application/json')

    def test_only_what_is_different_is_kept_and_sent(self):
        home = site_content.load('home')
        home['hero_title'] = 'Училището е *твое*'
        home['sections'] = [{'key': 'gallery', 'visible': True}, {'key': 'news', 'visible': False}]
        answer = self.edit('home', home)
        self.assertEqual(answer.status_code, 200, answer.content)
        self.assertEqual(set(SiteContent.objects.get(pk='home').changes), {'hero_title', 'sections'})
        sent = self.client.get(reverse('site-content')).json()
        self.assertEqual(sent['changes']['home']['hero_title'], 'Училището е *твое*')
        # A part that was not sent is not lost.
        self.assertEqual([row['key'] for row in sent['changes']['home']['sections']][:3], ['gallery', 'news', 'events'])
        self.assertEqual(self.client.get('/api/site-status/').json()['content_version'], sent['version'])
        self.assertIn('Голямото заглавие', LogEntry.objects.get(content_type__model='sitecontent').change_message)

        self.edit('home', site_content.DEFAULTS['home'], version=answer.json()['version'])
        self.assertEqual(self.client.get(reverse('site-content')).json()['changes'], {})

    def test_mistakes_are_named_by_their_place(self):
        faq = site_content.load('faq')
        faq['questions'] = [{'question': 'Нов въпрос?', 'answer': ''}]
        self.assertEqual(self.edit('faq', faq).json()['errors'], {'questions.0.answer': 'Попълни това поле.'})
        contact = {**site_content.load('contact'), 'facebook': 'javascript:alert(1)', 'phone': 'няма', 'support_email': 'x', 'tiktok': ''}
        self.assertEqual(set(self.edit('contact', contact).json()['errors']), {'facebook', 'phone', 'support_email'})
        self.assertFalse(SiteContent.objects.exists())

    def test_the_menus_must_fit(self):
        menus = site_content.load('menus')
        for row in menus['main']:
            row['place'] = 'top'
        self.assertIn('Най-горе', self.edit('menus', menus).json()['errors']['main'])
        menus = site_content.load('menus')
        for row in menus['main']:
            row['phone'] = True
        self.assertIn('телефона', self.edit('menus', menus).json()['errors']['main'])
        menus = site_content.load('menus')
        menus['main'].append(dict(menus['main'][-1]))
        self.assertIn('два пъти', self.edit('menus', menus).json()['errors']['main'])

    def test_the_second_of_two_people_is_warned(self):
        first = self.edit('patron', {**site_content.load('patron'), 'title': 'Първи'}).json()['version']
        self.edit('patron', {**site_content.load('patron'), 'title': 'Втори'}, version=first)
        late = self.edit('patron', {**site_content.load('patron'), 'title': 'Закъснял'}, version=first)
        self.assertEqual(late.status_code, 400)
        self.assertIn('записа промени тук', late.json()['errors'][''])
        self.assertEqual(site_content.load('patron')['title'], 'Втори')
        self.assertEqual(self.edit('patron', {**site_content.load('patron'), 'title': 'Закъснял'}, version=late.json()['version']).status_code, 200)

    def test_every_form_opens_and_only_the_management_may_change(self):
        for name in site_content.DOCUMENTS:
            if name in ('pages', 'off', 'sitemap'):  # they have screens of their own
                continue
            # The texts of one page open in the form of the page.
            page = self.client.get(reverse('admin:blog_sitecontent_edit', args=(name,)), follow=True)
            self.assertContains(page, 'site-editor-config', msg_prefix=name)
            config = page.context['config']
            self.assertIn(name, [config.get('name'), *(document['name'] for document in config.get('documents', ()))])
        self.assertContains(self.client.get(reverse('admin:blog_sitecontent_changelist')), 'Съобщение най-горе')
        self.assertEqual(self.client.get('/admin/blog/sitecontent/nyama/').status_code, 404)
        self.assertEqual(self.client.get('/admin/blog/sitecontent/faq/edit/', follow=True).status_code, 404)
        self.client.force_login(person('editor', 'Редактори'))
        self.assertEqual(self.client.get(reverse('admin:blog_sitecontent_changelist')).status_code, 403)
        self.assertEqual(self.edit('home', site_content.load('home')).status_code, 403)


class PageTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        media = override_settings(MEDIA_ROOT=folder.name)
        media.enable()
        self.addCleanup(media.disable)
        self.boss = person('boss', 'Управление на сайта')
        self.client.force_login(self.boss)
        self.picture = MediaItem.objects.create(kind='image', original_name='a.jpg', file=ContentFile(b'x', 'a.jpg'), size=1, uploaded_by=self.boss)
        self.file = MediaItem.objects.create(kind='file', original_name='grafik.pdf', file=ContentFile(b'pdf', 'grafik.pdf'), size=3, uploaded_by=self.boss)
        self.video = PostVideo.objects.create(status='ready', video='v.mp4', in_library=True, uploaded_by=self.boss, width=16, height=9)

    def data(self, **values):
        return {
            'title': 'Прием 2027', 'slug': 'priem-2027', 'text': 'Как се кандидатства', 'label': '', 'art': 'cap', 'picture': '', 'published': True, 'blocks': [
                {'type': 'text', 'text': 'Срокът е **5 юли**.'}, {'type': 'images', 'items': [{'id': self.picture.pk, 'text': 'Сградата'}]},
                {'type': 'video', 'items': [{'id': self.video.pk, 'text': ''}]}, {'type': 'files', 'items': [{'id': self.file.pk, 'text': 'График'}]},
                {'type': 'button', 'label': 'Кандидатствай', 'link': '/contact'},
            ], **values,
        }

    def save(self, data, page=None, **extra):
        url = reverse('admin:blog_sitepage_change', args=(page.pk,)) if page else reverse('admin:blog_sitepage_add')
        return self.client.post(url, json.dumps({'data': data, **extra}), content_type='application/json')

    def test_a_page_with_every_block_reaches_the_site(self):
        ready = {block['type']: block for name in TEMPLATES for block in page_from(name)['blocks']}
        data = self.data()
        data['blocks'] += [ready[kind] for kind in list(BLOCKS)[len(data['blocks']):]]
        answer = self.save(data)
        self.assertEqual(answer.status_code, 200, answer.content)
        page = SitePage.objects.get()
        self.assertEqual(answer.json()['url'], reverse('admin:blog_sitepage_change', args=(page.pk,)))
        self.client.logout()
        shown = self.client.get(reverse('site-page', args=('priem-2027',))).json()
        self.assertEqual([block['type'] for block in shown['blocks']], list(BLOCKS))
        self.assertEqual(shown['blocks'][1]['items'][0]['text'], 'Сградата')
        self.assertEqual(shown['blocks'][3]['items'][0]['name'], 'График')
        self.assertIn('/priem-2027', self.client.get('/sitemap/').content.decode())

    def test_a_draft_is_nowhere_on_the_site(self):
        self.save(self.data(published=False))
        self.assertEqual(self.client.get(reverse('site-page', args=('priem-2027',))).status_code, 404)
        self.assertNotIn('/priem-2027', self.client.get('/sitemap/').content.decode())

    def test_mistakes(self):
        self.save(self.data())
        errors = self.save(self.data(title='', slug='news', blocks=[
            {'type': 'text', 'text': ''}, {'type': 'images', 'items': []}, {'type': 'files', 'items': [{'id': self.picture.pk}]}, {'type': 'button', 'label': 'x', 'link': 'javascript:x'},
        ])).json()['errors']
        self.assertEqual(set(errors), {'title', 'slug', 'blocks.0.text', 'blocks.1.items', 'blocks.2.items', 'blocks.3.link'})
        for slug, reason in (('priem-2027', 'Вече има'), ('Прием', 'латински'), ('admin', 'друга част'), ('2027', 'друга част'), ('a--b', 'латински')):
            self.assertIn(reason, self.save(self.data(slug=slug)).json()['errors']['slug'], slug)
        self.assertIn('blocks', self.save(self.data(blocks=[{'type': 'html', 'html': '<script>'}])).json()['errors'])
        self.assertEqual(SitePage.objects.count(), 1)

    def test_what_stands_on_the_site_cannot_be_deleted_from_the_library(self):
        self.save(self.data())
        for key in (f'm{self.picture.pk}', f'v{self.video.pk}'):
            answer = self.client.post(reverse('admin:blog_mediaitem_remove', args=(key,)))
            self.assertEqual(answer.status_code, 400)
            self.assertIn('Прием 2027', answer.json()['error'])
        items = self.client.get(reverse('admin:blog_mediaitem_items'), {'kind': 'free'}).json()['items']
        self.assertEqual(items, [])
        self.assertIn('Прием 2027', self.client.get(reverse('admin:blog_mediaitem_items'), {'kind': 'file'}).json()['items'][0]['place'])

    def test_the_forms_and_the_list_open(self):
        self.save(self.data())
        page = SitePage.objects.get()
        for url in (reverse('admin:blog_sitepage_add'), reverse('admin:blog_sitepage_change', args=(page.pk,)), reverse('admin:blog_sitepage_changelist'), reverse('admin:blog_sitepage_delete', args=(page.pk,))):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertContains(self.client.get(reverse('admin:blog_sitepage_change', args=(page.pk,))), 'още не е в менюто')
        self.client.force_login(person('author', 'Автори'))
        self.assertEqual(self.client.get(reverse('admin:blog_sitepage_changelist')).status_code, 403)
        self.assertEqual(self.save(self.data(slug='drugo')).status_code, 403)


@override_settings(PUBLIC_SITE_URL='https://pgknma.space')
class HeadTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        index = Path(folder.name) / 'index.html'
        index.write_text(INDEX, encoding='utf-8')
        (Path(folder.name) / 'secret.txt').write_text('x')
        settings = override_settings(FRONTEND_INDEX_PATH=index)
        settings.enable()
        self.addCleanup(settings.disable)

    def test_each_page_has_its_own_title(self):
        news = self.client.get('/news').content.decode()
        self.assertIn('<title>Новини | ПГКНМА Блог</title>', news)
        self.assertIn('property="og:url" content="https://pgknma.space/news"', news)
        self.assertNotIn('Общо', news)
        self.assertIn('content="index, follow"', news)
        self.assertIn('<title>ПГКНМА Блог</title>', self.client.get('/').content.decode())
        self.assertIn('noindex', self.client.get('/login').content.decode())
        SitePage.objects.create(title='Прием 2027', slug='priem-2027', text='Как се кандидатства', picture='/files/library/x/a.jpg', published=True)
        own = self.client.get('/priem-2027').content.decode()
        self.assertIn('<title>Прием 2027 | ПГКНМА Блог</title>', own)
        self.assertIn('property="og:image" content="https://pgknma.space/files/library/x/a.jpg"', own)

    def test_a_changed_title_and_text_are_in_the_page_itself(self):
        SiteSettings.objects.update_or_create(pk=1, defaults={'page_protection': 'off'})  # a nonce would make every page new
        pages = site_content.load('pages')
        pages['/news'].update(name='Вести <и> още', description='„Ново“')
        site_content.save('pages', pages, None)
        page = self.client.get('/news')
        self.assertContains(page, '<title>Вести &lt;и&gt; още | ПГКНМА Блог</title>')
        self.assertContains(page, 'id="site-content"')
        self.assertNotContains(page, 'Вести <и>')
        again = self.client.get('/news', headers={'If-None-Match': page['ETag']})
        self.assertEqual(again.status_code, 304)

    def test_unknown_pages_and_drafts_are_an_error(self):
        SitePage.objects.create(title='Чернова', slug='chernova')
        for path in ('/nyama-takova', '/chernova', '/post/999999', '/games/nyama', '/news/x', '/secret.txt', '/../secret.txt'):
            answer = self.client.get(path)
            self.assertEqual(answer.status_code, 404, path)
            self.assertContains(answer, 'id="root"', status_code=404)
            self.assertNotIn('Чернова', answer.content.decode())

    def test_the_parts_of_django_are_not_covered(self):
        self.assertEqual(self.client.get('/api/nyama/').status_code, 404)
        self.assertNotIn('id="root"', self.client.get('/api/nyama/').content.decode())
        self.assertEqual(self.client.get('/admin').status_code, 301)

    def test_the_page_works_with_google_and_in_the_preview(self):
        page = self.client.get('/login')
        self.assertEqual(page['Cross-Origin-Opener-Policy'], 'same-origin-allow-popups')
        self.assertEqual(page['X-Frame-Options'], 'SAMEORIGIN')

    def test_the_page_says_which_scripts_may_run_and_only_reports_at_first(self):
        Path(settings_module.FRONTEND_INDEX_PATH).write_text(INDEX.replace('</head>', '<script>window.theme = 1</script><script type="module" src="/assets/a.js"></script></head>'), encoding='utf-8')
        first = self.client.get('/news')
        policy = first['Content-Security-Policy-Report-Only']
        nonce = re.search(r"'nonce-([\w-]+)'", policy).group(1)
        self.assertIn(f'<script nonce="{nonce}">window.theme = 1</script>', first.content.decode())
        self.assertIn('<script type="module" src="/assets/a.js">', first.content.decode())  # 'self' is enough for it
        self.assertIn('<script id="site-content" type="application/json">', first.content.decode())
        self.assertNotIn(nonce, self.client.get('/news')['Content-Security-Policy-Report-Only'])  # new every time
        self.assertNotIn('ETag', first)
        for mode, header in (('on', 'Content-Security-Policy'), ('off', None)):
            SiteSettings.objects.update_or_create(pk=1, defaults={'page_protection': mode})
            page = self.client.get('/news')
            self.assertEqual([name for name in ('Content-Security-Policy', 'Content-Security-Policy-Report-Only') if name in page], [header] if header else [])

    def test_what_the_policy_stops_is_written_once_a_day(self):
        report = {'csp-report': {'document-uri': 'https://pgknma.space/post/7?who=maya', 'effective-directive': 'script-src-elem',
                                 'blocked-uri': 'https://evil.example/x.js?token=1'}}
        with self.assertLogs('blog.site_shell', 'WARNING') as written:
            for _ in range(3):
                self.assertEqual(self.client.post('/api/csp-report/', json.dumps(report), content_type='application/csp-report').status_code, 204)
        self.assertEqual(len(written.output), 1)
        self.assertIn('script-src-elem от „evil.example“ на /post/7', written.output[0])
        self.assertNotIn('token', written.output[0])
        self.assertNotIn('maya', written.output[0])
        self.assertEqual(self.client.post('/api/csp-report/', 'не е JSON', content_type='application/csp-report').status_code, 204)

    def test_a_report_cannot_write_lines_of_its_own_into_the_journal(self):
        report = {'csp-report': {'document-uri': 'https://pgknma.space/news', 'effective-directive': ' ',
                                 'blocked-uri': 'inline\nCSP: img-src от „ok“ на /'}}
        with self.assertLogs('blog.site_shell', 'WARNING') as written:
            self.assertEqual(self.client.post('/api/csp-report/', json.dumps(report), content_type='application/csp-report').status_code, 204)
        self.assertEqual(len(written.output), 1)
        self.assertNotIn('\n', written.output[0])

    def test_profiles_are_not_for_search_engines_and_a_hidden_one_is_not_there(self):
        pupil = User.objects.create_user('Maya', password='A-strong-test-password-2026')
        shown = self.client.get('/users/maya')
        UserProfile.objects.update_or_create(user=pupil, defaults={'public_profile_enabled': False})
        for path in ('/users/maya', '/users/nyama-takava'):
            self.assertEqual(self.client.get(path).status_code, 404, path)
        self.assertEqual(shown.status_code, 200)
        self.assertContains(shown, 'content="noindex, nofollow"')

    def test_while_the_site_is_closed_only_the_team_gets_an_ordinary_page(self):
        SiteSettings.objects.update_or_create(pk=1, defaults={'maintenance_mode': True})
        closed = self.client.get('/news')
        self.client.force_login(User.objects.create_user('team', password='A-strong-test-password-2026', is_staff=True))
        open_for_team = self.client.get('/news')
        self.assertEqual((closed.status_code, closed['Retry-After']), (503, '3600'))
        self.assertContains(closed, 'id="root"', status_code=503)  # React says why
        self.assertEqual(open_for_team.status_code, 200)


class PreviewTests(TestCase):
    def setUp(self):
        self.author = person('author', 'Автори')
        self.post = Posts.objects.create(title='Чернова', hook='h', content='c', author=self.author)

    def link(self, **values):
        return self.client.post(reverse('admin:blog_posts_preview_link', args=(self.post.pk,)), values)

    def test_a_secret_link_shows_the_draft_until_it_is_stopped(self):
        self.client.force_login(self.author)
        address = self.link().json()['url']
        self.assertEqual(self.link().json()['url'], address)
        self.client.logout()
        api = reverse('preview', args=(address.rsplit('/', 1)[1],))
        shown = self.client.get(api)
        self.assertEqual(shown.json()['post']['title'], 'Чернова')
        self.assertFalse(shown.json()['can_approve'])
        self.assertEqual(shown['Cache-Control'], 'no-store')
        self.assertIn(self.client.post(api).status_code, (401, 403))
        PreviewLink.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.client.get(api).status_code, 404)
        self.client.force_login(self.author)
        address = self.link().json()['url']
        self.link(stop='1')
        self.assertEqual(self.client.get(reverse('preview', args=(address.rsplit('/', 1)[1],))).status_code, 404)

    def test_the_secret_address_is_not_kept_in_the_statistics(self):
        from .visit_stats import counted_path

        self.assertIsNone(counted_path('/preview/abc'))
        self.assertEqual(counted_path('/priem-2027'), '/priem-2027')

    def test_nobody_gets_a_link_to_a_post_that_is_not_theirs(self):
        self.client.force_login(person('other', 'Автори'))
        self.assertEqual(self.link().status_code, 403)

    def test_an_editor_approves_from_the_preview(self):
        from rest_framework.test import APIClient

        self.client.force_login(self.author)
        api = reverse('preview', args=(self.link().json()['url'].rsplit('/', 1)[1],))
        client = APIClient()
        client.force_authenticate(self.author)
        self.assertEqual(client.post(api).status_code, 403)
        client.force_authenticate(person('editor', 'Редактори'))
        self.assertTrue(client.get(api).json()['can_approve'])
        self.assertTrue(client.post(api).json()['approved'])
        self.post.refresh_from_db()
        self.assertTrue(self.post.allowed)
        self.assertFalse(self.post.published)

    def test_the_post_form_gives_the_preview_what_is_saved(self):
        self.client.force_login(self.author)
        for url in (reverse('admin:blog_posts_change', args=(self.post.pk,)), reverse('admin:blog_posts_add')):
            self.assertContains(self.client.get(url), 'id="saved-post"')


class PencilTests(TestCase):
    def setUp(self):
        from rest_framework.test import APIClient

        self.client = APIClient()
        self.boss = person('boss', 'Управление на сайта')
        self.author = person('author', 'Автори')
        self.post = Posts.objects.create(title='Моя', hook='h', content='c', author=self.author)

    def change(self, user, target, path, before, value):
        self.client.force_authenticate(user)
        return self.client.post(reverse('pencil'), {'target': target, 'path': path, 'before': before, 'value': value}, format='json')

    def test_a_text_a_question_and_a_page_title(self):
        first = site_content.DEFAULTS['faq']['questions'][2]['answer']
        for target, path, before, value in (
            ('content:contact', ['address'], site_content.DEFAULTS['contact']['address'], 'Нов адрес'),
            ('content:faq', ['questions', 2, 'answer'], first, 'Нов отговор'),
            ('content:home', ['hero_points', 0], 'Актуални новини', 'Свежи новини'),
            ('content:pages', ['/news', 'title'], 'Последни *новини*', 'Нашите *новини*'),
        ):
            answer = self.change(self.boss, target, path, before, value)
            self.assertEqual((answer.status_code, answer.data.get('value')), (200, value), answer.data)
        self.assertEqual(site_content.load('faq')['questions'][2]['answer'], 'Нов отговор')
        self.assertEqual(site_content.load('pages')['/news']['title'], 'Нашите *новини*')
        self.assertEqual(LogEntry.objects.filter(change_message__startswith='Променено с молива').count(), 4)

    def test_what_is_refused(self):
        address = site_content.DEFAULTS['contact']['address']
        late = self.change(self.boss, 'content:contact', ['address'], 'друго', 'x')
        self.assertEqual((late.status_code, late.data['value']), (409, address))
        self.assertEqual(self.change(self.boss, 'content:contact', ['facebook'], site_content.DEFAULTS['contact']['facebook'], 'javascript:x').status_code, 400)
        self.assertEqual(self.change(self.boss, 'content:contact', ['address'], address, '').status_code, 400)
        self.assertEqual(self.change(self.author, 'content:contact', ['address'], address, 'x').status_code, 403)
        self.assertEqual(self.change(person('student'), 'content:contact', ['address'], address, 'x').status_code, 403)
        for path in (['questions'], ['questions', 99, 'answer'], ['questions', 0, 'id'], ['nyama'], ['sections'], [], 'address'):
            self.assertIn(self.change(self.boss, 'content:faq', path, '', 'x').status_code, (400, 403), path)
        self.assertEqual(self.change(self.boss, 'settings:1', ['x'], '', 'x').status_code, 400)
        self.assertFalse(SiteContent.objects.exclude(changes={}).exists())

    def test_a_post_by_the_rules_of_the_admin(self):
        self.assertEqual(self.change(self.author, f'post:{self.post.pk}', ['title'], 'Моя', 'Моята').data['value'], 'Моята')
        self.assertEqual(self.change(self.author, f'post:{self.post.pk}', ['title'], 'Моята', 'а' * 101).status_code, 400)
        self.assertEqual(self.change(self.author, f'post:{self.post.pk}', ['allowed'], False, 'True').status_code, 400)
        other = Posts.objects.create(title='Чужда', hook='h', content='c', published=True, allowed=True)
        self.assertIn(self.change(self.author, f'post:{other.pk}', ['title'], 'Чужда', 'x').status_code, (403, 404))
        self.post.refresh_from_db()
        self.assertEqual((self.post.title, self.post.allowed), ('Моята', False))

    def test_a_page_from_blocks(self):
        page = SitePage.objects.create(title='Прием', slug='priem', blocks=[{'type': 'text', 'text': 'Старо'}, {'type': 'button', 'label': 'x', 'link': '/news'}], published=True)
        self.assertEqual(self.change(self.boss, f'page:{page.pk}', ['blocks', 0, 'text'], 'Старо', 'Ново').data['value'], 'Ново')
        self.assertEqual(self.change(self.boss, f'page:{page.pk}', ['title'], 'Прием', '').status_code, 400)
        self.assertEqual(self.change(self.boss, f'page:{page.pk}', ['blocks', 1, 'link'], '/news', '/faq').status_code, 400)
        self.assertEqual(self.change(self.author, f'page:{page.pk}', ['title'], 'Прием', 'x').status_code, 403)
        page.refresh_from_db()
        self.assertEqual(page.blocks[0]['text'], 'Ново')

    def test_the_bar_says_what_may_be_changed(self):
        SitePage.objects.create(title='Прием', slug='priem', published=True)
        self.client.force_authenticate(self.boss)
        bar = lambda path: self.client.get(reverse('team-bar'), {'path': path}).json()  # noqa: E731
        self.assertEqual(bar('/priem')['pencil'], {'content': True, 'page': True, 'post': False, 'post_waits': False})
        self.assertEqual(bar('/faq')['edit']['url'], reverse('admin:blog_sitepage_built_in', args=('faq',)))
        self.client.force_authenticate(self.author)
        self.assertEqual(bar(f'/post/{self.post.pk}')['pencil'], {'content': False, 'page': False, 'post': True, 'post_waits': False})
        Posts.objects.filter(pk=self.post.pk).update(published=True, allowed=True)
        self.assertTrue(bar(f'/post/{self.post.pk}')['pencil']['post_waits'])


@override_settings(TURNSTILE_SECRET_KEY='test')
class OneLoginTests(TestCase):
    def setUp(self):
        self.boss = person('boss', 'Управление на сайта')

    def sign_in_on_site(self, name='boss'):
        answer = Mock()
        answer.json.return_value = {'success': True}
        with patch('blog.turnstile.requests.post', return_value=answer):
            return self.client.post(
                reverse('token_obtain_pair'), {'username': name, 'password': 'A-strong-test-password-2026', 'captcha_answer': 'x'}, content_type='application/json',
            )

    def from_admin(self, **headers):
        return self.client.post(reverse('auth-from-admin'), headers=headers)

    def test_from_the_site_to_the_admin_and_out_of_both(self):
        tokens = self.sign_in_on_site().json()
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)
        self.client.post(reverse('logout'), {'refresh': tokens['refresh']}, content_type='application/json', headers={'Authorization': f'Bearer {tokens["access"]}'})
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 302)

    def test_a_student_gets_no_session_of_the_admin(self):
        person('student')
        self.assertEqual(self.sign_in_on_site('student').status_code, 200)
        self.assertNotIn('sessionid', self.client.cookies)

    def test_from_the_admin_to_the_site_and_out_of_both(self):
        self.client.post(reverse('admin:login'), {'username': 'boss', 'password': 'A-strong-test-password-2026'})
        found = self.from_admin().json()
        self.assertEqual(found['user']['username'], 'boss')
        headers = {'Authorization': f'Bearer {found["access"]}'}
        self.assertEqual(self.client.get(reverse('team-bar'), headers=headers).status_code, 200)
        self.assertEqual(BlogLoginSession.objects.get().auth_method, 'admin')
        self.client.post(reverse('admin:logout'))
        self.assertEqual(self.client.get(reverse('team-bar'), headers=headers).status_code, 401)

    def test_a_token_of_the_site_does_not_open_the_admin(self):
        tokens = self.sign_in_on_site().json()
        self.client.cookies.clear()
        headers = {'Authorization': f'Bearer {tokens["access"]}'}
        self.assertEqual(self.client.get(reverse('admin:index'), headers=headers).status_code, 302)
        self.assertEqual(self.from_admin(**headers).status_code, 403)

    def test_another_site_cannot_ask_for_the_tokens(self):
        from django.test import Client

        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.boss)
        self.assertEqual(browser.post(reverse('auth-from-admin')).status_code, 403)
        self.assertFalse(BlogLoginSession.objects.exists())

    def test_who_has_no_verified_mail_or_no_place_in_the_team(self):
        UserProfile.objects.filter(user=self.boss).update(email_verified=False)
        self.client.force_login(self.boss)
        self.assertEqual(self.from_admin().status_code, 403)
        self.client.force_login(person('student'))
        self.assertEqual(self.from_admin().status_code, 403)

    def test_a_device_thrown_out_from_the_profile_is_out_of_the_admin(self):
        self.sign_in_on_site()
        BlogLoginSession.objects.update(revoked_at=timezone.now(), revoked_reason='user')
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 302)


class RoleTests(TestCase):
    def test_only_the_management_has_the_site(self):
        for name in ('Автори', 'Редактори', 'Модератори'):
            self.assertFalse(Group.objects.get(name=name).permissions.filter(codename__in=('change_sitecontent', 'change_sitepage')).exists(), name)
        rights = set(Group.objects.get(name='Управление на сайта').permissions.values_list('codename', flat=True))
        self.assertLessEqual({'change_sitecontent', 'add_sitepage', 'change_sitepage', 'delete_sitepage', 'add_mediaitem'}, rights)
        self.assertEqual(set(FIELDS) & {'slug', 'blocks'}, set())
