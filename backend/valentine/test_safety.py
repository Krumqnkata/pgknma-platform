"""What could go wrong in a campaign: codes, anonymity, reports and actions that cannot be undone."""

from datetime import timedelta
from io import BytesIO

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from blog.models import SiteSettings, TeamChatMessage

from .models import NEW_CODE_ALPHABET, Profile, Register, Settings, ValentineCampaign, Valenitines, generate_unique_code
from .profile_import import ProfileImportError, build_profile_import_plan, parse_profile_csv

CHANGELIST = '/admin/valentine/profile/'


class Base(TestCase):
    def setUp(self):
        self.ivan = self.person('ABC23H', 'Иван', '10A')
        self.maria = self.person('KMT45X', 'Мария', '10A')
        self.petya = self.person('PEH67B', 'Петя', '11A')
        now = timezone.now()
        # By the clock of the school: on 29 December, between midnight and two, it is another year than in Greenwich.
        reveal_date = timezone.localdate(now + timedelta(days=3))
        self.campaign = ValentineCampaign.objects.create(year=reveal_date.year)
        self.settings = Settings.objects.create(
            active_campaign=self.campaign, reveal_date=reveal_date, reveal_at=now + timedelta(days=3),
            sending_starts_at=now - timedelta(days=1), sending_ends_at=now + timedelta(days=2), daily_limit=10, cooldown_seconds=0,
        )

    def person(self, code, name, class_name):
        person = Profile(code=code, first_name=name, last_name='Петрова', clas=class_name)
        person.set_pin('123456')
        person.save()
        return person

    def enter(self, person, code=None):
        self.client.post(reverse('valentine:login'), {'code': code or person.code})
        return self.client.post(reverse('valentine:pin'), {'pin': '123456'})

    def boss(self, *permissions):
        if not permissions:
            return get_user_model().objects.create_superuser('boss')
        helper = get_user_model().objects.create_user('helper', is_staff=True)
        helper.user_permissions.set(Permission.objects.filter(codename__in=permissions, content_type__app_label='valentine'))
        return helper


class SignInTests(Base):
    def test_a_code_typed_with_bulgarian_letters_and_a_space_works(self):
        self.assertRedirects(self.enter(self.ivan, ' авс 23н '), reverse('valentine:home'))

    def test_new_codes_have_no_letters_that_look_alike(self):
        self.assertFalse(set('O0I1') & set(NEW_CODE_ALPHABET))
        self.assertLessEqual(set(generate_unique_code()), set(NEW_CODE_ALPHABET))

    def test_the_number_of_a_session_is_not_a_way_in(self):
        self.enter(self.ivan)
        cookie = self.client.cookies['authv'].value
        number = str(Register.objects.get().uuid)
        self.assertNotEqual(cookie, number)
        stranger = self.client_class()
        stranger.cookies.load({'authv': number})
        self.assertEqual(stranger.get(reverse('valentine:inbox')).status_code, 302)
        stranger.cookies.load({'authv': cookie})
        self.assertEqual(stranger.get(reverse('valentine:inbox')).status_code, 200)

    @override_settings(VALENTINE_PIN_MAX_ATTEMPTS=5)
    def test_after_the_wait_all_tries_are_back(self):
        Profile.objects.filter(pk=self.ivan.pk).update(pin_failed_attempts=5, pin_locked_until=timezone.now() - timedelta(minutes=1))
        self.client.post(reverse('valentine:login'), {'code': self.ivan.code})
        self.assertContains(self.client.post(reverse('valentine:pin'), {'pin': '000000'}), 'невалиден')
        self.assertRedirects(self.client.post(reverse('valentine:pin'), {'pin': '123456'}), reverse('valentine:home'))

    def test_a_form_sent_after_the_session_ended_does_not_lead_to_an_error(self):
        answer = self.client.post(reverse('valentine:logout'), follow=True)
        self.assertEqual(answer.redirect_chain, [(reverse('valentine:login'), 302)])
        self.assertContains(answer, 'не беше изпратено')

    def test_maintenance_closes_the_valentines_too(self):
        SiteSettings.objects.update_or_create(pk=1, defaults={'maintenance_mode': True})
        self.assertContains(self.client.get(reverse('valentine:login')), 'Сайтът е в поддръжка', status_code=503)
        self.client.force_login(self.boss())
        self.assertEqual(self.client.get(reverse('valentine:login')).status_code, 200)


