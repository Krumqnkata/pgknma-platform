"""The page of a person: their points and badges, what they have sent, where they are signed in, and their data and roles.

It is the usual page of the user with an overview before the form. What somebody may not see is left out of it.
"""

from django import forms
from django.contrib import messages
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import Truncator
from django.views.decorators.http import require_POST
from unfold.admin import StackedInline
from unfold.widgets import UnfoldAdminIntegerFieldWidget, UnfoldAdminSelectWidget, UnfoldAdminTextareaWidget, UnfoldAdminTextInputWidget

from . import accounts
from .admin_people import ago, full_name, person_link, user_avatar
from .avatars import reset_profile_avatar
from .game_icons import badge_art, icon_svg
from .gamification.services import award_badge, change_points, level_state
from .models import (
    Badge,
    BellSongSuggestion,
    BlogLoginSession,
    Comments,
    MemeOfWeek,
    PointTransaction,
    PollAnswer,
    UserBadge,
    UserProfile,
)
from .session_auth import revoke_login_session

SHOWN = 6  # rows in each part; the rest are in the lists


class PointAdjustmentForm(forms.Form):
    points = forms.IntegerField(
        label='Промяна в точки',
        min_value=-10000,
        max_value=10000,
        help_text='С минус отпред, за да отнемете: -20.',
        widget=UnfoldAdminIntegerFieldWidget,
    )
    reason = forms.CharField(
        label='Причина',
        max_length=255,
        widget=UnfoldAdminTextareaWidget(attrs={'rows': 3}),
    )


class BadgeAwardForm(forms.Form):
    badge = forms.ModelChoiceField(
        label='Значка',
        queryset=Badge.objects.filter(active=True).order_by('title'),
        widget=UnfoldAdminSelectWidget,
    )
    reason = forms.CharField(
        label='Причина',
        max_length=255,
        required=False,
        widget=UnfoldAdminTextInputWidget,
    )


class WritingStopForm(forms.Form):
    days = forms.TypedChoiceField(
        label='За колко', coerce=int, choices=[(days, f'{days} дни') for days in accounts.STOP_DAYS], initial=accounts.STOP_DAYS[0], widget=UnfoldAdminSelectWidget,
    )
    reason = forms.CharField(
        label='Причина', max_length=200, help_text='Човекът я вижда, когато се опита да пише.', widget=UnfoldAdminTextareaWidget(attrs={'rows': 3}),
    )


class ProfileInline(StackedInline):
    model = UserProfile
    verbose_name = verbose_name_plural = 'Профилът в сайта'
    can_delete = False
    fields = ('public_profile_enabled', 'show_email_on_profile', 'show_comments_on_profile', 'bio')


def _list(model, user):
    return f'{reverse(f"admin:blog_{model}_changelist")}?user__id__exact={user.pk}'


def _sent(request, user):
    """The last things the person has written or suggested, and how many of each there are."""
    from .admin import status_badge

    looks = {'pending': 'warn', 'approved': 'ok', 'rejected': 'danger'}
    rows, totals = [], []
    for model, words, icon, date, text in (
        (Comments, ('коментар', 'коментара'), 'comment', 'created_at', lambda obj: obj.content),
        (BellSongSuggestion, ('песен', 'песни'), 'music_note', 'submitted_at', lambda obj: obj.title),
        (MemeOfWeek, ('меме', 'мемета'), 'sentiment_very_satisfied', 'created_at', lambda obj: obj.title or 'Меме'),
    ):
        name = model._meta.model_name
        if not request.user.has_perm(f'blog.view_{name}'):
            continue
        found = model.objects.filter(user=user)
        count = found.count()
        totals.append({'count': count, 'word': words[count != 1], 'url': _list(name, user)})
        rows += [{
            'icon': icon, 'text': Truncator(text(obj)).chars(140), 'moment': getattr(obj, date), 'when': ago(getattr(obj, date)),
            'url': reverse(f'admin:blog_{name}_change', args=(obj.pk,)),
            'state': status_badge(obj.get_status_display(), looks.get(obj.status, 'muted')) if hasattr(obj, 'status') else '',
        } for obj in found.order_by(f'-{date}')[:SHOWN]]
    return sorted(rows, key=lambda row: row['moment'], reverse=True)[:SHOWN], totals


