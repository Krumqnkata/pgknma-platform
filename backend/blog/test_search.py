"""The search of the site: forms of the words, any order, mistakes, and what is nearest when nothing fits."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from . import accounts, search, site_content
from .models import BellSongSuggestion, Category, Event, MemeOfWeek, Posts, SiteSettings


class SearchTests(TestCase):
    def setUp(self):
        SiteSettings.objects.get_or_create(pk=1)
        self.author = User.objects.create_user('krumqnkata', 'k@example.com', 'x')
        self.visit = self.post('На гости в София', 'Ученици разгледаха сградата', 'Посетихме Народното събрание и говорихме с кмета на Стара Загора.')
        self.photo = self.post('Есента през обектива', 'Победители', 'Завърши училищният фотоконкурс. Имаше и ИТ клуб с Arduino и Discord.')

    def post(self, title, hook='Кратко', content='Текст', **values):
        return Posts.objects.create(title=title, hook=hook, content=content, author=self.author, published=True, allowed=True, **values)

    def event(self, title, days, **values):
        return Event.objects.create(title=title, start_datetime=timezone.now() + timedelta(days=days), **{'location': 'Двор', 'category': 'Other', 'description': 'Ела', 'attendees_text': 'Всички', **values})

    def found(self, query):
        return [row['title'] for row in self.client.get('/api/search/', {'q': query}).json()['results']]

    def test_the_forms_of_the_words_in_any_order(self):
        for query in ('народно събрание', 'събранието народното', 'КМЕТ НА СТАРА ЗАГОРА', 'narodno sybranie', 'народно  събрание!'):
            self.assertEqual(self.found(query)[0], self.visit.title, query)

    def test_a_word_written_as_two_and_letters_of_two_alphabets(self):
        for query in ('фото конкурс', 'фотоконкурс', 'it club', 'ит клуб', 'ардуино', 'arduino', 'дискорд', 'discord'):
            self.assertIn(self.photo.title, self.found(query), query)

    def test_a_mistake_in_the_word(self):
        self.post('Английски без граници')
        self.assertEqual(self.found('англиски')[0], 'Английски без граници')
        self.assertEqual(self.found('хххххх'), [])

    def test_what_is_nearest_is_said_to_be_only_near(self):
        self.event('Коледна ваканция', 3)
        self.assertTrue(self.client.get('/api/search/', {'q': 'коледна ваканция'}).json()['exact'])
        answer = self.client.get('/api/search/', {'q': 'лятна ваканция'}).json()
        self.assertEqual((answer['exact'], answer['results'][0]['title']), (False, 'Коледна ваканция'))

    def test_the_title_comes_before_the_text_and_what_is_coming_before_what_is_over(self):
        self.post('Друго', content='В текста пише олимпиада.')
        self.post('Олимпиада по физика')
        self.event('Олимпиада миналата седмица', -7)
        self.event('Олимпиада след месец', 30)
        self.event('Олимпиада утре', 1)
        self.assertEqual(self.found('олимпиада'), ['Олимпиада утре', 'Олимпиада след месец', 'Олимпиада по физика', 'Олимпиада миналата седмица', 'Друго'])

    def test_the_place_of_the_words_is_shown(self):
        long = self.post('Дълга', content='Нещо друго. ' * 40 + 'Накрая дойде Дядо Коледа с подаръци.')
        [row] = [row for row in self.client.get('/api/search/', {'q': 'подарък'}).json()['results'] if row['id'] == long.pk]
        self.assertIn('Дядо Коледа с подаръци', row['description'])
        [row] = self.client.get('/api/search/', {'q': 'обектива'}).json()['results']
        self.assertEqual(row['description'], 'Победители')

    def test_only_what_anybody_may_see(self):
        self.post('Скрита тайна', published_at=timezone.now() + timedelta(days=1))
        Posts.objects.create(title='Чернова тайна', hook='h', content='c')
        BellSongSuggestion.objects.create(title='Тайна песен', link='https://example.com', status='pending')
        self.assertEqual(self.found('тайна'), [])
        self.assertNotIn('/easter-egg', [row['url'] for row in self.client.get('/api/search/', {'q': 'балкански'}).json()['results']])  # his page is a surprise
        song = BellSongSuggestion.objects.create(title='Весела песничка', link='https://example.com', status='approved')
        meme = MemeOfWeek.objects.create(title='Веселото меме', status='approved')
        self.assertEqual(set(self.found('весело')), {song.title, meme.title})
        SiteSettings.objects.get().save()
        SiteSettings.objects.filter(pk=1).update(enable_bell_suggestions=False, enable_meme_of_the_week=False)
        search._forget(None)
        self.assertEqual(self.found('весело'), [])

    def test_the_questions_and_the_pages_are_found_and_lead_to_the_right_place(self):
        question = site_content.load('faq')['questions'][0]
        [row] = [row for row in self.client.get('/api/search/', {'q': question['question']}).json()['results'] if row['title'] == question['question']]
        self.assertEqual((row['kind'], row['url']), ('question', f'/faq#{question["id"]}'))
        contact = [row['url'] for row in self.client.get('/api/search/', {'q': 'контакти'}).json()['results']]
        self.assertEqual(contact.count('/contact'), 1)

    def test_the_list_of_the_news_searches_the_same_way_and_by_author(self):
        found = lambda query: [row['id'] for row in self.client.get('/api/posts/', {'view': 'cards', 'search': query}).json()]  # noqa: E731
        self.assertEqual(found('народно събрание'), [self.visit.pk])
        self.assertEqual(set(found('krumqnkata')), {self.visit.pk, self.photo.pk})
        accounts.stop(self.author)
        search._forget(None)
        self.assertEqual(found('krumqnkata'), [])
        category = Category.objects.create(full_name='Роботика', short_name='robo')
        self.photo.categories.add(category)
        self.assertEqual(found('роботиката'), [self.photo.pk])

    def test_the_words_are_read_once_a_minute(self):
        self.found('народно')
        with self.assertNumQueries(1):  # the settings, for a site that is stopped
            self.found('събрание')
        with patch('blog.search.time.monotonic', return_value=search.index().made + search.KEPT + 1):
            before = search._index
            self.assertIsNot(search.index(), before)
