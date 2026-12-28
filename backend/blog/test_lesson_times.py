"""„Кой час кога е“: the times of the lessons from the page „Програма“, and whether there are lessons on a day."""

import json
from datetime import date, datetime, time
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from . import site_content
from .ai.facts import collect
from .ai.intents import AskContext, match_builtin
from .models import Event, ScheduleEntry, SiteSettings
from .school_day import lessons_on, school_day, school_days, times_text

SHORT = [{'start': '08:00', 'end': '08:30'}, {'start': '08:35', 'end': '09:05'}]


def lessons(**changes):
    return {**site_content.DEFAULTS['lessons'], **changes}


def day_without_lessons(title, first, last=None, **extra):
    at = lambda day, clock: timezone.make_aware(datetime.combine(day, clock))  # noqa: E731
    return Event.objects.create(**{
        'title': title, 'category': 'Holiday', 'published': True, 'attendees_text': '', 'start_datetime': at(first, time(0)), 'end_datetime': at(last or first, time(23, 59)), **extra,
    })


class FormTests(SimpleTestCase):
    def wrong(self, **changes):
        return site_content.clean_document('lessons', lessons(**changes))[1]

    def test_the_times_of_the_rules_of_the_school_are_right(self):
        cleaned, errors = site_content.clean_document('lessons', lessons())
        self.assertEqual((errors, cleaned), ({}, lessons()))
        self.assertEqual([len(cleaned['times']), cleaned['times'][0]['start'], cleaned['times'][-1]['end']], [7, '08:00', '14:30'])

    def test_it_says_which_lesson_is_wrong(self):
        first = {'start': '08:00', 'end': '08:45'}
        for second, message in (
            ({'start': '08:40', 'end': '09:25'}, '2. час почва, преди да е свършил 1. час.'),
            ({'start': '09:40', 'end': '08:55'}, '2. час свършва, преди да е почнал.'),
            ({'start': '08:55', 'end': ''}, '2. час: напиши кога почва и кога свършва.'),
            ({'start': '8:55', 'end': '09:40'}, '2. час: напиши кога почва и кога свършва.'),
            ({'start': '08:55', 'end': '25:10'}, '2. час: напиши кога почва и кога свършва.'),
        ):
            self.assertEqual(self.wrong(times=[first, second]), {'times': message})
        self.assertIn('times', self.wrong(times=[]))
        self.assertIn('times', self.wrong(times='08:00'))
        self.assertEqual(self.wrong(times=[first, {'start': '', 'end': ''}]), {})  # an empty line is nothing

    def test_shortened_days_need_their_times(self):
        day = {'day': '2027-02-05', 'until': ''}
        self.assertIn('Напиши и намалените часове', self.wrong(short_days=[day])['short'])
        self.assertEqual(self.wrong(short=SHORT, short_days=[day]), {})
        self.assertEqual(list(self.wrong(short=SHORT, short_days=[{'day': '2027-02-05', 'until': '2027-02-01'}])), ['short_days.0.until'])
        self.assertEqual(list(self.wrong(short=SHORT, short_days=[{'day': '', 'until': ''}])), ['short_days.0.day'])


class AdminTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('shef'))
        self.url = reverse('admin:blog_sitepage_built_in', args=('program',))

    def test_they_are_changed_in_the_page(self):
        config = self.client.get(self.url).context['config']
        [document] = config['documents']
        self.assertEqual((document['name'], len(document['data']['times'])), ('lessons', 7))
        data = {**config['data'], 'docs': {'lessons': lessons(times=SHORT)}}
        answer = self.client.post(self.url, json.dumps({'data': data, 'version': config['version']}), content_type='application/json')
        self.assertEqual(answer.status_code, 200, answer.content)
        self.assertEqual(self.client.get('/api/site-content/').json()['changes']['lessons'], {'times': SHORT})
        self.assertContains(self.client.get(self.url), '08:35')  # „Стари текстове“
        self.assertRedirects(self.client.get(reverse('admin:blog_sitecontent_edit', args=('lessons',))), self.url)

    def test_the_way_to_them(self):
        link = f'{self.url}?part=docs.lessons.times'
        self.assertContains(self.client.get(reverse('admin:index')), link)
        self.assertContains(self.client.get(reverse('admin:blog_scheduleentry_changelist')), link)
        # Only for people who may open the form.
        editor = User.objects.create_user('redaktor', is_staff=True)
        editor.user_permissions.add(*Permission.objects.filter(codename__in=('view_scheduleentry', 'change_sitecontent')))
        self.client.force_login(editor)
        self.assertNotContains(self.client.get(reverse('admin:blog_scheduleentry_changelist')), link)


