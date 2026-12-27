"""Stopping and deleting an account by its owner, coming back, the letters, and the days of only reading."""

import re
from datetime import timedelta
from importlib import import_module
from unittest.mock import patch

from django.apps import apps
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from . import accounts, turnstile
from .ai.intents import AskContext, match_builtin
from .data_retention import cleanup_personal_data
from .letters import KINDS
from .models import (
    BlogLoginSession, Comments, KeptName, MemeOfWeek, Notification, PersonalDataCleanupRun, PointTransaction, Posts, PushSubscription, SiteSettings, UserProfile,
    meme_week_start,
)
from .personal_data_export import build_personal_data_export
from .push import _eligible_subscriptions
from .usernames import is_taken

PASSWORD = 'Dulga-parola-2026'


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.user = self.person('ivan')
        self.post = Posts.objects.create(title='Т', hook='Х', content='С', published=True, allowed=True)
        self.comment = Comments.objects.create(post=self.post, user=self.user, content='Здравейте')

    def person(self, name, **values):
        user = User.objects.create_user(name, f'{name}@example.com', PASSWORD, **values)
        UserProfile.objects.update_or_create(user=user, defaults={'email_verified': True})
        return User.objects.get(pk=user.pk)

    def client_of(self, user):
        client = APIClient()
        client.force_authenticate(User.objects.get(pk=user.pk))
        return client

    def sign_in(self, name='ivan', password=PASSWORD):
        with patch('blog.serializer.ask_turnstile', return_value=turnstile.OK):
            return APIClient().post('/api/auth/token/', {'username': name, 'password': password, 'captcha_answer': 'да'}, format='json')

    def stop(self, user=None, **data):
        return self.client_of(user or self.user).post('/api/auth/profile/deactivate/', {'current_password': PASSWORD, **data}, format='json')

    def delete(self, user=None, **data):
        return self.client_of(user or self.user).post('/api/auth/profile/delete/', {'current_password': PASSWORD, **data}, format='json')

    def shown(self):
        return APIClient().get(f'/api/posts/{self.post.pk}/comments/').json()[0]

    def profile(self, user=None):
        return UserProfile.objects.select_related('user').get(user=user or self.user)