def _sign_ins(request, user):
    if not request.user.has_perm('blog.view_blogloginsession'):
        return {'sessions': None}
    active = BlogLoginSession.objects.filter(user=user, revoked_at__isnull=True, expires_at__gt=timezone.now())
    return {
        'sessions': [{
            'pk': row.pk, 'device': row.device_label or 'Непознато устройство', 'how': row.get_auth_method_display(), 'when': ago(row.last_seen_at),
            'place': row.network_operator or row.ip_address or '', 'is_phone': any(word in row.device_label.lower() for word in ('android', 'iphone', 'ios')),
        } for row in active.order_by('-last_seen_at')[:SHOWN]],
        'sessions_count': active.count(), 'sessions_url': f'{_list("blogloginsession", user)}&session_status=active', 'can_stop': request.user.is_superuser,
    }


WRITING_STOPPED = 'Спряно писане'


def may_stop_writing(request, user):
    """Who may delete comments; the staff is stopped only by somebody with full access, and nobody by themselves."""
    if user == request.user or user.is_superuser or (user.is_staff and not request.user.is_superuser):
        return False
    return request.user.has_perm('blog.delete_comments')


def _state(user, profile):
    """What the person or the team has done with the account."""
    if user.is_active:
        return ''
    if not accounts.stopped_by_owner(user):
        return 'Спрян е от екипа. Човекът не може да се върне сам.'
    if profile.delete_on:
        return f'Човекът сам поиска да го изтрие. Изтрива се на {profile.delete_on:%d.%m.%Y}, ако дотогава не влезе.'
    return f'Човекът сам го спря на {timezone.localtime(profile.stopped_at):%d.%m.%Y}. Връща се, щом влезе.'


def overview(request, user):
    can = request.user.has_perm
    profile = getattr(user, 'userprofile', None)  # none for accounts made before the profiles
    stopped = accounts.writing_stop(user)
    points = profile.gamification_points if profile else 0
    level = level_state(points)
    sent, totals = _sent(request, user)
    earned = list(UserBadge.objects.filter(user=user).select_related('badge')) if can('blog.view_userbadge') else None
    return {
        'user': user, 'name': full_name(user), 'picture': user_avatar(user, 'is-huge'), 'has_picture': bool(profile and profile.avatar_url),
        'seen': ago(user.last_login) if user.last_login else '', 'joined': ago(user.date_joined),
        'site': f'/users/{user.get_username()}' if profile and profile.public_profile_enabled and user.is_active else '',
        'points': points, 'level': level, 'level_icon': icon_svg(level.current.icon, 'star') if level.current else '',
        'history': [{
            'points': f'{row.points:+d}', 'is_plus': row.points > 0, 'text': row.description, 'when': ago(row.created_at),
            'by': full_name(row.created_by) if row.created_by else '',
        } for row in PointTransaction.objects.filter(user=user).select_related('created_by')[:SHOWN]] if can('blog.view_pointtransaction') else None,
        'history_url': _list('pointtransaction', user),
        'badges': None if earned is None else [{'art': badge_art(row.badge), 'title': row.badge.title, 'when': ago(row.awarded_at)} for row in earned],
        'sent': sent, 'totals': totals, 'votes': PollAnswer.objects.filter(user=user).count() if can('blog.view_pollanswer') else None,
        **_sign_ins(request, user),
        'state': _state(user, profile), 'writing': stopped and {'until': stopped['until'], 'reason': stopped['reason']},
        'can_stop_writing': may_stop_writing(request, user),
        'can_reward': can('blog.change_userprofile'),
        'points_form': PointAdjustmentForm(prefix='points'),
        'badge_form': BadgeAwardForm(prefix='badge'),
    }


