from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory

from .gamification.services import award_activity
from .models import Comments, Notification, Posts, SiteSettings, UserProfile
from .session_auth import issue_session_tokens
from .usernames import is_taken

User = get_user_model()
PASSWORD = 'Slanchevo-utro-27'


class AccountCase(TestCase):
    def setUp(self):
        SiteSettings.objects.get_or_create(pk=1)
        self.post = Posts.objects.create(title='Новина', hook='Кратко', content='Текст', published=True, allowed=True)

    def person(self, name, **more):
        user = User.objects.create_user(name, f'{name}@example.com', PASSWORD, **more)
        UserProfile.objects.update_or_create(user=user, defaults={'email_verified': True})
        return user

    def signed_in(self, user):
        """As in the browser: with tokens."""
        _, refresh = issue_session_tokens(user, APIRequestFactory().post('/'), auth_method='password')
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        return client, str(refresh)


class NameTests(AccountCase):
    def test_a_name_that_only_looks_like_another_one_is_taken(self):
        krum = self.person('Krum')
        for name in ('krum', 'Кrum', 'KRUМ'):  # with Cyrillic К and М
            self.assertTrue(is_taken(name), name)
        self.assertFalse(is_taken('Кrum', except_user=krum))
        self.assertFalse(is_taken('Крум'))
        self.assertFalse(self.client.get('/api/auth/check-username/', {'username': 'Кrum'}).json()['is_available'])

    def test_a_pupil_cannot_sound_like_the_team_or_the_school(self):
        pupil, team = self.person('ученик'), self.person('редактор', is_staff=True)
        client, _ = self.signed_in(pupil)
        for name in ('admin', 'Admin_2', 'АДМИН', 'аdmin', 'ПГКНМА', 'pgknma.2027', 'Модератор-1', 'директор'):  # „аdmin“ with a Cyrillic „а“
            with self.subTest(name=name):
                cache.clear()  # the limit of account changes is not what is tested here
                answer = client.put('/api/auth/profile/change-username/', {'new_username': name, 'current_password': PASSWORD}, format='json')
                self.assertIn('new_username', answer.json())
                self.assertEqual(self.client.get('/api/auth/check-username/', {'username': name}).status_code, 400)
        for name in ('badminton', 'adminka', 'Мария'):  # a kept word only inside another word
            with self.subTest(name=name):
                self.assertTrue(self.client.get('/api/auth/check-username/', {'username': name}).json()['is_available'])
        cache.clear()
        self.addCleanup(cache.clear)
        team_client, _ = self.signed_in(team)
        answer = team_client.put('/api/auth/profile/change-username/', {'new_username': 'pgknma_admin', 'current_password': PASSWORD}, format='json')
        self.assertEqual(answer.status_code, 200, answer.content.decode())

    def test_without_a_password_the_name_can_still_be_changed(self):
        user = self.person('потребител-abc123')
        user.set_unusable_password()
        user.save()
        client = APIClient()
        client.force_authenticate(user)
        answer = client.put('/api/auth/profile/change-username/', {'new_username': 'мария'}, format='json')
        self.assertEqual(answer.status_code, 200, answer.content)
        user.refresh_from_db()
        self.assertEqual(user.username, 'мария')


