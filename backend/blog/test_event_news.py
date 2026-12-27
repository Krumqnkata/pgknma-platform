"""Events that are moved, cancelled, put in a calendar, shared by their address and followed by a post."""

import re
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .automatic_notifications import event_moment, notify_event_reminder_if_due
from .models import Event, Notification, Posts, SiteSettings


class EventNewsTests(TestCase):
    def setUp(self):
        self.now = timezone.make_aware(datetime(2027, 1, 5, 9, 0))
        clock = patch('django.utils.timezone.now', lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.event = Event.objects.create(
            title='Турнир по шах', start_datetime=self.day(12, 18), location='Актова зала', category='Sports', description='Ела, играй; спечели.\n\nВтори ред', attendees_text='Всички',
        )
        self.now += timedelta(hours=1)

    @staticmethod
    def day(number, hour=0, minute=0, month=1):
        return timezone.make_aware(datetime(2027, month, number, hour, minute))

    def change(self, **values):
        event = Event.objects.get(pk=self.event.pk)
        for name, value in values.items():
            setattr(event, name, value)
        event.save()

    def told(self):
        return list(Notification.objects.order_by('pk').values_list('text', flat=True))[1:]

    def test_the_first_message_says_when_and_where(self):
        self.assertEqual(Notification.objects.get().text, 'Ново събитие: „Турнир по шах“, 12 януари в 18:00, Актова зала.')

    def test_a_moved_event_is_told_to_everybody(self):
        self.change(start_datetime=self.day(14, 17, 30))
        self.change(description='Само текстът')
        self.assertEqual(self.told(), ['Преместено: „Турнир по шах“ вече е на 14 януари в 17:30, Актова зала. Беше на 12 януари в 18:00.'])
        self.change(location='Физкултурен салон')
        self.assertEqual(self.told()[1], 'Ново място: „Турнир по шах“ на 14 януари в 17:30 ще бъде в „Физкултурен салон“.')
        note = Notification.objects.latest('pk')
        self.assertEqual((note.user, note.category, note.action_url), (None, 'content_event', f'/events?event={self.event.pk}'))

    def test_a_cancelled_event_stays_in_the_calendar_and_is_told_once(self):
        self.change(cancelled=True)
        self.change(start_datetime=self.day(20, 18))
        self.assertEqual(self.told(), ['Отменено: „Турнир по шах“ на 12 януари в 18:00 няма да се проведе.'])
        [row] = self.client.get('/api/events/').json()
        self.assertTrue(row['cancelled'])
        self.assertIsNone(notify_event_reminder_if_due(self.event.pk, now=self.day(20, 10)))
        self.change(published=False)
        self.assertTrue(Notification.objects.latest('pk').enabled)  # the news about it stays
        self.change(published=True)
        self.change(cancelled=False)
        self.assertEqual(self.told()[1:], ['„Турнир по шах“ все пак ще се проведе: 20 януари в 18:00, Актова зала.'])

    def test_a_correction_right_after_the_announcement_worries_nobody(self):
        self.now -= timedelta(minutes=50)
        self.change(start_datetime=self.day(13, 18))
        self.assertEqual(self.told(), [])

    def test_what_is_over_or_hidden_or_a_holiday_is_not_told(self):
        self.change(published=False)
        self.change(start_datetime=self.day(13, 18))
        self.change(published=True)
        self.now = self.day(25)
        self.change(start_datetime=self.day(14, 18))
        Event.objects.filter(pk=self.event.pk).update(auto_key='holiday:x', start_datetime=self.day(28))
        self.change(cancelled=True)
        self.assertEqual(self.told(), [])

    def test_the_reminder_says_the_day_the_hour_and_the_place(self):
        note = notify_event_reminder_if_due(self.event.pk, now=self.day(11, 19))
        self.assertEqual(note.text, 'Напомняне: „Турнир по шах“ е утре в 18:00, Актова зала.')
        Event.objects.update(reminder_notified_at=None, start_datetime=self.day(13))
        self.assertEqual(notify_event_reminder_if_due(self.event.pk, now=self.day(12, 9)).text, 'Напомняне: „Турнир по шах“ е утре, Актова зала.')
        self.event.start_datetime = self.day(12, 18)
        self.assertEqual(event_moment(self.event, now=self.day(12, 9)), 'днес в 18:00')
        self.assertEqual(event_moment(self.event, timezone.make_aware(datetime(2028, 3, 1))), '1 март 2028')

    def file(self, address=''):
        answer = self.client.get(address or f'/api/events/{self.event.pk}/calendar.ics')
        self.assertEqual((answer.status_code, answer['Content-Type']), (200, 'text/calendar; charset=utf-8'))
        text = answer.content.decode()
        self.assertTrue(all(len(line.encode()) <= 75 for line in text.split('\r\n')), text)
        return text.replace('\r\n ', '')

    def test_the_file_for_the_calendar(self):
        text = self.file()
        for line in ('DTSTART:20270112T160000Z', 'DTEND:20270112T170000Z', 'SUMMARY:Турнир по шах', 'LOCATION:Актова зала', 'STATUS:CONFIRMED', 'DESCRIPTION:Ела\\, играй\\; спечели.'):
            self.assertIn(f'\r\n{line}', text)
        self.assertIn(f'/events?event={self.event.pk}\r\n', text)
        Event.objects.update(start_datetime=self.day(23), end_datetime=self.day(25, 23, 59), cancelled=True)
        text = self.file()
        self.assertIn('DTSTART;VALUE=DATE:20270123\r\nDTEND;VALUE=DATE:20270126', text)
        self.assertIn('STATUS:CANCELLED', text)
        Event.objects.update(published=False)
        self.assertEqual(self.client.get(f'/api/events/{self.event.pk}/calendar.ics').status_code, 404)

    def test_the_whole_calendar_has_an_address_to_subscribe_to(self):
        def add(title, start, **more):
            return Event.objects.create(title=title, start_datetime=start, location='ПГКНМА', category='Other', description='Ела', attendees_text='Всички', **more)

        vacation = add('Междусрочна ваканция', self.day(30), end_datetime=self.day(31, 23, 59))
        add('Чернова', self.day(20), published=False)
        add('Много отдавна', self.day(1) - timedelta(days=700))
        Event.objects.filter(pk=self.event.pk).update(cancelled=True)
        text = self.file('/api/events/calendar.ics')
        self.assertEqual(text.count('BEGIN:VCALENDAR'), 1)
        self.assertIn('\r\nX-WR-CALNAME:Училищен календар\\, ПГКНМА\r\n', text)
        self.assertEqual(re.findall(r'SUMMARY:(.+)\r', text), ['Турнир по шах (отменено)', 'Междусрочна ваканция'])
        self.assertIn('DTSTART;VALUE=DATE:20270130\r\nDTEND;VALUE=DATE:20270201\r\nTRANSP:TRANSPARENT', text)
        # The same name as in the file for one event, so the two do not become two events.
        self.assertIn(f'UID:event-{vacation.pk}@pgknma.space', text)
        self.assertIn(f'UID:event-{self.event.pk}@pgknma.space', self.file())
        SiteSettings.objects.update_or_create(pk=1, defaults={'maintenance_mode': True})
        self.assertNotEqual(self.client.get('/api/events/calendar.ics').status_code, 200)

    def test_the_news_about_it_is_shown_when_it_is_on_the_site(self):
        post = Posts.objects.create(title='Как мина турнирът', hook='h', content='c', published=True)
        Event.objects.update(post=post)
        self.assertIsNone(self.client.get('/api/events/').json()[0]['post'])
        Posts.objects.update(allowed=True)
        self.assertEqual(self.client.get('/api/events/').json()[0]['post'], {'id': post.pk, 'title': 'Как мина турнирът'})

    def test_a_shared_address_has_the_title_of_the_event(self):
        with TemporaryDirectory() as folder:
            index = Path(folder) / 'index.html'
            index.write_text('<html><head><title>x</title></head><body></body></html>', encoding='utf-8')
            with self.settings(FRONTEND_INDEX_PATH=index, PUBLIC_SITE_URL='https://pgknma.space'):
                page = self.client.get(f'/events?event={self.event.pk}')
                self.assertContains(page, '<title>Турнир по шах | ПГКНМА Блог</title>')
                self.assertContains(page, '12 януари в 18:00, Актова зала.')
                self.assertContains(page, f'content="https://pgknma.space/events?event={self.event.pk}"')
                for wrong in ('99999', 'x', ''):
                    self.assertNotContains(self.client.get(f'/events?event={wrong}'), 'Турнир')

    def test_the_form_has_the_switch_and_the_news(self):
        self.client.force_login(User.objects.create_superuser('shef', 's@example.com', 'x'))
        page = self.client.get(reverse('admin:blog_event_change', args=(self.event.pk,)))
        self.assertContains(page, 'name="cancelled"')
        self.assertContains(page, 'Публикация за него')
        Event.objects.update(cancelled=True)
        self.assertContains(self.client.get(reverse('admin:blog_event_changelist')), 'Отменено')