class PersonPageMixin:
    """For the admin of the users."""

    change_form_template = 'admin/person.html'

    def get_urls(self):
        def address(name, view):
            return path(f'<int:pk>/{name}/', self.admin_site.admin_view(require_POST(view)), name=f'auth_user_{name}')

        return [
            address('points', self.give_points), address('badge', self.give_badge), address('sessions', self.stop_sessions), address('picture', self.reset_picture),
            path('<int:pk>/writing/', self.admin_site.admin_view(self.writing_view), name='auth_user_writing'),
        ] + super().get_urls()

    def get_inline_instances(self, request, obj=None):
        return [ProfileInline(self.model, self.admin_site)] if obj is not None and request.user.is_superuser else []

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        if obj is not None:
            context.update(person=overview(request, obj), person_roles=self.assigned_roles(obj) if request.user.is_superuser else '', own_heading=full_name(obj))
        return super().render_change_form(request, context, add=add, change=change, form_url=form_url, obj=obj)

    def _back(self, request, user, text, level=messages.SUCCESS):
        self.message_user(request, text, level)
        return redirect('admin:auth_user_change', user.pk)

    def _rewarded(self, request, pk, form_class, prefix):
        if not request.user.has_perm('blog.change_userprofile'):
            raise PermissionDenied
        return get_object_or_404(User, pk=pk), form_class(request.POST, prefix=prefix)

    def give_points(self, request, pk):
        user, form = self._rewarded(request, pk, PointAdjustmentForm, 'points')
        if not form.is_valid():
            return self._back(request, user, 'Точките не са променени: напиши цяло число и причина.', messages.ERROR)
        points, reason = form.cleaned_data['points'], form.cleaned_data['reason']
        change, created = change_points(
            user=user, points=points, action='admin_adjustment', description=reason,
            source=PointTransaction.Source.ADMIN, created_by=request.user, evaluate_badges=False,
        )
        if not created:
            return self._back(request, user, 'Точките останаха същите.', messages.INFO)
        self.log_change(request, user, f'Точки: {change.points:+d}. {reason}')
        return self._back(request, user, f'Точки: {change.points:+d}. Сега са {change.balance_after}.')

    def give_badge(self, request, pk):
        user, form = self._rewarded(request, pk, BadgeAwardForm, 'badge')
        if not form.is_valid():
            return self._back(request, user, 'Избери значка.', messages.ERROR)
        badge = form.cleaned_data['badge']
        _, created = award_badge(user, badge, awarded_by=request.user, reason=form.cleaned_data['reason'])
        if not created:
            return self._back(request, user, f'{full_name(user)} вече има „{badge.title}“ или тя не се дава сега.', messages.INFO)
        self.log_change(request, user, f'Дадена значка „{badge.title}“.')
        return self._back(request, user, f'Дадена е значката „{badge.title}“.')

    def writing_view(self, request, pk):
        """Only reading for some days, or writing again with `allow`. A page of its own, because the moderators
        come here from a comment and do not see the accounts."""
        user = get_object_or_404(User, pk=pk)
        if not may_stop_writing(request, user):
            raise PermissionDenied
        back = request.POST.get('next') or request.GET.get('next', '')
        if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            back = person_link(request, user) or reverse('admin-review')
        form = WritingStopForm(request.POST if request.method == 'POST' and 'allow' not in request.POST else None)
        if request.method == 'POST' and 'allow' in request.POST:
            if accounts.let_write(user):
                self.log_change(request, user, 'Пуснато писане преди срока.')
            self.message_user(request, f'{full_name(user)} отново може да пише.', messages.SUCCESS)
            return redirect(back)
        if form.is_valid():
            until = accounts.stop_writing(user, form.cleaned_data['days'], form.cleaned_data['reason'])
            self.log_change(request, user, f'{WRITING_STOPPED} до {timezone.localtime(until):%d.%m.%Y %H:%M}. {form.cleaned_data["reason"]}')
            self.message_user(request, f'{full_name(user)} не може да пише до {timezone.localtime(until):%d.%m.%Y, %H:%M}. После се пуска само.', messages.SUCCESS)
            return redirect(back)
        request.current_app = self.admin_site.name
        return TemplateResponse(request, 'admin/stop_writing.html', {
            **self.admin_site.each_context(request), 'title': 'Спиране на писането', 'content_title': 'Спиране на писането', 'opts': self.opts,
            'form': form, 'name': full_name(user), 'picture': user_avatar(user, 'is-medium'), 'writing': accounts.writing_stop(user), 'back': back,
            'times_stopped': LogEntry.objects.filter(content_type=ContentType.objects.get_for_model(User), object_id=user.pk, change_message__startswith=WRITING_STOPPED).count(),
        }, status=400 if form.errors else 200)

    def stop_sessions(self, request, pk):
        """One sign-in, or all of them without `session`."""
        if not request.user.is_superuser:
            raise PermissionDenied
        user = get_object_or_404(User, pk=pk)
        sessions = BlogLoginSession.objects.filter(user=user, revoked_at__isnull=True)
        if request.POST.get('session'):
            sessions = sessions.filter(pk=forms.UUIDField().clean(request.POST['session']))
        count = sum(revoke_login_session(session, BlogLoginSession.REVOKED_ADMIN) for session in sessions)
        if count:
            self.log_change(request, user, f'Прекратени входове: {count}.')
        return self._back(request, user, f'Прекратени входове: {count}.')

    def reset_picture(self, request, pk):
        if not request.user.has_perm('blog.change_userprofile'):
            raise PermissionDenied
        user = get_object_or_404(User, pk=pk)
        profile = get_object_or_404(UserProfile, user=user)
        reset_profile_avatar(profile, user_selected=True)
        self.log_change(request, user, 'Профилната снимка е махната.')
        return self._back(request, user, 'Снимката е махната. Сега има инициали.')
