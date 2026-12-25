"""One screen for each page, switched-off pages, the sitemap, the two menus and the search of the admin."""

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group, Permission, User
from django.test import TestCase
from django.urls import reverse

from . import page_state, site_content
from .admin_roles import sync_admin_roles
from .admin_search import search
from .models import Notification, PostImage, Posts, SiteContent, SitePage, SiteSettings, UserProfile
from .test_built_in_pages import BUTTON, ITSELF, Base


def page_url(slug):
    return reverse('admin:blog_sitepage_built_in', args=(slug,))


class OneScreenTests(Base):
    def setUp(self):
        super().setUp()
        self.url = page_url('faq')

    def test_the_questions_are_saved_together_with_the_title_and_the_blocks(self):
        config = self.config()
        self.assertEqual([document['name'] for document in config['documents']], ['faq'])
        faq = {**config['documents'][0]['data'], 'questions': [{'question': 'Кога е приемът?', 'answer': 'През юни.'}]}
        answer = self.save(title='Въпроси и *отговори*', blocks=[ITSELF, BUTTON], docs={'faq': faq})
        self.assertEqual(answer.status_code, 200, answer.content)
        changes = self.client.get('/api/site-content/').json()['changes']
        self.assertEqual(changes['faq']['questions'][0]['question'], 'Кога е приемът?')
        self.assertEqual(changes['pages']['/faq']['title'], 'Въпроси и *отговори*')
        self.assertEqual(SitePage.objects.get(built_in='/faq').blocks[1]['type'], 'button')
        self.assertTrue(LogEntry.objects.filter(object_id='faq').exists())

    def test_a_mistake_in_a_question_stops_everything_and_is_named_by_its_place(self):
        faq = {**site_content.load('faq'), 'questions': [{'question': 'Кога?', 'answer': ''}]}
        answer = self.save(title='Ново', docs={'faq': faq})
        self.assertEqual(answer.json()['errors'], {'docs.faq.questions.0.answer': 'Попълни това поле.'})
        self.assertFalse(SiteContent.objects.exists())

    def test_texts_of_another_page_are_not_taken_from_here(self):
        self.assertEqual(self.save(docs={'home': {'hero_title': 'Х'}, 'faq': None}).status_code, 400)
        self.assertEqual(self.save(docs={'home': {'hero_title': 'Х'}}).status_code, 200)
        self.assertFalse(SiteContent.objects.filter(pk='home').exists())

    def test_somebody_elses_new_question_is_not_wiped_out(self):
        old = self.config()['version']
        site_content.save('faq', {**site_content.load('faq'), 'questions': [{'question': 'Чужд', 'answer': 'Да'}]}, None)
        answer = self.save(version=old, docs={'faq': site_content.DEFAULTS['faq']})
        self.assertEqual(answer.status_code, 400)
        self.assertEqual(site_content.load('faq')['questions'][0]['question'], 'Чужд')

    def test_the_old_addresses_lead_to_the_new_places(self):
        for name, slug in (('home', 'home'), ('faq', 'faq'), ('team', 'developers'), ('points', 'gamification'), ('tv', 'tv'), ('patron', 'easter-egg')):
            self.assertRedirects(self.client.get(reverse('admin:blog_sitecontent_edit', args=(name,))), page_url(slug))
        self.assertRedirects(self.client.get(reverse('admin:blog_sitecontent_edit', args=('pages',))), reverse('admin:blog_sitepage_changelist'))
        self.assertEqual(self.client.get(reverse('admin:blog_sitecontent_edit', args=('contact',))).status_code, 200)


