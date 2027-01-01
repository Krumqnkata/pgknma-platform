"""The letters of the site: who sends them, whether they go out, and their words in the admin."""

import json
from datetime import timedelta
from unittest.mock import Mock, patch

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import letters, mailing, site_content, system_status
from .ai.secrets import decrypt, encrypt
from .models import MailSettings, SiteContent

SERVER = {'DEFAULT_FROM_EMAIL': 'PGKNMA Blog <noreply@pgknma.space>', 'EMAIL_VERIFICATION_REPLY_TO': 'support@pgknma.space', 'RESEND_API_KEY': 'key-of-the-server'}


def refusal(status, name, message):
    error = RuntimeError(f'Resend API response {status}')
    error.status_code, error.response = status, Mock(text=json.dumps({'name': name, 'message': message}))
    error.response.json.return_value = {'name': name, 'message': message, 'statusCode': status}
    return error


class LettersTests(SimpleTestCase):
    def test_what_a_person_has_typed_cannot_become_part_of_the_letter(self):
        words = {**letters.FIRST_WORDS, 'stopped_text': 'Това е <b>нарочно</b>.\n\n**{име}**, виж.'}
        subject, html, text = letters.write('stopped', '<img src=x>', 'https://pgknma.space/a', words=words)
        self.assertNotIn('<img src=x>', html)
        self.assertNotIn('<b>', html)
        self.assertIn('<strong>&lt;img src=x&gt;</strong>, виж.', html)
        self.assertIn('Не бях аз, върнете го: https://pgknma.space/a', text)
        self.assertNotIn('**', text)
        self.assertEqual(subject, 'Спряхте профила си в ПГКНМА Блог')

    def test_every_letter_is_complete(self):
        for letter in letters.examples(letters.FIRST_WORDS):
            for sign in '{}*':
                self.assertNotIn(sign, letter['html'].split('<body')[1], letter['key'])
                self.assertNotIn(sign, letter['subject'], letter['key'])

    def test_a_place_that_the_site_does_not_know_is_refused(self):
        _, errors = site_content.clean_document('mail', {**letters.FIRST_WORDS, 'verify_text': 'До {час}.', 'stopped_title': 'На {дата}'})
        self.assertIn('{час}', errors['verify_text'])
        self.assertIn('{дата}', errors['stopped_title'])  # only the letters about deleting have a day

    def test_the_answers_of_the_service_are_said_in_plain_words(self):
        for error, words, code, is_ours in (
            (refusal(429, 'daily_quota_exceeded', 'You have exceeded your daily email sending quota.'), 'Дневният лимит', mailing.DAILY_QUOTA_EXCEEDED, True),
            (refusal(429, 'monthly_quota_exceeded', '…'), 'Месечният лимит', mailing.MONTHLY_QUOTA_EXCEEDED, True),
            (refusal(429, 'rate_limit_exceeded', 'Too many requests.'), 'наведнъж', mailing.RATE_LIMIT_EXCEEDED, True),
            (refusal(401, 'validation_error', 'API key is invalid'), 'не приема ключа', mailing.DELIVERY_FAILED, True),
            (refusal(403, 'suspended_api_key', 'This API key is suspended'), 'не приема ключа', mailing.DELIVERY_FAILED, True),
            (refusal(403, 'validation_error', 'The pgknma.space domain is not verified.'), 'от този адрес', mailing.DELIVERY_FAILED, True),
            (refusal(422, 'validation_error', 'Invalid `to` field.'), 'получателя', mailing.DELIVERY_FAILED, False),
            (refusal(503, 'service_unavailable', 'API is temporarily unavailable'), 'не работи', mailing.SERVICE_UNAVAILABLE, True),
            (OSError('no way'), 'Няма връзка', mailing.DELIVERY_FAILED, True),
        ):
            trouble = mailing.trouble_of(error)
            self.assertIn(words, trouble.words)
            self.assertEqual((trouble.code, trouble.is_ours), (code, is_ours), words)


