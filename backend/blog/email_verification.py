"""Secure, one-time email verification through Django's Resend backend."""

from dataclasses import dataclass
from datetime import timedelta
import hashlib
import logging
import secrets
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from . import letters, mailing
from .models import EmailVerificationToken, SiteSettings, UserProfile


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VerificationDeliveryResult:
    sent: bool
    auto_verified: bool
    failure_reason: str | None = None


def _token_hash(raw_token):
    return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()


def _mark_verified(user, *, verified_at=None):
    verified_at = verified_at or timezone.now()
    profile, _ = UserProfile.objects.get_or_create(user=user)
    if not profile.email_verified or not profile.email_verified_at:
        profile.email_verified = True
        profile.email_verified_at = verified_at
        profile.save(update_fields=('email_verified', 'email_verified_at'))
    EmailVerificationToken.objects.filter(
        user=user,
        used_at__isnull=True,
        new_email='',  # a change of the e-mail waits for its own letter (accounts.py)
    ).update(used_at=verified_at)
    return profile


def mark_google_email_verified(user):
    """Google's signed email_verified claim is the verification authority."""

    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=user.pk)
        _mark_verified(locked_user)


def resend_is_on_cooldown(user):
    seconds = max(
        0,
        getattr(settings, 'EMAIL_VERIFICATION_RESEND_COOLDOWN_SECONDS', 60),
    )
    if not seconds:
        return False
    cutoff = timezone.now() - timedelta(seconds=seconds)
    return EmailVerificationToken.objects.filter(
        user=user,
        used_at__isnull=True,
        created_at__gte=cutoff,
        new_email='',
    ).exists()


def _create_token(user):
    ttl_seconds = max(
        300,
        getattr(settings, 'EMAIL_VERIFICATION_TOKEN_TTL_SECONDS', 86400),
    )
    now = timezone.now()
    raw_token = secrets.token_urlsafe(32)
    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=user.pk)
        EmailVerificationToken.objects.filter(
            user=locked_user,
            used_at__isnull=True,
            new_email='',
        ).update(used_at=now)
        token = EmailVerificationToken.objects.create(
            user=locked_user,
            token_hash=_token_hash(raw_token),
            expires_at=now + timedelta(seconds=ttl_seconds),
        )
    return raw_token, token


def _verification_url(raw_token):
    path = reverse('email-verification-confirm')
    return f'{settings.PUBLIC_SITE_URL}{path}?{urlencode({"token": raw_token})}'


def send_verification_email(user):
    """Create a fresh token and synchronously send it through the Resend API."""

    raw_token, token = _create_token(user)
    try:
        mailing.send('verify', user.email, user.username, _verification_url(raw_token), {'до': letters.moment(token.expires_at)})
        return VerificationDeliveryResult(sent=True, auto_verified=False)
    except Exception as exc:
        failure_reason = mailing.trouble_of(exc).code
        logger.exception(
            'Email verification delivery failed for user %s (reason=%s)',
            user.pk,
            failure_reason,
        )
        now = timezone.now()
        EmailVerificationToken.objects.filter(
            pk=token.pk,
            used_at__isnull=True,
        ).update(used_at=now)
        site_settings, _ = SiteSettings.objects.get_or_create(pk=1)
        if site_settings.auto_verify_on_email_failure:
            with transaction.atomic():
                locked_user = User.objects.select_for_update().get(pk=user.pk)
                _mark_verified(locked_user, verified_at=now)
            return VerificationDeliveryResult(
                sent=False,
                auto_verified=True,
                failure_reason=failure_reason,
            )
        return VerificationDeliveryResult(
            sent=False,
            auto_verified=False,
            failure_reason=failure_reason,
        )


def verify_email_token(raw_token):
    """Consume a raw token and return a redirect-safe status string."""

    if not raw_token or len(raw_token) > 512:
        return 'invalid'

    token_digest = _token_hash(raw_token)
    now = timezone.now()
    with transaction.atomic():
        token = (
            EmailVerificationToken.objects.select_for_update()
            .select_related('user')
            .filter(token_hash=token_digest, new_email='')
            .first()
        )
        if token is None:
            return 'invalid'

        profile, _ = UserProfile.objects.select_for_update().get_or_create(
            user=token.user
        )
        if profile.email_verified:
            if token.used_at is None:
                token.used_at = now
                token.save(update_fields=('used_at',))
            return 'already-verified'
        if token.used_at is not None:
            return 'invalid'
        if token.expires_at <= now:
            return 'expired'

        _mark_verified(token.user, verified_at=now)
        return 'verified'
