"""The bar for the staff on the public site gives only links that open for this person."""

from django.contrib.auth.models import Permission, User
from django.urls import reverse
from rest_framework.test import APITestCase

from .models import Posts


class TeamBarTests(APITestCase):
    def setUp(self):
        self.author = self.staff('author', 'view_posts', 'change_posts', 'add_posts', 'view_only_posts')
        self.post = Posts.objects.create(title='Новина', hook='h', content='c', author=self.author, published=True, allowed=True)
        self.foreign = Posts.objects.create(title='Чужда', hook='h', content='c', published=True, allowed=True)

    def staff(self, name, *permissions):
        user = User.objects.create_user(name, password='x', is_staff=True)
        user.user_permissions.set(Permission.objects.filter(content_type__app_label='blog', codename__in=permissions))
        return user

    def bar(self, user, path):
        self.client.force_authenticate(user)
        return self.client.get(reverse('team-bar'), {'path': path})

    def test_visitors_and_students_get_nothing(self):
        self.assertEqual(self.bar(None, '/').status_code, 401)
        self.assertEqual(self.bar(User.objects.create_user('student'), '/').status_code, 403)

    def test_an_author(self):
        found = self.bar(self.author, f'/post/{self.post.pk}').json()
        self.assertEqual(found['edit']['url'], reverse('admin:blog_posts_change', args=(self.post.pk,)))
        self.assertIsNone(found['statistics'])
        self.assertEqual([row['title'] for row in found['new']], ['Публикация'])
        self.assertIsNone(self.bar(self.author, f'/post/{self.foreign.pk}').json()['edit'])
        self.assertIsNone(self.bar(self.author, '/events').json()['edit'])
        self.assertIsNone(self.bar(self.author, '/post/99999').json()['edit'])

    def test_the_boss_everywhere(self):
        boss = User.objects.create_superuser('boss', 'b@example.com', 'x')
        found = self.bar(boss, f'/gallery/{self.foreign.pk}/').json()
        self.assertIn('Чужда', found['edit']['title'])
        self.assertEqual(found['statistics'], reverse('admin:blog_pageview_post', args=(self.foreign.pk,)))
        from .team_bar import _MANAGED
        self.client.force_login(boss)
        for path in _MANAGED:
            found = self.bar(boss, path).json()
            self.assertTrue(found['edit'], path)
            self.assertEqual(self.client.get(found['edit']['url']).status_code, 200, path)
            self.assertEqual(self.client.get(found['statistics']).status_code, 200, path)