@override_settings(**SERVER)
class SendingTests(TestCase):
    def send(self, to='ani@example.com'):
        mailing.send('stopped', to, 'ani', 'https://pgknma.space/a')

    def refuse(self, error):
        with patch('blog.mailing.EmailMultiAlternatives.send', side_effect=error), self.assertRaises(type(error)):
            self.send()

    def test_the_server_decides_until_somebody_fills_the_page(self):
        self.send()
        self.assertEqual((str(mail.outbox[0].message()['From']), mail.outbox[0].reply_to), ('PGKNMA Blog <noreply@pgknma.space>', ['support@pgknma.space']))
        MailSettings.objects.update(sender_name='ПГКНМА Блог', sender_address='blog@pgknma.space', reply_to='ekip@example.com')
        self.send()
        self.assertEqual(mail.outbox[1].reply_to, ['ekip@example.com'])
        self.assertEqual(str(mail.outbox[1].message()['From']), 'ПГКНМА Блог <blog@pgknma.space>')

    def test_the_letters_of_a_day_are_counted(self):
        now = timezone.now()
        self.send()
        self.send()
        row = MailSettings.objects.get()
        self.assertEqual(mailing.sent_today(row, now), 2)
        self.assertEqual(mailing.sent_today(row, now + timedelta(days=1)), 0)
        MailSettings.objects.update(counted_on=row.counted_on - timedelta(days=1))  # the day of Resend, not ours
        self.send()
        self.assertEqual(MailSettings.objects.get().sent_today, 1)

    def test_a_failure_is_shown_until_a_letter_goes_again(self):
        def state():
            return system_status.email(None, timezone.now())

        self.assertEqual(state()['tone'], 'info')
        self.refuse(refusal(429, 'daily_quota_exceeded', '…'))
        self.assertEqual(state()['tone'], 'warn')
        self.assertIn('Дневният лимит', state()['text'])
        self.send()
        self.assertEqual(state()['tone'], 'ok')
        self.assertIn('Днес: 1', state()['text'])
        self.refuse(refusal(422, 'validation_error', 'Invalid `to` field.'))  # one wrong address stops nobody else
        self.assertEqual(state()['tone'], 'ok')

    @override_settings(EMAIL_BACKEND=mailing.RESEND, ANYMAIL={'RESEND_API_KEY': 'key-of-the-server'})
    def test_the_key_of_the_admin_comes_before_the_one_of_the_server(self):
        keys = []

        def answer(backend, message):
            keys.append(backend.api_key)
            return True

        with patch('anymail.backends.resend.EmailBackend._send', new=answer), patch('anymail.backends.resend.EmailBackend.open', return_value=True):
            self.send()
            MailSettings.objects.update(api_key_encrypted=encrypt('key-of-the-admin'))
            self.send()
        self.assertEqual(keys, ['key-of-the-server', 'key-of-the-admin'])


