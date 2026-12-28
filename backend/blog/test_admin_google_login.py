"""The way into the admin with Google: who comes in, who does not, and that nobody can be sent in by somebody else."""

import json
from io import BytesIO
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from .auth import GoogleAuthError

LOGIN = reverse('admin:login')


@override_settings(GOOGLE_CLIENT_ID='our-client', GOOGLE_CLIENT_SECRET='our-secret')
class GoogleLoginTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user('redaktor', is_staff=True)

    def start(self):
        """Opens the button and gives the state that Google has to send back."""
        answer = self.client.get(reverse('admin_google_login'))
        address = urlsplit(answer.url)
        self.assertEqual((answer.status_code, address.scheme, address.netloc), (302, 'https', 'accounts.google.com'))
        self.asked = {key: value[0] for key, value in parse_qs(address.query).items()}
        return self.asked['state']

    def come_back(self, state, user=None, *, code='the-code', tokens=None, error=None):
        """What happens after the person has chosen a profile in Google."""
        tokens = {'id_token': 'signed-by-google'} if tokens is None else tokens
        with (
            patch('blog.admin_auth.urlopen', side_effect=error or (lambda request, timeout: self.requests.append(request) or BytesIO(json.dumps(tokens).encode()))),
            patch('blog.admin_auth.verify_google_credential', side_effect=None if user else GoogleAuthError('не'), return_value=(user, False)),
        ):
            self.requests = []
            return self.client.get(reverse('admin_google_login_callback'), {'code': code, 'state': state})

    def refused(self, answer, words):
        self.assertRedirects(answer, LOGIN, fetch_redirect_response=False)  # the words are shown only once
        self.assertContains(self.client.get(LOGIN), words)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_somebody_of_the_team_comes_in(self):
        state = self.start()
        self.assertEqual((self.asked['client_id'], self.asked['response_type'], self.asked['scope']), ('our-client', 'code', 'openid email profile'))
        self.assertTrue(self.asked['redirect_uri'].endswith(reverse('admin_google_login_callback')))
        self.assertRedirects(self.come_back(state, self.staff), reverse('admin:index'))
        self.assertEqual(self.client.session['_auth_user_id'], str(self.staff.pk))
        [request] = self.requests
        sent = {key: value[0] for key, value in parse_qs(request.data.decode()).items()}
        self.assertEqual(request.full_url, 'https://oauth2.googleapis.com/token')
        self.assertEqual((sent['code'], sent['client_secret'], sent['redirect_uri']), ('the-code', 'our-secret', self.asked['redirect_uri']))

    def test_the_answer_must_belong_to_this_browser_and_works_once(self):
        """Otherwise a link could bring somebody into another person's profile."""
        for state in ('', 'invented', None):
            self.start()
            with self.subTest(state=state):
                self.refused(self.come_back(state or '', self.staff), 'прекъсна')
                self.assertEqual(self.requests, [])  # Google is not even asked
        state = self.start()
        self.come_back(state, self.staff)
        self.client.logout()
        self.refused(self.come_back(state, self.staff), 'прекъсна')
        self.refused(self.come_back(self.start(), self.staff, code=''), 'прекъсна')

    def test_people_who_are_not_in_the_team_stay_out(self):
        stopped = User.objects.create_user('bivsh', is_staff=True, is_active=False)
        for user in (User.objects.create_user('uchenik'), stopped):
            with self.subTest(user=user.username):
                self.refused(self.come_back(self.start(), user), 'няма достъп до админ панела')

    def test_what_is_said_when_google_does_not_help(self):
        self.refused(self.come_back(self.start(), self.staff, error=OSError('няма мрежа')), 'Няма връзка с Google')
        self.refused(self.come_back(self.start(), self.staff, tokens={'error': 'invalid_grant'}), 'Google не потвърди профила ви')
        self.refused(self.come_back(self.start(), None), 'Google не потвърди профила ви')

    def test_without_the_keys_nobody_is_sent_to_google(self):
        with override_settings(GOOGLE_CLIENT_ID=''):
            self.refused(self.client.get(reverse('admin_google_login')), 'временно не е достъпен')
        state = self.start()
        with override_settings(GOOGLE_CLIENT_SECRET=''):
            self.refused(self.come_back(state, self.staff), 'временно не е достъпен')
        self.assertEqual(self.client.post(reverse('admin_google_login')).status_code, 405)
