import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import SiteSettings

PDF = b'%PDF-1.4\n%%EOF'


class BellRulesTests(TestCase):
    """The rules for the bell are a file from the settings, not a part of the code."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        media = override_settings(MEDIA_ROOT=folder)
        media.enable()
        self.addCleanup(media.disable)
        self.settings_record, _ = SiteSettings.objects.get_or_create(pk=1)
        self.client.force_login(get_user_model().objects.create_superuser('shef', 'shef@example.com', 'x'))
        self.url = reverse('admin:blog_sitesettings_change', args=(1,))

    def form(self, **changes):
        fields = self.client.get(self.url).context['adminform'].form
        data = {}
        for name, field in fields.fields.items():
            value = fields.get_initial_for_field(field, name)
            if value not in (None, False, '') and name != 'bell_rules':
                data[name] = 'on' if value is True else value
        return {**data, **changes}

    def upload(self, content=PDF, name='Регламент 2027.pdf'):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(self.url, self.form(bell_rules=SimpleUploadedFile(name, content)))

    def rules(self):
        return self.client.get('/api/site-status/').json()['bell_rules']

    def test_without_a_file_the_site_shows_its_own(self):
        self.assertEqual(self.rules(), '')

    def test_an_uploaded_file_is_shown_and_the_old_one_is_deleted(self):
        self.assertEqual(self.upload().status_code, 302)
        first = SiteSettings.objects.get(pk=1).bell_rules
        self.assertTrue(first.storage.exists(first.name))
        self.assertRegex(self.rules(), r'^/files/site/bell-rules-\w+\.pdf$')

        self.assertEqual(self.upload().status_code, 302)
        second = SiteSettings.objects.get(pk=1).bell_rules
        self.assertNotEqual(first.name, second.name)
        self.assertFalse(first.storage.exists(first.name))

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.url, self.form(**{'bell_rules-clear': 'on'}))
        self.assertEqual(self.rules(), '')
        self.assertFalse(second.storage.exists(second.name))

    def test_only_a_real_pdf_is_accepted(self):
        self.assertContains(self.upload(b'PK\x03\x04 word'), 'Файлът не е PDF')
        self.assertEqual(self.upload(name='pravila.docx').status_code, 200)
        self.assertEqual(self.rules(), '')

    def test_a_missing_file_does_not_stop_the_other_settings(self):
        self.upload()
        kept = SiteSettings.objects.get(pk=1).bell_rules
        kept.storage.delete(kept.name)
        self.assertEqual(self.client.post(self.url, self.form(maintenance_mode='on')).status_code, 302)
        self.assertTrue(SiteSettings.objects.get(pk=1).maintenance_mode)