class SwitchedOffPageTests(Base):
    def off(self, slug, on=False):
        return self.save(page_url(slug), published=on)

    def test_a_page_with_a_switch_in_the_settings(self):
        SiteSettings.objects.get_or_create(pk=1)
        self.assertEqual(self.off('weekly-poll').status_code, 200)
        self.assertFalse(SiteSettings.objects.get(pk=1).enable_weekly_poll)
        self.assertFalse(self.config(page_url('weekly-poll'))['switch']['on'])
        self.assertFalse(SiteContent.objects.get(pk='off').changes)

    def test_any_other_page_that_may_be_off(self):
        answer = self.off('games')
        self.assertIn('спряна', answer.json()['message'])
        self.assertEqual(self.client.get('/api/site-content/').json()['changes']['off'], {'pages': ['/games']})
        self.assertEqual(page_state.off_pages(), {'/games'})
        self.assertContains(self.client.get(reverse('admin:blog_sitepage_changelist')), 'Спряна')
        self.assertNotIn('/games<', self.client.get('/sitemap/').content.decode())
        self.off('games', on=True)
        self.assertEqual(page_state.off_pages(), set())
        self.assertEqual(LogEntry.objects.filter(object_id='off').count(), 2)

    def test_the_most_important_pages_have_no_switch(self):
        for slug in ('home', 'news', 'login', 'profile', 'privacy-policy', 'terms-of-service'):
            self.assertIsNone(self.config(page_url(slug))['switch'], slug)
            self.assertEqual(self.off(slug).status_code, 200)
        self.assertEqual(page_state.off_pages(), set())
        self.assertEqual(site_content.clean_document('off', {'pages': ['/', '/faq', 5]})[0], {'pages': ['/faq']})

    def test_the_switch_of_the_settings_needs_the_right_for_the_settings(self):
        SiteSettings.objects.get_or_create(pk=1)
        writer = User.objects.create_user('pisar', is_staff=True)
        writer.user_permissions.set(Permission.objects.filter(codename__in=('view_sitepage', 'change_sitepage', 'change_sitecontent')))
        self.client.force_login(writer)
        self.assertFalse(self.config(page_url('program'))['switch']['may'])
        self.assertEqual(self.off('program').status_code, 403)
        self.assertEqual(self.off('faq').status_code, 200)


class SitemapScreenTests(Base):
    def setUp(self):
        super().setUp()
        self.url = reverse('admin:blog_sitecontent_sitemap')
        author = User.objects.get(username='shef')
        self.first, self.second = (Posts.objects.create(title=title, hook='К', content='Т', author=author, published=True, allowed=True) for title in ('Първа', 'Втора'))
        PostImage.objects.bulk_create([PostImage(post=self.first, image='x.webp')])
        self.page = SitePage.objects.create(title='Прием', slug='priem', published=True)

    def addresses(self):
        return {part.split('</loc>')[0].split('://', 1)[1].partition('/')[2] for part in self.client.get('/sitemap/').content.decode().split('<loc>')[1:]}

    def send(self, **changes):
        pages = [path for path in site_content.DEFAULTS['pages'] if path not in site_content.PRIVATE_PAGES]
        data = {'posts': 'on', 'albums': 'on', 'own': 'on', 'page': pages, 'own_page': [self.page.pk], **changes}
        return self.client.post(self.url, {key: value for key, value in data.items() if value is not None})

    def robots(self, path):
        with tempfile.TemporaryDirectory() as folder:
            index = Path(folder) / 'index.html'
            index.write_text('<html><head></head><body></body></html>', encoding='utf-8')
            with self.settings(FRONTEND_INDEX_PATH=index):
                return 'noindex' in self.client.get(path).content.decode()

    def test_nothing_changes_when_it_is_saved_as_it_is(self):
        before = self.addresses()
        self.assertContains(self.client.get(self.url), 'Публикации')
        self.assertRedirects(self.send(), self.url)
        self.assertEqual(self.addresses(), before)
        self.assertLessEqual({'', 'news', 'priem', f'post/{self.first.pk}', f'gallery/{self.first.pk}'}, before)

    def test_what_is_hidden_leaves_the_sitemap_and_google(self):
        pages = [path for path in site_content.DEFAULTS['pages'] if path not in (*site_content.PRIVATE_PAGES, '/games')]
        self.send(page=pages, own_page=None, hidden_post=[self.first.pk, 999, 'x'], extra=['/files/pravilnik.pdf', ' ', 'https://pgknma.space/files/drug.pdf'])
        found = self.addresses()
        self.assertFalse(found & {'games', 'priem', f'post/{self.first.pk}', f'gallery/{self.first.pk}'})
        self.assertLessEqual({'news', f'post/{self.second.pk}', 'files/pravilnik.pdf', 'files/drug.pdf'}, found)
        for path in ('/games', '/priem', f'/post/{self.first.pk}', f'/gallery/{self.first.pk}'):
            self.assertTrue(self.robots(path), path)
        for path in ('/', '/news', f'/post/{self.second.pk}'):
            self.assertFalse(self.robots(path), path)
        self.assertNotIn('sitemap', self.client.get('/api/site-content/').json()['changes'])
        self.assertContains(self.client.get(self.url), 'Първа')

    def test_a_whole_group(self):
        self.send(posts=None, albums=None, own=None)
        self.assertFalse(self.addresses() & {'priem', f'post/{self.first.pk}', f'gallery/{self.first.pk}'})
        self.assertTrue(self.robots(f'/post/{self.second.pk}'))

    def test_a_page_that_is_off_or_a_draft_keeps_its_choice(self):
        site_content.save('sitemap', {**site_content.load('sitemap'), 'hidden': ['/games'], 'hidden_own': [self.page.pk]}, None)
        page_state.switch_page('/games', False, None)
        SitePage.objects.update(published=False)
        self.send(page=['/news'], own_page=None)
        rules = site_content.load('sitemap')
        self.assertIn('/games', rules['hidden'])
        self.assertEqual(rules['hidden_own'], [self.page.pk])

    def test_addresses_that_google_must_not_have(self):
        for value in ('https://example.com/a', 'javascript:alert(1)', '/admin/', '/preview/abc', '/login', '/news', 'файл'):
            answer = self.send(extra=[value])
            self.assertContains(answer, 'Не е запазено', msg_prefix=value)
        self.assertFalse(SiteContent.objects.filter(pk='sitemap').exists())

    def test_only_the_management(self):
        reader = User.objects.create_user('chete', is_staff=True)
        reader.user_permissions.set(Permission.objects.filter(codename='view_sitecontent'))
        self.client.force_login(reader)
        self.assertNotContains(self.client.get(self.url), 'Добави публикация')
        self.assertEqual(self.send().status_code, 403)
        self.client.force_login(User.objects.create_user('gost', is_staff=True))
        self.assertEqual(self.client.get(self.url).status_code, 403)


class MenuModeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('shef')
        self.client.force_login(self.user)

    def titles(self, url='/admin/'):
        return {item['title']: area['key'] for area in self.client.get(url).wsgi_request.admin_frame['areas'] for item in area['items']}

    def choose(self, mode, following='/admin/'):
        return self.client.post(reverse('admin-menu-mode'), {'mode': mode, 'next': following})

    def test_easy_is_first_and_everybody_chooses_for_themselves(self):
        easy = self.titles()
        self.assertLess(len(easy), 45)
        self.assertNotIn('Нива', easy)
        self.assertRedirects(self.choose('full', '/admin/blog/posts/?q=а'), '/admin/blog/posts/?q=%D0%B0')
        full = self.titles()
        self.assertIn('Нива', full)
        self.assertLess(set(easy), set(full))
        self.assertTrue(UserProfile.objects.get(user=self.user).admin_full_menu)
        self.client.force_login(User.objects.create_superuser('drug'))
        self.assertNotIn('Нива', self.titles())
        self.assertRedirects(self.choose('easy', 'https://example.com/'), '/admin/')

    def test_the_open_page_and_what_waits_are_always_there(self):
        self.assertIn('Нива', self.titles(reverse('admin:blog_gamificationlevel_changelist')))
        self.assertNotIn('Чернови на правила', self.titles())
        from django.core.cache import cache

        cache.set('admin-badge:rule-drafts', 3, 60)
        self.addCleanup(cache.clear)
        self.assertIn('Чернови на правила', self.titles())

    def test_an_area_with_only_rare_rows_is_not_lost(self):
        helper = User.objects.create_user('istoria', is_staff=True)
        helper.user_permissions.set(Permission.objects.filter(codename='view_gamesession'))
        self.client.force_login(helper)
        self.assertIn('Игрови сесии', self.titles())

    def test_each_screen_lights_its_own_row(self):
        SiteSettings.objects.get_or_create(pk=1)
        settings = reverse('admin:blog_sitesettings_change', args=(1,))
        for url, title in (
            (reverse('admin:blog_sitecontent_changelist'), 'Общи части'), (reverse('admin:blog_sitecontent_edit', args=('notice',)), 'Общи части'),
            (reverse('admin:blog_sitecontent_special'), 'Специални екрани'), (reverse('admin:blog_sitecontent_edit', args=('jokes',)), 'Специални екрани'), (page_url('tv'), 'Специални екрани'),
            (reverse('admin:blog_sitecontent_sitemap'), 'Google и споделяне'), (reverse('admin:blog_sitecontent_edit', args=('robots',)), 'Google и споделяне'),
            (reverse('admin:blog_headerlogo_changelist'), 'Общи части'), (reverse('admin:blog_sitecontent_edit', args=('assistant',)), 'Поздрав на ИИ асистента'),
            (page_url('faq'), 'Страници'), (settings, 'Настройки на сайта'), (f'{settings}?part=ai', 'Настройки на ИИ'),
        ):
            areas = self.client.get(url).wsgi_request.admin_frame['areas']
            self.assertEqual([item['title'] for area in areas for item in area['items'] if item.get('active')], [title], url)

    def test_the_ai_settings_are_the_same_form_with_another_menu(self):
        SiteSettings.objects.get_or_create(pk=1)
        page = self.client.get(reverse('admin:blog_sitesettings_changelist') + '?part=ai', follow=True)
        self.assertEqual({section['name'] for section in page.context['settings_sections']}, set(page.context['adminform'].model_admin.AI_SECTIONS))
        self.assertContains(page, 'Настройки на ИИ')
        form = page.context['adminform'].form
        data = {name: value for name in form.fields if (value := form.get_initial_for_field(form.fields[name], name)) not in (None, False, '')}
        data = {name: getattr(value, 'pk', value) for name, value in data.items() if name != 'bell_rules'}
        url = reverse('admin:blog_sitesettings_change', args=(1,))
        for button in ('_save', '_continue'):
            self.assertRedirects(self.client.post(f'{url}?part=ai', {**data, button: '1'}), f'{url}?part=ai')
        self.assertRedirects(self.client.post(url, {**data, '_save': '1'}), url)


