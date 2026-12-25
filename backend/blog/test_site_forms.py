"""What was added to „Сайт“: the message on top, more blocks, forms with answers, dates, old addresses, copies and templates."""

import json
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from . import site_content, site_forms, site_pages
from .data_retention import cleanup_personal_data
from .models import FormAnswer, MediaItem, OldPageAddress, Posts, SitePage
from .personal_data_export import build_personal_data_export
from .site_places import PlaceNotFound, find_place
from .site_templates import TEMPLATES, page_from
from .test_site import person


def later(**kwargs):
    return (timezone.localtime() + timedelta(**kwargs)).isoformat()


def form_block(**values):
    start = {key: field.get('default', next(iter(field['options'])) if field['type'] == 'choice' else '') for key, field in site_forms.FIELDS.items()}
    return {'type': 'form', **start, 'title': 'Клуб', 'questions': [
        {'label': 'Име', 'kind': 'short', 'options': [], 'required': True}, {'label': 'Имейл', 'kind': 'email', 'options': [], 'required': False},
        {'label': 'Ден', 'kind': 'choice', 'options': ['Вторник', 'Петък'], 'required': True}, {'label': 'Какво знаеш', 'kind': 'many', 'options': ['Python', 'C++'], 'required': False},
        {'label': 'Съгласен съм', 'kind': 'yes', 'options': [], 'required': True},
    ], **values}


def make_page(*blocks, slug='klub', published=True, **values):
    data = {'title': 'Клуб', 'slug': slug, 'art': 'robot', 'text': '', 'label': '', 'picture': '', 'blocks': list(blocks), 'published': published, **values}
    cleaned, errors = site_pages.clean_page(data)
    assert not errors, errors
    return site_pages.keep(SitePage(), cleaned, None)


class DescriptionTests(TestCase):
    def test_every_template_is_a_valid_page(self):
        for name in TEMPLATES:
            data = page_from(name)
            _, errors = site_pages.clean_page({**data, 'slug': f'nova-{name}'})
            self.assertEqual(errors, {}, name)
        self.assertIsNone(page_from('nyama'))

    def test_the_message_needs_a_text_and_a_day_that_has_not_passed(self):
        good = {**site_content.DEFAULTS['notice'], 'visible': True, 'text': 'Утре няма занятия', 'until': later(days=1)[:16]}
        data, errors = site_content.clean_document('notice', good)
        self.assertEqual(errors, {})
        self.assertGreater(site_content.read_moment(data['until']), timezone.now())
        for change, place in (({'text': ''}, 'text'), ({'until': later(days=-1)}, 'until'), ({'button': 'Виж'}, 'link'), ({'until': 'утре'}, 'until'), ({'tone': 'x'}, 'tone')):
            self.assertIn(place, site_content.clean_document('notice', {**good, **change})[1])

    def test_what_a_form_may_not_ask(self):
        for label in ('ЕГН на ученика', 'Парола за акаунта', 'Номер на лична карта'):
            errors = {}
            block = form_block()
            block['questions'][0]['label'] = label
            site_pages.clean_blocks([block], errors)
            self.assertIn('blocks.0.questions.0.label', errors, label)
        errors = {}
        block = form_block()
        block['questions'][2]['options'] = ['Само едно']
        site_pages.clean_blocks([block], errors)
        self.assertIn('blocks.0.questions.2.options', errors)

    def test_the_names_of_a_form_stay_when_it_is_changed(self):
        first = site_pages.clean_blocks([form_block()], {})[0]
        again = site_pages.clean_blocks([{**first, 'title': 'Друго име'}], {})[0]
        self.assertEqual((first['key'], [row['key'] for row in first['questions']]), (again['key'], [row['key'] for row in again['questions']]))
        self.assertEqual(len({row['key'] for row in first['questions']}), 5)

    def test_a_place_needs_its_point(self):
        for place in (None, {}, {'address': 'Тук'}, {'address': 'Тук', 'lat': 200, 'lon': 1}, {'address': '', 'lat': 1, 'lon': 1}):
            errors = {}
            site_pages.clean_blocks([{'type': 'map', 'place': place}], errors)
            self.assertIn('blocks.0.place', errors)


class PlaceTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_coordinates_and_addresses(self):
        with patch('blog.site_places.requests.get') as get:
            self.assertEqual(find_place('42.4264, 25.6457'), {'lat': 42.4264, 'lon': 25.6457})
            get.assert_not_called()
            get.return_value.json.return_value = [{'lat': '42.1', 'lon': '25.2'}]
            self.assertEqual(find_place('Стара Загора'), {'lat': 42.1, 'lon': 25.2})
            find_place('стара  загора')
            self.assertEqual(get.call_count, 1)  # the same question is asked once
            get.return_value.json.return_value = []
            for words in ('Никъде 5', 'аб'):
                with self.assertRaises(PlaceNotFound):
                    find_place(words)


class PageLifeTests(TestCase):
    def setUp(self):
        self.boss = person('boss', 'Управление на сайта')

    def seen(self, path='/klub'):
        return self.client.get(f'/api/pages{path}/').status_code

    def test_a_page_comes_and_goes_on_its_days(self):
        page = make_page({'type': 'text', 'text': 'Здравей'}, visible_from=later(hours=1), visible_until=later(hours=3))
        self.assertEqual((page.stage, self.seen()), ('later', 404))
        with patch('django.utils.timezone.now', return_value=timezone.now() + timedelta(hours=2)):
            self.assertEqual((page.stage, self.seen()), ('live', 200))
        with patch('django.utils.timezone.now', return_value=timezone.now() + timedelta(hours=4)):
            self.assertEqual((page.stage, self.seen()), ('over', 404))
        _, errors = site_pages.clean_page({**site_pages.as_data(page), 'visible_until': later(minutes=10)}, page)
        self.assertIn('visible_until', errors)

    def test_an_old_address_leads_to_the_new_one(self):
        page = make_page({'type': 'text', 'text': 'Здравей'})
        site_pages.keep(page, {'slug': 'robotika'}, self.boss)
        site_pages.keep(page, {'slug': 'roboti'}, self.boss)
        for old in ('/klub', '/robotika'):
            answer = self.client.get(old)
            self.assertEqual((answer.status_code, answer['Location']), (301, '/roboti'))
            self.assertEqual(self.client.get(f'/api/pages{old}/').json()['path'], '/roboti')
        # Another page may take an old address.
        make_page({'type': 'text', 'text': 'Друга'})
        self.assertFalse(OldPageAddress.objects.filter(slug='klub').exists())
        site_pages.keep(page, {'published': False}, self.boss)
        self.assertEqual(self.seen('/robotika'), 404)

    def test_a_draft_leaves_no_old_address(self):
        page = make_page({'type': 'text', 'text': 'Здравей'}, published=False)
        site_pages.keep(page, {'slug': 'robotika'}, self.boss)
        self.assertFalse(OldPageAddress.objects.exists())

    def test_the_menu_leaves_out_what_cannot_be_opened(self):
        page = make_page({'type': 'text', 'text': 'Здравей'})
        menus = site_content.load('menus')
        menus['quick'].append({'label': 'Клуб', 'link': '/klub'})
        site_content.save('menus', menus, self.boss)
        before = site_content.version()
        self.assertNotIn('hidden', site_content.public_content())
        page.delete()
        self.assertEqual(site_content.public_content()['hidden'], ['/klub'])
        self.assertNotEqual(site_content.version(), before)
        self.assertEqual(site_content.public_content()['version'], site_content.version())

    def test_a_copy_is_a_draft_for_the_next_year(self):
        page = make_page(form_block(), slug='priem-2027', title='Прием 2027')
        self.client.force_login(self.boss)
        answer = self.client.post(reverse('admin:blog_sitepage_copy', args=(page.pk,)))
        copy = SitePage.objects.exclude(pk=page.pk).get()
        self.assertRedirects(answer, reverse('admin:blog_sitepage_change', args=(copy.pk,)))
        self.assertEqual((copy.title, copy.slug, copy.published, copy.blocks), ('Прием 2028', 'priem-2028', False, page.blocks))
        again = site_pages.copy_page(page, self.boss)
        self.assertEqual(again.slug, 'priem-2028-2')
        plain = site_pages.copy_page(make_page({'type': 'text', 'text': 'а'}, slug='ekip', title='Екип'), self.boss)
        self.assertEqual((plain.title, plain.slug), ('Екип (копие)', 'ekip-2'))

    def test_the_search_finds_words_inside_the_blocks(self):
        make_page({'type': 'questions', 'title': '', 'rows': [{'question': 'Трябва ли лаптоп?', 'answer': 'Не, **имаме** достатъчно.'}]})
        make_page({'type': 'text', 'text': 'Лаптоп'}, slug='chernova', published=False)
        found = [row for row in self.client.get('/api/search/', {'q': 'ЛАПТОП'}).json()['results'] if row['kind'] == 'page']
        self.assertEqual([row['url'] for row in found], ['/klub'])
        self.assertEqual([row for row in self.client.get('/api/search/', {'q': 'достатъчно'}).json()['results']][0]['description'], 'Не, имаме достатъчно.')

    def test_the_screens_open(self):
        self.client.force_login(self.boss)
        page = make_page(form_block(), {'type': 'map', 'place': site_pages.SCHOOL})
        self.assertContains(self.client.get(reverse('admin:blog_sitepage_add')), 'Клуб')
        for name in ('', *TEMPLATES):
            self.assertEqual(self.client.get(reverse('admin:blog_sitepage_add'), {'from': name}).status_code, 200)
        self.assertContains(self.client.get(reverse('admin:blog_sitepage_change', args=(page.pk,))), 'Направи копие')
        with patch('blog.site_places.requests.get') as get:
            get.return_value.json.return_value = []
            answer = self.client.post(reverse('admin:blog_sitepage_place'), {'address': 'Никъде 7'}, content_type='application/json')
        self.assertEqual(answer.status_code, 400)

    def test_a_picture_in_a_text_cannot_be_deleted_from_the_library(self):
        item = MediaItem(kind='image', original_name='a.jpg', size=1, file_hash='1' * 64, uploaded_by=self.boss)
        item.file.save('a.jpg', ContentFile(b'1'), save=False)
        item.display.save('a.webp', ContentFile(b'2'), save=False)
        item.save()
        self.addCleanup(item.file.delete, save=False)
        self.addCleanup(item.display.delete, save=False)
        self.assertEqual(item.shown, item.display)
        Posts.objects.create(title='Новина', hook='h', content=f'![Отбор]({item.display.url})', author=self.boss)
        self.client.force_login(self.boss)
        answer = self.client.post(reverse('admin:blog_mediaitem_remove', args=(f'm{item.pk}',)))
        self.assertEqual(answer.status_code, 400)
        self.assertIn('Новина', answer.json()['error'])