class SchoolDayTests(TestCase):
    def test_an_ordinary_day_and_the_weekend(self):
        self.assertEqual(school_day(date(2027, 1, 14)), {'date': '2027-01-14', 'off': '', 'next': '2027-01-15'})
        self.assertEqual(school_day(date(2027, 1, 15))['next'], '2027-01-18')
        self.assertEqual(school_day(date(2027, 1, 16)), {'date': '2027-01-16', 'off': 'събота', 'next': '2027-01-18'})

    def test_a_vacation(self):
        day_without_lessons('Коледна ваканция', date(2026, 12, 24), date(2027, 1, 3))
        self.assertEqual(school_day(date(2026, 12, 29)), {'date': '2026-12-29', 'off': 'Коледна ваканция', 'next': '2027-01-04'})
        self.assertEqual(school_day(date(2026, 12, 23)), {'date': '2026-12-23', 'off': '', 'next': '2027-01-04'})

    def test_the_bell_rings_while_one_grade_has_lessons(self):
        day_without_lessons('Пролетна ваканция (VIII – XI клас)', date(2027, 4, 5), date(2027, 4, 7))
        day_without_lessons('Пролетна ваканция (XII клас)', date(2027, 4, 7))
        self.assertEqual(school_day(date(2027, 4, 5))['off'], '')
        self.assertEqual(school_day(date(2027, 4, 7))['off'], 'Пролетна ваканция (VIII – XI клас)')
        days = school_days({'11': [11], '12': [12]}, date(2027, 4, 5))
        self.assertEqual((days['11']['off'], days['11']['next']), ('Пролетна ваканция (VIII – XI клас)', '2027-04-08'))
        self.assertEqual((days['12']['off'], days['12']['next']), ('', '2027-04-06'))

    def test_the_summer_of_each_grade(self):
        ends = {'category': 'Academic', 'end_datetime': None}
        day_without_lessons('Край на втория учебен срок (XII клас)', date(2027, 5, 13), auto_key='mon:2026/2027:last_school_day:20270513:1', **ends)
        day_without_lessons('Край на втория учебен срок (VIII – XI клас)', date(2027, 7, 2), auto_key='mon:2026/2027:last_school_day:20270702:2', **ends)
        for day, off in ((date(2027, 5, 13), ['', '']), (date(2027, 5, 14), ['', 'Лятна ваканция']), (date(2027, 7, 2), ['', 'Лятна ваканция']), (date(2027, 7, 5), ['Лятна ваканция', 'Лятна ваканция'])):
            days = school_days({'11': [11], '12': [12]}, day)
            self.assertEqual([days['11']['off'], days['12']['off']], off, day)
        self.assertEqual(school_days({'12': [12]}, date(2027, 5, 14))['12']['next'], '2027-09-15')
        # Without an order of MON for the year: from 1 July.
        self.assertEqual([school_day(date(2028, 6, 30))['off'], school_day(date(2028, 7, 3))['off']], ['', 'Лятна ваканция'])

    def test_shortened_lessons_are_only_on_their_days(self):
        site_content.save('lessons', lessons(short=SHORT, short_days=[{'day': '2027-02-05', 'until': ''}, {'day': '2027-06-14', 'until': '2027-06-16'}]), None)
        self.assertEqual([lessons_on(date(2027, *day))[1] for day in ((2, 4), (2, 5), (2, 6), (6, 14), (6, 16), (6, 17))], [False, True, False, True, True, False])
        self.assertEqual(times_text(date(2027, 2, 5)), '1. час 08:00–08:30; 2. час 08:35–09:05 (намалени часове)')

    def test_the_site_gets_it(self):
        ScheduleEntry.objects.create(class_name='11Б', lesson_number=1, monday='Физика')
        ScheduleEntry.objects.create(class_name='12А', lesson_number=1, monday='История')
        day_without_lessons('Неучебен ден (XII клас)', date(2027, 1, 14))
        with patch('blog.school_day.timezone.localdate', return_value=date(2027, 1, 14)):
            self.assertEqual(self.client.get('/api/site-status/').json()['school_day'], {'date': '2027-01-14', 'off': '', 'next': '2027-01-15'})
            days = self.client.get('/api/program/').json()['days']
        self.assertEqual({grade: day['off'] for grade, day in days.items()}, {'11': '', '12': 'Неучебен ден (XII клас)'})


class AssistantTests(TestCase):
    today = date(2027, 1, 14)

    def ask(self, question):
        answer = match_builtin(AskContext(question=question, today=self.today, site_settings=SiteSettings.objects.get_or_create(pk=1)[0]))
        return answer and answer.text

    def test_it_knows_when_the_bell_rings(self):
        self.assertEqual(self.ask('кога почва 3 час?'), '3. час е от 09:50 до 10:35.')
        self.assertEqual(self.ask('koga svurshva 7 chas'), '7. час е от 13:45 до 14:30.')
        self.assertIn('Последният е 7. час, до 14:30.', self.ask('кога е 8 час'))
        for question in ('в колко часа започват часовете', 'кога бие звънецът', 'кога е голямото междучасие'):
            self.assertIn('5. час: 12:00 – 12:45', self.ask(question), question)

    def test_other_questions_keep_their_answers(self):
        ScheduleEntry.objects.create(class_name='11Б', lesson_number=3, thursday='Физика')
        self.assertIn('Физика', self.ask('какъв е 3 час на 11б'))
        self.assertNotIn('08:00', self.ask('как да предложа песен за звънеца') or '')
        self.assertNotIn('08:00', self.ask('кога започва коледната ваканция') or '')

    def test_shortened_lessons_and_the_switch_of_the_page(self):
        site_content.save('lessons', lessons(short=SHORT, short_days=[{'day': '2027-01-14', 'until': ''}]), None)
        self.assertEqual(self.ask('кога почва 2 час'), '2. час на 14.01.2027 (намалени часове) е от 08:35 до 09:05.')
        self.assertIn('2. час 08:35–09:05 (намалени часове)', collect(AskContext(question='докога сме днес', today=self.today))[0])
        settings = SiteSettings.objects.get(pk=1)
        settings.enable_program_page = False
        self.assertIsNone(match_builtin(AskContext(question='кога бие звънецът', today=self.today, site_settings=settings)))
        self.assertNotIn('Кога са учебните часове', collect(AskContext(question='докога сме', today=self.today, site_settings=settings))[0])
