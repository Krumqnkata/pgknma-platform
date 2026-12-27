"""The weekly question for guests, why the answer is right, and the questions that are over."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .ai.polls import publish_draft
from .models import PollAnswer, PollDraft, PollOption, PollQuestion, SiteSettings


class PastPollsTests(TestCase):
    def setUp(self):
        SiteSettings.objects.get_or_create(pk=1)
        self.ani = User.objects.create_user('ani', 'ani@example.com', 'x')
        self.poll = self.make('Коя е столицата?', 0)

    def make(self, title, weeks_ago):
        start = timezone.now() - timedelta(days=7 * weeks_ago + 1)
        poll = PollQuestion.objects.create(title=title, explanation='Защото е столица от 1879 г.', start_date=start, end_date=start + timedelta(days=7))
        for key, text in (('a', 'Пловдив'), ('b', 'София')):
            PollOption.objects.create(question=poll, key=key, text=text, is_correct=key == 'b')
        return poll

    def api(self, user=None):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def test_a_guest_sees_the_question_without_the_answer(self):
        seen = self.api().get('/api/poll/status/')
        self.assertEqual((seen.status_code, seen.data['question']['title'], seen.data['last_result'], seen.data['is_locked']), (200, 'Коя е столицата?', None, False))
        self.assertNotIn('1879', str(seen.data))
        self.assertNotIn('is_correct', str(seen.data))
        option = self.poll.options.get(key='b')
        self.assertEqual(self.api().post('/api/poll/submit/', {'question': self.poll.pk, 'selected_option': option.pk}, format='json').status_code, 401)

    def test_why_it_is_right_comes_with_the_answer_and_stays(self):
        self.assertNotIn('1879', str(self.api(self.ani).get('/api/poll/status/').data))
        answer = self.api(self.ani).post('/api/poll/submit/', {'question': self.poll.pk, 'selected_option': self.poll.options.get(key='a').pk}, format='json')
        result = {'questionId': self.poll.pk, 'selected': 'a', 'correct': 'b', 'explanation': 'Защото е столица от 1879 г.'}
        self.assertEqual((answer.status_code, answer.data['last_result']), (201, result))
        self.assertEqual(self.api(self.ani).get('/api/poll/status/').data['last_result'], result)

    def test_the_questions_that_are_over_some_at_a_time(self):
        past = [self.make(f'Въпрос {number}', number) for number in range(1, 9)]
        PollAnswer.objects.create(user=self.ani, question=past[0], selected_option=past[0].options.get(key='b'))
        PollAnswer.objects.create(user=User.objects.create_user('boris'), question=past[0], selected_option=past[0].options.get(key='a'))
        first = self.api(self.ani).get('/api/poll/history/').data
        self.assertEqual([row['title'] for row in first['results']], [f'Въпрос {number}' for number in range(1, 7)])
        self.assertTrue(first['has_more'])
        newest = first['results'][0]
        self.assertEqual((newest['correct'], newest['selected'], newest['answers'], newest['right_answers']), ('b', 'b', 2, 1))
        second = self.api().get('/api/poll/history/', {'page': 2}).data
        self.assertEqual(([row['selected'] for row in second['results']], second['has_more']), ([None, None], False))
        for page in ('0', 'x', '-1', '99999999'):
            self.assertEqual(self.api().get('/api/poll/history/', {'page': page}).status_code, 200, page)

    def test_a_page_of_them_asks_the_database_the_same_number_of_times(self):
        self.make('Едно', 1)
        with self.assertNumQueries(4):  # the site is not stopped, the settings, the questions, the answers
            APIClient().get('/api/poll/history/')
        for number in range(2, 7):
            self.make(f'Още {number}', number)
        with self.assertNumQueries(4):
            APIClient().get('/api/poll/history/')

    def test_nothing_is_shown_when_the_polls_are_off(self):
        SiteSettings.objects.update(enable_weekly_poll=False)
        self.assertEqual([self.api().get(f'/api/poll/{part}/').status_code for part in ('status', 'history')], [404, 404])

    def test_the_explanation_of_a_draft_is_corrected_and_goes_with_the_question(self):
        monday = timezone.localdate() + timedelta(days=14 - timezone.localdate().weekday())
        draft = PollDraft.objects.create(
            week_start=monday, title='Тест', task_description='?', option_a='1', option_b='2', option_c='3', option_d='4', correct_key='a', explanation='Груба грешка',
        )
        self.client.force_login(User.objects.create_superuser('shef', 's@example.com', 'x'))
        url = reverse('admin:blog_polldraft_change', args=(draft.pk,))
        self.assertContains(self.client.get(url), 'name="explanation"')
        self.client.post(url, {'title': 'Тест', 'task_description': '?', 'option_a': '1', 'option_b': '2', 'option_c': '3', 'option_d': '4', 'correct_key': 'a', 'explanation': 'Вярното'})
        self.assertEqual(publish_draft(draft).explanation, 'Вярното')
