"""A password for people who came to the admin with Google and have none."""

from datetime import timedelta

from django.contrib import admin, messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import SetPasswordForm
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.utils import timezone

FRESH_LOGIN = timedelta(minutes=15)


def set_password(request):
    """Django's own page asks for the old password. Here there is none, so the person must have
    signed in a moment ago: an admin left open on a shared computer is not enough."""
    if request.user.has_usable_password():
        return redirect('admin:password_change')
    request.current_app = admin.site.name
    fresh = bool(request.user.last_login and timezone.now() - request.user.last_login < FRESH_LOGIN)
    form = SetPasswordForm(request.user, request.POST if fresh and request.method == 'POST' else None)
    if form.is_bound and form.is_valid():
        form.save()
        update_session_auth_hash(request, form.user)
        messages.success(request, 'Паролата е готова. Може да влизате и с нея, и с Google.')
        return redirect('admin:index')
    return TemplateResponse(request, 'admin/set_password.html', {
        **admin.site.each_context(request), 'title': 'Нова парола', 'content_title': 'Нова парола', 'form': form, 'fresh': fresh,
    })