class AdminSearchTests(TestCase):
    def setUp(self):
        SiteSettings.objects.get_or_create(pk=1)
        self.boss = User.objects.create_superuser('shef')

    def find(self, term, user=None):
        return search(SimpleNamespace(user=user or self.boss, GET={}, path='/admin/'), term.lower())

    def test_texts_settings_and_screens_are_found(self):
        for term, link in (
            ('телефон', '#phone'), ('robots', '/sitecontent/robots/'), ('sitemap', '/sitecontent/sitemap/'), ('лимит комент', '#id_comments_per_half_hour'),
            ('често задавани', '/sitepage/site/faq/'), ('поддръжка', '#id_maintenance_mode'), ('игри', '/sitepage/site/games/'),
        ):
            self.assertTrue(any(link in str(result.link) for result in self.find(term)), (term, [str(result.link) for result in self.find(term)]))
        self.assertTrue(any('?part=ai#id_ai_' in str(result.link) for result in self.find('асистент')))

    def test_what_is_written_on_the_site_is_found(self):
        site_content.save('faq', {**site_content.load('faq'), 'questions': [{'question': 'Има ли басейн?', 'answer': 'Още не.'}]}, None)
        found = self.find('басейн')
        self.assertEqual([str(result.link) for result in found], [f'{page_url("faq")}#docs.faq.questions'])
        self.assertIn('Има ли басейн', str(found[0].description))

    def test_no_row_is_there_twice(self):
        for term in ('анкет', 'сайт', 'настройки', 'ии'):
            links = [str(result.link) for result in self.find(term)]
            self.assertEqual(len(links), len(set(links)), term)

    def test_nobody_finds_what_they_may_not_open(self):
        sync_admin_roles(reset=True)
        writer = User.objects.create_user('avtor', is_staff=True)
        writer.groups.add(Group.objects.get(name='Автори'))
        for term in ('телефон', 'robots', 'лимит', 'sitemap'):
            self.assertEqual(self.find(term, writer), [], term)


class NoticeTests(TestCase):
    def test_the_list_shows_clean_text(self):
        Notification.objects.create(text='**Коледен календар**\n\n* всеки ден')
        self.client.force_login(User.objects.create_superuser('shef'))
        page = self.client.get(reverse('admin:blog_notification_changelist'))
        self.assertContains(page, 'Коледен календар всеки ден')
        self.assertNotContains(page, '**Коледен')

    def test_a_list_after_a_line_stays_a_list(self):
        Notification.objects.create(text='Какво ви очаква?\n* изненади\n* награди')
        self.assertEqual(self.client.get('/api/notifications/').json()[0]['html_text'], 'Какво ви очаква?  \n* изненади  \n* награди')
