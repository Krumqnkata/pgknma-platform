"""A body that is not a JSON object is a mistake of the sender (400), never a fault of the site (500)."""

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

# The addresses that answered such a body with 500 before blog/parsers.py (the check of 1 January 2027).
ADDRESSES = (
    '/api/auth/token/', '/api/auth/google/', '/api/auth/google/link/', '/api/auth/profile/email/',
    '/api/auth/profile/email/letter/', '/api/auth/profile/return/', '/api/auth/profile/change-password/',
    '/api/auth/validate-password/', '/api/notifications/read-all/', '/api/notifications/archive-read/',
    '/api/pencil/', '/api/push/subscription/',
)
BODIES = ('[]', '["password"]', '"text"', '1', 'true', 'null')


class RequestBodyTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(User.objects.create_superuser('owner', 'owner@example.com', 'A-strong-test-password-2026'))

    def test_a_body_that_is_not_an_object_is_refused_with_400(self):
        for address in ADDRESSES:
            for body in BODIES:
                with self.subTest(address=address, body=body):
                    cache.clear()  # the limits of the addresses are not what is tested here
                    send = self.client.put if address.endswith('change-password/') else self.client.post
                    answer = send(address, body, content_type='application/json')
                    self.assertEqual(answer.status_code, 400)

    def test_the_password_check_takes_only_text(self):
        for password in (123, ['a'], {'a': 1}, None):
            with self.subTest(password=password):
                answer = self.client.post('/api/auth/validate-password/', {'password': password}, format='json')
                self.assertEqual((answer.status_code, answer.data['is_valid']), (400, False))
