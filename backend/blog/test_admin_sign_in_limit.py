"""The admin stops taking passwords for a while after too many wrong ones (blog/login_failures.py)."""

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import RequestFactory, TestCase

PASSWORD = 'A-strong-test-password-2026'
WAITS = 'Твърде много грешни пароли'


class AdminSignInLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_superuser('owner', 'owner@example.com', PASSWORD)
        User.objects.create_user('editor', 'editor@example.com', PASSWORD, is_staff=True)

    def sign_in(self, username, password, address='198.51.100.7'):
        self.client.logout()
        return self.client.post('/admin/login/?next=/admin/', {'username': username, 'password': password}, REMOTE_ADDR=address)

    def test_a_name_waits_after_ten_wrong_passwords_and_the_other_names_do_not(self):
        for _ in range(10):
            self.assertNotContains(self.sign_in('owner', 'wrong'), WAITS)
        self.assertContains(self.sign_in('owner', PASSWORD, address='203.0.113.5'), WAITS)  # also from another address
        self.assertEqual(self.sign_in('editor', PASSWORD).status_code, 302)

    def test_an_address_waits_after_twenty_wrong_passwords(self):
        for index in range(20):
            self.sign_in(f'nobody{index}', 'wrong')
        self.assertContains(self.sign_in('editor', PASSWORD), WAITS)
        self.assertEqual(self.sign_in('editor', PASSWORD, address='198.51.100.8').status_code, 302)

    def test_wrong_passwords_on_the_site_do_not_close_the_admin(self):
        site = RequestFactory().post('/api/auth/token/', REMOTE_ADDR='198.51.100.7')
        for _ in range(30):
            self.assertIsNone(authenticate(site, username='owner', password='wrong'))
        self.assertEqual(self.sign_in('owner', PASSWORD).status_code, 302)