class SendingTests(Base):
    def send(self, class_name):
        return self.client.post(reverse('valentine:home'), {
            'target_type': 'class', 'target_class': class_name, 'content': 'Честит празник!', 'theme': 'classic', 'is_anonymous': 'on',
        })

    def test_the_sender_is_not_the_only_one_in_the_class_without_it(self):
        self.enter(self.ivan)
        self.send('10A')
        self.assertEqual(set(Valenitines.objects.values_list('profile', flat=True)), {self.ivan.pk, self.maria.pk})
        self.send('11A')
        self.assertEqual(Valenitines.objects.filter(recipient_class_snapshot='11A').count(), 1)

    def test_an_old_valentine_can_be_reported_and_the_team_hears_about_it(self):
        old = ValentineCampaign.objects.create(year=2025, is_archived=True, archived_at=timezone.now())
        rude = Valenitines.objects.create(profile=self.ivan, sender_profile=self.maria, campaign=old, content='обида', is_anonymous=True)
        foreign = Valenitines.objects.create(profile=self.petya, sender_profile=self.maria, campaign=old, content='друго')
        self.enter(self.ivan)
        self.assertContains(self.client.get(reverse('valentine:archive')), reverse('valentine:report', args=(rude.pk,)))
        answer = self.client.post(reverse('valentine:report', args=(rude.pk,)), {'reason': 'offensive'})
        self.assertRedirects(answer, reverse('valentine:archive'))
        rude.refresh_from_db()
        self.assertEqual(rude.moderation_status, 'pending')
        message = TeamChatMessage.objects.get()
        self.assertIn('Докладвана е валентинка', message.text)
        self.assertNotIn('обида', message.text)
        self.assertEqual(self.client.post(reverse('valentine:report', args=(foreign.pk,)), {'reason': 'offensive'}).status_code, 404)


class AdminTests(Base):
    def act(self, name, people, **more):
        return self.client.post(CHANGELIST, {'action': name, '_selected_action': [person.pk for person in people], **more}, follow=True)

    def test_codes_and_pins_change_only_after_a_question_and_leave_a_trace(self):
        boss = self.boss()
        self.client.force_login(boss)
        for action, field in (('regenerate_access_codes', 'code'), ('reset_pins', 'pin_hash')):
            before = getattr(self.ivan, field)
            self.assertContains(self.act(action, [self.ivan]), 'Иван Петрова')
            self.ivan.refresh_from_db()
            self.assertEqual(getattr(self.ivan, field), before, action)
            self.act(action, [self.ivan], apply='yes')
            self.ivan.refresh_from_db()
            self.assertNotEqual(getattr(self.ivan, field), before, action)
        self.assertEqual(LogEntry.objects.filter(user=boss, object_id=str(self.ivan.pk)).count(), 2)
        self.assertEqual(self.client.get(reverse('admin:valentine_profile_active_codes_pdf')).status_code, 200)
        self.assertTrue(LogEntry.objects.filter(user=boss, change_message__contains='PDF').exists())

    def test_the_ready_wishes_ask_first(self):
        self.client.force_login(self.boss())
        self.act('send_system_valentine', [self.ivan, self.maria])
        self.assertFalse(Valenitines.objects.exists())
        self.act('send_system_valentine', [self.ivan, self.maria], apply='yes')
        self.assertEqual(Valenitines.objects.count(), 2)

    def test_a_preview_is_sent_only_once(self):
        self.client.force_login(self.boss())
        url = reverse('admin:valentine_profile_send_system_valentine')
        page = self.client.post(url, {'recipient_scope': 'all', 'content': 'Весел празник на всички!', 'theme': 'classic'})
        token = page.context['preview']['token']
        for _ in range(2):
            self.client.post(url, {'confirm': 'yes', 'system_valentine_token': token})
        self.assertEqual(Valenitines.objects.count(), 3)

    def test_a_code_cannot_be_guessed_from_the_address(self):
        self.client.force_login(self.boss('view_profile', 'change_profile'))
        for query in ('code__startswith=A', 'pin_hash__startswith=p'):
            answer = self.client.get(f'{CHANGELIST}?{query}')
            self.assertNotContains(answer, 'Мария', status_code=answer.status_code, msg_prefix=query)

    def test_only_a_profile_without_valentines_may_be_deleted(self):
        self.client.force_login(self.boss())
        Valenitines.objects.create(profile=self.ivan, sender_profile=self.maria, campaign=self.campaign, content='Здравей')
        for person, status in ((self.ivan, 403), (self.maria, 403), (self.petya, 200)):
            self.assertEqual(self.client.get(f'{CHANGELIST}{person.pk}/delete/').status_code, status, person)

    def test_nobody_is_moved_two_classes_up(self):
        self.client.force_login(self.boss())
        for _ in range(2):
            year = self.act('promote_to_next_academic_year', [self.ivan]).context['promotion_form'].initial['target_academic_year_start']
            self.act('promote_to_next_academic_year', [self.ivan], apply='yes', target_academic_year_start=year)
        self.act('promote_to_next_academic_year', [self.ivan], apply='yes', target_academic_year_start=year + 2)
        self.ivan.refresh_from_db()
        self.assertIn(self.ivan.clas, ('10A', '11A'))

    def test_sealed_valentines_are_not_opened_by_the_next_campaign(self):
        self.client.force_login(self.boss())
        Valenitines.objects.create(profile=self.ivan, sender_profile=self.maria, campaign=self.campaign, content='Тайна')
        Settings.objects.update(valentines_enabled=False)
        following = ValentineCampaign.objects.create(year=self.campaign.year + 1)
        dates = {'sending_starts_at': f'{following.year}-01-15T08:00', 'sending_ends_at': f'{following.year}-02-13T23:59', 'reveal_at': f'{following.year}-02-14T08:00'}
        data = {'action': 'make_active', '_selected_action': following.pk, 'apply': 'yes', **dates}
        answer = self.client.post('/admin/valentine/valentinecampaign/', data)
        self.assertContains(answer, 'още не е разкрита')
        self.assertContains(answer, 'Изпращането сега е изключено')
        Settings.objects.update(reveal_at=timezone.now() - timedelta(minutes=1))
        self.assertContains(self.client.post('/admin/valentine/valentinecampaign/', data, follow=True), 'няма да почне само')
        self.assertEqual(Settings.objects.get().active_campaign, following)


