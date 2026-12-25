"""Small things that went wrong in the audit of December 2026."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .automatic_notifications import notify_event_reminder_if_due
from .games.engine import plain_answer
from .meme_weeks import current_week_start, finalize_meme_weeks
from .models import Event, MemeOfWeek, MemeWeekResult, Notification, PostImage, Posts, SiteSettings, UserProfile

User = get_user_model()


class AnswerTests(SimpleTestCase):
    def test_a_full_stop_or_quotes_do_not_make_an_answer_wrong(self):
        for answer in ('сензор.', '„Сензор“', ' сензор! ', '"сензор"'):
            self.assertEqual(plain_answer(answer), 'сензор')
        self.assertNotEqual(plain_answer('два сензора'), 'сензор')


class ReminderTests(TestCase):
    def test_a_moved_event_is_reminded_of_again(self):
        now = timezone.now()
        event = Event.objects.create(title='Концерт', start_datetime=now + timedelta(hours=5), published=True)
        Event.objects.filter(pk=event.pk).update(publication_notified_at=now - timedelta(days=3), reminder_notified_at=None)
        self.assertIsNotNone(notify_event_reminder_if_due(event.pk, now=now))
        self.assertIsNone(notify_event_reminder_if_due(event.pk, now=now))
        event.refresh_from_db()
        event.start_datetime += timedelta(days=10)
        event.save()
        self.assertIsNotNone(notify_event_reminder_if_due(event.pk, now=now + timedelta(days=10)))
        self.assertEqual(Notification.objects.filter(category='event_reminder').count(), 2)


class MemeWeekTests(TestCase):
    def setUp(self):
        SiteSettings.objects.get_or_create(pk=1)
        self.week = current_week_start() - timedelta(days=7)
        self.author = User.objects.create_user('ani')
        self.meme = MemeOfWeek.objects.create(title='М', user=self.author, status='approved', image='memes/x.jpg')
        MemeOfWeek.objects.filter(pk=self.meme.pk).update(week_start=self.week)

    def test_without_votes_nobody_wins(self):
        finalize_meme_weeks()
        self.assertIsNone(MemeWeekResult.objects.get(week_start=self.week).winner)

    def test_an_interrupted_ending_is_finished_the_next_time(self):
        MemeOfWeek.objects.filter(pk=self.meme.pk).update(votes=3)
        with patch('blog.meme_weeks._announce', side_effect=RuntimeError('stop')), self.assertLogs('blog.meme_weeks', 'ERROR'):
            finalize_meme_weeks()
        self.assertIsNone(MemeWeekResult.objects.get().announced_at)
        finalize_meme_weeks()
        finalize_meme_weeks()
        self.assertIsNotNone(MemeWeekResult.objects.get().announced_at)
        self.assertEqual(Notification.objects.filter(category='content_meme').count(), 1)


class AdminTests(TestCase):
    def setUp(self):
        SiteSettings.objects.get_or_create(pk=1)
        self.shef = User.objects.create_superuser('shef', 's@example.com', 'x')
        self.client.force_login(self.shef)

    def test_a_late_approval_gives_the_day_of_the_approval(self):
        post = Posts.objects.create(title='Стара чернова', hook='К', content='Т', published=True, allowed=False)
        Posts.objects.filter(pk=post.pk).update(created_at=timezone.now() - timedelta(days=30))
        url = reverse('admin:blog_posts_change', args=(post.pk,))
        form = self.client.get(url).context['adminform'].form
        data = {name: form.get_initial_for_field(field, name) for name, field in form.fields.items()}
        data = {name: value for name, value in data.items() if isinstance(value, (str, int)) and value not in ('', False)}
        answer = self.client.post(url, {**data, 'allowed': 'on', 'images-TOTAL_FORMS': 0, 'images-INITIAL_FORMS': 0})
        self.assertEqual(answer.status_code, 302, answer.content[:300])
        post.refresh_from_db()
        self.assertLess(timezone.now() - post.published_at, timedelta(minutes=5))

    def test_the_page_for_points_looks_like_the_rest(self):
        profile, _ = UserProfile.objects.get_or_create(user=User.objects.create_user('ani'))
        answer = self.client.post(reverse('admin:blog_userprofile_changelist'), {'action': 'adjust_points', '_selected_action': [profile.pk]})
        self.assertContains(answer, 'Промени точките')
        self.assertContains(answer, 'Отказ')
        self.assertContains(answer, 'ani')

    def test_statistics_do_not_lead_to_a_closed_door(self):
        helper = User.objects.create_user('stats', is_staff=True)
        helper.user_permissions.set(Permission.objects.filter(codename='view_pageview'))
        self.client.force_login(helper)
        self.assertEqual(self.client.get('/admin/').status_code, 200)


class SitemapTests(TestCase):
    """Search engines hear about every public page and about nothing else."""

    def setUp(self):
        SiteSettings.objects.get_or_create(pk=1)
        self.author = User.objects.create_user('redaktor')

    def addresses(self):
        text = self.client.get('/sitemap/').content.decode()
        return {part.split('</loc>')[0].split('://', 1)[1].partition('/')[2] for part in text.split('<loc>')[1:]}

    def post(self, **values):
        return Posts.objects.create(title='Новина', hook='Кратко', content='Текст', author=self.author, **{'published': True, 'allowed': True, **values})

    def test_only_what_everybody_can_open(self):
        shown = self.post()
        hidden = [self.post(published=False), self.post(allowed=False), self.post(published_at=timezone.now() + timedelta(days=2))]
        found = self.addresses()
        self.assertIn(f'post/{shown.pk}', found)
        self.assertFalse(found & {f'post/{post.pk}' for post in hidden})
        self.assertFalse(found & {'login', 'register', 'profile', 'tv', 'easter-egg'})
        self.assertLessEqual({'', 'news', 'events', 'gallery', 'program', 'contact'}, found)

    def test_an_album_only_for_a_post_with_photos(self):
        plain, album = self.post(), self.post()
        PostImage.objects.bulk_create(PostImage(post=album, image=f'posts/{name}.jpg', position=at) for at, name in enumerate('xy'))
        found = self.addresses()
        self.assertIn(f'gallery/{album.pk}', found)
        self.assertNotIn(f'gallery/{plain.pk}', found)

    def test_a_page_that_is_switched_off_is_left_out(self):
        self.assertIn('bell-suggest', self.addresses())
        SiteSettings.objects.filter(pk=1).update(enable_bell_suggestions=False)
        self.assertNotIn('bell-suggest', self.addresses())


class PreparedNotificationTests(TestCase):
    def test_phones_get_it_when_it_is_switched_on_for_the_first_time(self):
        with patch('blog.push_signals.web_push_is_configured', return_value=True), \
                patch('blog.push_signals.send_notification_push') as send, self.captureOnCommitCallbacks(execute=True):
            notice = Notification.objects.create(text='Утре няма час', enabled=False)
            notice.text = 'Утре няма учебни занятия'
            notice.save()
            send.assert_not_called()
        with patch('blog.push_signals.web_push_is_configured', return_value=True), patch('blog.push_signals.send_notification_push') as send:
            with self.captureOnCommitCallbacks(execute=True):
                notice.enabled = True
                notice.save()
            send.assert_called_once_with(notice.pk)
            with self.captureOnCommitCallbacks(execute=True):
                notice.text += '!'
                notice.save()
            send.assert_called_once()


class EmailLogoTests(TestCase):
    def test_the_logo_is_a_picture_every_mail_program_shows(self):
        html = render_to_string('email/verify-email.html', {'username': 'ani', 'verification_url': 'https://x', 'expiry_time': '', 'logo_url': 'https://pgknma.space/logo-dark.png'})
        self.assertIn('src="https://pgknma.space/logo-dark.png"', html)
        self.assertNotIn('data:image', html)