class StoppingTests(Base):
    def test_a_stopped_account_is_hidden_and_an_ordinary_sign_in_brings_it_back(self):
        UserProfile.objects.filter(user=self.user).update(public_profile_enabled=True)
        self.assertEqual(APIClient().get('/api/users/ivan/profile/').status_code, 200)
        self.assertEqual(self.stop().json(), {'status': 'Профилът е спрян.', 'letter': True})
        self.assertFalse(self.profile().user.is_active)
        self.assertEqual((self.shown()['username'], self.shown()['user_hidden'], self.shown()['content']), (None, True, 'Здравейте'))
        self.assertEqual(APIClient().get('/api/users/ivan/profile/').status_code, 404)
        self.assertEqual(self.sign_in(password='greshna').status_code, 401)
        self.assertFalse(self.profile().user.is_active)
        answer = self.sign_in()
        self.assertEqual((answer.status_code, answer.json()['returned']), (200, {'was_waiting': False}))
        self.assertEqual((self.profile().user.is_active, self.profile().stopped_at), (True, None))
        self.assertEqual((self.shown()['username'], self.shown()['user_hidden']), ('ivan', False))
        self.assertIsNone(self.sign_in().json()['returned'])

    def test_it_is_not_in_the_ranking_and_the_assistant_does_not_name_it(self):
        other = self.person('maria')
        for user in (self.user, other):
            UserProfile.objects.filter(user=user).update(leaderboard_opt_in=True, gamification_points=50)
            PointTransaction.objects.create(user=user, action='proba', points=50, balance_after=50, description='Проба')
        MemeOfWeek.objects.create(title='Понеделник', user=self.user, status='approved', week_start=meme_week_start(timezone.localdate()), image='memes/a.webp')
        ranking = lambda: {key: [row['username'] for row in found['top']] for key, found in APIClient().get('/api/gamification/leaderboard/').json().items()}  # noqa: E731
        says = lambda question: match_builtin(AskContext(question, site_settings=SiteSettings.objects.first())).text  # noqa: E731
        self.assertEqual(ranking(), dict.fromkeys(('weekly', 'monthly', 'all_time'), ['ivan', 'maria']))
        self.assertIn('ivan', says('Кой води в класацията?') + says('Кое е мемето на седмицата?'))
        self.stop()
        self.assertEqual(ranking(), dict.fromkeys(('weekly', 'monthly', 'all_time'), ['maria']))
        self.assertNotIn('ivan', says('Кой води в класацията?') + says('Кое е мемето на седмицата?'))
        self.assertIn('от скрит потребител', says('Кое е мемето на седмицата?'))

    def test_who_was_stopped_by_the_team_is_told_so_only_with_the_right_password(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertNotIn('екипа', str(self.sign_in(password='greshna').json()))
        answer = self.sign_in()
        self.assertEqual(answer.status_code, 401)
        self.assertIn('спрян от екипа', str(answer.json()))
        self.assertFalse(User.objects.get(pk=self.user.pk).is_active)
        self.assertEqual(self.shown()['username'], 'ivan')  # what the team stops keeps its name

    def test_all_devices_are_signed_out_and_get_no_messages(self):
        self.sign_in()
        PushSubscription.objects.create(user=self.user, endpoint='https://push.example/1', endpoint_hash='1' * 64, p256dh='k', auth='a', active=True)
        letter = Notification.objects.create(text='Здравей', user=self.user)
        self.assertEqual(_eligible_subscriptions(letter).count(), 1)
        self.stop()
        self.assertFalse(BlogLoginSession.objects.filter(user=self.user, revoked_at__isnull=True).exists())
        self.assertEqual(_eligible_subscriptions(letter).count(), 0)
        self.sign_in()
        self.assertEqual(_eligible_subscriptions(letter).count(), 1)

    def test_a_password_is_asked_for(self):
        for address in ('deactivate', 'delete'):
            answer = self.client_of(self.user).post(f'/api/auth/profile/{address}/', {'current_password': 'greshna'}, format='json')
            self.assertEqual(answer.status_code, 400, address)
        self.assertTrue(self.profile().user.is_active)

    def test_the_team_can_bring_anybody_back_from_the_admin(self):
        self.delete()
        user = User.objects.get(pk=self.user.pk)
        user.is_active = True
        user.save()
        self.assertEqual((self.profile().stopped_at, self.profile().delete_on), (None, None))


class StoppedInTheOldWayTests(Base):
    def test_who_has_done_it_alone_can_come_back_and_who_was_stopped_by_the_team_cannot(self):
        boss = User.objects.create_superuser('shef', 'shef@example.com', PASSWORD)
        by_session, by_message, later_by_team, by_team = self.user, self.person('maria'), self.person('petar'), self.person('georgi')
        when = timezone.now() - timedelta(days=5)
        for user in (by_session, later_by_team):
            BlogLoginSession.objects.create(user=user, ip_address='203.0.113.9', last_seen_at=when, expires_at=when, refresh_jti=user.username, revoked_at=when, revoked_reason='account_deactivated')
        Notification.objects.create(user=by_message, text='Профилът Ви беше деактивиран.', deduplication_key=f'account-deactivated:{by_message.pk}:2026-12-20')
        for user in (later_by_team, by_team):
            LogEntry.objects.create(user=boss, content_type=ContentType.objects.get_for_model(User), object_id=user.pk, object_repr=str(user), action_flag=2, change_message='Променен „Активен“.')
        User.objects.exclude(pk=boss.pk).update(is_active=False)
        import_module('blog.migrations.0118_who_stopped_alone').remember(apps, None)
        self.assertEqual([bool(self.profile(user).stopped_at) for user in (by_session, by_message, later_by_team, by_team)], [True, True, False, False])
        self.assertEqual([self.sign_in(user.username).status_code for user in (by_session, by_message, later_by_team, by_team)], [200, 200, 401, 401])


class DeletingTests(Base):
    def test_what_will_be_lost_is_said_before(self):
        MemeOfWeek.objects.create(user=self.user, title='М', image='m.png')
        UserProfile.objects.filter(user=self.user).update(gamification_points=40)
        found = self.client_of(self.user).get('/api/auth/profile/delete/').json()
        self.assertEqual((found['may'], found['days'], found['needs_password'], found['goes']['points'], found['stays']['comments'], found['stays']['memes']), (True, 30, True, 40, 1, 1))

    def test_the_account_waits_thirty_days_and_a_sign_in_saves_it(self):
        day = timezone.localdate() + timedelta(days=30)
        self.assertEqual(self.delete().json(), {'delete_on': day.isoformat(), 'letter': True})
        cleanup_personal_data(days=90, now=timezone.now() + timedelta(days=29))
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.assertEqual(self.sign_in().json()['returned'], {'was_waiting': True})
        cleanup_personal_data(days=90, now=timezone.now() + timedelta(days=60))
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_then_everything_goes_but_the_comment_stays_without_a_name(self):
        self.delete()
        later = timezone.now() + timedelta(days=30)
        self.assertEqual(cleanup_personal_data(days=90, now=later, dry_run=True)['deleted_accounts'], 1)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.assertEqual(cleanup_personal_data(days=90, now=later)['deleted_accounts'], 1)
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists() or UserProfile.objects.filter(user_id=self.user.pk).exists())
        self.assertEqual((self.shown()['username'], self.shown()['user_hidden'], self.shown()['content']), (None, False, 'Здравейте'))

    def test_the_journal_does_not_keep_the_name(self):
        boss = User.objects.create_superuser('shef', 'shef@example.com', PASSWORD)
        note = lambda thing: LogEntry.objects.create(user=boss, content_type=ContentType.objects.get_for_model(thing), object_id=thing.pk, object_repr=str(thing), action_flag=2, change_message='Дадени точки: 5.')  # noqa: E731
        mine, profile, other = note(self.user), note(self.profile()), note(boss)
        self.delete()
        cleanup_personal_data(days=90, now=timezone.now() + timedelta(days=30))
        self.assertEqual([LogEntry.objects.get(pk=entry.pk).object_repr for entry in (mine, profile, other)], ['Изтрит профил', 'Изтрит профил', 'shef'])

    def test_an_active_or_a_team_stopped_account_is_never_deleted_by_itself(self):
        UserProfile.objects.filter(user=self.user).update(delete_on=timezone.localdate() - timedelta(days=5))
        cleanup_personal_data(days=90)
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        cleanup_personal_data(days=90)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_one_that_cannot_be_deleted_does_not_stop_the_others(self):
        other = self.person('petar')
        self.delete()
        self.delete(other)
        real = accounts.delete_for_good
        with patch.object(accounts, 'delete_for_good', side_effect=lambda user, now: (_ for _ in ()).throw(ValueError) if user == self.user else real(user, now)), self.assertLogs(accounts.logger, 'ERROR'):
            self.assertEqual(cleanup_personal_data(days=90, now=timezone.now() + timedelta(days=31))['deleted_accounts'], 1)
        self.assertEqual(set(User.objects.filter(username__in=('ivan', 'petar')).values_list('username', flat=True)), {'ivan'})

    def test_nobody_takes_the_name_for_ninety_days(self):
        self.delete()
        later = timezone.now() + timedelta(days=30)
        cleanup_personal_data(days=90, now=later)
        self.assertTrue(is_taken('Ivan'))  # and what only looks like it
        self.assertNotIn('ivan', KeptName.objects.get().digest)
        cleanup_personal_data(days=90, now=later + timedelta(days=91))
        self.assertFalse(is_taken('ivan'))

    def test_who_has_worked_in_the_admin_cannot_delete_the_account_alone(self):
        staff = self.person('avtor', is_staff=True)
        self.assertEqual((self.delete(staff).status_code, self.client_of(staff).get('/api/auth/profile/delete/').json()['may']), (403, False))
        LogEntry.objects.create(user=self.user, action_flag=2, object_repr='x', change_message='x')
        self.assertEqual(self.delete().status_code, 403)
        self.assertEqual(self.stop().status_code, 200)

    def test_with_google_a_word_is_typed_instead_of_a_password(self):
        self.user.set_unusable_password()
        self.user.save()
        self.assertEqual(self.delete(word='да').status_code, 400)
        self.assertEqual(self.delete(word=' изтрий ').status_code, 200)

    def test_the_cleaning_names_what_it_did(self):
        from django.contrib import admin
        labels = admin.site._registry[PersonalDataCleanupRun].RESULT_LABELS
        self.assertLessEqual({'deleted_accounts', 'old_texts'}, set(labels))


