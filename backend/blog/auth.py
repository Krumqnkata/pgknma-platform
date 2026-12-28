import logging
import random
import string
import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .accounts import STOPPED_BY_TEAM, bring_back, stopped_by_owner
from .models import GoogleIdentity, SiteSettings, UserProfile
from .avatars import AvatarImportError, import_google_avatar_once
from .email_verification import mark_google_email_verified
from .one_login import open_admin
from .permissions import SiteIsAvailable
from .serializer import CurrentUserSerializer
from .session_auth import issue_session_tokens


logger = logging.getLogger(__name__)
User = get_user_model()
GOOGLE_ISSUER = 'https://accounts.google.com'
VALID_GOOGLE_ISSUERS = {'accounts.google.com', GOOGLE_ISSUER}
GOOGLE_UNAVAILABLE_MESSAGE = 'Входът с Google временно не е достъпен.'


class GoogleAuthError(ValueError):
    """A Google sign-in failure that carries the HTTP status the API returns."""

    def __init__(self, message, status_code=status.HTTP_400_BAD_REQUEST):
        super().__init__(message)
        self.words = message
        self.status_code = status_code


def _verified_email(id_info):
    email = id_info.get('email')
    verified = id_info.get('email_verified')
    if isinstance(verified, str):
        verified = verified.lower() == 'true'
    if not email or verified is not True:
        return None
    return User.objects.normalize_email(email).strip().lower()


def _generate_available_username():
    """Everybody sees the name, so it says nothing about the e-mail. The person can change it in the profile."""
    alphabet = string.ascii_lowercase + string.digits
    for _ in range(100):
        username = f"potrebitel_{''.join(random.SystemRandom().choices(alphabet, k=6))}"
        if not User.objects.filter(username__iexact=username).exists():
            return username
    raise RuntimeError("Unable to allocate a unique username")


