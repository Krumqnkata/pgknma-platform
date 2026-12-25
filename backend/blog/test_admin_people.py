"""People with their pictures in the admin, and the menu of the settings."""

from datetime import datetime, timedelta

from django.contrib.auth.models import Permission, User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from . import admin_people
from .admin import SiteSettingsAdmin
from .models import BellSongSuggestion, Comments, ContactSubmission, Posts, SiteSettings, UserProfile


class PeopleTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('people-admin', 'people@example.com', 'x', first_name='Мария', last_name='Петрова')
        self.client.force_login(self.admin)
        self.student = User.objects.create_user('ivan_11a', 'ivan@example.com', 'x')

    def picture(self, user, preset='robot'):
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.avatar_source, profile.avatar_preset = UserProfile.AvatarSource.PRESET, preset
        profile.save()
        return profile.avatar_url

    def page(self, model):
        return self.client.get(reverse(f'admin:{model}_changelist'))

    def test_my_picture_is_in_the_menu_and_on_the_start_page(self):
        page = self.client.get(reverse('admin:index'))
        self.assertContains(page, 'aria-hidden="true">МП</span>', count=2)
        url = self.picture(self.admin)
        page = self.client.get(reverse('admin:index'))
        self.assertContains(page, f'<img src="{url}"', count=2)
        self.assertContains(page, 'Добре дошли, Мария!')
        self.assertContains(page, 'Смени профилната снимка')

    def test_an_account_without_a_profile_gets_letters(self):
        UserProfile.objects.filter(user=self.student).delete()
        self.assertIn('>i</span>', str(admin_people.user_avatar(User.objects.get(pk=self.student.pk))))
        self.assertEqual(admin_people.person(None), '—')

    def test_names_cannot_bring_html(self):
        self.student.first_name = '<script>x</script>'
        self.student.save()
        ContactSubmission.objects.create(name='<b>Петър</b>', email='p@example.com', reason='Общо запитване', message='<img src=x onerror=alert(1)>')
        for model in ('auth_user', 'blog_contactsubmission'):
            page = self.page(model)
            for text in ('<script>x</script>', '<b>Петър</b>', '<img src=x'):
                self.assertNotContains(page, text)

    def test_lists_show_the_picture_of_the_person(self):
        url = self.picture(self.student)
        post = Posts.objects.create(title='Публикация', hook='h', content='c', author=self.student)
        Comments.objects.create(content='Браво на отбора', user=self.student, post=post)
        BellSongSuggestion.objects.create(title='Песен', link='https://youtu.be/dQw4w9WgXcQ', user=self.student)
        for model in ('blog_posts', 'blog_comments', 'blog_bellsongsuggestion', 'auth_user', 'blog_userprofile'):
            self.assertContains(self.page(model), f'<img src="{url}"', msg_prefix=model)
        self.assertContains(self.page('blog_comments'), 'Под „Публикация“')
        self.assertContains(self.page('blog_bellsongsuggestion'), 'https://i.ytimg.com/vi/dQw4w9WgXcQ/mqdefault.jpg')

    def test_the_number_of_queries_does_not_grow_with_the_rows(self):
        post = Posts.objects.create(title='Публикация', hook='h', content='c')

        def queries(first, last):
            for number in range(first, last):
                user = User.objects.create_user(f'reader{number}')
                Comments.objects.create(content='Коментар', user=user, post=post)
                BellSongSuggestion.objects.create(title='Песен', link='https://youtu.be/dQw4w9WgXcQ', user=user)
            counts = []
            for model in ('blog_comments', 'blog_bellsongsuggestion', 'auth_user', 'blog_userprofile'):
                with CaptureQueriesContext(connection) as counter:
                    self.page(model)
                counts.append(len(counter))
            return counts

        queries(0, 2)  # the first visit fills the caches
        few = queries(2, 4)
        self.assertEqual(queries(4, 10), few)

    def test_emails_are_only_for_superusers(self):
        helper = User.objects.create_user('helper', password='x', is_staff=True)
        helper.user_permissions.add(Permission.objects.get(codename='view_user', content_type__app_label='auth'))
        self.client.force_login(helper)
        page = self.page('auth_user')
        self.assertContains(page, 'ivan_11a')
        self.assertNotContains(page, 'ivan@example.com')

    def test_time_in_words(self):
        self.assertIn('току-що', admin_people.ago(timezone.now()))
        self.assertIn('преди 3', admin_people.ago(timezone.now() - timedelta(hours=3, minutes=5)))
        self.assertIn('01.02.2020', admin_people.ago(timezone.make_aware(datetime(2020, 2, 1))))
        self.assertEqual(admin_people.ago(None), '—')


class SettingsMenuTests(TestCase):
    def test_every_section_is_in_the_menu(self):
        self.client.force_login(User.objects.create_superuser('menu-admin', 'menu@example.com', 'x'))
        settings = SiteSettings.objects.first() or SiteSettings.objects.create()
        url = reverse('admin:blog_sitesettings_change', args=(settings.pk,))
        site, ai = self.client.get(url), self.client.get(f'{url}?part=ai')
        for name, _ in SiteSettingsAdmin.fieldsets:
            is_ai = name in SiteSettingsAdmin.AI_SECTIONS
            self.assertContains(ai, f'data-section="{name}"', count=int(is_ai))
            self.assertContains(site, f'data-section="{name}"', count=int(not is_ai))
