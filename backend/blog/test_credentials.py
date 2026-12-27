"""A password for people with Google, another e-mail with a letter, a sign-in with the e-mail, and names that are not e-mails."""

import re
import time
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from . import accounts, turnstile
from .data_retention import cleanup_personal_data
from .models import BlogLoginSession, EmailVerificationToken, GoogleIdentity, Notification, UserProfile

GOOGLE = 'blog.auth.id_token.verify_oauth2_token'


class CredentialsCase(TestCase):
    def setUp(self):
        cache.clear()
        self.ani = User.objects.create_user('ani', 'ani@example.com', 'Stara-Parola-9')
        self.google = User.objects.create_user('goog', 'goog@example.com')
        GoogleIdentity.objects.create(user=self.google, issuer='https://accounts.google.com', subject='g-1', email_at_link_time='goog@example.com')
        UserProfile.objects.update(email_verified=True)

    def api(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def sign_in(self, name, password, client=None):
        with patch('blog.serializer.ask_turnstile', return_value=turnstile.OK):
            return (client or APIClient()).post('/api/auth/token/', {'username': name, 'password': password, 'captcha_answer': 'x'}, format='json')

    def claims(self, subject='g-1', age=0):
        return patch(GOOGLE, return_value={'iss': 'https://accounts.google.com', 'sub': subject, 'iat': time.time() - age})

    def told(self, user):
        return list(Notification.objects.filter(user=user, category='security_account').order_by('pk').values_list('text', flat=True))


class PasswordTests(CredentialsCase):
    URL = '/api/auth/profile/change-password/'
    NEW = {'new_password': 'Nova-Parola-77', 'new_password_confirm': 'Nova-Parola-77'}

    def test_who_signs_in_with_google_gets_a_password_after_google_says_who_it_is(self):
        client = self.api(self.google)
        with patch(GOOGLE, side_effect=ValueError('bad')):
            self.assertEqual(client.put(self.URL, self.NEW, format='json').status_code, 400)
        for wrong in ({'subject': 'somebody'}, {'age': 3600}):
            with self.claims(**wrong):
                answer = client.put(self.URL, {**self.NEW, 'google_credential': 'c'}, format='json')
            self.assertEqual(answer.status_code, 400, wrong)
            self.assertIn('Google', answer.data['detail'])
        with self.claims():
            answer = client.put(self.URL, {**self.NEW, 'google_credential': 'c'}, format='json')
        self.assertEqual(answer.status_code, 200, answer.data)
        self.assertTrue(answer.data['user']['has_password'])
        self.assertEqual(self.told(self.google), ['На профила Ви беше сложена парола. Вече можете да влизате и с нея.'])
        self.assertEqual(self.sign_in('goog', 'Nova-Parola-77').status_code, 200)

    def test_this_device_stays_signed_in_and_the_others_do_not(self):
        here, there = (self.sign_in('ani', 'Stara-Parola-9').data for _ in range(2))
        client, other = APIClient(), APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {here["access"]}')
        other.credentials(HTTP_AUTHORIZATION=f'Bearer {there["access"]}')
        self.assertEqual(client.put(self.URL, {**self.NEW, 'current_password': 'грешна'}, format='json').data['current_password'], ['Грешна парола.'])
        answer = client.put(self.URL, {**self.NEW, 'current_password': 'Stara-Parola-9'}, format='json')
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(client.get('/api/auth/profile/email/').status_code, 401)
        self.assertEqual(other.get('/api/auth/profile/email/').status_code, 401)
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {answer.data["access"]}')
        self.assertEqual(client.get('/api/auth/profile/email/').status_code, 200)
        self.assertEqual(client.post('/api/auth/token/refresh/', {'refresh': answer.data['refresh']}, format='json').status_code, 200)
        self.assertEqual(BlogLoginSession.objects.filter(user=self.ani, revoked_at=None).count(), 1)

    def test_the_password_cannot_be_guessed_from_a_phone_left_unlocked(self):
        client = self.api(self.ani)
        tries = [client.put(self.URL, {'current_password': f'Parola-{number}', 'new_password': 'Nova-Parola-77', 'new_password_confirm': 'Nova-Parola-77'}, format='json').status_code for number in range(11)]
        self.assertEqual(tries, [400] * 10 + [429])

    def test_the_two_new_passwords_have_to_be_the_same(self):
        answer = self.api(self.ani).put(self.URL, {**self.NEW, 'new_password_confirm': 'x', 'current_password': 'Stara-Parola-9'}, format='json')
        self.assertEqual(answer.status_code, 400)


class EmailTests(CredentialsCase):
    URL = '/api/auth/profile/email/'

    def ask(self, email='nov@example.com', user=None, **extra):
        return self.api(user or self.ani).post(self.URL, {'new_email': email, 'current_password': 'Stara-Parola-9', **extra}, format='json')

    def key(self, letter, name):
        return re.search(rf'/verify-email#{name}=([\w:.-]+)', letter.body)[1]

    def press(self, **data):
        return APIClient().post(f'{self.URL}letter/', data, format='json')

    def test_the_new_address_counts_only_after_its_letter_is_opened(self):
        answer = self.ask('Nov@Example.com')
        self.assertEqual((answer.status_code, answer.data['email'], answer.data['waits']), (200, 'ani@example.com', 'nov@example.com'))
        [letter] = mail.outbox
        self.assertEqual((letter.to, 'ani' in letter.body), (['nov@example.com'], True))
        self.assertEqual(self.press(new='грешен').data['result'], 'invalid')
        self.assertEqual(self.press(new=self.key(letter, 'new')).data['result'], 'changed')
        self.assertEqual(self.press(new=self.key(letter, 'new')).data['result'], 'changed')  # pressed twice
        self.ani.refresh_from_db()
        self.assertEqual(self.ani.email, 'nov@example.com')
        self.assertEqual(self.told(self.ani), ['Имейлът на профила Ви е сменен.'])
        self.assertEqual(self.sign_in('nov@example.com', 'Stara-Parola-9').status_code, 200)
        self.assertEqual(self.sign_in('ani@example.com', 'Stara-Parola-9').status_code, 401)

    def test_the_old_address_can_take_it_back(self):
        self.ask()
        self.press(new=self.key(mail.outbox[0], 'new'))
        warning = mail.outbox[1]
        self.assertEqual((warning.to, 'no***@example.com' in warning.body, 'nov@example.com' in warning.body), (['ani@example.com'], True, False))
        self.sign_in('ani', 'Stara-Parola-9')
        self.assertEqual(self.press(old='x').status_code, 400)
        self.assertEqual(self.press(old=self.key(warning, 'old')).data['result'], 'returned')
        self.ani.refresh_from_db()
        self.assertEqual((self.ani.email, BlogLoginSession.objects.filter(user=self.ani, revoked_at=None).count()), ('ani@example.com', 0))
        with patch('django.core.signing.time.time', return_value=time.time() + 15 * 86400):
            self.assertEqual(self.press(old=self.key(warning, 'old')).data['result'], 'invalid')

    def test_it_is_really_the_person_and_the_address_is_free(self):
        self.assertEqual(self.ask(current_password='грешна').data['current_password'], ['Грешна парола.'])
        self.assertIn('друг профил', str(self.ask('goog@example.com').data['new_email']))
        self.assertIn('имате сега', str(self.ask('ANI@example.com').data['new_email']))
        self.assertEqual(self.ask('не е имейл').status_code, 400)
        self.assertEqual(self.ask(user=self.google, current_password='').status_code, 400)
        self.assertEqual(mail.outbox, [])
        with self.claims():
            self.assertEqual(self.ask(user=self.google, google_credential='c').status_code, 200)

    def test_an_address_taken_meanwhile_and_an_old_letter(self):
        self.ask()
        key = self.key(mail.outbox[0], 'new')
        other = User.objects.create_user('vtori', 'nov@example.com')
        self.assertEqual(self.press(new=key).data['result'], 'taken')
        other.delete()
        EmailVerificationToken.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.press(new=key).data['result'], 'invalid')
        self.assertEqual(self.api(self.ani).get(self.URL).data['waits'], '')
        # The policy says so: an address that nobody has confirmed goes with its letter.
        cleanup_personal_data(days=90, now=timezone.now())
        self.assertFalse(EmailVerificationToken.objects.exists())

    def test_a_second_try_takes_the_place_of_the_first_and_it_may_be_given_up(self):
        self.ask('greshen@example.com')
        self.ask('nov@example.com')
        self.assertEqual(self.press(new=self.key(mail.outbox[0], 'new')).data['result'], 'invalid')
        self.assertEqual(self.api(self.ani).delete(self.URL).data['waits'], '')
        self.assertEqual(self.press(new=self.key(mail.outbox[1], 'new')).data['result'], 'invalid')

    def test_only_a_few_letters_in_a_day_and_nothing_waits_for_one_that_was_not_sent(self):
        self.assertEqual([self.ask(f'n{number}@example.com').status_code for number in range(4)], [200, 200, 200, 400])
        cache.clear()
        with patch('blog.accounts.EmailMultiAlternatives.send', side_effect=OSError):
            self.assertEqual(self.ask().status_code, 400)
        self.assertEqual(self.api(self.ani).get(self.URL).data['waits'], '')

    def test_a_sign_in_with_google_does_not_throw_the_letter_away(self):
        from .email_verification import mark_google_email_verified, verify_email_token

        self.ask()
        mark_google_email_verified(self.ani)
        key = self.key(mail.outbox[0], 'new')
        self.assertEqual(verify_email_token(key), 'invalid')  # not the button of a registration
        self.assertEqual(self.press(new=key).data['result'], 'changed')


