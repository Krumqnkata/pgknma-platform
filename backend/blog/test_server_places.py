"""The robot must not stop the site: how many places the server has and how many of them the assistant may take."""

from threading import BoundedSemaphore
from unittest.mock import patch

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase
from waitress.adjustments import Adjustments
from waitress.runner import run

from .ai import assistant
from .ai.assistant import BUSY_TEXT, answer_question
from .ai.client import AIUnavailable
from .test_ai_assistant import AI_KEYS, enable_assistant, fake_cloudflare


class ServerTests(SimpleTestCase):
    def test_the_command_of_the_service_starts_with_enough_places(self):
        started = {}
        run(['waitress-serve', '--host=127.0.0.1', '--port=8000', 'cms.wsgi:application'], _serve=lambda app, **said: started.update(threads=Adjustments(**said).threads))
        self.assertEqual(started['threads'], settings.SERVER_THREADS)
        run(['waitress-serve', '--host=127.0.0.1', '--threads=7', 'cms.wsgi:application'], _serve=lambda app, **said: started.update(threads=Adjustments(**said).threads))
        self.assertEqual(started['threads'], 7)  # what the service says is stronger
        self.assertLess(settings.AI_ASSISTANT_AT_ONCE, settings.SERVER_THREADS)


@override_settings(**AI_KEYS)
class SeatTests(APITestCase):
    def setUp(self):
        self.site_settings = enable_assistant()
        self.reserved = []

    def ask(self, question='Какво ново в роботиката?'):
        return answer_question(question, site_settings=self.site_settings, reserve_ai=lambda: self.reserved.append(1) or True)

    def test_a_question_without_a_place_gets_a_polite_answer_and_costs_nothing(self):
        seats = BoundedSemaphore(1)
        seats.acquire()
        post, calls = fake_cloudflare()
        with patch.object(assistant, '_seats', seats), patch.object(assistant, 'SEAT_SECONDS', 0.01), patch('blog.ai.client.requests.post', side_effect=post):
            busy = self.ask()
            ready = self.ask('кога почва 3 час?')
        self.assertEqual((busy.answer, busy.answer_source, busy.rule_key), (BUSY_TEXT, 'none', 'busy'))
        self.assertIn('09:50', ready.answer)  # what the site knows by itself is answered at once
        self.assertEqual((self.reserved, calls['chat']), ([], []))

    def test_the_place_is_free_again_also_after_a_mistake(self):
        seats = BoundedSemaphore(1)
        with patch.object(assistant, '_seats', seats), patch('blog.ai.assistant.run_chat', side_effect=AIUnavailable('няма връзка')) as chat:
            self.ask()
            self.ask()
        self.assertEqual(chat.call_count, 2)
        self.assertEqual(chat.call_args.kwargs['seconds'], assistant.ANSWER_SECONDS)
        with patch.object(assistant, '_seats', seats), patch('blog.ai.assistant.run_chat', side_effect=ZeroDivisionError), self.assertRaises(ZeroDivisionError):
            self.ask()
        self.assertTrue(seats.acquire(blocking=False))
