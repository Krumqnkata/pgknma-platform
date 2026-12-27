"""Every admin page starts the site's worker, which asks again for files that were dropped on the way."""

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

MARK = 'pgknma-admin-reloads'


class AdminAddressesTests(TestCase):
    def test_cloudflare_is_asked_to_leave_the_addresses_on_every_whole_page(self):
        self.client.force_login(User.objects.create_superuser('drop-admin', 'drop@example.com', 'x'))
        for name in ('admin:index', 'admin:auth_user_changelist', 'admin-help', 'admin-content-calendar'):
            response = self.client.get(reverse(name))
            page = response.content.decode()
            start, end = page.index('<!--email_off-->'), page.rindex('<!--/email_off-->')
            self.assertLess(start, page.index('<body'), name)
            self.assertEqual(page[end:].split(), ['<!--/email_off--></body>', '</html>'], name)
            self.assertEqual(int(response.headers['Content-Length']), len(response.content), name)
        self.assertLess(page.index('<!--email_off-->'), page.index('<body'))
        self.assertNotIn(b'email_off', self.client.get('/api/site-status/').content)
        self.assertNotContains(self.client.get(reverse('team-chat-unread')), 'email_off')


class AdminDroppedFilesTests(TestCase):
    def test_script_comes_before_every_file_of_the_page(self):
        self.client.force_login(User.objects.create_superuser('drop-admin', 'drop@example.com', 'x'))
        for name in ('admin:index', 'admin:blog_posts_add', 'admin-content-calendar', 'team-chat-index', 'admin-help'):
            response = self.client.get(reverse(name))
            page = response.content.decode()
            self.assertEqual(page.count(MARK), 1, name)
            self.assertIn('const canReload = true;', page, name)
            self.assertLess(page.index(MARK), page.index('<link'), name)
            self.assertLess(page.index(MARK), page.index('<script src'), name)
            self.assertEqual(int(response.headers['Content-Length']), len(response.content), name)

    def test_login_page_has_it_and_the_answer_to_a_form_is_never_opened_again(self):
        url = reverse('admin:login')
        self.assertContains(self.client.get(url), 'const canReload = true;')
        refused = self.client.post(url, {'username': 'nobody', 'password': 'wrong'})
        self.assertContains(refused, 'const canReload = false;')

    def test_only_whole_admin_pages_are_changed(self):
        self.client.force_login(User.objects.create_superuser('drop-admin', 'drop@example.com', 'x'))
        self.assertNotContains(self.client.get(reverse('team-chat-inbox')), MARK)
        self.assertNotContains(self.client.get(reverse('team-chat-unread')), MARK)
        self.assertNotIn(MARK.encode(), self.client.get('/api/site-status/').content)
        with override_settings(DEBUG=True):
            self.assertNotContains(self.client.get(reverse('admin:index')), MARK)
