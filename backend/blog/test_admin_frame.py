"""The menu, the starred pages, the roles as a table of rights and the password of Google accounts."""

import re
from datetime import timedelta
from unittest.mock import patch

from django.contrib import admin
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Group, Permission, User
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import admin_roles
from .admin_navigation import ADMIN_NAVIGATION, AREAS
from .admin_roles import AdminRole, role_difference, sync_admin_roles
from .admin_shortcuts import LIMIT, clean_link
from .models import AdminShortcut, Category, Comments, Event, Posts, PrivacyPolicy


class MenuTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('frame-admin', 'frame@example.com', 'x', first_name='Мария')
        self.client.force_login(self.admin)

    def test_every_page_has_an_area_and_keeps_its_address(self):
        self.assertEqual({section['area'] for section in ADMIN_NAVIGATION}, {area['key'] for area in AREAS})
        links = [item['link'] for section in ADMIN_NAVIGATION for item in section['items']]
        self.assertEqual(len(links), len(set(links)))
        for link in links:
            self.assertIn(self.client.get(link).status_code, (200, 302), link)

    def test_the_open_page_is_marked_with_its_area(self):
        for link, area, title in (
            (reverse('admin:blog_posts_add'), 'write', 'Публикации'),
            (reverse('admin:blog_sitesettings_cleanup'), 'settings', 'Почистване на записи'),
            (reverse('admin-help'), 'home', 'Ръководство'),
        ):
            page = self.client.get(link)
            frame = page.wsgi_request.admin_frame
            self.assertEqual([item['key'] for item in frame['areas'] if item.get('active')], [area], link)
            self.assertEqual({item['title'] for item in frame['areas'] for item in item['items'] if item['active']}, {title}, link)

    def test_a_person_sees_only_what_they_may_open_and_create(self):
        writer = User.objects.create_user('frame-writer', password='x', is_staff=True)
        writer.user_permissions.add(*Permission.objects.filter(content_type__app_label='blog', codename__in=('view_event', 'add_event')))
        self.client.force_login(writer)
        page = self.client.get(reverse('admin:index'))
        frame = page.wsgi_request.admin_frame
        self.assertEqual([area['key'] for area in frame['areas']], ['home', 'write', 'chat'])
        self.assertEqual([item['title'] for item in frame['new']], ['Събитие'])

    def test_a_starred_list_with_a_filter_is_a_saved_view(self):
        link = reverse('admin:blog_event_changelist') + '?published__exact=0&p=3'
        self.assertRedirects(
            self.client.post(reverse('admin-shortcut-save'), {'link': link, 'title': '  Скрити   събития '}),
            reverse('admin:blog_event_changelist') + '?published__exact=0',
        )
        shortcut = AdminShortcut.objects.get()
        self.assertEqual((shortcut.title, shortcut.icon), ('Скрити събития', 'event'))
        self.client.post(reverse('admin-shortcut-save'), {'link': shortcut.link, 'title': 'Чернови'})
        page = self.client.get(shortcut.link)
        self.assertContains(page, 'Махни от любими')
        self.assertEqual(page.wsgi_request.admin_frame['current'].title, 'Чернови')

        self.client.force_login(User.objects.create_superuser('frame-other', 'o@example.com', 'x'))
        self.assertNotContains(self.client.get(shortcut.link), 'Махни от любими')
        self.client.post(reverse('admin-shortcut-remove', args=(shortcut.pk,)))
        self.assertTrue(AdminShortcut.objects.exists())  # only the owner may
        self.client.force_login(self.admin)
        self.client.post(reverse('admin-shortcut-remove', args=(shortcut.pk,)), {'next': 'https://example.com/'})
        self.assertFalse(AdminShortcut.objects.exists())

    def test_only_pages_of_the_admin_can_be_starred(self):
        for link in ('https://example.com/admin/', '//example.com/admin/', '/profile', 'javascript:alert(1)', '/admin//example.com', '/admin/../x', ''):
            self.assertIsNone(clean_link(link), link)
            self.assertEqual(self.client.post(reverse('admin-shortcut-save'), {'link': link, 'title': 'x'}).status_code, 400, link)
        self.assertEqual(clean_link('/admin/blog/posts/?q=а&p=2&_popup=1'), '/admin/blog/posts/?q=%D0%B0')
        self.assertEqual(self.client.get(reverse('admin-shortcut-save')).status_code, 405)

    def test_limit_and_order(self):
        for number in range(LIMIT + 1):
            self.client.post(reverse('admin-shortcut-save'), {'link': f'/admin/blog/posts/{number}/change/', 'title': str(number)})
        self.assertEqual(AdminShortcut.objects.count(), LIMIT)
        first, second = AdminShortcut.objects.all()[:2]
        self.client.post(reverse('admin-shortcut-order'), {'ids': f'{second.pk},{first.pk},x'})
        self.assertEqual(list(AdminShortcut.objects.filter(pk__in=(first.pk, second.pk))), [second, first])

    def test_recent_records_are_mine_and_not_deleted(self):
        post = Posts.objects.create(title='Моята', hook='h', content='c')
        gone = Posts.objects.create(title='Изтритата', hook='h', content='c')
        event = Event.objects.create(title='Чуждото', description='d', location='l', start_datetime=timezone.now())
        other = User.objects.create_superuser('frame-second', 's@example.com', 'x')
        for user, obj, flag in ((self.admin, post, ADDITION), (self.admin, post, CHANGE), (self.admin, gone, CHANGE), (self.admin, gone, DELETION), (other, event, CHANGE)):
            LogEntry.objects.create(
                user=user, content_type=ContentType.objects.get_for_model(obj), object_id=obj.pk, object_repr=obj.title, action_flag=flag,
            )
        frame = self.client.get(reverse('admin:index')).wsgi_request.admin_frame
        self.assertEqual([item['title'] for item in frame['recent']], ['Моята'])


class RoleTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('roles-admin', 'roles@example.com', 'x')
        self.client.force_login(self.admin)
        sync_admin_roles(reset=True)
        self.role = Group.objects.get(name='Автори')

    def names(self):
        return {f'{app}.{name}' for app, name in self.role.permissions.values_list('content_type__app_label', 'codename')}

    def test_a_new_right_in_the_code_reaches_the_role_but_a_removed_one_stays_removed(self):
        self.role.permissions.remove(Permission.objects.get(codename='add_posts', content_type__app_label='blog'))
        standard = next(role for role in admin_roles.ADMIN_ROLES if role.name == 'Автори')
        newer = AdminRole(standard.name, standard.description, standard.permissions | {'blog.view_event'})
        with patch.object(admin_roles, 'ADMIN_ROLES', (newer,)):
            result = sync_admin_roles()
            self.assertEqual(result['added'], {'Автори': ['blog.view_event']})
            self.assertEqual(sync_admin_roles()['added'], {})
        self.assertIn('blog.view_event', self.names())
        self.assertNotIn('blog.add_posts', self.names())

    def test_a_role_from_before_the_synchronization_gets_what_it_misses(self):
        self.role.baseline.delete()
        self.role.permissions.clear()
        sync_admin_roles()
        self.assertEqual(role_difference(self.role), ([], []))

    def test_the_table_keeps_every_right_when_it_is_saved(self):
        rare = Permission.objects.get(codename='view_session')
        self.role.permissions.add(rare)
        before = set(self.role.permissions.values_list('pk', flat=True))
        page = self.client.get(reverse('admin:auth_group_change', args=(self.role.pk,)))
        self.assertContains(page, 'aria-label="Публикации: Променя"')
        self.assertContains(page, 'type="checkbox" name="permissions"', count=Permission.objects.count())
        self.client.post(reverse('admin:auth_group_change', args=(self.role.pk,)), {'name': 'Автори', 'permissions': list(before)})
        self.assertEqual(set(self.role.permissions.values_list('pk', flat=True)), before)

    def test_back_to_the_standard_asks_first(self):
        self.role.permissions.clear()
        url = reverse('admin:auth_group_reset_role', args=(self.role.pk,))
        self.assertContains(self.client.get(url), 'Ще получи')
        self.assertFalse(self.role.permissions.exists())
        self.client.post(url)
        self.assertEqual(role_difference(self.role), ([], []))
        self.client.force_login(User.objects.create_user('roles-staff', password='x', is_staff=True))
        self.assertEqual(self.client.post(url).status_code, 403)

    def user_form(self, user, **data):
        return self.client.post(reverse('admin:auth_user_change', args=(user.pk,)), {
            'username': user.username, 'is_active': 'on', 'date_joined_0': '01.01.2026', 'date_joined_1': '10:00:00', **data,
        }, follow=True)

    def test_a_role_gives_access_by_itself(self):
        user = User.objects.create_user('newcomer', password='x')
        page = self.user_form(user, groups=[self.role.pk])
        user.refresh_from_db()
        self.assertTrue(user.is_staff)
        self.assertContains(page, 'вече има достъп до админа')
        page = self.user_form(user, is_staff='on')
        self.assertContains(page, 'няма роля и вижда само екипния чат')

    def test_the_form_says_what_the_person_sees(self):
        user = User.objects.create_user('author', password='x', is_staff=True)
        user.groups.add(self.role)
        page = self.client.get(reverse('admin:auth_user_change', args=(user.pk,)))
        self.assertContains(page, 'Създават и редактират собствените си публикации')
        self.assertContains(page, 'Екипен чат, Публикации')


class PasswordTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('google-staff', is_staff=True)
        self.client.force_login(self.user)
        self.url = reverse('admin-set-password')

    def test_a_google_account_can_get_a_password_right_after_signing_in(self):
        self.assertContains(self.client.get(reverse('admin:index')), 'Задай парола')
        self.assertContains(self.client.post(self.url, {'new_password1': '123', 'new_password2': '123'}), 'role="alert"')
        self.client.post(self.url, {'new_password1': 'Dълга-парола-91', 'new_password2': 'Dълга-парола-91'})
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Dълга-парола-91'))
        self.assertContains(self.client.get(reverse('admin:index')), 'Смени паролата')
        self.assertRedirects(self.client.get(self.url), reverse('admin:password_change'))

    def test_an_old_session_is_not_enough(self):
        User.objects.filter(pk=self.user.pk).update(last_login=timezone.now() - timedelta(hours=2))
        self.assertContains(self.client.get(self.url), 'влез пак с Google')
        self.client.post(self.url, {'new_password1': 'Dълга-парола-91', 'new_password2': 'Dълга-парола-91'})
        self.user.refresh_from_db()
        self.assertFalse(self.user.has_usable_password())


class TidyScreensTests(TestCase):
    """What was crooked once: raw names in headings, two lit pages, technical rows before deleting."""

    def setUp(self):
        self.boss = User.objects.create_superuser('boss', 'b@example.com', 'x')
        self.client.force_login(self.boss)

    def heading(self, url):
        found = re.search(r'<h1>(.*?)</h1>', self.client.get(url).content.decode(), re.S)
        return found.group(1).strip() if found else None

    def test_every_record_has_a_name_for_people(self):
        for model in admin.site._registry:
            if model._meta.app_label in ('blog', 'valentine'):
                self.assertIsNot(model.__str__, models.Model.__str__, model)
        self.assertTrue(str(PrivacyPolicy.objects.create(content='# Политика\n\n**Версия:** 5<br>')).startswith('Политика от '))

    def test_lists_are_called_as_in_the_menu(self):
        self.assertEqual(self.heading(reverse('admin:auth_group_changelist')), 'Роли и права')
        self.assertEqual(self.heading(reverse('admin:auth_group_add')), 'Нова роля')
        self.assertEqual(self.heading(reverse('admin:auth_user_changelist')), 'Потребители')
        for name in ('team-chat-index', 'team-chat-discussions'):
            self.assertIsNone(self.heading(reverse(name)), name)

    def test_one_page_is_lit(self):
        rules = reverse('admin:blog_assistantrule_changelist')
        for url, title in ((rules, 'Правила на ИИ асистента'), (f'{rules}?review_status__exact=pending', 'Чернови на правила (ИИ)')):
            lit = re.findall(r'aria-current="page">\s*<span[^>]*>[^<]*</span><span>([^<]+)</span>', self.client.get(url).content.decode())
            self.assertEqual(lit, [title])

    def test_before_deleting_it_says_what_goes_too_without_the_tables(self):
        category = Category.objects.create(short_name='sport', full_name='Спорт')
        post = Posts.objects.create(title='Мач', hook='h', content='c')
        post.categories.add(category)
        page = self.client.get(reverse('admin:blog_category_delete', args=(category.pk,))).content.decode()
        self.assertIn('Да изтрия ли това завинаги?', page)
        self.assertNotIn('object (', page)
        self.assertNotIn('Заедно с това', page)
        user = User.objects.create_user('ivo')
        Comments.objects.create(content='Браво', post=post, user=user)
        chosen = {'action': 'delete_selected', '_selected_action': list(Comments.objects.values_list('pk', flat=True))}
        self.assertContains(self.client.post(reverse('admin:blog_comments_changelist'), chosen), 'Да изтрия ли избраните?')
        self.client.post(reverse('admin:blog_comments_changelist'), {**chosen, 'post': 'yes'})
        self.assertFalse(Comments.objects.exists())
        self.client.post(reverse('admin:blog_category_delete', args=(category.pk,)), {'post': 'yes'})
        self.assertFalse(Category.objects.filter(pk=category.pk).exists())
