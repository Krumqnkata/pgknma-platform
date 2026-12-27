"""Stopping and deleting an account by its owner, and the days in which somebody may only read.

A stopped account is hidden and comes back with an ordinary sign-in. The same is true for the first 30 days
after its owner has asked for it to be deleted; then the nightly cleaning (data_retention.py) deletes it.
An account stopped by the team has no `stopped_at`, so its owner cannot bring it back.
"""

import hashlib
import logging
import secrets
from datetime import UTC, timedelta

from django.conf import settings
from django.contrib.admin.models import LogEntry
from django.contrib.auth.backends import BaseBackend, ModelBackend
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.core import signing
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.permissions import BasePermission

from .automatic_notifications import create_notification_once
from .models import (
    AssistantConversation, BellSongSuggestion, BlogLoginSession, Comments, EmailVerificationToken, KeptName, MemeOfWeek, Posts, UserBadge, UserDigitalReward, UserProfile,
)
from .notification_categories import SECURITY_ACCOUNT
from .session_auth import revoke_login_session
from .usernames import look

logger = logging.getLogger(__name__)

DAYS_TO_THINK = 30
REMIND_BEFORE = 3
NAME_KEPT_DAYS = 90
# Resend sends 100 letters a day for free and refuses the rest. Most of them are for the new registrations,
# so somebody who stops an account again and again must not use them up.
MOST_LETTERS = 20
STOP_DAYS = (3, 7, 30)
STOPPED_BY_TEAM = 'Профилът ви е спрян от екипа на сайта. Пишете ни от „Контакти“.'
_LINK = 'blog.account-return'
_OLD_EMAIL = 'blog.old-email'
NEW_EMAIL_WAITS = timedelta(days=1)
OLD_EMAIL_WAITS = timedelta(days=14)


# ---------- Whose name is seen ----------

def profile_of(user):
    try:
        return user.userprofile if user else None
    except UserProfile.DoesNotExist:
        return None


def stopped_by_owner(user):
    if user is None or user.is_active:  # most people, without a question to the database
        return False
    profile = profile_of(user)
    return bool(profile and profile.stopped_at)


def seen(user):
    """The person, or nobody when the account is hidden now: their comments stay without a name."""
    return None if user is None or stopped_by_owner(user) else user


# ---------- Stopping ----------

def may_delete_alone(user):
    """The journal of the admin is deleted together with the person, so for the team another admin does it."""
    return not (user.is_staff or user.is_superuser or LogEntry.objects.filter(user=user).exists())


def what_goes(user):
    """What is lost with the account, and what stays without a name."""
    profile = profile_of(user)
    count = lambda model, **where: model.objects.filter(**(where or {'user': user})).count()  # noqa: E731
    return {
        'goes': {
            'points': profile.gamification_points if profile else 0, 'badges': count(UserBadge), 'rewards': count(UserDigitalReward), 'conversations': count(AssistantConversation),
        },
        'stays': {'comments': count(Comments), 'memes': count(MemeOfWeek), 'songs': count(BellSongSuggestion), 'posts': count(Posts, author=user)},
    }


def stop(user, *, delete=False, now=None):
    """Hide the account and sign it out everywhere. With `delete` it waits for its last day."""
    now = now or timezone.now()
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        profile, _ = UserProfile.objects.select_for_update().get_or_create(user=user)
        user.is_active = False
        user.save(update_fields=['is_active'])
        profile.stopped_at, profile.delete_reminded_at = now, None
        profile.delete_on = timezone.localdate(now) + timedelta(days=DAYS_TO_THINK) if delete else None
        profile.save(update_fields=['stopped_at', 'delete_on', 'delete_reminded_at'])
        for session in BlogLoginSession.objects.select_for_update().filter(user=user, revoked_at__isnull=True):
            revoke_login_session(session, BlogLoginSession.REVOKED_ACCOUNT_DEACTIVATED)
    return profile


@receiver(post_save, sender=User)
def not_stopped_any_more(sender, instance, raw=False, **kwargs):
    """Whoever makes an account active, also from the admin, stops its deletion."""
    if not raw and instance.is_active:
        UserProfile.objects.filter(user=instance, stopped_at__isnull=False).update(stopped_at=None, delete_on=None, delete_reminded_at=None)


# ---------- Signing in ----------

