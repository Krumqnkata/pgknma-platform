"""People, dates and pictures in the lists of the admin.

A person is shown with the picture from their profile on the site, or with the first letters
of the name on a colour that is always the same for them (as in the team chat).
"""

from django.contrib import admin
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.timesince import timesince

from .team_chat import AVATAR_TONES


def full_name(user):
    return user.get_full_name() or user.get_username()


def user_avatar_url(user):
    profile = getattr(user, 'userprofile', None)  # none for accounts made before the profiles
    return profile.avatar_url if profile else None


def avatar(name, url=None, tone=0, size=''):
    """A round picture. The name is always next to it, so it says nothing to a screen reader."""
    letters = ''.join(word[0] for word in name.split()[:2]) or '?'
    inside = format_html('<img src="{}" alt="" loading="lazy" decoding="async">', url) if url else letters
    return format_html(
        '<span class="team-chat-avatar {} tone-{}" aria-hidden="true">{}</span>', size, tone % AVATAR_TONES, inside,
    )


def user_avatar(user, size=''):
    return avatar(full_name(user), user_avatar_url(user), user.pk or 0, size)


def person(user, note=None):
    """The picture, the name, and under it the username or another note."""
    if user is None:
        return '—'
    name = full_name(user)
    if note is None:
        note = f'@{user.get_username()}' if name != user.get_username() else ''
    return format_html(
        '<span class="ux-person">{}<span><b>{}</b><small>{}</small></span></span>', user_avatar(user, 'is-medium'), name, note,
    )


def person_link(request, user):
    """The page of the person, for those who may look at the accounts."""
    return reverse('admin:auth_user_change', args=(user.pk,)) if user and request.user.has_perm('auth.view_user') else ''


def tile(icon, tone=0):
    return format_html(
        '<span class="ux-tile tone-{}" aria-hidden="true"><span class="material-symbols-outlined">{}</span></span>', tone, icon,
    )


def two_lines(main, *notes):
    """The main thing, and under it, small, what goes with it."""
    return format_html('<span class="ux-two"><b>{}</b><small>{}</small></span>', main, ', '.join(str(note) for note in notes if note))


def date_tile(day):
    """A page of a wall calendar: the day and the month."""
    return format_html('<span class="ux-date"><b>{}</b><span>{}</span></span>', day.day, date_format(day, 'M'))


def ago(moment):
    """„преди 3 часа“ for the last week, a date for everything older. The exact time is in the title."""
    if not moment:
        return '—'
    local, age = timezone.localtime(moment), timezone.now() - moment
    if 0 <= age.total_seconds() < 60:
        text = 'току-що'
    elif 0 <= age.days < 7:
        text = f'преди {timesince(moment, depth=1)}'
    else:
        text = f'{local:%d.%m.%Y}'
    return format_html('<time datetime="{}" title="{}">{}</time>', local.isoformat(), f'{local:%d.%m.%Y %H:%M}', text)


class PersonColumnMixin:
    """`person` in list_display shows the user of the record with a picture."""

    @admin.display(description='Потребител', ordering='user__username')
    def person(self, obj):
        return person(obj.user)

    def get_list_display(self, request):
        """The name leads to the page of the person, where the row itself does not open from it."""
        columns = super().get_list_display(request)
        if 'person' not in columns or 'person' in (self.get_list_display_links(request, columns) or ()) or not request.user.has_perm('auth.view_user'):
            return columns

        @admin.display(description='Потребител', ordering='user__username')
        def person(obj):  # the name gives the class of the cell
            words = self.person(obj)
            return format_html('<a href="{}" class="ux-to-person">{}</a>', person_link(request, obj.user), words) if obj.user else words

        return tuple(person if column == 'person' else column for column in columns)
