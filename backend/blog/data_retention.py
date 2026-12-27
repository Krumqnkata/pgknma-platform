from datetime import timedelta

from django.contrib.sessions.models import Session as DjangoSession
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

from valentine.models import Register, ValentineLoginAttempt

from .models import (
    AssistantConversation,
    AssistantUnansweredQuestion,
    BlogLoginSession,
    ConsentRecord,
    EmailVerificationToken,
    FormAnswer,
    Notification,
    OldText,
    PageView,
    Posts,
    SiteAction,
    TeamChatDiscussion,
    TeamChatMessage,
    VisitorSalt,
)
from . import accounts, post_changes
from .old_texts import KEPT_DAYS
from .visit_stats import keep_totals


def cleanup_personal_data(*, days, now=None, dry_run=False):
    """Apply the configured retention window to security/network metadata."""
    if days < 1:
        raise ValueError('Retention days must be a positive integer.')

    now = now or timezone.now()
    if not dry_run:
        # Before the old visits go: their sums stay for comparing with other years.
        keep_totals(now)
        VisitorSalt.objects.filter(day__lt=timezone.localdate(now)).delete()
    cutoff = now - timedelta(days=days)

    old_consents = ConsentRecord.objects.filter(timestamp__lt=cutoff)
    old_blog_sessions = BlogLoginSession.objects.filter(created_at__lt=cutoff)
    old_valentine_sessions = Register.objects.filter(created_at__lt=cutoff)
    old_valentine_attempts = ValentineLoginAttempt.objects.filter(
        updated_at__lt=cutoff
    )
    expired_django_sessions = DjangoSession.objects.filter(expire_date__lt=now)
    expired_jwt_tokens = OutstandingToken.objects.filter(expires_at__lt=now)
    old_email_verification_tokens = EmailVerificationToken.objects.filter(
        # An address that nobody has confirmed is not kept after its letter.
        Q(expires_at__lt=cutoff) | Q(used_at__lt=cutoff) | Q(used_at=None, expires_at__lt=now) & ~Q(new_email='')
    )
    old_page_views = PageView.objects.filter(created_at__lt=cutoff)
    old_site_actions = SiteAction.objects.filter(created_at__lt=cutoff)
    old_expired_notifications = Notification.objects.filter(
        important=False,
        expires_at__lt=cutoff,
    )
    old_team_chat_messages = TeamChatMessage.objects.filter(created_at__lt=cutoff)
    old_team_chat_discussions = TeamChatDiscussion.objects.filter(
        updated_at__lt=cutoff,
    ).exclude(messages__created_at__gte=cutoff)
    # AI assistant conversations follow the shared window from their last activity.
    old_assistant_conversations = AssistantConversation.objects.filter(updated_at__lt=cutoff)
    # Unanswered questions carry no user link; they are kept twice as long for admins.
    old_unanswered_questions = AssistantUnansweredQuestion.objects.filter(
        last_asked_at__lt=now - timedelta(days=days * 2),
    )

    old_deleted_posts = Posts.with_deleted.filter(deleted_at__lt=now - timedelta(days=Posts.BIN_DAYS))

    old_texts = OldText.objects.filter(replaced_at__lt=now - timedelta(days=KEPT_DAYS))

    # Each form says how long its answers are kept.
    old_form_answers = FormAnswer.objects.filter(delete_on__lte=timezone.localdate(now))

    counts = {
        'form_answers': old_form_answers.count(),
        'deleted_accounts': accounts.to_delete(now).count(),
        'deleted_posts': old_deleted_posts.count(),
        'old_texts': old_texts.count(),
        'consent_records': old_consents.count(),
        'blog_login_sessions': old_blog_sessions.count(),
        'valentine_sessions': old_valentine_sessions.count(),
        'valentine_login_attempts': old_valentine_attempts.count(),
        'expired_django_sessions': expired_django_sessions.count(),
        'expired_jwt_tokens': expired_jwt_tokens.count(),
        'email_verification_tokens': old_email_verification_tokens.count(),
        'page_views': old_page_views.count(),
        'site_actions': old_site_actions.count(),
        'expired_notifications': old_expired_notifications.count(),
        'team_chat_messages': old_team_chat_messages.count(),
        'team_chat_discussions': old_team_chat_discussions.count(),
        'assistant_conversations': old_assistant_conversations.count(),
        'assistant_unanswered_questions': old_unanswered_questions.count(),
    }
    if dry_run:
        return counts

    accounts.remind_waiting(now)
    accounts.forget_old_stops(now)
    post_changes.forget_given_back(now)
    counts['deleted_accounts'] = accounts.delete_waiting(now)
    with transaction.atomic():
        # Deleting the persisted BlogLoginSession invalidates both access and
        # refresh tokens immediately through SessionJWTAuthentication.
        old_blog_sessions.delete()
        old_consents.delete()
        old_valentine_sessions.delete()
        old_valentine_attempts.delete()
        expired_django_sessions.delete()
        expired_jwt_tokens.delete()
        old_email_verification_tokens.delete()
        old_page_views.delete()
        old_site_actions.delete()
        # Notification read states and queued push deliveries follow through
        # their foreign keys, after the expired row has remained archived for
        # the configured retention window.
        old_expired_notifications.delete()
        # Chat references, mentions and revision history are removed through
        # cascading foreign keys after the shared 90-day retention window.
        # django-cleanup also removes private image and thumbnail files.
        old_team_chat_messages.delete()
        old_team_chat_discussions.delete()
        old_assistant_conversations.delete()
        old_unanswered_questions.delete()
        old_form_answers.delete()
        old_texts.delete()
        # Everything in a post goes with it; django-cleanup removes the files.
        old_deleted_posts.delete()

    return counts