def sign_in_name(typed):
    """The user name for what somebody has typed: a name, or the e-mail of exactly one account."""
    typed = (typed or '').strip()
    if '@' not in typed:
        return typed
    found = User.objects.filter(email__iexact=typed).order_by('-userprofile__email_verified').values_list('username', 'userprofile__email_verified')[:2]
    verified = [name for name, is_verified in found if is_verified]
    if len(verified) == 1:
        return verified[0]
    return found[0][0] if len(found) == 1 else typed


class EmailBackend(BaseBackend):
    """The sign-in with an e-mail in place of the user name, on the site and in the admin."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or password is None or '@' not in username:
            return None
        user = User.objects.filter(username=sign_in_name(username)).first()
        if user is None:
            User().set_password(password)  # as long as for a real one, so the time does not tell who is here
            return None
        return user if user.check_password(password) and user.is_active else None

    def get_user(self, user_id):
        return ModelBackend().get_user(user_id)


# ---------- Coming back ----------

def bring_back(user):
    """Returns whether the account was waiting to be deleted."""
    was_waiting = bool(profile_of(user).delete_on)
    user.is_active = True
    user.save(update_fields=['is_active'])
    user.userprofile.refresh_from_db()
    create_notification_once(
        key=f'account-returned:{user.pk}:{timezone.now().isoformat()}',
        text='Профилът ви отново е активен.' + (' Няма да бъде изтрит.' if was_waiting else ''),
        category=SECURITY_ACCOUNT, action_url='/profile?tab=settings', user=user,
    )
    return was_waiting


def wake(username, password):
    """For the sign-in with a password: brings back an account that its owner has stopped."""
    user = User.objects.filter(username=username or '', is_active=False).select_related('userprofile').first()
    if user is None or not user.check_password(password or ''):
        return None
    if not stopped_by_owner(user):
        raise AuthenticationFailed(STOPPED_BY_TEAM, code='account_stopped')
    return {'was_waiting': bring_back(user)}


def _link(profile):
    """After „#“, so that the token is not left in the journals of the servers."""
    token = signing.dumps(profile.user_id, salt=_LINK)
    return f'{settings.PUBLIC_SITE_URL.rstrip("/")}/login#return={token}'


def return_with(token):
    """The person of a link from a letter, brought back; None when the link is not for now."""
    try:
        pk = signing.loads(token, salt=_LINK, max_age=timedelta(days=DAYS_TO_THINK + 1))
    except signing.BadSignature:
        return None
    with transaction.atomic():
        user = User.objects.select_for_update(of=('self',)).filter(pk=pk).select_related('userprofile').first()
        if not stopped_by_owner(user):
            return None
        bring_back(user)
    return user


LETTERS = {
    'stopped': ('Спря профила си в ПГКНМА Блог', 'Профилът ти е спрян', 'Не бях аз, върни го'),
    'deleting': ('Профилът ти в ПГКНМА Блог ще бъде изтрит', 'Профилът ти чака изтриване', 'Не бях аз, върни го'),
    'reminder': ('След няколко дни профилът ти се изтрива', 'Последно напомняне', 'Върни профила ми'),
    'new_email': ('Потвърди новия си имейл в ПГКНМА Блог', 'Това твоят имейл ли е?', 'Да, потвърждавам го'),
    'email_changed': ('Имейлът на профила ти в ПГКНМА Блог е сменен', 'Имейлът ти е сменен', 'Не бях аз, върни стария'),
}


def _may_send(user, kind, times=1):
    """One letter of a kind for a person in a day, and a few in all. The link of the first one goes on working."""
    day = timezone.now().astimezone(UTC).date().isoformat()  # Resend counts the days so
    if not any(cache.add(f'account-letter:{user.pk}:{kind}:{number}:{day}', 1, 86400) for number in range(times)):
        return False
    cache.add(f'account-letters:{day}', 0, 2 * 86400)
    if cache.incr(f'account-letters:{day}') > MOST_LETTERS:
        logger.warning('No more letters about accounts today: %s', kind)
        for number in range(times):
            cache.delete(f'account-letter:{user.pk}:{kind}:{number}:{day}')
        return False
    return True


def send_letter(profile, kind):
    """Says what was done and has a link that brings the account back. Returns whether it was sent."""
    user = profile.user
    if not user.email or not profile.email_verified or not _may_send(user, kind):
        return False
    return _post_letter(user, kind, user.email, _link(profile), delete_on=profile.delete_on)