def verify_google_credential(credential):
    if not getattr(settings, 'GOOGLE_CLIENT_ID', '').strip():
        raise GoogleAuthError(
            GOOGLE_UNAVAILABLE_MESSAGE,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    try:
        id_info = id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            settings.GOOGLE_CLIENT_ID,
        )
    except ValueError as exc:
        logger.info("Google token refused: %s", exc)
        raise GoogleAuthError('Входът с Google изтече или не е валиден. Опитайте пак.') from exc
    except Exception:
        logger.exception("Google token verification failed unexpectedly")
        raise GoogleAuthError(
            GOOGLE_UNAVAILABLE_MESSAGE,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from None

    issuer = id_info.get('iss')
    subject = id_info.get('sub')
    email = _verified_email(id_info)
    if issuer not in VALID_GOOGLE_ISSUERS or not subject or not email:
        raise GoogleAuthError('Google не потвърди профила ви. Опитайте пак.')

    try:
        with transaction.atomic():
            site_settings, _ = (
                SiteSettings.objects.select_for_update()
                .get_or_create(pk=1)
            )
            identity = (
                GoogleIdentity.objects.select_for_update()
                .select_related('user')
                .filter(issuer=GOOGLE_ISSUER, subject=subject)
                .first()
            )

            if identity:
                user = identity.user
                if stopped_by_owner(user):
                    user.was_waiting = bring_back(user)
                if not user.is_active:
                    raise GoogleAuthError(STOPPED_BY_TEAM)
                if identity.email_at_link_time != email:
                    identity.email_at_link_time = email
                    identity.save(update_fields=['email_at_link_time', 'updated_at'])
            else:
                email_matches = list(
                    User.objects.select_for_update()
                    .filter(email__iexact=email)
                    .order_by('pk')[:2]
                )
                if (
                    len(email_matches) == 1
                    and email_matches[0].is_active
                    and not email_matches[0].has_usable_password()
                ):
                    user = email_matches[0]
                    user.email = email
                    user.set_unusable_password()
                    user.save(update_fields=['email', 'password'])
                    UserProfile.objects.get_or_create(user=user)
                    GoogleIdentity.objects.create(
                        user=user,
                        issuer=GOOGLE_ISSUER,
                        subject=subject,
                        email_at_link_time=email,
                    )
                elif email_matches:
                    raise GoogleAuthError(
                        'Вече има профил с този имейл. '
                        'Влезте с потребителско име и парола и го свържете с Google от настройките на профила.',
                        status.HTTP_409_CONFLICT,
                    )
                else:
                    if site_settings.maintenance_mode:
                        raise GoogleAuthError(
                            'Сайтът временно е в режим на поддръжка.',
                            status.HTTP_503_SERVICE_UNAVAILABLE,
                        )
                    if not site_settings.enable_user_registration:
                        raise GoogleAuthError(
                            'Регистрацията временно е деактивирана.',
                            status.HTTP_403_FORBIDDEN,
                        )

                    user = User(
                        username=_generate_available_username(),
                        email=email,
                        first_name=(
                            id_info.get('given_name') or ''
                        ).strip(),
                        last_name=(
                            id_info.get('family_name') or ''
                        ).strip(),
                        is_active=True,
                    )
                    user.set_unusable_password()
                    user.save()
                    UserProfile.objects.get_or_create(user=user)
                    GoogleIdentity.objects.create(
                        user=user,
                        issuer=GOOGLE_ISSUER,
                        subject=subject,
                        email_at_link_time=email,
                    )
    except IntegrityError:
        identity = (
            GoogleIdentity.objects.select_related('user')
            .filter(issuer=GOOGLE_ISSUER, subject=subject)
            .first()
        )
        if not identity or not identity.user.is_active:
            raise GoogleAuthError('Профилът не можа да се създаде. Опитайте пак.') from None
        user = identity.user

    mark_google_email_verified(user)
    return user, id_info


FRESH = 600  # seconds


def google_confirms(user, credential):
    """For somebody without a password: the window of Google says just now that it is the same person."""
    try:
        id_info = id_token.verify_oauth2_token(credential or '', google_requests.Request(), settings.GOOGLE_CLIENT_ID)
    except ValueError as exc:
        raise GoogleAuthError('Потвърдете с Google, че сте вие.') from exc
    except Exception as exc:
        logger.exception('Google token verification failed unexpectedly')
        raise GoogleAuthError(GOOGLE_UNAVAILABLE_MESSAGE, status.HTTP_503_SERVICE_UNAVAILABLE) from exc
    if id_info.get('iss') not in VALID_GOOGLE_ISSUERS or time.time() - id_info.get('iat', 0) > FRESH:
        raise GoogleAuthError('Потвърдете пак с Google, че сте вие.')
    if not GoogleIdentity.objects.filter(user=user, issuer=GOOGLE_ISSUER, subject=id_info.get('sub') or '').exists():
        raise GoogleAuthError('Това не е Google акаунтът, с който влизате в сайта. Изберете същия.')


class GoogleAuthView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'google_auth'

    def post(self, request):
        token = request.data.get('credential')
        if not token:
            return Response(
                {'error': 'Входът с Google прекъсна. Опитайте пак.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            user, id_info = verify_google_credential(token)
        except GoogleAuthError as exc:
            return Response({'error': exc.words}, status=exc.status_code)

        try:
            import_google_avatar_once(user, id_info.get('picture'))
        except AvatarImportError as exc:
            logger.warning(
                'Google avatar import skipped for user %s: %s',
                user.pk,
                exc,
            )
        except Exception:
            logger.exception(
                'Unexpected Google avatar import failure for user %s',
                user.pk,
            )

        login_session, refresh = issue_session_tokens(
            user,
            request,
            auth_method='google',
        )
        returned = {'was_waiting': user.was_waiting} if hasattr(user, 'was_waiting') else None
        user = User.objects.select_related('userprofile').get(pk=user.pk)
        open_admin(request, user, login_session)
        return Response(
            {
                'returned': returned,
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'user': CurrentUserSerializer(
                    user,
                    context={'request': request},
                ).data,
            },
            status=status.HTTP_200_OK,
        )


class GoogleLinkView(APIView):
    """Explicitly link Google from an already authenticated local account."""

    permission_classes = [SiteIsAvailable, IsAuthenticated]
    throttle_scope = 'google_auth'

    def post(self, request):
        token = request.data.get('credential')
        if not token:
            return Response(
                {'error': 'Входът с Google прекъсна. Опитайте пак.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not getattr(settings, 'GOOGLE_CLIENT_ID', '').strip():
            return Response(
                {'error': 'Свързването с Google временно не е достъпно.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            id_info = id_token.verify_oauth2_token(
                token,
                google_requests.Request(),
                settings.GOOGLE_CLIENT_ID,
            )
        except ValueError:
            return Response(
                {'error': 'Google не потвърди профила ви. Опитайте пак.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Google link token verification failed unexpectedly")
            return Response(
                {'error': 'Свързването с Google временно не е достъпно.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        issuer = id_info.get('iss')
        subject = id_info.get('sub')
        email = _verified_email(id_info)
        if (
            issuer not in VALID_GOOGLE_ISSUERS
            or not subject
            or not email
        ):
            return Response(
                {'error': 'Имейлът на този Google акаунт е различен от имейла в профила ви. Изберете акаунта със същия имейл.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                user = User.objects.select_for_update().get(pk=request.user.pk)
                local_email = User.objects.normalize_email(
                    user.email
                ).strip().lower()
                if email != local_email:
                    return Response(
                        {'error': 'Имейлът на този Google акаунт е различен от имейла в профила ви. Изберете акаунта със същия имейл.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if user.has_usable_password() and not user.check_password(
                    request.data.get('current_password', '')
                ):
                    return Response(
                        {'error': 'Паролата е грешна. Въведете паролата на профила си.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                subject_identity = (
                    GoogleIdentity.objects.select_for_update()
                    .filter(issuer=GOOGLE_ISSUER, subject=subject)
                    .first()
                )
                if subject_identity and subject_identity.user_id != user.pk:
                    return Response(
                        {'error': 'Този Google акаунт вече е свързан с друг профил.'},
                        status=status.HTTP_409_CONFLICT,
                    )

                user_identity = (
                    GoogleIdentity.objects.select_for_update()
                    .filter(user=user)
                    .first()
                )
                if user_identity and (
                    user_identity.issuer != GOOGLE_ISSUER
                    or user_identity.subject != subject
                ):
                    return Response(
                        {'error': 'Профилът ви вече е свързан с друг Google акаунт.'},
                        status=status.HTTP_409_CONFLICT,
                    )

                identity = subject_identity or user_identity
                if identity:
                    if identity.email_at_link_time != email:
                        identity.email_at_link_time = email
                        identity.save(
                            update_fields=['email_at_link_time', 'updated_at']
                        )
                else:
                    GoogleIdentity.objects.create(
                        user=user,
                        issuer=GOOGLE_ISSUER,
                        subject=subject,
                        email_at_link_time=email,
                    )
        except IntegrityError:
            return Response(
                {'error': 'Този Google акаунт не може да се свърже с профила ви.'},
                status=status.HTTP_409_CONFLICT,
            )
        except Exception:
            logger.exception("Google account linking failed unexpectedly")
            return Response(
                {'error': 'Свързването с Google временно не е достъпно.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        mark_google_email_verified(user)

        try:
            import_google_avatar_once(user, id_info.get('picture'))
        except AvatarImportError as exc:
            logger.warning(
                'Google avatar import skipped after linking for user %s: %s',
                user.pk,
                exc,
            )
        except Exception:
            logger.exception(
                'Unexpected Google avatar import failure after linking for user %s',
                user.pk,
            )

        return Response(
            {'detail': 'Google акаунтът е свързан успешно.'},
            status=status.HTTP_200_OK,
        )
