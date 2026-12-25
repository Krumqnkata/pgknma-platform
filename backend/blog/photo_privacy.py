"""Takes the place, the phone and the hour out of uploaded photos.

A phone writes where a picture was taken, and the file itself can be opened from the site. The copies
that the site shows never had it (post_images.py); this cleans the original too. Nothing is drawn
again: only the notes in a JPEG are left out, so the picture stays exactly the same.
"""

import logging
from io import BytesIO

from django.core.files.base import ContentFile
from django.db.models.signals import pre_save
from PIL import Image

logger = logging.getLogger(__name__)

ORIENTATION = 0x0112
_NOTES = {0xE1, 0xED, 0xFE}  # Exif and XMP, Photoshop, a comment


def _only_turned(data):
    """An Exif part that says only which way is up, or b''."""
    with Image.open(BytesIO(data)) as picture:
        turned = picture.getexif().get(ORIENTATION, 1)
    if turned == 1:
        return b''
    exif = Image.Exif()
    exif[ORIENTATION] = turned
    body = exif.tobytes()
    if not body.startswith(b'Exif\x00\x00'):
        body = b'Exif\x00\x00' + body
    return b'\xff\xe1' + (len(body) + 2).to_bytes(2, 'big') + body


def without_notes(data):
    """The same JPEG without its notes. Anything else, or a strange file, comes back as it is."""
    if data[:2] != b'\xff\xd8':
        return data
    parts, turned, place = [b'\xff\xd8'], _only_turned(data), 2
    while place + 4 <= len(data) and data[place] == 0xFF:
        marker = data[place + 1]
        if marker != 0xE0:  # after the opening part of the file, when it has one
            parts.append(turned)
            turned = b''
        if marker == 0xDA:  # the picture itself starts here
            return b''.join(parts) + data[place:]
        end = place + 2 + int.from_bytes(data[place + 2:place + 4], 'big')
        if marker not in _NOTES:
            parts.append(data[place:end])
        place = end
    return data


def clean_upload(file):
    """For a file that is being saved now."""
    if not file or getattr(file, '_committed', True):
        return
    try:
        file.seek(0)
        data = file.read()
        cleaned = without_notes(data)
        file.seek(0)
    except (OSError, ValueError, SyntaxError):
        logger.warning('The notes of an uploaded picture could not be read; it is kept as it is.')
        return
    if cleaned != data:
        file.file = ContentFile(cleaned, name=file.name)


def connect():
    from .models import MediaItem, MemeOfWeek, PollOption, PollQuestion, PostImage, Posts

    for model, field in ((PostImage, 'image'), (Posts, 'banner'), (MemeOfWeek, 'image'), (MediaItem, 'file'), (PollQuestion, 'image'), (PollOption, 'image')):
        def clean(sender, instance, field=field, **kwargs):
            clean_upload(getattr(instance, field))

        pre_save.connect(clean, sender=model, weak=False, dispatch_uid=f'blog.photo_privacy.{model.__name__}')