def _post_letter(user, kind, address, link, **about):
    subject, heading, button = LETTERS[kind]
    html = render_to_string('email/account.html', {
        'kind': kind, 'heading': heading, 'button': button, 'username': user.username, 'link': link, 'site': settings.PUBLIC_SITE_URL.rstrip('/'), **about,
    })
    words = [line.strip() for line in strip_tags(html).splitlines() if line.strip()][1:]  # the first is the title, which is said again
    letter = EmailMultiAlternatives(
        subject=subject, body='\n\n'.join([*words, f'{button}: {link}']), from_email=settings.DEFAULT_FROM_EMAIL, to=[address],
        reply_to=[settings.EMAIL_VERIFICATION_REPLY_TO] if settings.EMAIL_VERIFICATION_REPLY_TO else None,
    )
    letter.attach_alternative(html, 'text/html')
    try:
        letter.send(fail_silently=False)
    except Exception:
        logger.exception('The letter „%s“ to account %s was not sent', kind, user.pk)
        return False
    return True


# ---------- Another e-mail ----------

def _is_free(email, user):
    return not User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists()


def ask_for_email(user, email):
    """Sends a letter to the new address. Until somebody presses its button the old one stays. Returns whether it was sent."""
    if not _may_send(user, 'new_email', times=3):  # the first may be mistyped
        return False
    key, now = secrets.token_urlsafe(32), timezone.now()
    with transaction.atomic():
        forget_new_email(user)
        token = EmailVerificationToken.objects.create(
            user=user, new_email=email, token_hash=hashlib.sha256(key.encode()).hexdigest(), expires_at=now + NEW_EMAIL_WAITS,
        )
    link = f'{settings.PUBLIC_SITE_URL.rstrip("/")}/verify-email#new={key}'
    if _post_letter(user, 'new_email', email, link, until=token.expires_at):
        return True
    token.delete()
    return False


def new_email_of(user):
    """The change that waits for the letter to be opened, or None."""
    return user.email_verification_tokens.filter(used_at=None, expires_at__gt=timezone.now()).exclude(new_email='').first()


def forget_new_email(user):
    user.email_verification_tokens.filter(used_at=None).exclude(new_email='').delete()


def take_new_email(key):
    """The button in the letter to the new address: 'changed', 'taken' or 'invalid'."""
    digest = hashlib.sha256(key.encode()).hexdigest()
    with transaction.atomic():
        token = EmailVerificationToken.objects.select_for_update().select_related('user').filter(token_hash=digest).exclude(new_email='').first()
        if token is None or not token.user.is_active:
            return 'invalid'
        if token.used_at:  # pressed twice
            return 'changed' if token.user.email == token.new_email else 'invalid'
        if token.expires_at <= timezone.now():
            return 'invalid'
        user = User.objects.select_for_update().get(pk=token.user_id)
        if not _is_free(token.new_email, user):
            return 'taken'
        old, user.email = user.email, token.new_email
        user.save(update_fields=['email'])
        token.used_at = timezone.now()
        token.save(update_fields=['used_at'])
        UserProfile.objects.filter(user=user).update(email_verified=True, email_verified_at=token.used_at)
        create_notification_once(
            key=f'email-changed:{user.pk}:{token.used_at.isoformat()}', text='Имейлът на профила Ви е сменен.', category=SECURITY_ACCOUNT, action_url='/profile?tab=settings', user=user,
        )
    if old:
        back = signing.dumps([user.pk, old], salt=_OLD_EMAIL)
        name, _, place = token.new_email.partition('@')
        _post_letter(user, 'email_changed', old, f'{settings.PUBLIC_SITE_URL.rstrip("/")}/verify-email#old={back}', new_email=f'{name[:2]}***@{place}')
    return 'changed'


def take_old_email(key):
    """„Не бях аз“ in the letter to the old address: it is back, and everybody is signed out. Returns whether it was done."""
    try:
        pk, email = signing.loads(key, salt=_OLD_EMAIL, max_age=OLD_EMAIL_WAITS)
    except (signing.BadSignature, ValueError):
        return False
    with transaction.atomic():
        user = User.objects.select_for_update().filter(pk=pk).first()
        if user is None or not _is_free(email, user):
            return False
        if user.email != email:
            user.email = email
            user.save(update_fields=['email'])
            forget_new_email(user)
            for session in BlogLoginSession.objects.select_for_update().filter(user=user, revoked_at__isnull=True):
                revoke_login_session(session, BlogLoginSession.REVOKED_USER)
            create_notification_once(
                key=f'email-returned:{user.pk}:{timezone.now().isoformat()}', text='Предишният имейл на профила Ви е върнат. Сменете и паролата си.', category=SECURITY_ACCOUNT,
                action_url='/profile?tab=settings&section=security', user=user,
            )
    return True


