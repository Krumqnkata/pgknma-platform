"""One sign-in for the site and the admin.

The site keeps its own tokens (session_auth.py) and the admin has Django's session. Here the two are
tied together for the staff: whoever types a password in one of them is let in the other too, and
leaving one closes both.

A token of the site never opens the admin by itself. It is kept where the scripts of the page can
read it, so it must not be worth more than the site; only a password or Google opens the admin.
"""

from django.contrib.auth import SESSION_KEY, login, logout, user_logged_out
from django.contrib.sessions.models import Session
from django.dispatch import receiver
from django.utils import timezone
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import BlogLoginSession, UserProfile
from .session_auth import issue_session_tokens, revoke_login_session

SITE_SESSION = 'site_session'  # in the session of the admin: which sign-in of the site belongs to it
SEEN = 'seen_on'


def open_admin(request, user, login_session):
    """After a password or Google on the site: the same person is in the admin as well."""
    if user.is_active and user.is_staff:
        request = getattr(request, '_request', request)
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        request.session[SITE_SESSION] = str(login_session.pk)


def close_admin(request, user):
    """After „Изход“ on the site."""
    request = getattr(request, '_request', request)
    if request.session.get(SESSION_KEY) == str(user.pk):
        logout(request)


def close_other_admins(request, user):
    """After „Прекрати всички други сесии“: the admin on the other devices closes as well."""
    here = getattr(getattr(request, '_request', request).session, 'session_key', None)
    for session in Session.objects.filter(expire_date__gt=timezone.now()).exclude(session_key=here):
        if session.get_decoded().get(SESSION_KEY) == str(user.pk):
            session.delete()


def _site_session(request):
    session = getattr(request, 'session', None)
    key = session.get(SITE_SESSION) if session is not None else None
    return BlogLoginSession.objects.filter(pk=key).first() if key else None


@receiver(user_logged_out)
def close_site(sender, request, **kwargs):
    """After „Изход“ in the admin."""
    site = _site_session(request) if request is not None else None
    if site is not None:
        revoke_login_session(site, BlogLoginSession.REVOKED_LOGOUT)


class OneLoginMiddleware:
    """A device that was thrown out from „Моят профил“ is out of the admin too. Who works in the admin
    every week is never asked to sign in again."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith('/admin/') and request.session.get(SESSION_KEY):
            site = _site_session(request)
            if site is not None and site.revoked_at is not None:
                logout(request)
            elif request.session.get(SEEN) != (today := timezone.localdate().isoformat()):
                request.session[SEEN] = today  # saving it moves the end of the session forward
        return self.get_response(request)


class FromAdminView(APIView):
    """The site asks for its tokens when the person is already in the admin."""

    authentication_classes = (SessionAuthentication,)  # it also checks the CSRF token
    permission_classes = (IsAuthenticated,)
    throttle_scope = 'login'

    def post(self, request):
        from .serializer import CurrentUserSerializer

        user = request.user
        if not user.is_staff:
            raise PermissionDenied('Това е само за екипа на сайта.')
        profile, _ = UserProfile.objects.get_or_create(user=user)
        if not profile.email_verified:
            raise PermissionDenied('Потвърдете имейл адреса си, преди да влезете.')
        old = _site_session(request._request)
        login_session, refresh = issue_session_tokens(user, request, auth_method=BlogLoginSession.AUTH_ADMIN)
        request._request.session[SITE_SESSION] = str(login_session.pk)
        if old is not None:
            revoke_login_session(old, BlogLoginSession.REVOKED_LOGOUT)
        return Response({
            'access': str(refresh.access_token), 'refresh': str(refresh),
            'user': CurrentUserSerializer(user, context={'request': request}).data,
        })