class ImportTests(Base):
    @staticmethod
    def file(text):
        return SimpleUploadedFile('u.csv', BytesIO(text.encode()).read(), content_type='text/csv')

    def test_a_file_with_old_line_ends_and_a_long_email_are_explained(self):
        head = 'first_name;last_name;class;email\r'
        rows, errors = parse_profile_csv(self.file(head + 'Ани;Иванова;9А;ani@example.com\r'))
        self.assertEqual((len(rows), errors), (1, []))
        _, errors = parse_profile_csv(self.file(head + f'Ани;Иванова;9А;{"a" * 250}@example.com\r'))
        self.assertIn('254', errors[0])
        try:
            parse_profile_csv(self.file('first_name;last_name;class;email\n"' + 'a' * 140000 + '";б;9А;\n'))
        except ProfileImportError as error:
            self.assertIn('CSV UTF-8', error.errors[0])

    def test_a_new_name_or_a_second_same_person_has_to_be_checked(self):
        row = {'row_number': 2, 'first_name': 'Георги', 'last_name': 'Петров', 'clas': '10A', 'email': '', 'code': self.ivan.code}
        plans, _ = build_profile_import_plan([row, {**row, 'row_number': 3, 'first_name': 'Мария', 'last_name': 'Петрова', 'code': ''}])
        self.assertIn('Сега профилът е на Иван', plans[0]['warning'])
        self.assertIn('Вече има активен профил', plans[1]['warning'])

        self.client.force_login(self.boss())
        url = reverse('admin:valentine_profile_import_csv')
        text = f'first_name;last_name;class;email;code\nГеорги;Петров;10А;;{self.ivan.code}\n'
        page = self.client.post(url, {'csv_file': self.file(text), 'academic_year_start': 2026})
        self.assertContains(page, 'warnings_checked')
        token = page.context['import_token']
        self.client.post(url, {'confirm': 'yes', 'import_token': token})
        self.ivan.refresh_from_db()
        self.assertEqual(self.ivan.first_name, 'Иван')
        self.client.post(url, {'confirm': 'yes', 'import_token': token, 'warnings_checked': 'yes'})
        self.ivan.refresh_from_db()
        self.assertEqual(self.ivan.first_name, 'Георги')