class LetterTests(Base):
    def link(self, letter=-1):
        return re.search(r'#return=(\S+)', mail.outbox[letter].body)[1]

    def back(self, token):
        return APIClient().post('/api/auth/profile/return/', {'token': token}, format='json')

    def test_the_link_brings_the_account_back_and_works_again_the_next_time(self):
        self.delete()
        self.assertEqual((mail.outbox[0].to, mail.outbox[0].subject), (['ivan@example.com'], KINDS['deleting'].subject))
        token = self.link()
        self.assertEqual(self.back(token).json(), {'username': 'ivan'})
        self.assertEqual((self.profile().user.is_active, self.profile().delete_on), (True, None))
        self.assertEqual(self.back(token).status_code, 400)  # nothing to bring back now
        self.stop()
        self.assertEqual(self.back(token).status_code, 200)

    def test_a_link_of_another_kind_or_too_old_does_nothing(self):
        self.stop()
        token = self.link()
        for wrong in ('', 'x', token[:-2], f'{token}x'):
            self.assertEqual(self.back(wrong).status_code, 400, wrong)
        with patch('django.core.signing.time.time', return_value=timezone.now().timestamp() + 40 * 86400):
            self.assertEqual(self.back(token).status_code, 400)
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        UserProfile.objects.filter(user=self.user).update(stopped_at=None)  # the team has stopped it since
        self.assertEqual(self.back(token).status_code, 400)

    def test_the_letters_cannot_be_used_up(self):
        for _ in range(3):
            self.stop()
            self.sign_in()
        self.assertEqual(len(mail.outbox), 1)
        with patch.object(accounts, 'MOST_LETTERS', 1), self.assertLogs(accounts.logger, 'WARNING'):
            self.assertEqual(self.stop(self.person('petar')).json()['letter'], False)
        self.assertEqual(len(mail.outbox), 1)

    def test_the_account_is_stopped_also_when_the_letter_cannot_go(self):
        with patch('blog.mailing.EmailMultiAlternatives.send', side_effect=OSError), self.assertLogs(accounts.logger, 'ERROR'):
            self.assertEqual(self.stop().json()['letter'], False)
        self.assertFalse(self.profile().user.is_active)
        other = self.person('petar')
        UserProfile.objects.filter(user=other).update(email_verified=False)
        self.assertEqual(self.stop(other).json()['letter'], False)

    def test_a_last_letter_comes_once_three_days_before(self):
        self.delete()
        for days, letters in ((26, 1), (27, 2), (28, 2)):
            cleanup_personal_data(days=90, now=timezone.now() + timedelta(days=days))
            self.assertEqual(len(mail.outbox), letters, days)
        self.assertEqual(mail.outbox[1].subject, KINDS['reminder'].subject)


