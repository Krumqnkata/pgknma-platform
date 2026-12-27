"""The song that plays in the school now. The team chooses it; the voting never ends, so it can be changed at any time."""

from django.db import transaction
from django.utils import timezone

from .automatic_notifications import create_notification_once
from .models import BellSongSuggestion
from .notification_categories import SUBMISSION_STATUS


@transaction.atomic
def play(song):
    """One song for each moment of the day: the new one takes the place of the old one."""
    BellSongSuggestion.objects.filter(slot=song.slot).exclude(pk=song.pk).update(playing_since=None)
    today = timezone.localdate()
    if not BellSongSuggestion.objects.filter(pk=song.pk, playing_since=None).update(playing_since=today):
        return  # it plays already
    if song.user_id:
        create_notification_once(
            key=f'песен-playing:{song.pk}:{today:%Y%m%d}', text=f'Вашата песен „{song.title}“ вече звучи в училище!', category=SUBMISSION_STATUS,
            action_url='/bell-suggest', user=song.user, source=song,
        )
