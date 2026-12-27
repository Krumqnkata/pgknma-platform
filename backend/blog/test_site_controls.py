"""What moved from the code of the site to the admin: limits, switches and more texts."""

import copy
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from . import site_content
from .throttling import TrustedProxyAnonRateThrottle
from .models import BellSongSuggestion, ContactSubmission, Posts, SiteSettings

User = get_user_model()


class CheckTests(SimpleTestCase):
    def errors(self, name, **changes):
        return site_content.clean_document(name, {**copy.deepcopy(site_content.DEFAULTS[name]), **changes})[1]

    def test_the_screen_keeps_at_least_one_part(self):
        hidden = [{'key': key, 'visible': False} for key in site_content.TV_SECTIONS]
        self.assertIn('sections', self.errors('tv', sections=hidden))
        self.assertIn('seconds', self.errors('tv', seconds=2))
        self.assertEqual(self.errors('tv', seconds=30, sections=hidden[:1]), {})

    def test_the_map_needs_a_real_point(self):
        self.assertIn('map', self.errors('contact', map={'address': 'Училище', 'lat': 142, 'lon': 25}))
        self.assertIn('map', self.errors('contact', map='Стара Загора'))
        self.assertEqual(self.errors('contact', map={'address': 'Училище', 'lat': '42.4', 'lon': 25.6}), {})

    def test_lists_stay_short_and_not_empty(self):
        self.assertIn('reasons', self.errors('contact', reasons=[]))
        self.assertIn('not_found', self.errors('jokes', not_found=['а'] * 26))
        self.assertIn('riddle_answers', self.errors('patron', riddle_answers=[' ']))


class LimitTests(TestCase):
    def setUp(self):
        self.settings_record, _ = SiteSettings.objects.get_or_create(pk=1)
        self.user = User.objects.create_user('ani', 'ani@example.com', 'x')
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def change(self, **values):
        SiteSettings.objects.filter(pk=1).update(**values)

    def song(self, link='https://www.youtube.com/watch?v=dQw4w9WgXcQ'):
        return self.client.post('/api/bell-song-suggestions/submit/', {'title': 'Песен', 'link': link, 'slot': 'morning'}, format='json')

    def test_only_accepted_songs_are_counted(self):
        self.change(songs_per_day=2)
        self.assertEqual([self.song('https://example.com/x').status_code for _ in range(4)], [400] * 4)
        self.assertEqual([self.song(f'https://youtu.be/dQw4w9WgXc{number}').status_code for number in range(3)], [201, 201, 429])
        self.assertIn('до 2 песни', str(self.song().data))
        self.assertEqual(BellSongSuggestion.objects.count(), 2)

    def test_a_song_may_be_shared_in_any_usual_way(self):
        self.change(songs_per_day=30)
        for link, kept in {
            'https://music.youtube.com/watch?v=dQw4w9WgXcQ&si=abc': 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
            'https://youtube.com/shorts/dQw4w9WgXcQ?feature=share': 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
            'https://youtu.be/dQw4w9WgXcQ?t=43': 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
            'https://open.spotify.com/intl-bg/track/4uLU6hMCjMI75M1A2tKUQC?si=x': 'https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC',
        }.items():
            answer = self.song(link)
            self.assertEqual((answer.status_code, answer.data.get('link')), (201, kept), link)
            BellSongSuggestion.objects.all().delete()  # the same song is taken once
        for link in ('https://www.youtube.com/@pgknma', 'https://www.youtube.com/playlist?list=PL1234567890', 'https://spotify.link/abc', 'https://youtube.com.example.com/watch?v=dQw4w9WgXcQ'):
            self.assertEqual(self.song(link).status_code, 400, link)

    def test_comments_can_be_stopped_and_the_old_ones_stay(self):
        post = Posts.objects.create(title='Новина', hook='Кратко', content='Текст', published=True, allowed=True)
        url = f'/api/posts/{post.pk}/comments/'
        self.assertEqual(self.client.post(f'{url}add/', {'content': 'Здравейте'}, format='json').status_code, 201)
        self.change(enable_comments=False)
        answer = self.client.post(f'{url}add/', {'content': 'Още'}, format='json')
        self.assertEqual((answer.status_code, str(answer.data['detail'])), (403, 'Коментарите са спрени за момента.'))
        self.assertEqual(len(self.client.get(url).data), 1)

    def test_the_site_learns_the_limits(self):
        self.change(meme_max_mb=3, enable_push_prompt=False)
        found = self.client.get('/api/site-status/').json()
        self.assertEqual((found['meme_max_mb'], found['enable_push_prompt'], found['enable_comments']), (3, False, True))


class ReasonTests(TestCase):
    def send(self, reason):
        return APIClient().post('/api/contact/', {'name': 'Ани', 'email': 'a@example.com', 'message': 'Как да кандидатствам?', 'reason': reason}, format='json')

    def test_the_reasons_come_from_the_admin(self):
        self.client.force_login(User.objects.create_superuser('shef', 's@example.com', 'x'))
        data = {**site_content.load('contact'), 'reasons': ['Прием 2027', 'Друго']}
        answer = self.client.post(reverse('admin:blog_sitecontent_edit', args=('contact',)), json.dumps({'data': data}), content_type='application/json')
        self.assertEqual(answer.status_code, 200, answer.content)
        self.assertEqual(self.send('Прием 2027').status_code, 201)
        self.assertEqual(self.send('Общо запитване').status_code, 400)
        self.assertEqual(ContactSubmission.objects.get().reason, 'Прием 2027')
        self.assertContains(self.client.get(reverse('admin:blog_contactsubmission_changelist')), 'Прием 2027')


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'crowd'}})
class CrowdTests(TestCase):
    """The whole school comes from one address."""

    def setUp(self):
        cache.clear()
        SiteSettings.objects.get_or_create(pk=1)
        self.visitor = APIClient()

    def test_two_classes_can_open_the_site_at_once(self):
        answers = {self.visitor.get('/api/events/').status_code for _ in range(400)}
        self.assertEqual(answers, {200})

    def test_counting_the_visits_does_not_use_up_the_rest(self):
        for _ in range(150):
            self.assertEqual(self.visitor.post('/api/analytics/action/', {'kind': 'search', 'detail': 'x'}, format='json').status_code, 204)
        self.assertNotEqual(self.visitor.post('/api/contact/', {}, format='json').status_code, 429)

    def test_a_flood_is_still_stopped(self):
        with patch.dict(TrustedProxyAnonRateThrottle.THROTTLE_RATES, {'anon_read': '5/minute'}):
            answers = [self.visitor.get('/api/events/').status_code for _ in range(7)]
        self.assertEqual(answers, [200] * 5 + [429] * 2)