class OnlyReadingTests(Base):
    def setUp(self):
        super().setUp()
        SiteSettings.objects.update_or_create(pk=1)
        self.moderator = self.person('moderator', is_staff=True)
        self.moderator.groups.add(Group.objects.get(name='Модератори'))
        self.page = reverse('admin:auth_user_writing', args=(self.user.pk,))

    def stop_writing(self, by=None, page=None, **data):
        self.client.force_login(by or self.moderator)
        return self.client.post(page or self.page, {'days': 7, 'reason': 'Обиди', **data})

    def write(self):
        return self.client_of(self.user).post(f'/api/posts/{self.post.pk}/comments/add/', {'content': 'Още'}, format='json')

    def test_the_person_reads_and_is_told_why_and_until_when(self):
        self.assertEqual(self.stop_writing().status_code, 302)
        answer = self.write()
        self.assertEqual(answer.status_code, 403)
        self.assertIn('Причина: Обиди', str(answer.json()))
        client = self.client_of(self.user)
        self.assertEqual(client.post('/api/memes/', {'title': 'x'}, format='json').status_code, 403)
        self.assertEqual(client.post('/api/bell-song-suggestions/submit/', {}, format='json').status_code, 403)
        self.assertEqual(client.get(f'/api/posts/{self.post.pk}/comments/').status_code, 200)
        self.assertIn('Обиди', Notification.objects.get(user=self.user, text__contains='не можете да пишете').text)
        self.assertEqual(self.sign_in().json()['user']['writing_stopped']['reason'], 'Обиди')

    def test_it_ends_by_itself_or_earlier_from_the_admin(self):
        self.stop_writing()
        UserProfile.objects.filter(user=self.user).update(writing_stopped_until=timezone.now() - timedelta(minutes=1))
        self.assertNotEqual(self.write().status_code, 403)  # there is also a pause between two comments
        self.stop_writing()
        self.assertEqual(self.write().status_code, 403)
        self.assertEqual(self.client.post(self.page, {'allow': 1}).status_code, 302)
        self.assertNotEqual(self.write().status_code, 403)

    def test_the_reason_is_in_the_export_and_is_forgotten_after_the_last_day(self):
        self.stop_writing()
        self.assertEqual(build_personal_data_export(self.profile().user)['account']['writing_stopped']['reason'], 'Обиди')
        cleanup_personal_data(days=90)
        self.assertEqual(self.profile().writing_stopped_reason, 'Обиди')
        cleanup_personal_data(days=90, now=timezone.now() + timedelta(days=8))
        self.assertEqual((self.profile().writing_stopped_until, self.profile().writing_stopped_reason), (None, ''))

    def test_the_moderator_stops_from_the_comment_and_goes_back_to_it(self):
        self.client.force_login(self.moderator)
        card = reverse('admin:blog_comments_change', args=(self.comment.pk,))
        self.assertContains(self.client.get(card), 'Спри писането')
        self.assertEqual(self.client.get(reverse('admin:auth_user_change', args=(self.user.pk,))).status_code, 403)  # the accounts are not for moderators
        page = self.client.get(self.page, {'next': card})
        self.assertContains(page, f'value="{card}"')
        self.assertNotContains(page, 'Досега е спиран')
        self.assertRedirects(self.stop_writing(next=card), card)
        self.assertContains(self.client.get(card), 'Не пише до')
        self.client.post(self.page, {'allow': 1})
        self.assertContains(self.client.get(self.page), 'Досега е спиран 1 път')
        self.assertRedirects(self.stop_writing(next='https://evil.example/'), reverse('admin-review'))
        self.assertEqual(LogEntry.objects.filter(change_message__startswith='Спряно писане до').count(), 2)

    def test_a_reason_and_one_of_the_periods_are_needed(self):
        for wrong in ({'reason': ' '}, {'days': 365}, {'days': ''}):
            self.assertEqual(self.stop_writing(**wrong).status_code, 400, wrong)
            self.assertIsNone(accounts.writing_stop(User.objects.get(pk=self.user.pk)), wrong)

    def test_who_may_stop_whom(self):
        author = self.person('avtor', is_staff=True)
        author.groups.add(Group.objects.get(name='Автори'))
        boss = self.person('shef', is_staff=True, is_superuser=True)
        self.assertEqual(self.stop_writing(by=author).status_code, 403)
        for person in (author, boss, self.moderator):
            self.assertEqual(self.stop_writing(page=reverse('admin:auth_user_writing', args=(person.pk,))).status_code, 403, person)
        self.assertEqual(self.stop_writing(by=boss, page=reverse('admin:auth_user_writing', args=(author.pk,))).status_code, 302)

    def test_the_state_of_the_account_is_on_the_page(self):
        boss = self.person('shef', is_staff=True, is_superuser=True)
        self.client.force_login(boss)
        person = reverse('admin:auth_user_change', args=(self.user.pk,))
        self.delete()
        self.assertContains(self.client.get(person), 'Човекът сам поиска да го изтрие')
        self.sign_in()
        self.stop()
        self.assertContains(self.client.get(person), 'Човекът сам го спря')
        self.sign_in()
        self.stop_writing(by=boss)
        self.assertContains(self.client.get(person), 'Може само да чете до')
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertContains(self.client.get(person), 'Спрян е от екипа')