# ---------- Every night ----------

def _due(now):
    return UserProfile.objects.filter(delete_on__isnull=False, stopped_at__isnull=False, user__is_active=False).select_related('user')


def to_delete(now):
    return _due(now).filter(delete_on__lte=timezone.localdate(now))


def _digest(name):
    return hashlib.sha256(f'{settings.SECRET_KEY}{look(name)}'.encode()).hexdigest()


def name_is_kept(name):
    """For some time nobody else may take the name of a deleted account and pass for that person."""
    return KeptName.objects.filter(digest=_digest(name), until__gte=timezone.localdate()).exists()


def delete_for_good(user, now=None):
    """Comments, memes and songs stay without a name; everything else of the person goes with the account."""
    with transaction.atomic():
        KeptName.objects.update_or_create(digest=_digest(user.username), defaults={'until': timezone.localdate(now) + timedelta(days=NAME_KEPT_DAYS)})
        # What the team has done with the account stays in the journal, without whose it was.
        for thing in filter(None, (user, profile_of(user))):
            LogEntry.objects.filter(content_type=ContentType.objects.get_for_model(thing), object_id=thing.pk).update(object_repr='Изтрит профил')
        user.delete()


def delete_waiting(now):
    """Returns how many were deleted. One that cannot be deleted does not stop the others."""
    done = 0
    for profile in to_delete(now):
        pk = profile.user_id
        try:
            delete_for_good(profile.user, now)
            done += 1
        except Exception:
            logger.exception('Account %s could not be deleted', pk)
    KeptName.objects.filter(until__lt=timezone.localdate(now)).delete()
    return done


def remind_waiting(now):
    """A last letter, some days before the account is deleted."""
    soon = _due(now).filter(delete_on__lte=timezone.localdate(now) + timedelta(days=REMIND_BEFORE), delete_on__gt=timezone.localdate(now), delete_reminded_at__isnull=True)
    for profile in soon:
        if send_letter(profile, 'reminder'):
            UserProfile.objects.filter(pk=profile.pk).update(delete_reminded_at=now)


# ---------- Only reading for some days ----------

def writing_stop(user):
    """{until, reason} while the person may not write, or None."""
    profile = profile_of(user)
    if profile is None or not profile.writing_stopped_until or profile.writing_stopped_until <= timezone.now():
        return None
    return {'until': profile.writing_stopped_until, 'reason': profile.writing_stopped_reason}


def stop_writing(user, days, reason):
    until = timezone.now() + timedelta(days=days)
    UserProfile.objects.update_or_create(user=user, defaults={'writing_stopped_until': until, 'writing_stopped_reason': reason})
    create_notification_once(
        key=f'writing-stopped:{user.pk}:{until.isoformat()}',
        text=f'До {timezone.localtime(until):%d.%m.%Y, %H:%M} ч. не можете да пишете коментари и да пращате мемета и песни. Причина: {reason}',
        category=SECURITY_ACCOUNT, action_url='/contact', user=user,
    )
    return until


def forget_old_stops(now):
    """How many times somebody was stopped is in the journal; the reason is not needed after the last day."""
    UserProfile.objects.filter(writing_stopped_until__lt=now).update(writing_stopped_until=None, writing_stopped_reason='')


def let_write(user):
    """Returns whether the person was stopped."""
    if writing_stop(user) is None:
        return False
    UserProfile.objects.filter(user=user).update(writing_stopped_until=None, writing_stopped_reason='')
    create_notification_once(
        key=f'writing-allowed:{user.pk}:{timezone.now().isoformat()}', text='Отново можете да пишете коментари и да пращате мемета и песни.',
        category=SECURITY_ACCOUNT, action_url='/', user=user,
    )
    return True


class MayWrite(BasePermission):
    """For comments, memes and songs."""

    def has_permission(self, request, view):
        stopped = writing_stop(request.user) if request.method in ('POST', 'PATCH') and request.user.is_authenticated else None
        if stopped:
            raise PermissionDenied(f'Не можете да пишете до {timezone.localtime(stopped["until"]):%d.%m.%Y, %H:%M} ч. Причина: {stopped["reason"]}', code='writing_stopped')
        return True
