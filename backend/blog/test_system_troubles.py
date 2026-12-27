"""What has stopped on the server is said in the team chat once, and once more when it is over."""

from datetime import timedelta
from importlib import import_module
from io import StringIO
from unittest.mock import patch

from django.apps import apps
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from . import site_alerts, system_status
from .models import AIProvider, Event, MailSettings, SiteSettings, SystemTrouble, TeamChatMessage

WATCHED = {name: (name, *about) for name, *about in site_alerts.WATCHED}


def only(*names):
    """The computer that runs the tests may itself be busy or without place."""
    return patch('blog.site_alerts.WATCHED', [WATCHED[name] for name in names])


@override_settings(RESEND_API_KEY='x')
class TroubleTests(TestCase):
    def setUp(self):
        self.start = timezone.now()
        SiteSettings.objects.update_or_create(pk=1, defaults={'notifications_last_run_at': self.start, 'ai_tasks_last_run_at': self.start})

    def look(self, minutes, *names):
        with only(*(names or ('email',))):
            site_alerts.system_troubles(self.start + timedelta(minutes=minutes))

    def said(self):
        return list(TeamChatMessage.objects.order_by('pk').values_list('text', flat=True))

    def letters(self, go):
        MailSettings.objects.update_or_create(pk=1, defaults={
            'last_sent_at': self.start + timedelta(hours=1) if go else self.start - timedelta(hours=1), 'last_error_at': self.start, 'last_error': 'Нещо от друга услуга',
        })

    def test_it_is_said_once_and_again_when_it_is_over(self):
        self.letters(go=False)
        self.look(0)
        self.look(5)
        self.assertEqual(self.said(), [])
        for minutes in (10, 15, 300):
            self.look(minutes)
        [text] = self.said()
        self.assertTrue(text.startswith('⚠️ Последният имейл от сайта не тръгна.'), text)
        self.assertNotIn('друга услуга', text)
        self.letters(go=True)
        self.look(305)
        self.assertEqual(len(self.said()), 1)
        self.look(315)
        self.look(320)
        self.assertEqual(self.said()[1:], ['✅ Имейлите от сайта пак тръгват.'])
        self.assertFalse(SystemTrouble.objects.exists())

    def test_a_hiccup_is_not_worth_a_message(self):
        self.letters(go=False)
        self.look(0)
        self.letters(go=True)
        self.look(5)
        self.letters(go=False)
        self.look(12)
        self.assertEqual(self.said(), [])

    def test_a_short_recovery_does_not_start_it_again(self):
        self.letters(go=False)
        self.look(0)
        self.look(10)
        self.letters(go=True)
        self.look(15)
        self.letters(go=False)
        self.look(20)
        self.look(60)
        self.assertEqual(len(self.said()), 1)

    def test_what_nobody_repairs_is_said_again_after_a_week(self):
        self.letters(go=False)
        for minutes in (0, 10, 6 * 24 * 60, 7 * 24 * 60 + 11, 7 * 24 * 60 + 16):
            self.look(minutes)
        self.assertEqual(len(self.said()), 2)

    def test_each_timer_notices_when_the_other_one_stops(self):
        with only('notifications_timer', 'ai_timer'), patch('django.utils.timezone.now', side_effect=lambda: self.now):
            for minutes in (0, 60, 71):
                self.now = self.start + timedelta(minutes=minutes)
                call_command('run_ai_tasks', only='videos', stdout=StringIO())
        [text] = self.said()
        self.assertIn('Таймерът за известия спря', text)
        TeamChatMessage.objects.all().delete()
        with only('ai_timer'), patch('django.utils.timezone.now', side_effect=lambda: self.now):
            for minutes in (120, 131):
                self.now = self.start + timedelta(minutes=minutes)
                call_command('dispatch_scheduled_notifications', stdout=StringIO())
        [text] = self.said()
        self.assertIn('Автоматичните задачи не минават', text)

    def test_the_limit_of_the_ai_comes_back_on_its_own(self):
        SiteSettings.objects.update(enable_ai=True)
        AIProvider.objects.update(is_active=True, last_error_at=self.start, last_error='<b>quota</b>')
        self.look(0, 'ai_providers')
        self.look(23 * 60, 'ai_providers')
        self.assertEqual(self.said(), [])
        self.look(24 * 60, 'ai_providers')
        [text] = self.said()
        self.assertNotIn('quota', text)

    def test_the_switch_and_a_broken_check(self):
        SiteSettings.objects.update(team_chat_notify_troubles=False)
        self.letters(go=False)
        self.look(0)
        self.look(10)
        self.assertEqual(self.said(), [])
        SiteSettings.objects.update(team_chat_notify_troubles=True)
        with patch('blog.system_status.shutil.disk_usage', side_effect=OSError), self.assertLogs('blog.site_alerts', 'ERROR'):
            self.look(15, 'disk', 'email')
            self.look(25, 'disk', 'email')
        self.assertEqual(len(self.said()), 1)

    def test_every_watched_check_exists(self):
        for name, *_ in site_alerts.WATCHED:
            self.assertTrue(callable(getattr(system_status, name)), name)


class FullStopTests(TestCase):
    def test_the_old_vacations_have_one_full_stop(self):
        def add(key, text):
            return Event.objects.create(title='Ваканция', start_datetime=timezone.now(), location='x', category='Holiday', description=text, attendees_text='x', auto_key=key)

        made, by_hand = add('mon:2026/2027:x', 'заповед № РД09-3345/31.08.2026 г..\n\nУченици'), add('', 'Преди 5 г..\n')
        import_module('blog.migrations.0123_troubles_in_the_chat').one_full_stop(apps, None)
        made.refresh_from_db()
        by_hand.refresh_from_db()
        self.assertEqual((made.description, by_hand.description), ('заповед № РД09-3345/31.08.2026 г.\n\nУченици', 'Преди 5 г..\n'))
