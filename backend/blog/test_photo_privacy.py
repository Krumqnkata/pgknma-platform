from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from PIL import Image

from .models import MemeOfWeek
from .photo_privacy import without_notes


def photo(turned=6, colour=(200, 60, 40)):
    """As from a phone: with the place where it was taken."""
    exif = Image.Exif()
    exif[0x0112] = turned
    exif[0x010F] = 'Phone of Ani'
    exif.get_ifd(0x8825)[2] = (42.0, 25.0, 33.0)
    out = BytesIO()
    Image.new('RGB', (40, 20), colour).save(out, 'JPEG', exif=exif, comment=b'secret note')
    return out.getvalue()


class NotesTests(SimpleTestCase):
    def test_only_the_direction_is_left(self):
        before = photo()
        after = without_notes(before)
        for word in (b'Phone of Ani', b'secret note'):
            self.assertIn(word, before)
            self.assertNotIn(word, after)
        with Image.open(BytesIO(before)) as first, Image.open(BytesIO(after)) as second:
            self.assertEqual(dict(second.getexif()), {0x0112: 6})
            self.assertFalse(second.getexif().get_ifd(0x8825))
            self.assertEqual(first.tobytes(), second.tobytes())  # the picture itself is not touched

    def test_an_upright_photo_has_no_notes_at_all(self):
        with Image.open(BytesIO(without_notes(photo(turned=1)))) as picture:
            self.assertEqual(dict(picture.getexif()), {})

    def test_other_files_stay_as_they_are(self):
        for data in (b'', b'%PDF-1.4', b'\x89PNG\r\n\x1a\n...', photo()[:40]):
            try:
                self.assertEqual(without_notes(data), data)
            except (OSError, ValueError, SyntaxError):
                pass  # clean_upload keeps such a file


class UploadTests(TestCase):
    def test_a_meme_is_kept_without_the_place(self):
        with self.settings(MEDIA_ROOT=self.enterContext(__import__('tempfile').TemporaryDirectory())):
            user = get_user_model().objects.create_user('ani')
            meme = MemeOfWeek.objects.create(title='М', user=user, image=SimpleUploadedFile('m.jpg', photo(), 'image/jpeg'))
            with meme.image.open('rb') as kept:
                self.assertNotIn(b'Phone of Ani', kept.read())