class SignInTests(CredentialsCase):
    def test_with_the_name_or_with_the_email(self):
        for name in ('ani', 'ani@example.com', ' ANI@Example.com '):
            self.assertEqual(self.sign_in(name, 'Stara-Parola-9').status_code, 200, name)
        for name, password in (('ani@example.com', 'грешна'), ('nyama@example.com', 'Stara-Parola-9'), ('goog@example.com', '')):
            self.assertIn(self.sign_in(name, password).status_code, (400, 401), name)

    def test_an_address_of_two_accounts_is_the_one_that_has_confirmed_it(self):
        second = User.objects.create_user('vtori', 'ani@example.com', 'Vtora-Parola-9')
        self.assertEqual(accounts.sign_in_name('ani@example.com'), 'ani@example.com')
        UserProfile.objects.filter(user=second).update(email_verified=False)
        self.assertEqual(accounts.sign_in_name('ani@example.com'), 'ani')

    def test_a_name_that_looks_like_the_email_of_another_person_does_not_get_in_the_way(self):
        User.objects.create_user('ani@example.com', 'x@example.com', 'Chuzhda-Parola-9')
        self.assertEqual(self.sign_in('ani@example.com', 'Stara-Parola-9').data['user']['username'], 'ani')
        self.assertEqual(self.api(self.ani).put('/api/auth/profile/change-username/', {'new_username': 'a@b.bg', 'current_password': 'Stara-Parola-9'}, format='json').status_code, 400)
        self.assertEqual(APIClient().get('/api/auth/check-username/', {'username': 'a@b.bg'}).status_code, 400)

    def test_a_stopped_account_comes_back_with_the_email_too(self):
        accounts.stop(self.ani)
        self.assertIsNotNone(self.sign_in('ani@example.com', 'Stara-Parola-9').data['returned'])

    def test_the_admin_takes_the_email_as_well(self):
        User.objects.create_superuser('shef', 'shef@example.com', 'Shef-Parola-9')
        answer = self.client.post(reverse('admin:login'), {'username': 'shef@example.com', 'password': 'Shef-Parola-9'})
        self.assertEqual(answer.status_code, 302)
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)

    def test_the_session_goes_on_after_another_name(self):
        access = self.sign_in('ani', 'Stara-Parola-9').data['access']
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        self.assertEqual(client.put('/api/auth/profile/change-username/', {'new_username': 'aneta', 'current_password': 'Stara-Parola-9'}, format='json').status_code, 200)
        self.assertEqual(client.get('/api/auth/profile/email/').status_code, 200)