@override_settings(**SERVER)
class MailPageTests(TestCase):
    PAGE = '/admin/blog/mailsettings/1/change/'

    def setUp(self):
        cache.clear()
        self.boss = User.objects.create_superuser('boss', 'boss@example.com', 'x')
        self.client.force_login(self.boss)
        self.client.get('/admin/blog/mailsettings/')  # makes the row

    def save(self, button='_save', **values):
        data = {'sender_name': 'PGKNMA Blog', 'sender_address': 'noreply@pgknma.space', 'reply_to': 'support@pgknma.space', 'api_key': '', button: '1', **values}
        return self.client.post(self.PAGE, data, follow=True)

    def test_the_page_opens_from_the_menu_and_shows_what_is_used_now(self):
        page = self.client.get('/admin/blog/mailsettings/', follow=True)
        self.assertContains(page, 'noreply@pgknma.space')
        self.assertContains(page, 'support@pgknma.space')
        self.assertContains(page, 'Още няма')
        self.assertNotContains(page, 'key-of-the-server')
        # The easy menu does not have it, but the settings lead to it.
        self.assertContains(self.client.get('/admin/blog/sitesettings/', follow=True), 'Кой ги праща, какво пише в тях и тръгват ли')

    def test_the_sender_is_changed_and_stays_in_the_domain(self):
        self.assertContains(self.save(sender_address='noreply@gmail.com'), 'Адресът трябва да завършва на @pgknma.space')
        for name in ('ПГКНМА <x>', 'ПГКНМА "', 'ПГКНМА \\'):
            self.assertContains(self.save(sender_name=name), 'Без знаците')
        kept = MailSettings.objects.values_list('sender_name', 'sender_address', 'reply_to')
        self.save(sender_name=' ПГКНМА   Блог ', sender_address='Blog@pgknma.space', reply_to='ekip@example.com')
        self.assertEqual(kept.get(), ('ПГКНМА Блог', 'blog@pgknma.space', 'ekip@example.com'))
        self.save(reply_to='ekip@example.com')
        self.assertEqual(kept.get(), ('', '', 'ekip@example.com'))  # what is as on the server follows the server

    def test_a_test_goes_only_to_who_asked_for_it(self):
        page = self.save(button='blog_mailsettings_save_and_try')
        self.assertContains(page, 'Пробният имейл тръгна към boss@example.com')
        MailSettings.objects.update(last_sent_at=timezone.now() - timedelta(minutes=3))
        self.assertContains(self.client.get(self.PAGE), 'Последният тръгна преди 3 мин. Днес: 1.')
        self.assertEqual((mail.outbox[0].to, mail.outbox[0].subject), (['boss@example.com'], 'Пробен имейл от ПГКНМА Блог'))
        for _ in range(4):
            self.save(button='blog_mailsettings_save_and_try')
        self.assertContains(self.save(button='blog_mailsettings_save_and_try'), 'Твърде много проби')
        self.assertEqual(len(mail.outbox), 5)

    def test_a_key_is_kept_only_when_a_letter_goes_with_it(self):
        with patch('blog.mailing.EmailMultiAlternatives.send', side_effect=refusal(401, 'validation_error', 'API key is invalid')):
            page = self.save(api_key='re_wrong')
        self.assertContains(page, 'Resend не приема ключа.')
        row = MailSettings.objects.get()
        self.assertEqual((row.api_key_encrypted, row.last_error), ('', ''))  # the letters of the site still go with the old one
        page = self.save(api_key='re_good')
        self.assertContains(page, 'Новият ключ работи и е записан')
        row.refresh_from_db()
        self.assertEqual(decrypt(row.api_key_encrypted), 're_good')
        self.assertNotIn('re_good', row.api_key_encrypted)
        self.assertNotContains(page, 're_good')
        self.assertFalse(LogEntry.objects.filter(change_message__contains='re_good').exists())
        self.save(forget_key='on')
        self.assertEqual(MailSettings.objects.get().api_key_encrypted, '')

    def test_only_full_access_sees_the_key(self):
        manager = User.objects.create_user('manager', 'manager@example.com', 'x', is_staff=True)
        manager.groups.add(Group.objects.get(name='Управление на сайта'))
        self.client.force_login(manager)
        self.assertNotContains(self.client.get(self.PAGE), 'Ключ на Resend')
        self.save(sender_name='Друго име', api_key='re_mine')  # a request made by hand
        self.assertEqual(MailSettings.objects.values_list('sender_name', 'api_key_encrypted').get(), ('Друго име', ''))
        editor = User.objects.create_user('editor', 'editor@example.com', 'x', is_staff=True)
        editor.groups.add(Group.objects.get(name='Редактори'))
        self.client.force_login(editor)
        self.assertEqual(self.client.get('/admin/blog/mailsettings/').status_code, 403)

    # ---------- The words ----------

    def test_the_words_are_changed_like_the_other_texts(self):
        form = reverse('admin:blog_sitecontent_edit', args=('mail',))
        self.assertContains(self.client.get(form), 'Промените важат от следващия имейл')
        data = {**letters.FIRST_WORDS, 'stopped_text': 'Профилът на {име} е спрян.'}
        answer = self.client.post(form, json.dumps({'data': data, 'version': ''}), content_type='application/json')
        self.assertEqual(answer.json()['message'], 'Запазено. Важи от следващия имейл.')
        mailing.send('stopped', 'ani@example.com', 'ani', 'https://pgknma.space/a')
        self.assertIn('Профилът на ani е спрян.', mail.outbox[0].body)
        self.assertEqual(SiteContent.objects.get(pk='mail').changes, {'stopped_text': 'Профилът на {име} е спрян.'})
        self.assertNotIn('mail', site_content.public_content()['changes'])  # the site does not need them

    def test_the_preview_shows_what_is_not_kept_yet(self):
        address = reverse('admin:blog_sitecontent_letters')
        page = self.client.get(address)
        self.assertContains(page, 'Потвърдете имейла си в ПГКНМА Блог')
        self.assertContains(page, 'PGKNMA Blog &lt;noreply@pgknma.space&gt;')
        answer = self.client.post(address, json.dumps({'verify_text': 'Ново до {до}', 'other': 'x', 'foot': 7}), content_type='application/json').json()
        letter = next(letter for letter in answer['letters'] if letter['key'] == 'verify')
        self.assertIn('Ново до 28 декември, 14:30', letter['html'])
        self.assertFalse(SiteContent.objects.filter(pk='mail').exists())
        self.client.logout()
        self.assertEqual(self.client.get(address).status_code, 302)