class LeavingTests(AccountCase):
    def test_deactivating_asks_for_the_password(self):
        client, _ = self.signed_in(self.person('ani'))
        self.assertEqual(client.post('/api/auth/profile/deactivate/', {}, format='json').status_code, 400)
        self.assertTrue(User.objects.get(username='ani').is_active)
        self.assertEqual(client.post('/api/auth/profile/deactivate/', {'current_password': PASSWORD}, format='json').status_code, 200)
        self.assertFalse(User.objects.get(username='ani').is_active)

    def test_the_last_one_with_full_access_stays(self):
        client, _ = self.signed_in(self.person('shef', is_staff=True, is_superuser=True))
        self.assertEqual(client.post('/api/auth/profile/deactivate/', {'current_password': PASSWORD}, format='json').status_code, 403)
        self.assertTrue(User.objects.get(username='shef').is_active)

    def test_ending_the_other_sessions_closes_the_admin_there(self):
        user = self.person('shef', is_staff=True, is_superuser=True)
        self.client.force_login(user)  # the admin on another computer
        client, _ = self.signed_in(user)
        self.assertEqual(self.client.get('/admin/').status_code, 200)
        self.assertEqual(client.post('/api/profile/sessions/revoke-others/', {}, format='json').status_code, 200)
        self.assertEqual(self.client.get('/admin/').status_code, 302)

    def test_a_new_password_from_the_admin_ends_the_session_and_not_only_its_requests(self):
        user = self.person('ani')
        _, refresh = self.signed_in(user)
        user.set_password('Друга-парола-99')
        user.save()
        self.assertEqual(APIClient().post('/api/auth/token/refresh/', {'refresh': refresh}, format='json').status_code, 401)

    def test_a_refused_sign_in_is_logged_without_the_name(self):
        with self.assertLogs('blog.login', 'WARNING') as log:
            self.client.post('/admin/login/', {'username': 'tajna-parola', 'password': 'x'})
        self.assertNotIn('tajna-parola', ''.join(log.output))
        self.assertIn('/admin/login/', log.output[0])


class CommentTests(AccountCase):
    def write(self, user, text='Здравейте', parent=None):
        client = APIClient()
        client.force_authenticate(user)
        return client.post(f'/api/posts/{self.post.pk}/comments/add/', {'content': text, 'parent': parent}, format='json')

    def test_an_answer_to_an_answer_is_for_who_wrote_it(self):
        ani, boris, vera = (self.person(name) for name in ('ani', 'boris', 'vera'))
        first = self.write(ani).json()['id']
        second = self.write(boris, parent=first).json()['id']
        third = self.write(vera, parent=second).json()
        self.assertEqual((third['parent_id'], third['parent_username']), (first, 'boris'))
        self.assertEqual(list(Notification.objects.filter(source_object_id=str(third['id'])).values_list('user__username', flat=True)), ['boris'])

    def test_deleting_does_not_go_around_the_limit(self):
        ani = self.person('ani')
        Comments.objects.get(pk=self.write(ani).json()['id']).delete()
        self.assertEqual(self.write(ani).status_code, 429)


class PointsTests(AccountCase):
    def test_everybody_gets_points_for_the_same_post(self):
        for name in ('ani', 'boris'):
            user = self.person(name)
            _, created = award_activity(user, 'post_read', self.post)
            self.assertTrue(created, name)
            self.assertFalse(award_activity(user, 'post_read', self.post)[1])


class HiddenEmailTests(AccountCase):
    def test_hidden_emails_cannot_be_guessed_from_the_address(self):
        self.person('ani')
        helper = self.person('igri', is_staff=True)
        helper.user_permissions.set(Permission.objects.filter(codename='view_user'))
        self.client.force_login(helper)
        for lookup in ('email__startswith=a', 'password__startswith=p'):
            self.assertEqual(self.client.get(f'/admin/auth/user/?{lookup}').status_code, 400, lookup)
        self.assertEqual(self.client.get('/admin/auth/user/?is_active__exact=1').status_code, 200)


class NightTests(TestCase):
    def test_a_poll_from_midnight_is_announced_in_the_morning(self):
        from .models import PollQuestion

        SiteSettings.objects.get_or_create(pk=1)
        midnight = timezone.localtime().replace(hour=0, minute=5)
        poll = PollQuestion.objects.create(title='Анкета', start_date=midnight - timedelta(minutes=5), end_date=midnight + timedelta(days=7))
        PollQuestion.objects.filter(pk=poll.pk).update(activation_notified_at=None)
        Notification.objects.all().delete()
        for hour, announced in ((0, False), (8, True)):
            with patch('blog.management.commands.dispatch_scheduled_notifications.timezone.now', return_value=midnight.replace(hour=hour)):
                call_command('dispatch_scheduled_notifications', verbosity=0)
            self.assertEqual(Notification.objects.filter(category='content_poll').exists(), announced, hour)