class FormTests(TestCase):
    def setUp(self):
        cache.clear()
        self.page = make_page(form_block())
        self.block = self.page.blocks[0]
        self.keys = [row['key'] for row in self.block['questions']]

    def answers(self, *values):
        return dict(zip(self.keys, values or ('Иван Петров', 'ivan@example.com', 'Петък', ['Python', 'измислено'], True)))

    def send(self, answers=None, **extra):
        url = f'/api/pages/{self.page.slug}/form/{self.block["key"]}/'
        return self.client.post(url, {'answers': answers if answers is not None else self.answers(), **extra}, content_type='application/json')

    def change(self, **values):
        self.block.update(values)
        self.page.save()

    def test_an_answer_is_kept_with_its_questions(self):
        self.assertEqual(self.send().status_code, 201)
        answer = FormAnswer.objects.get()
        self.assertEqual([row['answer'] for row in answer.answers], ['Иван Петров', 'ivan@example.com', 'Петък', ['Python'], 'Да'])
        self.assertEqual((answer.title, answer.user, answer.seen), ('Клуб', None, False))
        self.assertEqual(answer.delete_on, timezone.localdate() + timedelta(days=90))

    def test_mistakes_stand_next_to_their_question(self):
        fields = self.send(self.answers('', 'няма', 'Сряда', [], False)).json()['fields']
        self.assertEqual(set(fields), {self.keys[0], self.keys[1], self.keys[2], self.keys[4]})
        self.assertEqual(self.send({'x': 1}).status_code, 400)
        self.assertEqual(self.send([]).status_code, 400)
        self.assertFalse(FormAnswer.objects.exists())

    def test_a_program_that_fills_in_everything_is_not_kept(self):
        self.assertEqual(self.send(website='https://spam.example').status_code, 201)
        self.assertFalse(FormAnswer.objects.exists())

    def test_closed_full_and_only_for_members(self):
        self.change(most=1)
        self.send()
        self.assertIn('Местата свършиха', self.send().json()['detail'])
        self.assertEqual(self.client.get('/api/pages/klub/').json()['blocks'][0]['state'], 'full')
        self.change(most='', closes=later(minutes=-1))
        self.assertIn('приключи', self.send().json()['detail'])
        self.change(closes='', who='members')
        self.assertIn('Влез', self.send().json()['detail'])
        self.page.published = False
        self.page.save()
        self.assertEqual(self.send().status_code, 404)

    def test_the_site_does_not_show_what_is_only_for_the_admin(self):
        block = self.client.get('/api/pages/klub/').json()['blocks'][0]
        self.assertEqual(block['keep'], '3 месеца')
        self.assertNotIn('most', block)

    def test_a_member_answers_once_and_finds_the_answer_in_the_export(self):
        member = person('member')
        self.change(who='members')
        site_forms.send(self.page, self.block['key'], self.answers(), member)
        with self.assertRaises(site_forms.FormRefused):
            site_forms.send(self.page, self.block['key'], self.answers(), member)
        self.assertIn('Иван Петров', json.dumps(build_personal_data_export(member), ensure_ascii=False, default=str))

    def test_answers_are_deleted_on_their_day(self):
        self.send()
        self.send()
        FormAnswer.objects.filter(pk=FormAnswer.objects.first().pk).update(delete_on=timezone.localdate())
        self.assertEqual(cleanup_personal_data(days=90, dry_run=True)['form_answers'], 1)
        cleanup_personal_data(days=90)
        self.assertEqual(FormAnswer.objects.count(), 1)

    def test_the_team_reads_downloads_and_deletes_them(self):
        self.send(self.answers('=HYPERLINK("x")', '', 'Петък', [], True))
        boss, author = person('boss', 'Управление на сайта'), person('author', 'Автори')
        url, params = reverse('admin:blog_formanswer_changelist'), {'page': self.page.pk, 'form': self.block['key']}
        self.client.force_login(author)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin:blog_formanswer_csv'), params).status_code, 403)
        self.client.force_login(boss)
        self.assertContains(self.client.get(url), '1 нов')
        self.assertContains(self.client.get(url, params), 'HYPERLINK')
        self.assertTrue(FormAnswer.objects.get().seen)
        table = self.client.get(reverse('admin:blog_formanswer_csv'), params)
        self.assertIn("\"'=HYPERLINK", table.content.decode())
        self.assertEqual(self.client.post(reverse('admin:blog_formanswer_remove'), params).status_code, 404)  # which ones was not said
        self.client.post(reverse('admin:blog_formanswer_remove'), {**params, 'answer': FormAnswer.objects.get().pk})
        self.assertFalse(FormAnswer.objects.exists())
        self.assertContains(self.client.get(url, params), 'Още няма отговори')

    def test_a_form_saved_before_a_field_was_added_still_works(self):
        for name in ('most', 'closes', 'who'):
            self.block.pop(name)
        self.page.save()
        self.assertEqual(self.client.get('/api/pages/klub/').json()['blocks'][0]['who'], '')
        self.assertEqual(self.send().status_code, 201)
