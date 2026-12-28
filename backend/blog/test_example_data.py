import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import SimpleTestCase, TestCase, override_settings

from .management.commands import example_data
from .models import PageView, Posts


class CommandLineTests(SimpleTestCase):
    def test_bulgarian_letters_can_go_to_a_file_on_every_computer(self):
        said = subprocess.run(
            [sys.executable, '-c', "import manage; manage.write_bulgarian(); print('Готово')"],
            cwd=settings.BASE_DIR, env={**os.environ, 'PYTHONIOENCODING': 'ascii', 'PYTHONUTF8': '0'}, capture_output=True, check=True,
        )
        self.assertEqual(said.stdout.decode('utf-8').strip(), 'Готово')


class ExampleDataTests(TestCase):
    def test_it_never_runs_on_the_real_site(self):
        for debug, kind in ((False, 'sqlite'), (True, 'mysql'), (False, 'mysql')):
            with self.subTest(debug=debug, kind=kind), override_settings(DEBUG=debug), patch.object(connection, 'vendor', kind):
                self.assertFalse(example_data.is_local())
        with patch.object(example_data, 'is_local', return_value=False), self.assertRaisesMessage(CommandError, 'само за местен компютър'):
            call_command('example_data')
        self.assertFalse(User.objects.exists())

    @patch.object(example_data, 'is_local', return_value=True)
    def test_it_does_not_touch_a_site_that_has_something(self, _):
        User.objects.create_user('ani')
        with self.assertRaisesMessage(CommandError, 'вече има хора'):
            call_command('example_data')
        self.assertEqual(User.objects.count(), 1)

    @patch.object(example_data, 'is_local', return_value=True)
    def test_every_part_of_the_site_has_something_to_show(self, _):
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            with self.captureOnCommitCallbacks(execute=False), patch('sys.stdout.write'):
                call_command('example_data', password='primer-za-proba-1')
            for address in ('posts/?view=cards', 'events/', 'approved-songs/', 'memes/', 'changelog/', 'poll/history/', 'poll/statistics/', 'program/'):
                with self.subTest(address=address):
                    answer = self.client.get(f'/api/{address}').json()
                    self.assertTrue(answer.get('results') or answer.get('rows') or answer.get('leaderboard') if isinstance(answer, dict) else answer)
            for address in ('poll/status/', 'pages/primerna-stranica/', 'privacy-policy/', 'terms-of-service/', f'posts/{Posts.objects.first().pk}/'):
                with self.subTest(address=address):
                    self.assertEqual(self.client.get(f'/api/{address}').status_code, 200)
            self.assertTrue(self.client.login(username='primer_urednik', password='primer-za-proba-1'))
            self.assertEqual(self.client.get('/admin/').status_code, 200)
            self.assertGreater(len(set(PageView.objects.values_list('created_at__date', flat=True))), 20)  # a month of visits, not one day
