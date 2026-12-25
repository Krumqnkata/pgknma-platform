from datetime import date, datetime, timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .ai.client import AIQuotaExceeded
from .ai.intents import AskContext, schedule
from .ai.text import find_day
from .forms import ScheduleCsvImportForm
from .models import Badge, Event, ScheduleEntry, SiteSettings
from .school_calendar import create_holiday_events, day_off

TODAY = date(2026, 12, 25)


def moment(day, hour=0, minute=0):
    return timezone.make_aware(datetime(day.year, day.month, day.day, hour, minute))


class DateTests(SimpleTestCase):
    def test_dates_in_a_question(self):
        for text, day in {
            'програма 11б за 15 януари': date(2027, 1, 15),
            'какво има на 15.01': date(2027, 1, 15),
            'какво имаме на 15.01.2028 г.': date(2028, 1, 15),
            'какво имаше на 18.12': date(2026, 12, 18),
            'следващия петък': date(2027, 1, 1),
            'в петък': TODAY,
            'кой е 3-ти час утре': date(2026, 12, 26),
        }.items():
            self.assertEqual(find_day(text, TODAY), day, text)
        self.assertIsNone(find_day('кога започва 3 час', TODAY))


class DayOffTests(TestCase):
    def setUp(self):
        SiteSettings.objects.get_or_create(pk=1)
        ScheduleEntry.objects.create(class_name='11Б', lesson_number=1, monday='Математика', tuesday='История', wednesday='Физика', thursday='Химия', friday='Биология')
        Event.objects.create(
            title='Коледна ваканция', category='Holiday', published=True, location='', description='', attendees_text='Ученици. Неучебен ден.',
            start_datetime=moment(date(2026, 12, 24)), end_datetime=moment(date(2027, 1, 3), 23, 59),
        )
        Event.objects.create(
            title='Неучебен ден (VIII – X клас)', category='Holiday', published=True, location='', description='', attendees_text='Ученици',
            start_datetime=moment(date(2027, 1, 15)), end_datetime=moment(date(2027, 1, 15), 23, 59),
        )

    def ask(self, question):
        return schedule(AskContext(question=question, today=TODAY, site_settings=SiteSettings.objects.get(pk=1))).text

    def test_the_assistant_does_not_give_lessons_in_a_vacation(self):
        self.assertIn('няма учебни часове: Коледна ваканция', self.ask('програма 11б в сряда'))
        self.assertIn('Биология', self.ask('програма 11б за 15 януари'))  # a day off only for the younger ones
        self.assertIn('Биология', self.ask('какво има 11б на 08.01'))

    def test_a_day_off_for_some_grades(self):
        self.assertEqual(day_off(date(2027, 1, 15), '9А'), 'Неучебен ден (VIII – X клас)')
        self.assertEqual(day_off(date(2027, 1, 15), '10А'), 'Неучебен ден (VIII – X клас)')
        self.assertEqual(day_off(date(2027, 1, 15), '11Б'), '')
        self.assertEqual(day_off(date(2027, 7, 20), '11Б'), 'Лятна ваканция')


class AutomaticEventTests(TestCase):
    def test_a_deleted_holiday_does_not_come_back(self):
        SiteSettings.objects.get_or_create(pk=1)
        self.client.force_login(get_user_model().objects.create_superuser('shef', 's@example.com', 'x'))
        create_holiday_events()
        holiday = Event.objects.filter(auto_key__startswith='holiday:').first()
        self.client.post(reverse('admin:blog_event_delete', args=(holiday.pk,)), {'post': 'yes'})
        create_holiday_events()
        self.assertFalse(Event.objects.get(auto_key=holiday.auto_key).published)
        own = Event.objects.create(title='Наше', start_datetime=timezone.now(), published=True)
        self.client.post(reverse('admin:blog_event_delete', args=(own.pk,)), {'post': 'yes'})
        self.assertFalse(Event.objects.filter(pk=own.pk).exists())


class TaskTests(TestCase):
    def setUp(self):
        SiteSettings.objects.get_or_create(pk=1)

    def run_tasks(self, **broken):
        out = StringIO()
        path = 'blog.management.commands.run_ai_tasks.Command.'
        patches = [patch(path + name, side_effect=broken.get(name), return_value='готово.') for name in (
            'videos', 'polls', 'calendar', 'summaries', 'moderation', 'knowledge', 'rule_drafts',
        )]
        for one in patches:
            one.start()
        try:
            call_command('run_ai_tasks', stdout=out)
        finally:
            for one in patches:
                one.stop()
        return out.getvalue()

    def test_a_used_up_limit_does_not_stop_the_rest(self):
        text = self.run_tasks(polls=AIQuotaExceeded('край'))
        self.assertIn('изчерпан', text)
        self.assertIn('knowledge: готово.', text)
        self.assertEqual(SiteSettings.objects.get(pk=1).ai_tasks_error, '')

    def test_a_failure_is_shown_and_the_rest_still_run(self):
        with self.assertRaises(CommandError), self.assertLogs('blog.management.commands.run_ai_tasks', 'ERROR'):
            self.run_tasks(calendar=KeyError('x'))
        saved = SiteSettings.objects.get(pk=1)
        self.assertEqual(saved.ai_tasks_error, 'calendar: KeyError')
        self.assertIsNotNone(saved.ai_tasks_last_run_at)


class ScheduleFileTests(SimpleTestCase):
    HEAD = 'Клас;Час;Понеделник;Вторник;Сряда;Четвъртък;Петък\n'

    def read(self, rows):
        form = ScheduleCsvImportForm({}, {'csv_file': SimpleUploadedFile('programa.csv', (self.HEAD + rows).encode())})
        form.is_valid()
        return form

    def test_an_extra_empty_cell_is_harmless(self):
        self.assertEqual(len(self.read('8А;1;а;б;в;г;д;\n').entries), 1)

    def test_a_shifted_row_is_named(self):
        self.assertIn('Ред 2', str(self.read('8А;1;а;б;в;г;д;е\n').errors))
        self.assertIn('Ред 2', str(self.read(f'8А;1;{"а" * 300};б;в;г;д\n').errors))


class BadgeFormTests(TestCase):
    def test_the_condition_of_a_badge_is_saved(self):
        self.client.force_login(get_user_model().objects.create_superuser('shef', 's@example.com', 'x'))
        url = reverse('admin:blog_badge_add')
        form = self.client.get(url).context['adminform'].form
        data = {name: form.get_initial_for_field(field, name) for name, field in form.fields.items()}
        data = {name: value for name, value in data.items() if isinstance(value, (str, int)) and value is not False}
        answer = self.client.post(url, {
            **data, 'title': 'Читател', 'slug': 'chitatel', 'description': 'Чете', 'condition_type': 'total_points', 'condition_target': 50,
        })
        self.assertEqual(answer.status_code, 302, getattr(answer, 'context', None) and answer.context['adminform'].form.errors)
        self.assertEqual(Badge.objects.get(title='Читател').requirement, {'type': 'total_points', 'target': 50})
