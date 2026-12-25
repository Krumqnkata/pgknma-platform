from blog.models import AIContentCheck, AssistantRule, AssistantUnansweredQuestion, KnowledgeChunk, MemeWeekResult, SchoolCalendarImport, CalendarObservance, Posts, Category, UserProfile, Comments, PollQuestion, PollOption, PollAnswer, PollDraft, ContactSubmission, Notification, GamificationNotification, NotificationPreference, NotificationReadState, PushSubscription, PushDelivery, PageView, TermsOfService, Event, PostImage, BellSongSuggestion, PrivacyPolicy, MemeOfWeek, Cookie, SiteSettings, PostDocument, Changelog, ScheduleEntry, ScheduleImport, GENERAL_CATEGORY_SLUG, BlogLoginSession, PersonalDataCleanupRun, Badge, DigitalReward, GamificationLevel, GamificationPointRule, Mission, MissionActivity, PointTransaction, UserBadge, UserDigitalReward, UserMissionProgress, calculate_file_sha256
from django.contrib import admin
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models, transaction
from django import forms
from django.forms.models import BaseInlineFormSet
from django.http import Http404, HttpResponse, HttpResponseNotAllowed
from django.urls import path, reverse
from django.utils.formats import date_format
from django.utils.dateparse import parse_datetime
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import Truncator, capfirst
from django.utils import timezone
import re
from urllib.parse import quote
from datetime import datetime, time, timedelta
from unfold.widgets import UnfoldAdminIntegerFieldWidget, UnfoldAdminSelectWidget, UnfoldAdminTextInputWidget, UnfoldAdminCheckboxSelectMultipleWidget, UnfoldAdminTextareaWidget, UnfoldBooleanSwitchWidget
from .forms import (
    MemeSelectionForm,
    BadgeAdminForm,
    DigitalRewardAdminForm,
    MissionAdminForm,
    PollQuestionSelectionForm,
    PostAdminForm,
    SongSuggestionSelectionForm,
    ScheduleCsvImportForm,
    UserDigitalRewardAdminForm,
    QuickPostForm,
    post_version,
)
from unfold.admin import ModelAdmin, StackedInline, TabularInline
from unfold.decorators import action as unfold_action
from unfold.enums import ActionVariant
from django.contrib.auth.models import Group, Permission, User
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from unfold.forms import UserChangeForm, UserCreationForm
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from django.template.response import TemplateResponse
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from io import StringIO
from types import SimpleNamespace
import csv
import json

from rest_framework.renderers import JSONRenderer

from .session_auth import revoke_login_session
from .admin_navigation import build_admin_navigation
from .admin_people import PersonColumnMixin, ago, avatar, date_tile, full_name, person, tile, user_avatar
from .admin_statistics import StatisticsAdminMixin
from .avatars import reset_profile_avatar
from .gamification.services import award_badge, change_points, evaluate_badge_for_all_users
from .games import admin as games_admin  # noqa: F401
from . import admin_header_logos  # noqa: F401
from .admin_ai import AIModelChoiceMixin
from .admin_library import visible_posts
from .admin_site import PreviewLinkMixin
from .admin_videos import PostVideoUploadMixin, save_field as save_video_field
from .admin_permissions import PermissionTableWidget, RoleCardsWidget
from .admin_roles import ADMIN_ROLE_BY_NAME, role_difference
from .notification_categories import GENERAL
from .text_editor import TextEditorWidget

try:
    admin.site.unregister(Group)
except admin.sites.NotRegistered:
    pass


class GroupedFieldsetsMixin:
    """Split a long form into short, named sections without losing any field.

    `fieldset_groups` lists the sections. Fields Django would show that are not
    listed (for example a new model field added later) go to „Други“, so the
    form never silently drops something. Fields that are not on the form for
    this user are left out of the sections.
    """

    fieldset_groups = ()

    def get_fieldsets(self, request, obj=None):
        if not self.fieldset_groups:
            return super().get_fieldsets(request, obj)
        available = list(self.get_fields(request, obj))
        used = set()
        fieldsets = []
        for title, options in self.fieldset_groups:
            fields = [field for field in options['fields'] if field in available]
            if not fields:
                continue
            used.update(fields)
            fieldsets.append((title, {**options, 'fields': tuple(fields)}))
        leftovers = tuple(field for field in available if field not in used)
        if leftovers:
            # On a form with tabs, „Други“ is a tab too, or it would sit above them.
            tabbed = any('tab' in options.get('classes', ()) for _, options in self.fieldset_groups)
            fieldsets.append(('Други', {'fields': leftovers, 'classes': ('tab',) if tabbed else ()}))
        return fieldsets


def status_badge(text, tone):
    """Coloured label for change lists. tone: ok, warn, info, muted, danger."""
    return format_html('<span class="ux-badge ux-badge-{}">{}</span>', tone, text)


def votes_count(votes):
    return format_html(
        '<span class="ux-stat"><span class="material-symbols-outlined" aria-hidden="true">favorite</span>{}</span>', votes,
    )


class PollStatusFilter(admin.SimpleListFilter):
    title = 'Състояние'
    parameter_name = 'poll_state'

    def lookups(self, request, model_admin):
        return (('active', 'Активна'), ('upcoming', 'Предстои'), ('past', 'Приключила'))

    def queryset(self, request, queryset):
        now = timezone.now()
        if self.value() == 'active':
            return queryset.filter(start_date__lte=now, end_date__gte=now)
        if self.value() == 'upcoming':
            return queryset.filter(start_date__gt=now)
        if self.value() == 'past':
            return queryset.filter(end_date__lt=now)
        return queryset


class EventTimeFilter(admin.SimpleListFilter):
    title = 'Кога'
    parameter_name = 'when'

    def lookups(self, request, model_admin):
        return (('upcoming', 'Предстоящи'), ('past', 'Минали'))

    def queryset(self, request, queryset):
        now = timezone.now()
        if self.value() == 'upcoming':
            return queryset.filter(start_datetime__gte=now)
        if self.value() == 'past':
            return queryset.filter(start_datetime__lt=now)
        return queryset


class PostStatusFilter(admin.SimpleListFilter):
    title = 'Статус'
    parameter_name = 'post_state'

    def lookups(self, request, model_admin):
        return (
            ('draft', 'Чернова'),
            ('pending', 'Чака одобрение'),
            ('scheduled', 'Планирана'),
            ('live', 'Публикувана'),
        )

    def queryset(self, request, queryset):
        now = timezone.now()
        if self.value() == 'draft':
            return queryset.filter(published=False)
        if self.value() == 'pending':
            return queryset.filter(published=True, allowed=False)
        if self.value() == 'scheduled':
            return queryset.filter(published=True, allowed=True, published_at__gt=now)
        if self.value() == 'live':
            return queryset.filter(published=True, allowed=True).exclude(published_at__gt=now)
        return queryset


class AltTextFilter(admin.SimpleListFilter):
    title = 'Описание'
    parameter_name = 'alt'

    def lookups(self, request, model_admin):
        return (('missing', 'Без описание'), ('written', 'С описание'))

    def queryset(self, request, queryset):
        if self.value() == 'missing':
            return queryset.filter(alt_text='')
        if self.value() == 'written':
            return queryset.exclude(alt_text='')
        return queryset


MODERATION_STATUS_TONES = {'pending': 'warn', 'approved': 'ok', 'rejected': 'muted'}


class PendingFirstMixin:
    """Change list shows pending items first, then the newest."""

    pending_date_field = 'created_at'

    def get_ordering(self, request):
        # An expression, not an annotation: ModelAdmin.get_queryset orders
        # before subclasses could annotate.
        pending_first = models.Case(
            models.When(status='pending', then=models.Value(0)),
            default=models.Value(1),
            output_field=models.IntegerField(),
        )
        return (pending_first.asc(), f'-{self.pending_date_field}')


class QuickStatusMixin:
    """„✓ Одобри“ / „✕ Откажи“ buttons in the list for pending items.

    Works on a phone without the status menu + „Запис“. The status is changed
    with save(), so the usual signals still notify the student.
    """

    QUICK_STATUSES = {'approved': 'Одобрено', 'rejected': 'Отказано'}

    def get_urls(self):
        opts = self.model._meta
        return [
            path(
                '<path:object_id>/quick-status/<str:status>/',
                self.admin_site.admin_view(self.quick_status_view),
                name=f'{opts.app_label}_{opts.model_name}_quick_status',
            ),
        ] + super().get_urls()

    def quick_status_view(self, request, object_id, status):
        if request.method != 'POST':
            return HttpResponseNotAllowed(['POST'])
        if status not in self.QUICK_STATUSES:
            raise Http404
        obj = self.get_object(request, object_id)
        if obj is None:
            raise Http404
        if not self.has_change_permission(request, obj):
            raise PermissionDenied
        if obj.status != status:
            obj.status = status
            obj.save(update_fields=('status',))
            self.log_change(request, obj, [{'changed': {'fields': ['Статус']}}])
        name = getattr(obj, 'title', '') or str(obj)
        self.message_user(request, f'{self.QUICK_STATUSES[status]}: „{name}“.', messages.SUCCESS)

        opts = self.model._meta
        back = request.META.get('HTTP_REFERER', '')
        if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            back = reverse(f'admin:{opts.app_label}_{opts.model_name}_changelist')
        return redirect(back)

    QUICK_BUTTONS = (
        ('approved', 'ux-quick-ok', '✓ Одобри'),
        ('rejected', 'ux-quick-no', '✕ Откажи'),
    )

    @admin.display(description='Бързо решение')
    def quick_status_buttons(self, obj):
        # Pending items get both buttons; decided ones keep the opposite one,
        # so a decision can be changed with one click.
        opts = self.model._meta
        url_name = f'admin:{opts.app_label}_{opts.model_name}_quick_status'
        # The buttons post the list's own form (it carries the CSRF token) to
        # their own address, so no nested <form> is needed.
        buttons = format_html_join(
            '',
            '<button type="submit" class="ux-quick-btn {}" formaction="{}" formmethod="post" formnovalidate>{}</button>',
            (
                (css, reverse(url_name, args=(obj.pk, status)), label)
                for status, css, label in self.QUICK_BUTTONS
                if status != obj.status
            ),
        )
        return format_html('<span class="ux-quick">{}</span>', buttons)


class CardsListMixin:
    """The list opens as cards with pictures; two buttons switch between cards and a table."""

    change_list_template = 'admin/cards_change_list.html'

    def cards_links(self, request):
        """Links next to the buttons: {'url', 'icon', 'label', 'count'}."""
        return []

    def changelist_view(self, request, extra_context=None):
        cookie = f'{self.opts.model_name}_view'
        return super().changelist_view(request, {
            'as_cards': request.COOKIES.get(cookie) != 'table' and '_popup' not in request.GET,
            'cards_cookie': cookie,
            'cards_links': self.cards_links(request),
            **(extra_context or {}),
        })


class CopyMixin:
    """„Направи копие“: opens the add form filled from this record. Nothing is saved before „Запис“."""

    actions_detail = ('make_copy',)
    copy_note = ''

    def copied_values(self, source):
        raise NotImplementedError

    @unfold_action(description='Направи копие', icon='content_copy', permissions=['make_copy'])
    def make_copy(self, request, object_id):
        return redirect(f'{reverse(f"admin:{self.opts.app_label}_{self.opts.model_name}_add")}?copy={object_id}')

    def has_make_copy_permission(self, request, object_id=None):
        return self.has_add_permission(request)

    def copy_source(self, request):
        """The record named in the address, if this person may see it. Only for an empty form."""
        pk = request.GET.get('copy', '')
        return self.get_queryset(request).filter(pk=pk).first() if request.method == 'GET' and pk.isdigit() else None

    def get_changeform_initial_data(self, request):
        source = self.copy_source(request)
        return {**super().get_changeform_initial_data(request), **(self.copied_values(source) if source else {})}

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        if object_id is None and self.copy_source(request):
            self.message_user(request, f'Това е копие и още не е записано. {self.copy_note}'.strip(), messages.INFO)
        return super().changeform_view(request, object_id, form_url, extra_context)


class DateSelectionForm(forms.Form):
    delete_before_date = forms.DateField(
        label="Изтрий записите преди:",
        widget=forms.DateInput(attrs={'type': 'date'})
    )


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


class BlogSessionStatusFilter(admin.SimpleListFilter):
    title = 'Статус'
    parameter_name = 'session_status'

    def lookups(self, request, model_admin):
        return (
            ('active', 'Активна'),
            ('revoked', 'Прекратена'),
            ('expired', 'Изтекла'),
        )

    def queryset(self, request, queryset):
        now = timezone.now()
        if self.value() == 'active':
            return queryset.filter(revoked_at__isnull=True, expires_at__gt=now)
        if self.value() == 'revoked':
            return queryset.filter(revoked_at__isnull=False)
        if self.value() == 'expired':
            return queryset.filter(revoked_at__isnull=True, expires_at__lte=now)
        return queryset


@admin.register(BlogLoginSession)
class BlogLoginSessionAdmin(PersonColumnMixin, ModelAdmin):
    list_select_related = ('user__userprofile',)
    list_display = (
        'person',
        'auth_method',
        'session_status',
        'ip_address',
        'network_operator',
        'device_label',
        'created_at',
        'last_seen_at',
    )
    list_filter = (
        BlogSessionStatusFilter,
        'auth_method',
        'created_at',
    )
    search_fields = (
        'user__username',
        'user__email',
        'ip_address',
        'network_operator',
    )
    ordering = ('-created_at',)
    readonly_fields = (
        'id',
        'user',
        'auth_method',
        'ip_address',
        'network_operator',
        'network_asn',
        'device_label',
        'created_at',
        'last_seen_at',
        'expires_at',
        'revoked_at',
        'revoked_reason',
    )
    exclude = ('refresh_jti',)
    actions = ('revoke_selected_sessions',)

    @admin.display(description='Статус')
    def session_status(self, obj):
        if obj.revoked_at is not None:
            return 'Прекратена'
        if obj.expires_at <= timezone.now():
            return 'Изтекла'
        return 'Активна'

    @admin.action(
        description='Прекрати избраните сесии',
        permissions=('change',),
    )
    def revoke_selected_sessions(self, request, queryset):
        if not request.user.is_superuser:
            raise PermissionDenied
        changed = 0
        with transaction.atomic():
            sessions = BlogLoginSession.objects.select_for_update().filter(
                pk__in=queryset.values('pk')
            )
            for login_session in sessions:
                if revoke_login_session(
                    login_session,
                    BlogLoginSession.REVOKED_ADMIN,
                ):
                    changed += 1
        self.message_user(
            request,
            f'Прекратени сесии: {changed}.',
            messages.SUCCESS,
        )

    def get_actions(self, request):
        actions = super().get_actions(request)
        if not request.user.is_superuser:
            actions.pop('revoke_selected_sessions', None)
        return actions

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PersonalDataCleanupRun)
class PersonalDataCleanupRunAdmin(ModelAdmin):
    list_display = (
        'started_at',
        'status',
        'dry_run',
        'retention_days',
        'affected_records_display',
        'finished_at',
        'error_preview',
    )
    list_filter = ('status', 'dry_run', 'started_at')
    ordering = ('-started_at',)
    date_hierarchy = 'started_at'
    readonly_fields = (
        'id',
        'started_at',
        'finished_at',
        'retention_days',
        'cutoff_at',
        'dry_run',
        'status',
        'affected_records_display',
        'result_summary',
        'result_counts',
        'error_message',
    )
    fields = readonly_fields

    RESULT_LABELS = {
        'form_answers': 'Отговори от форми с изтекъл срок',
        'deleted_posts': 'Публикации от кошчето',
        'consent_records': 'Съгласия за бисквитки',
        'blog_login_sessions': 'Сесии в блога',
        'valentine_sessions': 'Сесии във валентинките',
        'valentine_login_attempts': 'Опити за вход във валентинките',
        'expired_django_sessions': 'Изтекли Django сесии',
        'expired_jwt_tokens': 'Изтекли JWT токени',
        'page_views': 'Посещения (сборовете остават)',
        'site_actions': 'Действия в сайта (сборовете остават)',
    }

    @admin.display(description='Общо записи')
    def affected_records_display(self, obj):
        return obj.affected_records

    @admin.display(description='Резултат')
    def result_summary(self, obj):
        if not obj.result_counts:
            return '—'
        return '\n'.join(
            f'{self.RESULT_LABELS.get(key, key)}: {value}'
            for key, value in sorted(obj.result_counts.items())
        )

    @admin.display(description='Грешка')
    def error_preview(self, obj):
        return Truncator(obj.error_message).chars(80) if obj.error_message else '—'

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ScheduleEntry)
class ScheduleEntryAdmin(ModelAdmin):
    change_list_template = 'admin/scheduleentry/change_list.html'
    list_display = ('class_name', 'lesson_number', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday')
    list_filter = ('class_name',)
    search_fields = ('class_name', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday')
    ordering = ('class_name', 'lesson_number')

    def get_urls(self):
        opts = self.model._meta
        custom_urls = [
            path(
                'import-csv/',
                self.admin_site.admin_view(self.import_csv_view),
                name=f'{opts.app_label}_{opts.model_name}_import_csv',
            ),
        ]
        return custom_urls + super().get_urls()

    def import_csv_view(self, request):
        if not self.has_change_permission(request):
            raise PermissionDenied

        if request.method == 'POST':
            form = ScheduleCsvImportForm(request.POST, request.FILES)
            if form.is_valid():
                entries = form.entries
                with transaction.atomic():
                    self._create_current_snapshot_if_missing(request)
                    previous_count = ScheduleEntry.objects.count()
                    ScheduleImport.objects.filter(is_current=True).update(is_current=False)
                    ScheduleImport.objects.create(
                        source_file=form.cleaned_data['csv_file'],
                        imported_by=request.user,
                        entry_count=len(entries),
                        is_current=True,
                    )
                    ScheduleEntry.objects.all().delete()
                    ScheduleEntry.objects.bulk_create(entries)
                self.message_user(
                    request,
                    f'Програмата е обновена: добавени са {len(entries)} реда и са заменени {previous_count} стари реда.',
                    messages.SUCCESS,
                )
                return redirect('admin:blog_scheduleentry_changelist')
        else:
            form = ScheduleCsvImportForm()

        context = {
            **self.admin_site.each_context(request),
            'opts': self.model._meta,
            'title': 'Импортиране на учебна програма от CSV',
            'form': form,
        }
        return TemplateResponse(request, 'admin/scheduleentry/import_csv.html', context)

    def _create_current_snapshot_if_missing(self, request):
        """Preserve the schedule that existed before history support was enabled."""
        if ScheduleImport.objects.filter(is_current=True).exists():
            return

        existing_entries = list(ScheduleEntry.objects.all())
        if not existing_entries:
            return

        csv_buffer = StringIO()
        writer = csv.writer(csv_buffer, delimiter=';')
        writer.writerow(['Клас', 'Час', 'Понеделник', 'Вторник', 'Сряда', 'Четвъртък', 'Петък'])
        for entry in existing_entries:
            writer.writerow([
                entry.class_name,
                entry.lesson_number,
                entry.monday,
                entry.tuesday,
                entry.wednesday,
                entry.thursday,
                entry.friday,
            ])

        snapshot = ScheduleImport(
            imported_by=request.user,
            entry_count=len(existing_entries),
            is_current=True,
        )
        snapshot.source_file.save(
            'schedule_before_history.csv',
            ContentFile(csv_buffer.getvalue().encode('utf-8-sig')),
            save=False,
        )
        snapshot.save()


@admin.register(ScheduleImport)
class ScheduleImportAdmin(ModelAdmin):
    list_display = ('__str__', 'imported_by', 'entry_count', 'is_current', 'restore_link')
    list_filter = ('is_current', 'imported_at')
    readonly_fields = ('source_file', 'imported_at', 'imported_by', 'entry_count', 'is_current')
    ordering = ('-imported_at',)

    def get_urls(self):
        opts = self.model._meta
        custom_urls = [
            path(
                '<int:pk>/restore/',
                self.admin_site.admin_view(self.restore_view),
                name=f'{opts.app_label}_{opts.model_name}_restore',
            ),
        ]
        return custom_urls + super().get_urls()

    @admin.display(description='Действие')
    def restore_link(self, obj):
        if obj.is_current:
            return 'Текуща версия'
        url = reverse('admin:blog_scheduleimport_restore', args=(obj.pk,))
        return format_html('<a class="button" href="{}">Върни тази версия</a>', url)

    def restore_view(self, request, pk):
        schedule_import = self.get_object(request, pk)
        if schedule_import is None:
            raise Http404
        if not self.has_change_permission(request, schedule_import):
            raise PermissionDenied

        if request.method == 'POST':
            with schedule_import.source_file.open('rb') as source_file:
                uploaded_file = SimpleUploadedFile(
                    schedule_import.source_file.name.rsplit('/', 1)[-1],
                    source_file.read(),
                    content_type='text/csv',
                )
            form = ScheduleCsvImportForm({}, {'csv_file': uploaded_file})
            if not form.is_valid():
                self.message_user(
                    request,
                    'Версията не може да бъде възстановена, защото CSV файлът е невалиден: '
                    + '; '.join(form.errors.get('csv_file', [])),
                    messages.ERROR,
                )
                return redirect('admin:blog_scheduleimport_changelist')

            with transaction.atomic():
                ScheduleImport.objects.filter(is_current=True).update(is_current=False)
                schedule_import.is_current = True
                schedule_import.save(update_fields=['is_current'])
                ScheduleEntry.objects.all().delete()
                ScheduleEntry.objects.bulk_create(form.entries)
            self.message_user(request, 'Старата версия на програмата е възстановена успешно.', messages.SUCCESS)
            return redirect('admin:blog_scheduleentry_changelist')

        context = {
            **self.admin_site.each_context(request),
            'opts': self.model._meta,
            'title': 'Възстановяване на учебна програма',
            'schedule_import': schedule_import,
        }
        return TemplateResponse(request, 'admin/scheduleimport/restore_confirm.html', context)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

# 2. Регистрираме Group наново, но с Unfold класа
@admin.register(Group)
class GroupAdmin(BaseGroupAdmin, ModelAdmin):
    list_display = ('role', 'permission_count', 'member_count')
    list_display_links = ('role',)
    search_fields = ('name',)
    filter_horizontal = ()
    actions_detail = ('reset_role',)
    fieldsets = (
        (None, {"fields": ("name", "standard_state")}),
        ("Какво може", {
            "description": "Отбележи какво да вижда, добавя, променя и изтрива тази роля. Подредбата е като в менюто.",
            "fields": ("permissions",),
            "classes": ["permissions-box"],
        }),
    )
    readonly_fields = ('standard_state',)

    def formfield_for_manytomany(self, db_field, request=None, **kwargs):
        if db_field.name == 'permissions':
            kwargs['widget'] = PermissionTableWidget
            return db_field.formfield(**{**kwargs, 'label': '', 'help_text': '', 'required': False})
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    @admin.display(description='Роля', ordering='name')
    def role(self, obj):
        known = ADMIN_ROLE_BY_NAME.get(obj.name)
        return format_html(
            '<span class="ux-person">{}<span><b>{}</b><small>{}</small></span></span>', tile('admin_panel_settings', obj.pk % 6), obj.name,
            known.description if known else 'Роля, направена от вас.',
        )

    @admin.display(description='Спрямо стандарта')
    def standard_state(self, obj):
        difference = role_difference(obj) if obj and obj.pk else None
        if difference is None:
            return 'Това е ваша роля и няма стандартни права.'
        missing, extra = difference
        if not missing and not extra:
            return 'Точно стандартните права.'
        parts = [f'липсват {len(missing)}' if missing else '', f'добавени са {len(extra)}' if extra else '']
        return f'Променена на ръка: {" и ".join(part for part in parts if part)}. „Върни стандартните права“ горе я връща.'

    @unfold_action(description='Върни стандартните права', icon='restart_alt', permissions=['reset_role'])
    def reset_role(self, request, object_id):
        group = get_object_or_404(Group, pk=object_id)
        role = ADMIN_ROLE_BY_NAME.get(group.name)
        if role is None:
            self.message_user(request, 'Тази роля е направена от вас и няма стандартни права.', messages.WARNING)
        elif request.method == 'POST':
            group.permissions.set([
                permission for permission in Permission.objects.select_related('content_type')
                if f'{permission.content_type.app_label}.{permission.codename}' in role.permissions
            ])
            self.log_change(request, group, 'Върнати стандартни права.')
            self.message_user(request, f'„{group.name}“ пак има стандартните права.', messages.SUCCESS)
        else:
            missing, extra = role_difference(group)
            names = {f'{item.content_type.app_label}.{item.codename}': str(item.name) for item in Permission.objects.select_related('content_type')}
            return TemplateResponse(request, 'admin/role_reset.html', {
                **self.admin_site.each_context(request), 'title': 'Стандартни права', 'content_title': f'Стандартни права: {group.name}',
                'group': group, 'missing': [names.get(name, name) for name in missing], 'extra': [names.get(name, name) for name in extra],
            })
        return redirect('admin:auth_group_change', object_id)

    def has_reset_role_permission(self, request, object_id=None):
        return self.has_change_permission(request)

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('permissions', 'user_set')

    @admin.display(description='Права')
    def permission_count(self, obj):
        return len(obj.permissions.all())

    @admin.display(description='Потребители')
    def member_count(self, obj):
        return len(obj.user_set.all())

    def has_add_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser


admin.site.unregister(User)


@admin.register(UserProfile)
class UserProfileAdmin(PersonColumnMixin, ModelAdmin):
    list_display = ('person', 'points', 'public_profile_enabled', 'email_verified', 'avatar_source')
    list_filter = (
        'public_profile_enabled', 'show_email_on_profile',
        'show_comments_on_profile', 'leaderboard_opt_in', 'email_verified', 'avatar_source',
        'avatar_updated_at',
    )
    search_fields = ('user__username', 'user__email')
    ordering = ('-gamification_points', 'user__username')
    readonly_fields = (
        'user',
        'avatar_preview',
        'avatar_source',
        'avatar_preset',
        'avatar_user_selected',
        'avatar_updated_at',
        'email_verified',
        'email_verified_at',
        'gamification_points',
        'leaderboard_opt_in',
    )
    exclude = ('avatar', 'admin_full_menu')
    actions = ('reset_selected_avatars', 'adjust_points', 'award_selected_badge')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('user')

    def get_readonly_fields(self, request, obj=None):
        fields = set(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser:
            fields.update(field.name for field in self.model._meta.fields)
        return tuple(fields)

    def get_search_fields(self, request):
        if not request.user.is_superuser:
            return ('user__username',)
        return super().get_search_fields(request)

    def _gamification_action_response(self, request, queryset, form, title, action, confirm):
        return TemplateResponse(
            request,
            'admin/gamification_action.html',
            {
                **self.admin_site.each_context(request),
                'form': form,
                'title': title,
                'content_title': title,
                'confirm': confirm,
                'queryset': queryset,
                'people': queryset.select_related('user')[:12],
                'action': action,
                'opts': self.model._meta,
                'selected_count': queryset.count(),
            },
        )

    @admin.action(
        description='Дай или отнеми точки с причина',
        permissions=('change',),
    )
    def adjust_points(self, request, queryset):
        if not self.has_change_permission(request):
            raise PermissionDenied
        if 'apply' in request.POST:
            form = PointAdjustmentForm(request.POST)
            if form.is_valid():
                changed = 0
                with transaction.atomic():
                    for profile in queryset.select_for_update().select_related('user'):
                        point_transaction, created = change_points(
                            user=profile.user,
                            points=form.cleaned_data['points'],
                            action='admin_adjustment',
                            description=form.cleaned_data['reason'],
                            source=PointTransaction.Source.ADMIN,
                            created_by=request.user,
                            evaluate_badges=False,
                        )
                        changed += int(created)
                self.message_user(
                    request,
                    f'Коригирани профили: {changed}.',
                    messages.SUCCESS,
                )
                return redirect(request.get_full_path())
        else:
            form = PointAdjustmentForm()
        return self._gamification_action_response(
            request, queryset, form, 'Корекция на точки', 'adjust_points', 'Промени точките',
        )

    @admin.action(
        description='Дай значка на избраните потребители',
        permissions=('change',),
    )
    def award_selected_badge(self, request, queryset):
        if not self.has_change_permission(request):
            raise PermissionDenied
        if 'apply' in request.POST:
            form = BadgeAwardForm(request.POST)
            if form.is_valid():
                awarded = 0
                for profile in queryset.select_related('user'):
                    _, created = award_badge(
                        profile.user,
                        form.cleaned_data['badge'],
                        awarded_by=request.user,
                        reason=form.cleaned_data['reason'],
                    )
                    awarded += int(created)
                self.message_user(
                    request,
                    f'Дадени нови значки: {awarded}.',
                    messages.SUCCESS,
                )
                return redirect(request.get_full_path())
        else:
            form = BadgeAwardForm()
        return self._gamification_action_response(
            request, queryset, form, 'Даване на значка', 'award_selected_badge', 'Дай значката',
        )

    @admin.display(description='Преглед')
    def avatar_preview(self, obj):
        return user_avatar(obj.user, 'is-huge')

    @admin.display(description='Точки', ordering='gamification_points')
    def points(self, obj):
        return format_html(
            '<span class="ux-stat"><span class="material-symbols-outlined" aria-hidden="true">star</span>{}</span>',
            obj.gamification_points,
        )

    @admin.action(
        description='Върни избраните профили към инициали',
        permissions=('change',),
    )
    def reset_selected_avatars(self, request, queryset):
        if not self.has_change_permission(request):
            raise PermissionDenied
        changed = 0
        with transaction.atomic():
            profiles = UserProfile.objects.select_for_update().filter(
                pk__in=queryset.values('pk')
            )
            for profile in profiles:
                reset_profile_avatar(profile, user_selected=True)
                self.log_change(
                    request,
                    profile,
                    'Профилната снимка е върната към инициали.',
                )
                changed += 1
        self.message_user(
            request,
            f'Нулирани профилни снимки: {changed}.',
            messages.SUCCESS,
        )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    list_display = ('person', 'email', 'assigned_roles', 'is_staff', 'last_seen', 'joined')
    filter_horizontal = ()
    readonly_fields = ('effective_access',)
    ordering = ('-last_login',)  # По подразбиране — последно логвалите се първи
    list_filter = ('is_staff', 'is_superuser', 'is_active', 'groups', 'last_login')
    search_fields = ('username', 'first_name', 'last_name', 'email', 'groups__name')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('userprofile').prefetch_related('groups')

    def get_list_display(self, request):
        if not request.user.is_superuser:
            return ('person', 'is_active', 'last_seen')
        return super().get_list_display(request)

    @admin.display(description='Потребител', ordering='username')
    def person(self, obj):
        return person(obj)

    @admin.display(description='Последен вход', ordering='last_login')
    def last_seen(self, obj):
        return ago(obj.last_login)

    @admin.display(description='Регистриран', ordering='date_joined')
    def joined(self, obj):
        return ago(obj.date_joined)

    def get_list_filter(self, request):
        if not request.user.is_superuser:
            return ('is_active', 'last_login')
        return super().get_list_filter(request)

    def get_search_fields(self, request):
        if not request.user.is_superuser:
            return ('username', 'first_name', 'last_name')
        return super().get_search_fields(request)

    def lookup_allowed(self, lookup, value, request=None):
        # ?email__startswith=… in the address would tell the hidden e-mails letter by letter.
        if request is not None and not request.user.is_superuser and lookup.split('__')[0] not in {'id', 'pk', 'is_active', 'last_login'}:
            return False
        return super().lookup_allowed(lookup, value, request)

    @admin.display(description='Роли')
    def assigned_roles(self, obj):
        names = [group.name for group in obj.groups.all()]
        if names:
            return format_html_join(' ', '{}', ((status_badge(name, 'info'),) for name in names))
        # A superuser needs no role: it can do everything anyway.
        if obj.is_superuser:
            return status_badge('Пълен достъп', 'ok')
        return status_badge('Достъп без роля', 'warn') if obj.is_staff else status_badge('Без роля', 'muted')

    # Editing an existing user (superusers only). Roles come from „Групи“;
    # the 295 single permissions are rarely needed, so they are folded away.
    change_fieldsets = (
        ('Вход', {'fields': ('username', 'password')}),
        ('Лична информация', {'fields': ('first_name', 'last_name', 'email')}),
        ('Роли', {
            'description': 'Ролята решава какво вижда човекът в менюто и какво може да прави. С избрана роля достъпът до админа се включва сам.',
            'fields': ('groups', 'effective_access'),
        }),
        ('Достъп', {
            'description': 'Без роля човек с достъп вижда само началото, ръководството и екипния чат. „Пълен достъп“ дава всичко, без роли.',
            'fields': ('is_staff', 'is_superuser', 'is_active'),
        }),
        ('Отделни права (рядко нужни)', {
            'classes': ('collapse',),
            'description': 'Обикновено е достатъчна роля от „Групи“. Добавяйте отделни права само по изключение.',
            'fields': ('user_permissions',),
        }),
        ('Дати', {'fields': ('last_login', 'date_joined')}),
    )

    def formfield_for_manytomany(self, db_field, request=None, **kwargs):
        widget = {'groups': RoleCardsWidget, 'user_permissions': PermissionTableWidget}.get(db_field.name)
        if widget:
            return db_field.formfield(**{**kwargs, 'widget': widget, 'help_text': '', 'required': False})
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    @admin.display(description='Какво вижда сега')
    def effective_access(self, obj):
        if obj is None or not obj.pk:
            return '—'
        if not obj.is_active or not obj.is_staff:
            return 'Нищо: няма достъп до админа.'
        if obj.is_superuser:
            return 'Всичко.'
        titles = [item['title'] for section in build_admin_navigation(SimpleNamespace(user=obj, GET={}, path='/admin/')) for item in section['items']]
        return ', '.join(titles)

    def save_related(self, request, form, formsets, change):
        """The role gives the access: with a role nobody stays outside because of a forgotten switch."""
        super().save_related(request, form, formsets, change)
        user = form.instance
        roles = user.groups.exists()
        if roles and not user.is_staff:
            user.is_staff = True
            user.save(update_fields=['is_staff'])
            self.message_user(request, f'{full_name(user)} вече има достъп до админа, защото има роля.', messages.INFO)
        elif user.is_staff and not roles and not user.is_superuser and not user.user_permissions.exists():
            self.message_user(
                request, f'{full_name(user)} няма роля и вижда само екипния чат и ръководството. Ако не трябва да влиза, махнете и достъпа.', messages.WARNING,
            )

    def get_fieldsets(self, request, obj=None):
        if not request.user.is_superuser and obj is not None:
            return (
                (None, {
                    'fields': (
                        'username', 'first_name', 'last_name', 'is_active',
                        'last_login', 'date_joined',
                    ),
                }),
            )
        if obj is not None:
            return self.change_fieldsets
        return super().get_fieldsets(request, obj)

    def has_add_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser


class PostImageInlineFormSet(BaseInlineFormSet):
    """Validate gallery-wide rules before any inline image is saved."""

    def clean(self):
        super().clean()
        if any(self.errors):
            return

        featured_count = 0
        known_hashes = {}
        for form in self.forms:
            cleaned_data = getattr(form, 'cleaned_data', {})
            if not cleaned_data or cleaned_data.get('DELETE'):
                continue

            if cleaned_data.get('is_featured'):
                featured_count += 1

            image = cleaned_data.get('image')
            if not image:
                continue
            digest = form.instance.file_hash
            if not digest or 'image' in form.changed_data:
                try:
                    digest = calculate_file_sha256(image)
                except (FileNotFoundError, OSError, ValueError):
                    continue
                image._post_image_sha256 = digest
                uploaded_file = getattr(image, 'file', None)
                if uploaded_file is not None:
                    uploaded_file._post_image_sha256 = digest
                form.instance.file_hash = digest
                if form.instance.pk and not form.changed_data:
                    form.instance._gallery_hash_needs_backfill = True

            duplicate_name = known_hashes.get(digest)
            if duplicate_name:
                raise ValidationError(
                    'Галерията съдържа дублирани снимки: '
                    f'„{duplicate_name}“ и „{image.name.rsplit("/", 1)[-1]}“.'
                )
            known_hashes[digest] = image.name.rsplit('/', 1)[-1]

        if featured_count > 1:
            raise ValidationError(
                'Изберете само една водеща снимка за галерията.'
            )

    def save(self, commit=True):
        instances = super().save(commit=commit)
        if commit:
            for form in self.initial_forms:
                instance = form.instance
                if getattr(instance, '_gallery_hash_needs_backfill', False):
                    PostImage.objects.filter(
                        pk=instance.pk,
                        file_hash__isnull=True,
                    ).update(file_hash=instance.file_hash)
        return instances


class PostImageInline(StackedInline):
    model = PostImage
    formset = PostImageInlineFormSet
    extra = 0
    fields = (
        'image_preview',
        'image',
        'title',
        'alt_text',
        'is_featured',
        'focus_x',
        'focus_y',
        'position',
    )
    readonly_fields = ('image_preview',)
    ordering_field = 'position'
    hide_ordering_field = True
    # Unfold keeps the drag handle in the header while the detailed fields stay
    # collapsed.  An inline with validation errors opens automatically.
    collapsible = True
    show_change_link = True
    # admin_ux.js shows the gallery only under the „Снимки и файлове“ tab.
    classes = ('ux-into-tab', 'ux-tab-снимки-и-файлове')
    verbose_name = 'Снимка в галерията'
    verbose_name_plural = (
        'Галерия — влачете дръжката, за да промените реда; натиснете заглавието за детайли'
    )

    @admin.display(description='Преглед на кадрирането')
    def image_preview(self, obj):
        if not obj or not obj.image:
            return 'Ще се появи след записване.'
        return format_html(
            '<img src="{}" alt="{}" loading="lazy" decoding="async" '
            'style="width:220px;height:150px;object-fit:cover;'
            'object-position:{}% {}%;border-radius:10px;" />',
            (obj.thumbnail_image or obj.image).url,
            obj.alt_text or obj.title or '',
            obj.focus_x,
            obj.focus_y,
        )

@admin.register(Posts)
class PostsAdmin(CardsListMixin, CopyMixin, PreviewLinkMixin, PostVideoUploadMixin, GroupedFieldsetsMixin, ModelAdmin):
    form = PostAdminForm
    # Tabs instead of one long page. The gallery list shows only with
    # „Снимки и файлове“ (admin_ux.js, see `classes` on PostImageInline).
    fieldset_groups = (
        ('Основно', {
            'classes': ('tab',),
            'description': 'Само тези полета са задължителни: заглавие, кратко въведение и текст.',
            'fields': ('title', 'hook', 'content', 'categories'),
        }),
        ('Снимки и файлове', {
            'classes': ('tab',),
            'description': 'Банерът се показва най-горе. Снимките от галерията, видеата и документите са по избор.',
            'fields': ('banner', 'gallery_images', 'gallery_details', 'post_videos', 'gallery_documents', 'delete_documents'),
        }),
        ('Публикуване', {
            'classes': ('tab',),
            'description': (
                'Без отметка „Публикувана“ статията се пази като чернова. '
                'Празна дата = излиза веднага; бъдеща дата = излиза тогава.'
            ),
            'fields': ('published', 'published_at', 'allowed', 'author', 'created_at'),
        }),
        ('ИИ резюме', {
            'classes': ('tab',),
            'description': 'Кратко резюме „Накратко“ над статията.',
            'fields': ('ai_summary_info', 'ai_summary'),
        }),
    )
    inlines = (PostImageInline,)
    readonly_fields_base = ('author', 'created_at', 'ai_summary_info')
    list_display = ('cover', 'title', 'writer', 'categories_display', 'publication_status', 'views_30_days', 'publish_date')
    list_display_links = ('title',)
    list_filter = (PostStatusFilter, 'published', 'allowed', 'categories', 'published_at', 'created_at')
    search_fields = ('title', 'content')
    exclude = ('author',)
    actions = ('regenerate_ai_summary',)

    actions_detail = ('make_copy', 'open_statistics')

    # ---------- „Бърза промяна“: title, date and categories right in the list ----------

    def get_list_display(self, request):
        @admin.display(description='Бърза промяна')
        def quick(obj):
            if not self.has_change_permission(request, obj):
                return ''
            return format_html(
                '<button type="button" class="pl-quick" data-quick="{}" aria-label="Бърза промяна: {}">'
                '<span class="material-symbols-outlined" aria-hidden="true">bolt</span>Бързо</button>',
                reverse('admin:blog_posts_quick', args=(obj.pk,)), obj.title,
            )

        columns = list(super().get_list_display(request))
        columns.insert(columns.index('title') + 1, quick)
        return columns

    def quick_view(self, request, pk):
        post = get_object_or_404(self.get_queryset(request), pk=pk)
        if not self.has_change_permission(request, post):
            raise PermissionDenied
        form = QuickPostForm(request.POST or None, instance=post)
        if request.method == 'POST' and form.is_valid():
            if form.has_changed():
                form.save()
                self.log_change(request, post, self.construct_change_message(request, form, []))
                self.message_user(request, f'„{post.title}“ е променена.', messages.SUCCESS)
            return HttpResponse(status=204)
        return TemplateResponse(request, 'admin/blog/posts/quick.html', {
            'form': form, 'post': post, 'version': post_version(pk),
        }, status=400 if form.errors else 200)

    @unfold_action(description='Анализ', icon='monitoring', permissions=['open_statistics'])
    def open_statistics(self, request, object_id):
        return redirect('admin:blog_pageview_post', object_id)

    def has_open_statistics_permission(self, request, object_id=None):
        return request.user.has_perm('blog.view_pageview')

    copy_note = 'Текстът и категориите са пренесени. Корицата, снимките и видеата се добавят наново.'

    def copied_values(self, source):
        ending = ' (копие)'
        return {
            'title': source.title[:Posts._meta.get_field('title').max_length - len(ending)] + ending,
            'hook': source.hook, 'content': source.content,
            'categories': list(source.categories.values_list('pk', flat=True)),
            'published': False,
        }

    # ---------- The bin: „Изтрий“ only moves a post there ----------

    delete_confirmation_template = 'admin/blog/posts/delete_confirmation.html'
    delete_selected_confirmation_template = 'admin/blog/posts/delete_selected_confirmation.html'

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path('bin/', view(self.bin_view), name='blog_posts_bin'),
            path('<int:pk>/quick/', view(self.quick_view), name='blog_posts_quick'),
            path('bin/<int:pk>/restore/', view(require_POST(self.bin_restore)), name='blog_posts_bin_restore'),
            path('bin/<int:pk>/delete/', view(require_POST(self.bin_delete)), name='blog_posts_bin_delete'),
        ] + super().get_urls()

    def cards_links(self, request):
        if not self.has_delete_permission(request):
            return []
        return [{
            'url': reverse('admin:blog_posts_bin'), 'icon': 'delete', 'label': 'Кошче', 'count': len(self._bin(request)) or None,
        }]

    def _bin(self, request):
        """The deleted posts that this person may put back, the newest first."""
        posts = Posts.with_deleted.filter(deleted_at__isnull=False).select_related('author', 'deleted_by').order_by('-deleted_at')
        return [post for post in posts if self.has_delete_permission(request, post)]

    def _from_bin(self, request, pk):
        for post in self._bin(request):
            if post.pk == pk:
                return post
        raise Http404

    def get_deleted_objects(self, objs, request):
        # Nothing is deleted yet, so there is no list of comments and pictures to warn about.
        return [str(obj) for obj in objs], {}, set(), []

    def delete_model(self, request, obj):
        obj.move_to_bin(request.user)

    def delete_queryset(self, request, queryset):
        for post in queryset:
            post.move_to_bin(request.user)
        self.message_user(request, f'Публикациите са в „Кошче“ и могат да се върнат до {Posts.BIN_DAYS} дни.', messages.INFO)

    def response_delete(self, request, obj_display, obj_id):
        if '_popup' in request.POST:
            return super().response_delete(request, obj_display, obj_id)
        self.message_user(request, format_html(
            '„{}“ е в <a href="{}">кошчето</a> и може да се върне до {} дни.',
            obj_display, reverse('admin:blog_posts_bin'), Posts.BIN_DAYS,
        ), messages.SUCCESS)
        return redirect('admin:blog_posts_changelist')

    def bin_view(self, request):
        if not self.has_delete_permission(request):
            raise PermissionDenied
        posts = self._bin(request)
        now = timezone.now()
        for post in posts:
            post.days_left = max(0, Posts.BIN_DAYS - (now - post.deleted_at).days)
        request.current_app = self.admin_site.name
        return TemplateResponse(request, 'admin/blog/posts/bin.html', {
            **self.admin_site.each_context(request),
            'title': 'Кошче', 'content_title': 'Кошче', 'posts': posts, 'days': Posts.BIN_DAYS,
        })

    def bin_restore(self, request, pk):
        post = self._from_bin(request, pk)
        post.restore_from_bin()
        self.log_change(request, post, 'Върната от кошчето.')
        state = 'отново е на сайта' if post.published and post.allowed else 'отново е в списъка'
        self.message_user(request, format_html(
            '„{}“ {}. <a href="{}">Отвори я</a>', post.title, state, reverse('admin:blog_posts_change', args=(post.pk,)),
        ), messages.SUCCESS)
        return redirect('admin:blog_posts_bin')

    def bin_delete(self, request, pk):
        if not request.user.is_superuser:
            raise PermissionDenied
        post = self._from_bin(request, pk)
        title = post.title
        post.delete()
        self.message_user(request, f'„{title}“ е изтрита завинаги.', messages.SUCCESS)
        return redirect('admin:blog_posts_bin')

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        # A short list of checkboxes (at most 3 can be chosen) instead of the
        # two-box picker, which was wider than the screen.
        if db_field.name == 'categories':
            kwargs['widget'] = UnfoldAdminCheckboxSelectMultipleWidget()
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    @admin.display(description='Състояние на резюмето')
    def ai_summary_info(self, obj):
        if not obj or not obj.pk:
            return 'Резюмето се прави автоматично след публикуване.'
        if obj.ai_summary_manual:
            return 'Редактирано ръчно — ИИ няма да го презаписва.'
        if not obj.ai_summary:
            return 'Още няма резюме. Ще се появи до няколко минути след публикуване.'
        updated = timezone.localtime(obj.ai_summary_updated_at).strftime('%d.%m.%Y %H:%M') if obj.ai_summary_updated_at else '—'
        if obj.ai_summary_source_hash != obj.ai_summary_source_digest():
            return f'Направено от ИИ на {updated}. Статията е променена — ще се обнови автоматично.'
        return f'Направено от ИИ на {updated}.'

    @admin.action(
        description='Генерирай ИИ резюме наново',
        permissions=['change'],
    )
    def regenerate_ai_summary(self, request, queryset):
        from .ai import config
        from .ai.client import AIError
        from .ai.summaries import generate_summary

        if not config.ai_feature_enabled(config.SUMMARIES):
            self.message_user(
                request,
                'ИИ резюметата са изключени (копче в „Настройки на сайта“ или липсващи ключове).',
                messages.WARNING,
            )
            return
        done = failed = 0
        for post in queryset:
            if not self.has_change_permission(request, post):
                continue
            try:
                generate_summary(post)
                done += 1
            except AIError as exc:
                failed += 1
                self.message_user(request, f'„{post.title}“: {exc}', messages.ERROR)
        if done:
            self.message_user(request, f'Готови резюмета: {done}.', messages.SUCCESS)

    @admin.display(description='Автор', ordering='author__username')
    def writer(self, obj):
        if obj.author is None:
            return '—'
        return format_html('<span class="ux-byline">{}{}</span>', user_avatar(obj.author), full_name(obj.author))

    @admin.display(description='Корица')
    def cover(self, obj):
        if not obj.banner:
            return format_html('<span class="pl-no-cover">{}</span>', 'Без корица')
        # Some covers are several MB, so only those on the screen are loaded.
        return format_html('<img src="{}" alt="" loading="lazy" decoding="async">', obj.banner.url)

    @admin.display(description='Дата', ordering='published_at')
    def publish_date(self, obj):
        if obj.published_at is None:
            return format_html('<span class="pl-no-date">{}</span>', '—')
        return f'{timezone.localtime(obj.published_at):%d.%m.%Y %H:%M}'

    @admin.display(description='Статус', ordering='published_at')
    def publication_status(self, obj):
        if not obj.published:
            return status_badge('Чернова', 'muted')
        if not obj.allowed:
            return status_badge('Чака одобрение', 'warn')
        if obj.published_at and obj.published_at > timezone.now():
            local = timezone.localtime(obj.published_at)
            when = format_html(' <span class="pl-when">за {}</span>', f'{local:%d.%m.%Y %H:%M}')
            return status_badge(format_html('Планирана{}', when), 'info')
        return status_badge('Публикувана', 'ok')

    @admin.display(description='Прегледи (30 дни)', ordering='views_30')
    def views_30_days(self, obj):
        return getattr(obj, 'views_30', '—')

    @admin.display(description='Категории')
    def categories_display(self, obj):
        return ', '.join(c.full_name for c in obj.categories.all()) or '—'

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)
        form.request_user = request.user
        return form

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "content":
            kwargs["widget"] = TextEditorWidget(attrs={"rows": 25})
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "hook" and formfield is not None:
            # Up to 100 characters: three rows are enough and keep the form short.
            formfield.widget.attrs["rows"] = 3
        return formfield

    # V V V КОРЕКЦИЯ НА READONLY_FIELDS V V V
    def get_readonly_fields(self, request, obj=None):
        user = request.user
        base_fields = list(self.readonly_fields_base)
        if not user.has_perm('blog.can_allow_posts'):
            base_fields.append('allowed')
        return tuple(base_fields)

    def _ask_again_for_approval(self, request, obj):
        """What was approved is what is on the site: a change by somebody who may not approve waits for approval."""
        if not obj.allowed or request.user.has_perm('blog.can_allow_posts'):
            return False
        obj.allowed = False
        self.message_user(
            request,
            'Публикацията беше одобрена, но я променихте. Скрита е от сайта, докато редактор я одобри отново.',
            messages.WARNING,
        )
        return True

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # The photos and their descriptions are in forms of their own.
        if change and any(formset.has_changed() for formset in formsets) and self._ask_again_for_approval(request, form.instance):
            form.instance.save(update_fields=['allowed'])

    def save_model(self, request, obj, form, change):
        documents_to_delete = form.cleaned_data.get('delete_documents') or []
        if documents_to_delete and not request.user.has_perm('blog.delete_postdocument'):
            raise PermissionDenied

        is_new_post = obj.pk is None
        pending_banner = obj.banner if is_new_post and obj.banner else None

        # ImageField calculates upload_to before an AutoField primary key is
        # assigned.  Save a new post without the banner first, then commit the
        # banner below so it always lands in posts/<post id>/banner/.
        if pending_banner is not None:
            obj.banner = None

        if is_new_post:
            obj.author = request.user
        if 'ai_summary' in (getattr(form, 'changed_data', None) or ()):
            # A summary typed by a person wins over the AI. Clearing the field
            # hands it back to the AI, which writes a new one on the next run.
            obj.ai_summary = (obj.ai_summary or '').strip()
            obj.ai_summary_manual = bool(obj.ai_summary)
            obj.ai_summary_updated_at = timezone.now()
            if not obj.ai_summary:
                obj.ai_summary_source_hash = ''
        if change and getattr(form, 'changed_data', None):
            self._ask_again_for_approval(request, obj)
        # An article that waited for approval comes out with the day on which people can read it, not with the
        # day on which it was started.
        if obj.published and obj.allowed and not obj.published_at and not Posts.objects.filter(pk=obj.pk, published=True, allowed=True).exists():
            obj.published_at = timezone.now()
        super().save_model(request, obj, form, change)

        if pending_banner is not None:
            obj.banner = pending_banner
            obj.save(update_fields=('banner',))

        # Use the form's cleaned values so image/content and size validation
        # cannot be bypassed by reading request.FILES directly.
        images = form.cleaned_data.get('gallery_images') or []
        if not isinstance(images, (list, tuple)):
            images = [images]
        last_position = obj.images.aggregate(
            max_position=models.Max('position')
        )['max_position']
        next_position = 0 if last_position is None else last_position + 1
        has_featured_image = obj.images.filter(is_featured=True).exists()
        details = form.cleaned_data.get('gallery_details') or []
        created_images = []
        try:
            with transaction.atomic():
                for offset, image in enumerate(images):
                    chosen = dict(details[offset]) if offset < len(details) else {
                        'is_featured': not has_featured_image and offset == 0,
                    }
                    if chosen.get('position') is None:
                        chosen['position'] = next_position + offset
                    created_images.append(PostImage.objects.create(
                        post=obj,
                        image=image,
                        file_hash=getattr(image, '_post_image_sha256', None),
                        **chosen,
                    ))
        except Exception:
            # The admin wraps DB work in a transaction, but a rolled-back
            # multipart upload otherwise leaves successful earlier files.
            for created in created_images:
                for field in (created.image, created.display_image, created.thumbnail_image):
                    if field:
                        field.storage.delete(field.name)
            raise

        # Handle multiple document uploads
        documents = form.cleaned_data.get('gallery_documents') or []
        if not isinstance(documents, (list, tuple)):
            documents = [documents]
        for document in documents:
            PostDocument.objects.create(post=obj, file=document)

        # Handle document deletion
        if documents_to_delete:
            PostDocument.objects.filter(pk__in=documents_to_delete, post=obj).delete()

        save_video_field(form.cleaned_data.get('post_videos'), post=obj, user=request.user)

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        from .ai import config

        general = Category.objects.filter(short_name=GENERAL_CATEGORY_SLUG).values_list('pk', flat=True).first()
        post = self.get_queryset(request).filter(pk=object_id).first() if str(object_id).isdigit() else None
        return super().changeform_view(request, object_id, form_url, {
            'ai_writes_summary': config.ai_feature_enabled(config.SUMMARIES),
            'preview_post': self._preview_post(request, post),
            'general_category': general or '',
            'post_version': post_version(object_id) if str(object_id).isdigit() else '',
            **(extra_context or {}),
        })

    @staticmethod
    def _preview_post(request, post):
        """The post as the site gets it; the preview puts over it what is being written."""
        from .serializer import PostSerializer

        data = PostSerializer(post, context={'request': request}).data if post else {
            'id': 0, 'author': request.user.pk, 'author_username': request.user.get_username(), 'author_avatar_url': None, 'author_site_role': None,
            'author_equipped_rewards': [], 'category_name': None, 'created_at': timezone.now(), 'published_at': None, 'published': False, 'allowed': False,
            'images': [], 'gallery': [], 'documents': [], 'videos': [], 'views_this_month': 0, 'ai_summary': '',
        }
        return json.loads(JSONRenderer().render(data))

    @staticmethod
    def _saved(request, response):
        """Tell the browser which kept text (post_drafts.js) is saved now and can be forgotten."""
        token = request.POST.get('draft_token', '')
        if re.fullmatch(r'[\w-]{1,64}', token, re.ASCII):
            response.set_cookie('saved_draft', token, max_age=86400, path=reverse('admin:index'), samesite='Lax')
        return response

    def response_add(self, request, obj, post_url_continue=None):
        return self._saved(request, super().response_add(request, obj, post_url_continue))

    def response_change(self, request, obj):
        return self._saved(request, super().response_change(request, obj))


    # V V V КОРЕКЦИЯ НА GET_QUERYSET V V V
    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related('author__userprofile').prefetch_related('categories').annotate(
            views_30=models.Count(
                'page_views',
                filter=models.Q(page_views__created_at__gte=timezone.now() - timedelta(days=30)),
            ),
        )
        return visible_posts(request.user, qs)

    def has_change_permission(self, request, obj=None):
        if not super().has_change_permission(request, obj):
            return False
        if obj is None or request.user.is_superuser or obj.author_id == request.user.pk:
            return True
        return request.user.has_perm('blog.can_edit_users_post')

    def has_delete_permission(self, request, obj=None):
        if not super().has_delete_permission(request, obj):
            return False
        if obj is None or request.user.is_superuser or obj.author_id == request.user.pk:
            return True
        return request.user.has_perm('blog.can_edit_users_post')

class AICheckListFilter(admin.SimpleListFilter):
    title = 'ИИ проверка'
    parameter_name = 'ai_check'

    def lookups(self, request, model_admin):
        return (
            ('flagged', '⚠️ Маркирани от ИИ'),
            ('ok', '✓ Изглеждат наред'),
            ('unchecked', 'Непроверени'),
        )

    def queryset(self, request, queryset):
        if self.value() == 'flagged':
            return queryset.filter(ai_checks__verdict=AIContentCheck.VERDICT_FLAGGED)
        if self.value() == 'ok':
            return queryset.filter(ai_checks__verdict=AIContentCheck.VERDICT_OK)
        if self.value() == 'unchecked':
            return queryset.exclude(
                ai_checks__verdict__in=(AIContentCheck.VERDICT_OK, AIContentCheck.VERDICT_FLAGGED)
            )
        return queryset


class AICheckAdminMixin:
    """Adds the „ИИ“ column. The check only helps; moderators still decide."""

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('ai_checks')

    @admin.display(description='ИИ')
    def ai_check_display(self, obj):
        check = next(iter(obj.ai_checks.all()), None)
        if check is None:
            return format_html('<span title="{}">…</span>', 'Още не е проверено')
        if check.verdict == AIContentCheck.VERDICT_FLAGGED:
            return format_html(
                '<span title="{}" style="color:#b45309;font-weight:600">⚠️ {}</span>',
                check.reason or 'Без обяснение',
                check.get_category_display() or 'Възможно неподходящо',
            )
        if check.verdict == AIContentCheck.VERDICT_OK:
            return format_html('<span title="{}">✓</span>', check.reason or 'Изглежда наред')
        return format_html('<span title="{}">—</span>', 'Проверката не успя')


@admin.register(Category)
class CategoryAdmin(ModelAdmin):
    list_display = ('full_name', 'short_name')
    search_fields = ('full_name',)

@admin.register(Comments)
class CommentsAdmin(AICheckAdminMixin, ModelAdmin):
    readonly_fields = ('user', 'content', 'created_at', 'post', 'parent')
    list_display = ('comment', 'review_button', 'ai_check_display')
    list_select_related = ('user__userprofile', 'post')
    list_filter = (AICheckListFilter, 'created_at')
    search_fields = ('user__username', 'content')
    actions = ('mark_reviewed',)

    def get_urls(self):
        return [path(
            '<int:pk>/reviewed/', self.admin_site.admin_view(require_POST(self.mark_one_reviewed)),
            name='blog_comments_reviewed',
        )] + super().get_urls()

    @admin.display(description='Бързо решение')
    def review_button(self, obj):
        check = next(iter(obj.ai_checks.all()), None)
        if check is None or check.verdict != AIContentCheck.VERDICT_FLAGGED:
            return ''
        # Posts the list's own form, like the quick buttons of the songs.
        return format_html(
            '<span class="ux-quick"><button type="submit" class="ux-quick-btn ux-quick-ok" formaction="{}" '
            'formmethod="post" formnovalidate>✓ Наред е</button></span>',
            reverse('admin:blog_comments_reviewed', args=(obj.pk,)),
        )

    def _mark_reviewed(self, request, comments):
        """A person has read them and they are fine: the AI mark and the reminders go away."""
        checks = AIContentCheck.objects.filter(
            content_type=ContentType.objects.get_for_model(Comments),
            object_id__in=[comment.pk for comment in comments],
            verdict=AIContentCheck.VERDICT_FLAGGED,
        )
        marked = set(checks.values_list('object_id', flat=True))
        name = request.user.get_full_name() or request.user.get_username()
        checks.update(verdict=AIContentCheck.VERDICT_OK, category='', reason=f'Прегледан от {name}'[:300])
        for comment in comments:
            if comment.pk in marked:
                self.log_change(request, comment, 'Отбелязан като наред след маркиране от ИИ.')
        if marked:
            count = len(marked)
            self.message_user(
                request, 'Коментарът е отбелязан като наред.' if count == 1 else f'Отбелязани като наред: {count} коментара.',
                messages.SUCCESS,
            )
        else:
            self.message_user(request, 'ИИ не е маркирал тези коментари, затова няма какво да се отбележи.', messages.INFO)

    @admin.action(description='Отбележи като наред (махни знака от ИИ)', permissions=['change'])
    def mark_reviewed(self, request, queryset):
        self._mark_reviewed(request, list(queryset))

    def mark_one_reviewed(self, request, pk):
        if not self.has_change_permission(request):
            raise PermissionDenied
        self._mark_reviewed(request, [get_object_or_404(self.get_queryset(request), pk=pk)])
        return redirect('admin:blog_comments_changelist')

    def get_ordering(self, request):
        # Comments marked by the AI first, then the newest. An expression, not an
        # annotation: ModelAdmin.get_queryset orders before subclasses annotate.
        flagged = AIContentCheck.objects.filter(
            content_type=ContentType.objects.get_for_model(Comments),
            object_id=models.OuterRef('pk'),
            verdict=AIContentCheck.VERDICT_FLAGGED,
        )
        return (models.Exists(flagged).desc(), '-created_at')

    @admin.display(description='Коментар', ordering='created_at')
    def comment(self, obj):
        # As under a post: who, when, the text, and which post it is about.
        picture = user_avatar(obj.user, 'is-medium') if obj.user else avatar('Гост', size='is-medium')
        return format_html(
            '<span class="ux-comment">{}<span><span class="ux-comment-head"><b>{}</b> {}</span>'
            '<span class="ux-comment-text">{}</span><small>{}{}</small></span></span>',
            picture, full_name(obj.user) if obj.user else 'Гост', ago(obj.created_at), Truncator(obj.content).chars(280),
            'Отговор под ' if obj.parent_id else 'Под ', f'„{obj.post}“',
        )

    def has_add_permission(self, request):
        return False

class PollOptionFormSet(BaseInlineFormSet):
    """A poll is a quiz: without answers, or without a right one, nobody can take it."""

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        answers = [
            form.cleaned_data for form in self.forms
            if form.cleaned_data.get('text') and not form.cleaned_data.get('DELETE')
        ]
        if len(answers) < 2:
            raise ValidationError('Въведете поне два отговора. Анкета без отговори не може да се реши.')
        if not any(answer.get('is_correct') for answer in answers):
            raise ValidationError('Отбележете кой отговор е верният.')


class PollOptionInline(TabularInline):
    model = PollOption
    formset = PollOptionFormSet
    extra = 4
    max_num = 4
    verbose_name = "Отговор"
    verbose_name_plural = "Отговори (от 2 до 4, един от тях е верният)"
    fields = ('key', 'text', 'image', 'image_preview', 'is_correct')
    readonly_fields = ('key', 'image_preview')

    # The answers are a part of the question: who may edit it may edit them. With separate
    # rights a moderator saved a poll without seeing that it has no answers.
    def has_view_permission(self, request, obj=None):
        return request.user.has_perm('blog.view_pollquestion') or self.has_change_permission(request, obj)

    def has_add_permission(self, request, obj=None):
        return request.user.has_perm('blog.add_pollquestion') or self.has_change_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm('blog.change_pollquestion')

    has_delete_permission = has_change_permission

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        names = {'text': 'Отговор', 'is_correct': 'Това е верният отговор'}
        if db_field.name in names:  # the head of the table is not a name for the field
            field.widget.attrs['aria-label'] = names[db_field.name]
        return field

    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="max-width: 100px; max-height: 100px;" alt="" />',
                obj.image.url,
            )
        return "Няма"
    image_preview.short_description = "Преглед"

@admin.register(PollQuestion)
class PollQuestionAdmin(CopyMixin, GroupedFieldsetsMixin, ModelAdmin):
    fieldset_groups = (
        ('Въпрос', {
            'fields': ('title', 'subtitle', 'task_description', 'image', 'image_preview'),
        }),
        ('Кога се показва', {
            'description': (
                'По подразбиране анкетата е активна 7 дни от момента на създаване. '
                'Анкетите от „ИИ чернови“ получават датите сами (понеделник – неделя).'
            ),
            'fields': ('start_date', 'end_date'),
        }),
    )
    list_display = ('poll', 'state_display', 'answers_count', 'correct_rate')
    list_filter = (PollStatusFilter, 'start_date', 'end_date')
    search_fields = ('title', 'subtitle', 'task_description')
    inlines = [PollOptionInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            answer_total=models.Count('pollanswer', distinct=True),
            answer_correct=models.Count(
                'pollanswer',
                filter=models.Q(pollanswer__selected_option__is_correct=True),
                distinct=True,
            ),
        )

    @admin.display(description='Анкета', ordering='start_date')
    def poll(self, obj):
        return format_html(
            '<span class="ux-person">{}<span><b>{}</b><small>{} – {}</small></span></span>', tile('ballot', 2), obj.title,
            f'{timezone.localtime(obj.start_date):%d.%m}', f'{timezone.localtime(obj.end_date):%d.%m.%Y}',
        )

    @admin.display(description='Състояние')
    def state_display(self, obj):
        now = timezone.now()
        if obj.start_date > now:
            return status_badge('Предстои', 'info')
        if obj.end_date < now:
            return status_badge('Приключила', 'muted')
        return status_badge('Активна', 'ok')

    @admin.display(description='Отговори', ordering='answer_total')
    def answers_count(self, obj):
        return obj.answer_total

    @admin.display(description='Верни')
    def correct_rate(self, obj):
        if not obj.answer_total:
            return '—'
        rate = round(100 * obj.answer_correct / obj.answer_total)
        return format_html('<span class="ux-rate"><span><i style="width:{}%"></i></span>{}%</span>', rate, rate)

    fields = ('title', 'subtitle', 'task_description', 'image', 'image_preview', 'start_date', 'end_date')
    readonly_fields = ('image_preview',)

    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="max-width: 200px; max-height: 200px;" alt="" />',
                obj.image.url,
            )
        return "Няма изображение"
    image_preview.short_description = "Преглед на изображението"

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "task_description":
            # The site shows it as program code, exactly as it is typed.
            field.widget.attrs.update(rows=8, spellcheck="false", style="font-family: ui-monospace, Consolas, monospace")
        return field

    def save_formset(self, request, form, formset, change):
        # Populate deleted_objects/save_m2m without persisting partial changes.
        formset.save(commit=False)
        active_forms = [
            inline_form
            for inline_form in formset.forms
            if inline_form.cleaned_data
            and not inline_form.cleaned_data.get("DELETE")
            and (inline_form.instance.pk or inline_form.has_changed())
        ]
        letters = ("a", "b", "c", "d")

        if len(active_forms) > len(letters):
            raise ValidationError("Анкетата може да има най-много 4 опции.")

        with transaction.atomic():
            for deleted_object in formset.deleted_objects:
                deleted_object.delete()

            # Move persisted keys out of the a-d range first. This avoids a
            # transient unique(question, key) collision while gaps are closed.
            persisted_options = list(
                form.instance.options.order_by("key", "pk")
            )
            temporary_keys = ("W", "X", "Y", "Z")
            for index, option in enumerate(persisted_options):
                PollOption.objects.filter(pk=option.pk).update(
                    key=temporary_keys[index]
                )

            saved_options = []
            for index, inline_form in enumerate(active_forms):
                option = inline_form.save(commit=False)
                option.question = form.instance
                option.key = letters[index]
                option.save()
                saved_options.append(option)

            formset.save_m2m()

            # Preserve the previous behaviour: if several answers are marked,
            # the last visible one wins.
            correct_options = [
                option for option in saved_options if option.is_correct
            ]
            if len(correct_options) > 1:
                correct_option = correct_options[-1]
                form.instance.options.exclude(pk=correct_option.pk).update(
                    is_correct=False
                )

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        self._warn_about_other_polls(request, form.instance)

    copy_note = 'Датите са за първата седмица без анкета. Изображенията се добавят наново.'

    def copied_values(self, source):
        from .ai.polls import next_week_start, week_bounds, week_has_poll

        monday = next_week_start()
        while week_has_poll(monday):
            monday += timedelta(days=7)
        start, end = week_bounds(monday)
        return {
            'title': source.title, 'subtitle': source.subtitle, 'task_description': source.task_description,
            'start_date': start, 'end_date': end,
        }

    def get_formset_kwargs(self, request, obj, inline, prefix):
        kwargs = super().get_formset_kwargs(request, obj, inline, prefix)
        source = self.copy_source(request) if obj.pk is None else None
        if source:
            kwargs['initial'] = list(source.options.order_by('key').values('text', 'is_correct'))
        return kwargs

    def _warn_about_other_polls(self, request, poll):
        """The site shows one poll at a time: the one that started last."""
        now = timezone.now()
        if poll.end_date < now:
            return
        for other in PollQuestion.objects.filter(
            start_date__lt=poll.end_date, end_date__gt=max(poll.start_date, now),
        ).exclude(pk=poll.pk).order_by('start_date')[:3]:
            shown = poll if poll.start_date >= other.start_date else other
            self.message_user(request, (
                f'По същото време върви и анкетата „{other.title}“ '
                f'({timezone.localtime(other.start_date):%d.%m} – {timezone.localtime(other.end_date):%d.%m}). '
                f'Сайтът показва само по-късно започналата: „{shown.title}“. '
                'Ако не искате това, сменете датите.'
            ), messages.WARNING)

@admin.register(PollDraft)
class PollDraftAdmin(ModelAdmin):
    """AI quiz drafts: the admin edits one if needed and picks it for its week."""

    list_display = ('week_display', 'title_display', 'correct_answer_display', 'verification_display', 'status')
    list_filter = ('status', 'verification', 'week_start')
    search_fields = ('title', 'task_description')
    list_display_links = ('week_display', 'title_display')
    actions_submit_line = ('publish_this_draft',)
    fieldsets = (
        ('Състояние', {
            'fields': ('week_display', 'status', 'verification', 'verification_note', 'poll_link'),
        }),
        ('Въпрос', {
            'description': 'Можете да поправите текста, преди да изберете черновата.',
            'fields': ('title', 'task_description'),
        }),
        ('Отговори', {
            'fields': ('option_a', 'option_b', 'option_c', 'option_d', 'correct_key', 'explanation'),
        }),
        ('Технически данни', {
            'classes': ('collapse',),
            'fields': ('ai_model', 'created_at'),
        }),
    )
    editable_fields = ('title', 'task_description', 'option_a', 'option_b', 'option_c', 'option_d', 'correct_key')

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        always = ('week_display', 'status', 'verification', 'verification_note', 'poll_link', 'explanation', 'ai_model', 'created_at')
        if obj is None or obj.status == PollDraft.Status.PENDING:
            return always
        return always + self.editable_fields

    def get_actions_submit_line(self, request, object_id):
        draft = PollDraft.objects.filter(pk=object_id).only('status').first() if object_id else None
        if draft is None or draft.status != PollDraft.Status.PENDING:
            return []
        return super().get_actions_submit_line(request, object_id)

    def has_publish_draft_permission(self, request, object_id=None):
        # A method, not 'blog.add_pollquestion': Unfold's system check looks a
        # dotted permission up in the database, which breaks `manage.py check`
        # before the first migrate (CI, fresh servers).
        return request.user.has_perm('blog.add_pollquestion')

    @unfold_action(
        description='Запази и избери тази анкета',
        permissions=['publish_draft'],
        variant=ActionVariant.PRIMARY,
    )
    def publish_this_draft(self, request, obj):
        from .ai.polls import PollPublishError, publish_draft

        try:
            poll = publish_draft(obj)
        except (PollPublishError, ValidationError) as exc:
            message = exc.messages[0] if isinstance(exc, ValidationError) else str(exc)
            self.message_user(request, f'Анкетата не е пусната: {message}', messages.ERROR)
            return
        start = timezone.localtime(poll.start_date).strftime('%d.%m.%Y')
        self.message_user(
            request,
            f'Готово! „{poll.title}“ ще се показва от понеделник {start} до неделя. '
            'Другите чернови за тази седмица са отбелязани като неизбрани.',
            messages.SUCCESS,
        )

    @admin.display(description='Седмица', ordering='week_start')
    def week_display(self, obj):
        monday = obj.week_start
        sunday = monday + timedelta(days=6)
        return f"{monday:%d.%m} – {sunday:%d.%m.%Y}"

    @admin.display(description='Въпрос', ordering='title')
    def title_display(self, obj):
        if obj.status == PollDraft.Status.FAILED:
            return f'Неуспешен опит: {obj.verification_note or "ИИ не върна въпрос"}'
        return obj.title

    @admin.display(description='Верен отговор')
    def correct_answer_display(self, obj):
        if not obj.correct_key:
            return '—'
        return f"{obj.correct_key.upper()}) {getattr(obj, f'option_{obj.correct_key}')}"

    @admin.display(description='Втора проверка', ordering='verification')
    def verification_display(self, obj):
        if obj.status == PollDraft.Status.FAILED:
            return '—'
        return obj.get_verification_display()

    @admin.display(description='Анкета')
    def poll_link(self, obj):
        if not obj.poll_id:
            return 'Още не е избрана.'
        url = reverse('admin:blog_pollquestion_change', args=[obj.poll_id])
        return format_html('<a href="{}" class="text-primary-600 underline">Отвори анкетата</a>', url)


@admin.register(PollAnswer)
class PollAnswerAdmin(PersonColumnMixin, ModelAdmin):
    list_select_related = ('user__userprofile', 'question', 'selected_option')
    list_display = ('person', 'question', 'selected_option', 'created_at')
    list_filter = ('created_at', 'question')
    search_fields = ('user__username', 'question__title')
    readonly_fields = ('user', 'question', 'selected_option', 'created_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

@admin.register(BellSongSuggestion)
class BellSongSuggestionAdmin(PersonColumnMixin, QuickStatusMixin, PendingFirstMixin, AICheckAdminMixin, ModelAdmin):
    # Status can be changed straight from the list (quick buttons, or select + „Запис“); pending first.
    pending_date_field = 'submitted_at'
    list_display = ('song', 'quick_status_buttons', 'status', 'votes_count', 'person', 'ai_check_display')
    list_display_links = ('song',)
    list_select_related = ('user__userprofile',)
    list_editable = ('status',)
    list_filter = ('status', 'slot', AICheckListFilter)
    search_fields = ('title', 'link', 'user__username')
    readonly_fields = ('user', 'submitted_at', 'title', 'link', 'embedded_media_display', 'votes', 'slot', 'note',)
    
    # 1. Регистрираме двата екшъна
    actions = ['approve_selected', 'reject_selected', 'delete_by_date']

    
    @admin.action(
        description='Изтрий избраните записи по дата (преди...)',
        permissions=['delete'],
    )
    def delete_by_date(self, request, queryset):
        if not self.has_delete_permission(request):
            raise PermissionDenied

        if 'apply' in request.POST:
            form = DateSelectionForm(request.POST)
            if form.is_valid():
                date = form.cleaned_data['delete_before_date']
                selected_for_deletion = queryset.filter(
                    submitted_at__date__lt=date
                )
                selected_objects = list(selected_for_deletion)

                with transaction.atomic():
                    self.log_deletions(request, selected_for_deletion)
                    selected_for_deletion.delete()
                
                self.message_user(
                    request,
                    (
                        f'Успешно бяха изтрити {len(selected_objects)} от '
                        f'избраните записи преди дата {date}.'
                    ),
                    messages.SUCCESS
                )
                return redirect(request.get_full_path())
        else:
            form = DateSelectionForm()

        # Показваме междинна страница с формата
        # Използваме 'admin/forms/default.html' или персонализиран шаблон
        return TemplateResponse(
            request,
            "admin/delete_confirmation_by_date.html", # Трябва да създадеш този файл
            {
                'form': form,
                'title': "Избор на дата за изтриване",
                'opts': self.model._meta,
                'queryset': queryset,
                'action': 'delete_by_date',
                'selected_count': queryset.count(),
            }
        )

    # 2. Функция за масово одобряване
    @admin.action(
        description='Одобри избраните предложения',
        permissions=['change'],
    )
    def approve_selected(self, request, queryset):
        if not self.has_change_permission(request):
            raise PermissionDenied
        updated = 0
        with transaction.atomic():
            for suggestion in queryset.select_for_update():
                if suggestion.status != 'approved':
                    suggestion.status = 'approved'
                    suggestion.save(update_fields=('status',))
                    updated += 1
        self.message_user(request, f'Успешно одобрихте {updated} предложения за песни.')

    # 3. Функция за масово отхвърляне
    @admin.action(
        description='Отхвърли избраните предложения',
        permissions=['change'],
    )
    def reject_selected(self, request, queryset):
        if not self.has_change_permission(request):
            raise PermissionDenied
        updated = 0
        with transaction.atomic():
            for suggestion in queryset.select_for_update():
                if suggestion.status != 'rejected':
                    suggestion.status = 'rejected'
                    suggestion.save(update_fields=('status',))
                    updated += 1
        self.message_user(request, f'Успешно отхвърлихте {updated} предложения за песни.')

    fieldsets = (
        (None, {
            'fields': ('title', 'link', 'embedded_media_display', 'user', 'submitted_at')
        }),
        ('Настройки на предложението', {
            'fields': ('slot', 'note', 'status', 'votes')
        }),
    )

    YOUTUBE_LINK = re.compile(
        r'(?:https?://)?(?:www\.)?(?:m\.)?(?:youtube\.com|youtu\.be)/(?:watch\?v=|embed/|v/|)([a-zA-Z0-9_-]{11})(?:\S+)?'
    )

    @admin.display(description='Песен', ordering='submitted_at')
    def song(self, obj):
        video = self.YOUTUBE_LINK.search(obj.link or '')
        cover = format_html(
            '<img class="ux-song-cover" src="https://i.ytimg.com/vi/{}/mqdefault.jpg" alt="" loading="lazy" decoding="async">',
            video.group(1),
        ) if video else tile('music_note', 3)
        return format_html(
            '<span class="ux-person">{}<span><b>{}</b><small>{} · {}</small></span></span>',
            cover, obj.title, obj.get_slot_display(), ago(obj.submitted_at),
        )

    @admin.display(description='Гласове', ordering='votes')
    def votes_count(self, obj):
        return votes_count(obj.votes)

    def embedded_media_display(self, obj):
        if not obj.link:
            return "Няма линк"

        youtube_match = self.YOUTUBE_LINK.search(obj.link)
        spotify_match = re.search(r'(?:https?://)?(?:www\.)?(?:open\.spotify\.com)/(?:track|episode)/([a-zA-Z0-9]{22})(?:\S+)?', obj.link)

        if youtube_match:
            video_id = youtube_match.group(1)
            youtube_direct_url = f"https://www.youtube.com/watch?v={video_id}"
            return format_html(
                '<a href="{}" target="_blank" rel="noopener noreferrer">'
                'Гледай в YouTube: {}</a>',
                youtube_direct_url,
                obj.title,
            )
        elif spotify_match:
            track_id = spotify_match.group(1)
            return format_html(
                '<iframe src="https://open.spotify.com/embed/track/{}" '
                'width="300" height="152" frameborder="0" '
                'allowtransparency="true" allow="encrypted-media" '
                'loading="lazy" title="Spotify: {}"></iframe>',
                track_id,
                obj.title,
            )
        else:
            return format_html(
                '<a href="{}" target="_blank" rel="noopener noreferrer">{}</a> '
                '(Неподдържан формат)',
                obj.link,
                obj.link,
            )

    embedded_media_display.short_description = "Медия"

    def has_add_permission(self, request):
        return False

@admin.register(Notification)
class NotificationAdmin(ModelAdmin):
    list_display = (
        'text_line',
        'recipient_display',
        'enabled',
        'important',
        'expires_at',
        'created_at',
    )
    list_filter = ('enabled', 'important', 'audience', 'created_at', 'expires_at')
    search_fields = ('text', 'user__username')
    readonly_fields = ('created_at',)
    fields = (
        'text',
        'user',
        'audience',
        'action_url',
        'enabled',
        'important',
        'expires_at',
        'created_at',
    )

    def get_queryset(self, request):
        # This admin section is intentionally reserved for messages created by
        # an administrator. Automatic content, security, submission and game
        # events remain in the database but do not clutter "Official notices".
        return super().get_queryset(request).filter(category=GENERAL)

    def save_model(self, request, obj, form, change):
        obj.category = GENERAL
        super().save_model(request, obj, form, change)

    @admin.display(description='Текст на известието', ordering='text')
    def text_line(self, obj):
        return str(obj)

    @admin.display(description='Получател', ordering='user__username')
    def recipient_display(self, obj):
        if obj.user:
            return obj.user
        if obj.audience == Notification.Audience.AUTHENTICATED:
            return 'Регистрирани потребители'
        return 'Всички посетители'

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == 'text':
            kwargs['widget'] = TextEditorWidget(attrs={'rows': 3, 'data-text-editor': 'simple'})
        return super().formfield_for_dbfield(db_field, request, **kwargs)


@admin.register(GamificationNotification)
class GamificationNotificationAdmin(ModelAdmin):
    list_display = (
        'text_preview',
        'recipient_display',
        'event_display',
        'created_at',
    )
    list_filter = ('category', 'created_at')
    search_fields = ('text', 'user__username')
    readonly_fields = (
        'text',
        'user',
        'event_display',
        'action_url',
        'enabled',
        'created_at',
    )
    fields = (
        'text',
        'user',
        'event_display',
        'action_url',
        'enabled',
        'created_at',
    )
    actions = None

    CATEGORY_LABELS = {
        'gamification_points': 'Точки',
        'gamification_level': 'Ново ниво',
        'gamification_badge': 'Значка',
        'gamification_reward': 'Дигитална награда',
        'gamification_mission': 'Мисия',
    }

    def get_queryset(self, request):
        return super().get_queryset(request).filter(
            category__startswith='gamification_',
        ).select_related('user')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return (
            request.user.has_perm('blog.view_notification')
            or super().has_view_permission(request, obj)
        )

    @admin.display(description='Съобщение')
    def text_preview(self, obj):
        return Truncator(obj.text).chars(90)

    @admin.display(description='Получател', ordering='user__username')
    def recipient_display(self, obj):
        return obj.user or 'Всички потребители'

    @admin.display(description='Събитие', ordering='category')
    def event_display(self, obj):
        return self.CATEGORY_LABELS.get(obj.category, obj.category)


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(ModelAdmin):
    list_display = (
        'user',
        'general_enabled',
        'points_enabled',
        'badges_enabled',
        'missions_enabled',
        'posts_enabled',
        'events_enabled',
        'polls_enabled',
        'memes_enabled',
        'changelog_enabled',
        'updated_at',
    )
    list_filter = (
        'general_enabled',
        'points_enabled',
        'levels_enabled',
        'posts_enabled',
        'events_enabled',
        'polls_enabled',
        'memes_enabled',
        'changelog_enabled',
        'badges_enabled',
        'missions_enabled',
        'rewards_enabled',
    )
    search_fields = ('user__username', 'user__email')
    readonly_fields = ('updated_at',)


@admin.register(NotificationReadState)
class NotificationReadStateAdmin(ModelAdmin):
    list_display = ('user', 'notification', 'read_at', 'archived_at')
    list_filter = ('read_at', 'archived_at')
    search_fields = ('user__username', 'notification__text')
    readonly_fields = ('user', 'notification', 'read_at', 'archived_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PushSubscription)
class PushSubscriptionAdmin(ModelAdmin):
    list_display = ('owner_display', 'browser_display', 'active', 'general_enabled', 'posts_enabled', 'events_enabled', 'polls_enabled', 'memes_enabled', 'changelog_enabled', 'failure_count', 'last_success_at', 'updated_at')
    list_filter = ('active', 'general_enabled', 'posts_enabled', 'events_enabled', 'polls_enabled', 'memes_enabled', 'changelog_enabled', 'updated_at', 'last_success_at')
    search_fields = ('user__username', 'user__email', 'endpoint', 'user_agent')
    readonly_fields = (
        'user', 'endpoint', 'endpoint_hash', 'management_token_hash', 'p256dh', 'auth', 'user_agent', 'active',
        'general_enabled', 'posts_enabled', 'events_enabled', 'polls_enabled', 'memes_enabled', 'changelog_enabled',
        'failure_count', 'created_at', 'updated_at', 'last_success_at',
    )
    fields = readonly_fields

    @admin.display(description='Браузър')
    def browser_display(self, obj):
        return Truncator(obj.user_agent or 'Неизвестен браузър').chars(70)

    @admin.display(description='Собственик', ordering='user__username')
    def owner_display(self, obj):
        return obj.user or 'Анонимно устройство'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(PushDelivery)
class PushDeliveryAdmin(ModelAdmin):
    list_display = ('notification', 'subscription', 'status', 'attempts', 'last_attempt_at', 'sent_at', 'cancelled_at')
    list_filter = ('status', 'last_attempt_at', 'sent_at', 'cancelled_at')
    search_fields = ('notification__text', 'subscription__user__username', 'subscription__endpoint')
    readonly_fields = (
        'subscription', 'notification', 'status', 'attempts',
        'last_attempt_at', 'sent_at', 'cancelled_at', 'created_at',
    )
    fields = readonly_fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

@admin.register(PageView)
class PageViewAdmin(StatisticsAdminMixin, ModelAdmin):
    pass


@admin.register(ContactSubmission)
class ContactSubmissionAdmin(ModelAdmin):
    list_display = ('letter', 'reason_display', 'received')
    list_select_related = ('user__userprofile',)
    list_filter = ('reason', 'submitted_at')

    @admin.display(description='Причина', ordering='reason')
    def reason_display(self, obj):
        return status_badge(obj.reason, 'info')

    @admin.display(description='Съобщение', ordering='name')
    def letter(self, obj):
        picture = user_avatar(obj.user, 'is-medium') if obj.user else avatar(obj.name, tone=sum(map(ord, obj.name)), size='is-medium')
        return format_html(
            '<span class="ux-comment">{}<span><span class="ux-comment-head"><b>{}</b> {}</span>'
            '<span class="ux-comment-text">{}</span></span></span>',
            picture, obj.name, obj.email, Truncator(obj.message).chars(180),
        )

    @admin.display(description='Получено', ordering='submitted_at')
    def received(self, obj):
        return ago(obj.submitted_at)
    search_fields = ('name', 'email', 'message')
    readonly_fields = ('name', 'answer', 'message', 'submitted_at', 'user')
    fields = ('name', 'answer', 'reason', 'message', 'submitted_at', 'user')

    @admin.display(description='Имейл')
    def answer(self, obj):
        return format_html(
            '{} <a class="ux-mail" href="mailto:{}?subject={}">Отговори</a>',
            obj.email, quote(obj.email, safe='@'), quote('Отговор от ПГКНМА Блог'),
        )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

@admin.register(TermsOfService)
class TermsOfServiceAdmin(ModelAdmin):
    list_display = ('__str__', 'version', 'user')
    list_filter = ('date',)
    search_fields = ('user__username', 'content')

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "content":
            kwargs["widget"] = TextEditorWidget()
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        if not hasattr(obj, 'user') or not obj.user:
            obj.user = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description='Версия')
    def version(self, obj):
        """From the line „**Версия:** …“ at the top of the text."""
        found = re.search(r'\*\*Версия:\*\*\s*([^<\n]+)', obj.content)
        return found.group(1).strip() if found else None

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(PrivacyPolicy)
class PrivacyPolicyAdmin(ModelAdmin):
    list_display = ('__str__', 'version', 'user')
    list_filter = ('date',)
    search_fields = ('user__username', 'content')

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "content":
            kwargs["widget"] = TextEditorWidget()
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        if not hasattr(obj, 'user') or not obj.user:
            obj.user = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description='Версия')
    def version(self, obj):
        """From the line „**Версия:** …“ at the top of the text."""
        found = re.search(r'\*\*Версия:\*\*\s*([^<\n]+)', obj.content)
        return found.group(1).strip() if found else None

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(Event)
class EventAdmin(CopyMixin, GroupedFieldsetsMixin, ModelAdmin):
    list_display = ('event', 'time_display', 'category_display', 'published')
    list_filter = (EventTimeFilter, 'published', 'category', 'start_datetime')
    search_fields = ('title', 'description', 'location', 'attendees_text')
    readonly_fields = ('created_at',)
    copy_note = 'Датата е същата, но за следващата година. Проверете я и отбележете „Публикувано“.'

    def copied_values(self, source):
        def later(moment, years):
            moment = timezone.localtime(moment)
            try:
                return moment.replace(year=moment.year + years)
            except ValueError:  # 29 February
                return moment.replace(year=moment.year + years, day=28)

        years = 1
        while later(source.start_datetime, years) < timezone.now():
            years += 1
        return {
            **{name: getattr(source, name) for name in ('title', 'category', 'description', 'location', 'attendees_text')},
            'start_datetime': later(source.start_datetime, years),
            'end_datetime': later(source.end_datetime, years) if source.end_datetime else None,
            'published': False,
        }

    def get_ordering(self, request):
        # Upcoming events first (nearest at the top), then past ones (newest
        # first). Expressions, not annotations: see PendingFirstMixin.
        now = timezone.now()
        upcoming = models.Q(start_datetime__gte=now)
        past_last = models.Case(
            models.When(upcoming, then=models.Value(0)),
            default=models.Value(1),
            output_field=models.IntegerField(),
        )
        upcoming_start = models.Case(
            models.When(upcoming, then=models.F('start_datetime')),
            default=None,
            output_field=models.DateTimeField(),
        )
        return (past_last.asc(), upcoming_start.asc(nulls_last=True), models.F('start_datetime').desc())

    fieldset_groups = (
        ('Какво', {
            'fields': ('title', 'category', 'description'),
        }),
        ('Кога и къде', {
            'description': 'Крайният час е по избор.',
            'fields': ('start_datetime', 'end_datetime', 'location', 'attendees_text'),
        }),
        ('Показване', {
            'fields': ('published',),
        }),
        ('Информация', {
            'classes': ('collapse',),
            'fields': ('created_at',),
        }),
    )

    def _hide_automatic(self, request, events):
        """The holidays are added by the site itself, so a deleted one would be back in five minutes."""
        automatic = [event.pk for event in events if event.auto_key.startswith(('holiday:', 'observance:'))]
        if automatic:
            Event.objects.filter(pk__in=automatic).update(published=False)
            self.message_user(
                request,
                'Празниците и отбелязваните дни се добавят сами, затова не се трият, а се скриват от сайта. За да ги върнете, отбележете „Публикувано“.',
                messages.WARNING,
            )
        return automatic

    def delete_model(self, request, obj):
        if not self._hide_automatic(request, [obj]):
            super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        super().delete_queryset(request, queryset.exclude(pk__in=self._hide_automatic(request, list(queryset))))

    @admin.display(description='Събитие', ordering='title')
    def event(self, obj):
        start = timezone.localtime(obj.start_datetime)
        # The holidays start at 00:00: the hour says nothing there.
        when = f'{start:%d.%m.%Y}' + (f', {start:%H:%M}' if (start.hour, start.minute) != (0, 0) else '')
        return format_html(
            '<span class="ux-person">{}<span><b>{}</b><small>{} · {}</small></span></span>',
            date_tile(start), obj.title, when, obj.location,
        )

    @admin.display(description='Категория', ordering='category')
    def category_display(self, obj):
        return status_badge(obj.get_category_display(), 'muted')

    @admin.display(description='Кога', ordering='start_datetime')
    def time_display(self, obj):
        # Date and „след 2 дни“ in one column.
        now = timezone.now()
        end = obj.end_datetime or obj.start_datetime
        if obj.start_datetime > now:
            days = (timezone.localdate(obj.start_datetime) - timezone.localdate()).days
            label = 'Днес' if days == 0 else ('Утре' if days == 1 else f'След {days} дни')
            badge = status_badge(label, 'info')
        elif end >= now:
            badge = status_badge('Тече сега', 'ok')
        else:
            badge = status_badge('Мина', 'muted')
        return badge

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "description":
            kwargs["widget"] = TextEditorWidget(attrs={"rows": 10})
        return super().formfield_for_dbfield(db_field, request, **kwargs)

@admin.register(Changelog)
class ChangelogAdmin(ModelAdmin):
    list_display = ('__str__', 'is_active', 'created_at', 'updated_at')
    list_filter = ('is_active', 'updated_at')
    search_fields = ('content',)
    readonly_fields = ('created_at', 'updated_at')

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "content":
            kwargs["widget"] = TextEditorWidget(attrs={"rows": 15})
        return super().formfield_for_dbfield(db_field, request, **kwargs)

@admin.register(PostImage)
class PostImageAdmin(CardsListMixin, ModelAdmin):
    # The description is written right under the picture, for many pictures at once.
    list_display = ('cover', 'alt_text', 'post', 'title', 'is_featured')
    list_display_links = ('cover',)
    list_editable = ('alt_text',)
    list_filter = (AltTextFilter, 'is_featured', 'post')
    list_per_page = 48
    search_fields = ('title', 'alt_text', 'post__title')
    ordering = ('-post__created_at', '-post', 'position', 'pk')
    readonly_fields = ('post', 'image_preview', 'file_hash')
    fields = (
        'post',
        'image_preview',
        'image',
        'title',
        'alt_text',
        'is_featured',
        'focus_x',
        'focus_y',
        'position',
        'file_hash',
    )

    def cards_links(self, request):
        missing = self.get_queryset(request).filter(alt_text='').count()
        return [{'url': '?alt=missing', 'icon': 'edit_note', 'label': 'Без описание', 'count': missing}] if missing else []

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == 'alt_text':
            kwargs['widget'] = UnfoldAdminTextareaWidget(attrs={
                'rows': 2, 'placeholder': 'Какво се вижда на снимката?', 'aria-label': 'Описание на снимката',
            })
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    @admin.display(description='Снимка')
    def cover(self, obj):
        if not obj.image:
            return format_html('<span class="pl-no-cover">{}</span>', 'Няма файл')
        return format_html(
            '<img src="{}" alt="{}" loading="lazy" decoding="async" style="object-position:{}% {}%">',
            (obj.thumbnail_image or obj.image).url, f'Отвори снимка {obj.pk}', obj.focus_x, obj.focus_y,
        )

    @admin.display(description='Как се изрязва')
    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" alt="{}" loading="lazy" decoding="async" '
                'style="width:150px;height:110px;object-fit:cover;'
                'object-position:{}% {}%;border-radius:8px;" />',
                (obj.thumbnail_image or obj.image).url,
                obj.alt_text or obj.title or '',
                obj.focus_x,
                obj.focus_y,
            )
        return "Няма изображение"

    def has_add_permission(self, request):
        return False  # Images are created from the parent post form.

    def get_queryset(self, request):
        queryset = super().get_queryset(request).filter(post__deleted_at__isnull=True).select_related('post', 'post__author')
        if request.user.is_superuser or request.user.has_perm('blog.can_view_all_pnp_posts'):
            return queryset
        return queryset.filter(post__author=request.user)

    def get_list_filter(self, request):
        if request.user.is_superuser or request.user.has_perm('blog.can_view_all_pnp_posts'):
            return super().get_list_filter(request)
        return (AltTextFilter, 'is_featured')

@admin.register(PostDocument)
class PostDocumentAdmin(ModelAdmin):
    list_display = ('post', 'get_file_name')
    list_filter = ('post',)
    search_fields = ('file', 'post__title')
    readonly_fields = ('post', 'file')

    def get_file_name(self, obj):
        if obj.file:
            return obj.file.name.split('/')[-1]
        return "N/A"
    get_file_name.short_description = 'File Name'

    def has_add_permission(self, request):
        # Documents are added via the Post admin, not directly
        return False

    def get_queryset(self, request):
        queryset = super().get_queryset(request).filter(post__deleted_at__isnull=True).select_related('post', 'post__author')
        if request.user.is_superuser or request.user.has_perm('blog.can_view_all_pnp_posts'):
            return queryset
        return queryset.filter(post__author=request.user)

    def get_list_filter(self, request):
        if request.user.is_superuser or request.user.has_perm('blog.can_view_all_pnp_posts'):
            return super().get_list_filter(request)
        return ()

@admin.register(MemeOfWeek)
class MemeOfWeekAdmin(CardsListMixin, PersonColumnMixin, QuickStatusMixin, PendingFirstMixin, AICheckAdminMixin, ModelAdmin):
    # Status can be changed straight from the list (quick buttons, or select + „Запис“); pending first.
    list_display = (
        'cover', 'title', 'state', 'person', 'votes_count', 'quick_status_buttons', 'status', 'week_start', 'ai_check_display',
    )
    list_display_links = ('title',)
    list_select_related = ('user__userprofile',)
    STATE_LOOK = {'pending': 'warn', 'approved': 'ok', 'rejected': 'danger'}
    list_editable = ('status',)
    list_filter = ('status', 'week_start', 'created_at', AICheckListFilter)
    search_fields = ('title', 'user__username')
    readonly_fields = (
        'user', 'created_at', 'image_preview', 'votes', 'title', 'week_start',
    )
    exclude = ('voted_by', 'image')

    @admin.display(description='Меме')
    def cover(self, obj):
        if not obj.image:
            return format_html('<span class="pl-no-cover">{}</span>', 'Без снимка')
        return format_html(
            '<img src="{}" alt="" loading="lazy" decoding="async">', reverse('meme-image', kwargs={'pk': obj.pk}),
        )

    @admin.display(description='Състояние', ordering='status')
    def state(self, obj):
        return status_badge(obj.get_status_display(), self.STATE_LOOK.get(obj.status, 'muted'))

    @admin.display(description='Гласове', ordering='votes')
    def votes_count(self, obj):
        return votes_count(obj.votes)

    def image_preview(self, obj):
        if obj.pk and obj.image:
            return format_html(
                '<img src="{}" style="max-width: 150px; max-height: 150px;" alt="" />',
                reverse('meme-image', kwargs={'pk': obj.pk}),
            )
        return "Няма изображение"
    image_preview.short_description = "Изображение"

    def has_add_permission(self, request):
        return False  # Това ще забрани добавянето на нов мемета през админ панела


@admin.register(AssistantRule)
class AssistantRuleAdmin(ModelAdmin):
    """Ready answers of the AI assistant. They are checked before the AI is asked."""

    list_display = ('title', 'is_active', 'review_display', 'priority', 'hit_count', 'last_hit_at', 'updated_at')
    list_filter = ('is_active', 'review_status', 'origin')
    search_fields = ('title', 'phrases', 'answer')
    readonly_fields = (
        'hit_count', 'last_hit_at', 'origin', 'review_status', 'verified', 'ai_note',
        'auto_publish_at', 'source_questions_display',
    )
    actions = ('approve_rules', 'reject_rules')
    fieldsets = (
        (None, {
            'description': (
                'Асистентът първо проверява тези правила. Ако във въпроса има всички думи '
                'от някоя фраза, отговаря с текста отдолу — без ИИ и без да харчи лимит.'
            ),
            'fields': ('title', 'phrases', 'answer', 'link_title', 'link_url', 'priority', 'is_active'),
        }),
        ('ИИ чернова', {
            'description': (
                'Черновите от ИИ са написани по съдържанието на сайта. Запазването от човек '
                'ги одобрява — тогава етикетът на отговора става „Отговор от сайта“.'
            ),
            'fields': ('origin', 'review_status', 'verified', 'ai_note', 'auto_publish_at', 'source_questions_display'),
        }),
        ('Статистика', {'fields': ('hit_count', 'last_hit_at')}),
    )

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        if obj is None or obj.origin != AssistantRule.Origin.AI:
            return tuple(fieldset for fieldset in fieldsets if fieldset[0] != 'ИИ чернова')
        return fieldsets

    def save_model(self, request, obj, form, change):
        # A person saved an AI draft: that is the approval.
        if change and obj.origin == AssistantRule.Origin.AI and obj.review_status == AssistantRule.Review.PENDING:
            obj.review_status = AssistantRule.Review.APPROVED
            obj.auto_publish_at = None
            if 'is_active' not in (getattr(form, 'changed_data', None) or ()):
                obj.is_active = True
            self.message_user(
                request, 'Черновата е одобрена и асистентът вече отговаря с нея.' if obj.is_active else 'Черновата е одобрена, но е изключена.',
                messages.SUCCESS, fail_silently=True,
            )
            super().save_model(request, obj, form, change)
            obj.source_questions.update(status=AssistantUnansweredQuestion.STATUS_RESOLVED)
            return
        super().save_model(request, obj, form, change)

    @admin.display(description='Преглед', ordering='review_status')
    def review_display(self, obj):
        if obj.origin != AssistantRule.Origin.AI:
            return '—'
        if obj.review_status == AssistantRule.Review.PENDING:
            if obj.is_active:
                return 'ИИ, пуснато само — чака одобрение'
            if obj.verified and obj.auto_publish_at:
                return f'ИИ чернова — сама на {timezone.localtime(obj.auto_publish_at):%d.%m}'
            return 'ИИ чернова — непотвърдена, няма да се пусне сама'
        return obj.get_review_status_display()

    @admin.display(description='Въпроси, от които е черновата')
    def source_questions_display(self, obj):
        questions = list(obj.source_questions.values_list('question', 'times_asked')[:10])
        if not questions:
            return '—'
        return format_html_join(mark_safe('<br>'), '„{}“ ({} пъти)', questions)

    @admin.action(description='Одобри избраните ИИ чернови', permissions=['change'])
    def approve_rules(self, request, queryset):
        from .ai.rule_drafts import approve_rule

        rules = list(queryset.filter(origin=AssistantRule.Origin.AI).exclude(review_status=AssistantRule.Review.APPROVED))
        for rule in rules:
            approve_rule(rule)
        self.message_user(request, f'Одобрени и включени: {len(rules)}.', messages.SUCCESS)

    @admin.action(description='Отхвърли избраните ИИ чернови', permissions=['change'])
    def reject_rules(self, request, queryset):
        from .ai.rule_drafts import reject_rule

        rules = list(queryset.filter(origin=AssistantRule.Origin.AI).exclude(review_status=AssistantRule.Review.REJECTED))
        for rule in rules:
            reject_rule(rule)
        self.message_user(request, f'Отхвърлени и изключени: {len(rules)}.', messages.SUCCESS)


@admin.register(AssistantUnansweredQuestion)
class AssistantUnansweredQuestionAdmin(ModelAdmin):
    """Questions the assistant could not answer — without any user data."""

    list_display = ('question', 'times_asked', 'last_asked_at', 'status', 'create_rule_link')
    list_filter = ('status',)
    search_fields = ('question',)
    readonly_fields = ('question', 'times_asked', 'first_asked_at', 'last_asked_at', 'status', 'draft_rule', 'draft_checked_at')
    actions = ('mark_resolved',)

    def has_add_permission(self, request):
        return False

    @admin.display(description='Правило')
    def create_rule_link(self, obj):
        from urllib.parse import urlencode

        if obj.draft_rule_id:
            return format_html(
                '<a href="{}">ИИ чернова: {}</a>',
                reverse('admin:blog_assistantrule_change', args=[obj.draft_rule_id]),
                obj.draft_rule.get_review_status_display().lower(),
            )
        query = urlencode({'title': obj.question[:150], 'phrases': obj.question[:200]})
        return format_html('<a href="{}?{}">Създай правило</a>', reverse('admin:blog_assistantrule_add'), query)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('draft_rule')

    @admin.action(description='Маркирай като решени', permissions=['change'])
    def mark_resolved(self, request, queryset):
        updated = queryset.update(status=AssistantUnansweredQuestion.STATUS_RESOLVED)
        self.message_user(request, f'Маркирани като решени: {updated}.', messages.SUCCESS)


class SchoolCalendarPasteForm(forms.ModelForm):
    """„Add“ = paste the text of the MON page; the AI reads the dates as usual."""

    pasted_text = forms.CharField(
        label='Текст от страницата на МОН',
        widget=forms.Textarea(attrs={'rows': 14}),
        help_text=(
            'Отворете mon.bg/dyasno-menyu/vakantsii, маркирайте текста от „Ваканции и неучебни дни '
            'за учебната …“ до края на списъка, копирайте го и го поставете тук.'
        ),
    )

    class Meta:
        model = SchoolCalendarImport
        fields = ()

    def clean_pasted_text(self):
        from .ai.client import AIError
        from .ai.config import get_site_settings
        from .school_calendar import CalendarParseError, block_from_text, block_hash, read_calendar_text

        block = block_from_text(self.cleaned_data['pasted_text'])
        if not re.search(r'\d{2}\.\d{2}\.\d{4}', block):
            raise ValidationError('В текста няма дати. Копирайте списъка с ваканциите от страницата на МОН.')
        if SchoolCalendarImport.objects.filter(source_hash=block_hash(block)).exists():
            raise ValidationError('Този текст вече е внесен.')
        try:
            self.calendar_items, self.calendar_model = read_calendar_text(block, get_site_settings())
        except CalendarParseError as exc:
            raise ValidationError(f'ИИ не успя да прочете датите: {exc} Опитайте пак.')
        except AIError as exc:
            raise ValidationError(f'ИИ не е достъпен в момента: {exc}')
        self.calendar_block = block
        return block


class SchoolCalendarEventInline(TabularInline):
    model = Event
    fk_name = 'calendar_import'
    extra = 0
    can_delete = False
    show_change_link = True
    fields = ('title', 'start_datetime', 'end_datetime', 'attendees_text', 'published')
    readonly_fields = fields
    verbose_name = 'Дата'
    verbose_name_plural = 'Ваканции и неучебни дни (поправете ги от „Събития“)'

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(CalendarObservance)
class CalendarObservanceAdmin(ModelAdmin):
    """Days the calendar marks every year. Saving refreshes their upcoming events."""

    list_display = ('title', 'next_date', 'duration_days', 'category', 'is_active')
    list_filter = ('is_active', 'category', 'rule')
    search_fields = ('title', 'description')
    fieldsets = (
        (None, {
            'description': (
                'Тези дни се добавят сами в „Събития“ за тази и следващата година. Не са почивни '
                'и не пращат известия. След промяна предстоящите събития се обновяват.'
            ),
            'fields': ('title', 'description', 'category', 'is_active'),
        }),
        ('Кога е', {
            'fields': ('rule', 'month', 'day', 'weekday', 'nth', 'day_of_year', 'duration_days', 'move_off_weekend'),
        }),
    )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == 'description':
            kwargs['widget'] = TextEditorWidget(attrs={'rows': 6})
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    @admin.display(description='Следваща дата')
    def next_date(self, obj):
        today = timezone.localdate()
        for year in (today.year, today.year + 1):
            start = obj.date_in(year)
            if start and start + timedelta(days=max(1, obj.duration_days) - 1) >= today:
                return start.strftime('%d.%m.%Y')
        return '—'

    def save_model(self, request, obj, form, change):
        from .school_calendar import refresh_observance

        super().save_model(request, obj, form, change)
        refresh_observance(obj)

    def _drop_upcoming(self, observances):
        today = timezone.localdate()
        for observance in observances:
            Event.objects.filter(
                auto_key__startswith=f'observance:{observance.pk}:',
                end_datetime__gte=timezone.make_aware(datetime.combine(today, time.min)),
            ).delete()

    def delete_model(self, request, obj):
        self._drop_upcoming([obj])
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        self._drop_upcoming(list(queryset))
        super().delete_queryset(request, queryset)


@admin.register(SchoolCalendarImport)
class SchoolCalendarImportAdmin(ModelAdmin):
    """Vacations read from the MON page: approve, or they go live on their own."""

    list_display = ('school_year', 'order_reference', 'status', 'event_count', 'auto_publish_at', 'created_at')
    list_filter = ('status', 'school_year')
    inlines = (SchoolCalendarEventInline,)
    actions = ('publish_selected', 'reject_selected')
    actions_submit_line = ('publish_this_import', 'reject_this_import')
    readonly_fields = (
        'school_year', 'order_reference', 'source_link', 'status', 'verification_note',
        'auto_publish_at', 'published_at', 'ai_model', 'created_at', 'source_text',
    )
    fieldsets = (
        ('Състояние', {
            'description': (
                'Датите са извлечени от ИИ от страницата на МОН. Сайтът е проверил, че '
                'всяка дата е в текста на МОН. Сравнете ги с текста отдолу и одобрете.'
            ),
            'fields': ('school_year', 'order_reference', 'status', 'verification_note', 'auto_publish_at', 'published_at'),
        }),
        ('Текст от МОН', {
            'classes': ('collapse',),
            'fields': ('source_link', 'source_text', 'ai_model', 'created_at'),
        }),
    )

    def get_form(self, request, obj=None, **kwargs):
        if obj is None:
            kwargs['form'] = SchoolCalendarPasteForm
        return super().get_form(request, obj, **kwargs)

    def get_fieldsets(self, request, obj=None):
        if obj is None:
            return ((None, {
                'description': (
                    'Ако сайтът не може да прочете страницата на МОН сам, поставете текста тук. '
                    'ИИ ще извади датите, а сайтът ще провери всяка от тях спрямо текста.'
                ),
                'fields': ('pasted_text',),
            }),)
        return super().get_fieldsets(request, obj)

    def get_readonly_fields(self, request, obj=None):
        return () if obj is None else super().get_readonly_fields(request, obj)

    def get_inlines(self, request, obj):
        return () if obj is None else super().get_inlines(request, obj)

    def save_model(self, request, obj, form, change):
        if change:
            return super().save_model(request, obj, form, change)
        from .ai.config import get_site_settings
        from .school_calendar import import_calendar

        site_settings = get_site_settings()
        import_calendar(
            form.calendar_block,
            url=site_settings.school_calendar_source_url,
            items=form.calendar_items,
            model=form.calendar_model,
            site_settings=site_settings,
            calendar_import=obj,
        )

    def get_actions_submit_line(self, request, object_id):
        calendar_import = SchoolCalendarImport.objects.filter(pk=object_id).only('status').first() if object_id else None
        if calendar_import is None or calendar_import.status not in (
            SchoolCalendarImport.Status.PENDING, SchoolCalendarImport.Status.NEEDS_REVIEW,
        ):
            return []
        return super().get_actions_submit_line(request, object_id)

    def has_publish_calendar_permission(self, request, object_id=None):
        # A method, not a dotted permission: see PollDraftAdmin.has_publish_draft_permission.
        return request.user.has_perm('blog.change_event')

    @admin.display(description='Дати')
    def event_count(self, obj):
        return obj.events.count()

    @admin.display(description='Източник')
    def source_link(self, obj):
        return format_html('<a href="{0}" target="_blank" rel="noopener">{0}</a>', obj.source_url)

    def _publish(self, request, imports):
        from .school_calendar import publish_import

        done = 0
        for calendar_import in imports:
            if calendar_import.status in (SchoolCalendarImport.Status.PENDING, SchoolCalendarImport.Status.NEEDS_REVIEW):
                publish_import(calendar_import)
                done += 1
        self.message_user(request, f'Публикувани графици: {done}. Датите вече се виждат в „Събития“.', messages.SUCCESS)

    def _reject(self, request, imports):
        from .school_calendar import reject_import

        done = 0
        for calendar_import in imports:
            if calendar_import.status in (SchoolCalendarImport.Status.PENDING, SchoolCalendarImport.Status.NEEDS_REVIEW):
                reject_import(calendar_import)
                done += 1
        self.message_user(request, f'Отхвърлени графици: {done}. Датите им са изтрити.', messages.SUCCESS)

    @admin.action(description='Одобри и публикувай', permissions=['publish_calendar'])
    def publish_selected(self, request, queryset):
        self._publish(request, queryset)

    @admin.action(description='Отхвърли', permissions=['publish_calendar'])
    def reject_selected(self, request, queryset):
        self._reject(request, queryset)

    @unfold_action(description='Одобри и публикувай', permissions=['publish_calendar'], variant=ActionVariant.PRIMARY)
    def publish_this_import(self, request, obj):
        self._publish(request, [obj])

    @unfold_action(description='Отхвърли', permissions=['publish_calendar'])
    def reject_this_import(self, request, obj):
        self._reject(request, [obj])


@admin.register(MemeWeekResult)
class MemeWeekResultAdmin(ModelAdmin):
    """Closed meme weeks. Read-only: results are produced by the scheduler."""

    list_display = ('week_start', 'winner', 'winner_votes', 'meme_count', 'announced_at', 'points_awarded_at')
    list_filter = ('week_start',)
    search_fields = ('winner__title', 'winner__user__username')
    readonly_fields = ('week_start', 'winner', 'winner_votes', 'meme_count', 'finalized_at', 'announced_at', 'points_awarded_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(GamificationLevel)
class GamificationLevelAdmin(ModelAdmin):
    list_display = ('number', 'title', 'minimum_points', 'icon')
    ordering = ('minimum_points',)
    search_fields = ('title',)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Badge)
class BadgeAdmin(ModelAdmin):
    form = BadgeAdminForm
    list_display = ('badge', 'rarity_display', 'active', 'hidden', 'repeatable', 'points_reward')
    list_filter = ('active', 'hidden', 'repeatable', 'rarity')
    search_fields = ('title', 'slug', 'description')
    filter_horizontal = ('digital_rewards',)
    fieldsets = (
        ('Основна информация', {'fields': ('slug', 'title', 'description', 'icon', 'rarity')}),
        ('Автоматично отключване', {'fields': ('condition_type', 'condition_action', 'condition_target')}),
        ('Награди', {'fields': ('points_reward', 'digital_rewards')}),
        ('Достъпност и период', {'fields': ('active', 'hidden', 'repeatable', 'starts_at', 'ends_at')}),
    )

    RARITY_LOOK = {'common': ('muted', 0), 'rare': ('info', 1), 'epic': ('ok', 2), 'seasonal': ('warn', 4)}

    @admin.display(description='Значка', ordering='title')
    def badge(self, obj):
        return format_html(
            '<span class="ux-person">{}<span><b>{}</b><small>{}</small></span></span>',
            tile('award_star', self.RARITY_LOOK.get(obj.rarity, ('', 0))[1]), obj.title, Truncator(obj.description).chars(90),
        )

    @admin.display(description='Рядкост', ordering='rarity')
    def rarity_display(self, obj):
        return status_badge(obj.get_rarity_display(), self.RARITY_LOOK.get(obj.rarity, ('muted', 0))[0])

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        awarded = evaluate_badge_for_all_users(obj)
        if awarded:
            self.message_user(
                request,
                f'Значката беше дадена автоматично на {awarded} потребители.',
                messages.SUCCESS,
            )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(UserBadge)
class UserBadgeAdmin(PersonColumnMixin, ModelAdmin):
    list_select_related = ('user__userprofile', 'badge', 'awarded_by')
    list_display = ('person', 'badge', 'awarded_at', 'awarded_by', 'reason')
    list_filter = ('badge', 'awarded_at')
    search_fields = ('user__username', 'badge__title', 'reason')
    readonly_fields = (
        'user', 'badge', 'award_key', 'awarded_at', 'awarded_by', 'reason',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


def action_name(action):
    """„Валиден коментар“ for „comment“, also when its points were taken back."""
    known = action.removesuffix('_reversed')
    name = dict(GamificationPointRule.ACTION_CHOICES).get(known, known)
    return f'Върнати точки: {name}' if known != action else name


class ActionFilter(admin.SimpleListFilter):
    title = 'Действие'
    parameter_name = 'action'

    def lookups(self, request, model_admin):
        used = model_admin.model._default_manager.order_by('action').values_list('action', flat=True).distinct()
        return [(action, action_name(action)) for action in used]

    def queryset(self, request, queryset):
        return queryset.filter(action=self.value()) if self.value() else queryset


class ActionNameMixin:
    @admin.display(description='Действие', ordering='action')
    def action_name(self, obj):
        return action_name(obj.action)


@admin.register(PointTransaction)
class PointTransactionAdmin(ActionNameMixin, PersonColumnMixin, ModelAdmin):
    list_select_related = ('user__userprofile',)
    list_display = (
        'person', 'points', 'balance_after', 'action_name', 'source', 'created_at',
    )
    list_filter = ('source', ActionFilter, 'created_at')
    search_fields = ('user__username', 'description', 'idempotency_key')
    exclude = ('action',)
    readonly_fields = (
        'user', 'action_name', 'points', 'balance_after', 'description', 'source',
        'reference_type', 'reference_id', 'idempotency_key', 'created_by',
        'reversal_of', 'metadata', 'created_at',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(GamificationPointRule)
class GamificationPointRuleAdmin(ModelAdmin):
    list_display = ('action', 'points', 'daily_limit', 'active')
    list_editable = ('points', 'daily_limit', 'active')
    list_filter = ('active',)
    ordering = ('action',)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Mission)
class MissionAdmin(ModelAdmin):
    form = MissionAdminForm
    list_display = (
        'title', 'start_date', 'end_date', 'reward_points', 'active',
    )
    list_filter = ('active', 'start_date', 'end_date')
    search_fields = ('title', 'slug', 'description')

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(UserMissionProgress)
class UserMissionProgressAdmin(PersonColumnMixin, ModelAdmin):
    list_select_related = ('user__userprofile', 'mission')
    list_display = (
        'person', 'mission', 'completed_at', 'rewarded_at', 'updated_at',
    )
    list_filter = ('mission', 'completed_at', 'rewarded_at')
    search_fields = ('user__username', 'mission__title')
    fields = ('user', 'mission', 'goals', 'completed_at', 'rewarded_at', 'updated_at')
    readonly_fields = fields

    @admin.display(description='Прогрес')
    def goals(self, obj):
        return format_html_join('', '<p>{}: {} от {}</p>', [
            (goal.get('label') or action_name(goal.get('action', '')), (obj.progress or {}).get(goal.get('key', goal.get('action')), 0), goal.get('target', 1))
            for goal in obj.mission.requirements or []
        ]) or None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MissionActivity)
class MissionActivityAdmin(ActionNameMixin, PersonColumnMixin, ModelAdmin):
    list_select_related = ('user__userprofile', 'mission')
    list_display = ('person', 'mission', 'action_name', 'reference_id', 'created_at')
    list_filter = ('mission', ActionFilter, 'created_at')
    search_fields = ('user__username', 'reference_id')
    fields = ('user', 'mission', 'action_name', 'reference_id', 'created_at')
    readonly_fields = fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DigitalReward)
class DigitalRewardAdmin(ModelAdmin):
    form = DigitalRewardAdminForm
    list_display = ('title', 'kind', 'key', 'active')
    list_filter = ('kind', 'active')
    search_fields = ('title', 'key')
    fieldsets = (
        ('Основна информация', {'fields': ('key', 'title', 'kind', 'active')}),
        ('Визуален дизайн', {'fields': ('visual_color', 'secondary_color', 'effect_style', 'display_text', 'display_icon')}),
    )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(UserDigitalReward)
class UserDigitalRewardAdmin(PersonColumnMixin, ModelAdmin):
    form = UserDigitalRewardAdminForm
    list_select_related = ('user__userprofile', 'reward', 'source_badge')
    list_display = ('person', 'reward', 'unlocked_at', 'source_badge', 'selected')
    list_filter = ('reward__kind', 'selected', 'unlocked_at')
    search_fields = ('user__username', 'reward__title')
    readonly_fields = ('unlocked_at',)
    autocomplete_fields = ('user', 'reward', 'source_badge')

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            fields.extend(('user', 'reward', 'source_badge'))
        return tuple(fields)

    def save_model(self, request, obj, form, change):
        if obj.selected and obj.reward.kind != DigitalReward.Kind.USER_TITLE:
            UserDigitalReward.objects.filter(
                user=obj.user,
                reward__kind=obj.reward.kind,
            ).exclude(pk=obj.pk).update(selected=False)
        super().save_model(request, obj, form, change)

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(Cookie.ConsentRecord)
class ConsentRecordAdmin(ModelAdmin):
    list_display = ('user_display', 'ip_address', 'network_operator', 'network_asn_display', 'consent_status', 'timestamp', 'policy')
    list_filter = ('consent_status', 'policy_version')
    search_fields = ('ip_address', 'network_operator', 'user__username')
    fields = ('user', 'ip_address', 'network_operator', 'network_asn', 'consent_status', 'timestamp', 'policy')
    readonly_fields = fields

    @admin.display(description='Политика от', ordering='policy_version')
    def policy(self, obj):
        # The site sends the moment the policy was published; older records have „v1.0“.
        moment = parse_datetime(obj.policy_version)
        return f'{timezone.localtime(moment):%d.%m.%Y %H:%M}' if moment else obj.policy_version

    def has_add_permission(self, request):
        return False # Records are created via API, not admin

    def has_change_permission(self, request, obj=None):
        return False # Records should not be changeable

    def has_delete_permission(self, request, obj=None):
        return False

    def user_display(self, obj):
        return obj.user.username if obj.user else "Анонимен"
    user_display.short_description = "Потребител"

    def network_asn_display(self, obj):
        return f"AS{obj.network_asn}" if obj.network_asn else "—"
    network_asn_display.short_description = "ASN"

@admin.register(SiteSettings)
class SiteSettingsAdmin(AIModelChoiceMixin, ModelAdmin):
    change_form_template = 'admin/site_settings_change_form.html'
    list_display = ('__str__', 'maintenance_mode', 'enable_bell_suggestions', 'enable_weekly_poll', 'enable_meme_of_the_week', 'enable_user_registration', 'auto_verify_on_email_failure', 'enable_program_page', 'enable_ai')
    readonly_fields = ('ai_connection_status', 'ai_knowledge_status', 'school_calendar_status')
    # settings_sections.js shows one section at a time and searches in all of them.
    fieldsets = (
        ('Сайт', {
            'fields': (
                'maintenance_mode',
                'enable_bell_suggestions',
                'bell_rules',
                'enable_weekly_poll',
                'enable_meme_of_the_week',
                'enable_comments',
                'enable_user_registration',
                'auto_verify_on_email_failure',
                'enable_program_page',
                'enable_push_prompt',
                'enable_install_prompt',
            ),
        }),
        ('Лимити за посетителите', {
            'description': 'Пазят сайта от наводняване. Важат веднага.',
            'fields': ('memes_per_day', 'meme_max_mb', 'songs_per_day', 'comments_per_half_hour'),
        }),
        ('Изкуствен интелект (ИИ)', {
            'description': (
                'Общото копче спира всички ИИ функции наведнъж. Отделните '
                'копчета действат само когато общото е включено. Доставчиците, ключовете и '
                'моделите в менютата се добавят в „ИИ доставчици и модели“.'
            ),
            'fields': (
                'enable_ai',
                'enable_ai_summaries',
                'enable_ai_moderation',
                'enable_ai_editor',
                'ai_public_model',
                'ai_student_model',
                'ai_connection_status',
            ),
        }),
        ('ИИ асистент', {
            'fields': (
                'enable_ai_assistant',
                'ai_assistant_use_ai',
                'ai_assistant_mode',
                'ai_assistant_model',
                'ai_assistant_instructions',
                'ai_assistant_daily_limit',
                'enable_ai_rule_drafts',
                'ai_rule_drafts_per_day',
                'ai_knowledge_status',
            ),
        }),
        ('Видеа в публикациите', {
            'fields': (
                'video_max_mb',
                'video_max_minutes',
                'video_max_per_post',
                'video_max_height',
            ),
        }),
        ('ИИ чернови за седмичната анкета', {
            'description': (
                'Всеки четвъртък ИИ подготвя 3 викторини за следващата седмица '
                'и проверява верния отговор с втора заявка. Изберете една от '
                '„ИИ → Чернови за анкети“.'
            ),
            'fields': (
                'enable_ai_poll_drafts',
                'ai_poll_topic',
                'ai_poll_auto_publish',
            ),
        }),
        ('Календар: празници и ваканции', {
            'description': (
                'Официалните празници се изчисляват от сайта. Ваканциите се взимат от '
                'страницата на МОН веднъж дневно; ИИ извлича датите, а сайтът проверява, '
                'че всяка е в текста на МОН. Прегледайте ги в „Ваканции от МОН“.'
            ),
            'fields': (
                'enable_school_holidays',
                'enable_school_observances',
                'enable_ai_school_calendar',
                'school_calendar_source_url',
                'school_first_grade',
                'school_last_grade',
                'school_calendar_status',
            ),
        }),
        ('ИИ чернови: автоматично публикуване', {
            'description': (
                'Важи за ваканциите от МОН и за черновите на правила за асистента. '
                'Пуска се само чернова, минала проверката.'
            ),
            'fields': (
                'ai_drafts_auto_publish',
                'ai_drafts_auto_publish_days',
            ),
        }),
        ('Екипен чат: автоматични съобщения', {
            'description': (
                'Сайтът пише в екипния чат като „Сайтът (автоматично)“. '
                'Към съобщението е прикачен записът, но всеки го вижда само ако има достъп до него.'
            ),
            'fields': (
                'team_chat_notify_polls',
                'team_chat_notify_pending_digest',
                'team_chat_notify_weekly_stats',
                'team_chat_notify_site_alerts',
                'team_chat_notify_ai_flags',
                'team_chat_notify_contact',
                'team_chat_notify_ai_drafts',
            ),
        }),
    )

    # Shown in „ИИ → Настройки на ИИ“ (?part=ai) instead of here. It is one form with two doors.
    AI_SECTIONS = ('Изкуствен интелект (ИИ)', 'ИИ асистент', 'ИИ чернови за седмичната анкета', 'ИИ чернови: автоматично публикуване')

    # The menu of the sections: icon, colour, and what is inside. In the order of the fieldsets.
    SECTIONS = (
        ('toggle_on', 0, 'Какво работи в сайта: песни, анкета, мемета, регистрации'),
        ('speed', 4, 'Колко мемета, песни и коментари приема сайтът от един човек'),
        ('auto_awesome', 2, 'Общото копче и моделите'),
        ('forum', 1, 'Как отговаря чатът на сайта'),
        ('movie', 3, 'Колко големи и колко дълги може да са'),
        ('ballot', 4, 'Викторините, които ИИ подготвя всяка седмица'),
        ('calendar_month', 5, 'Празници, отбелязвани дни и ваканции от МОН'),
        ('schedule_send', 2, 'Кое се пуска само, без преглед'),
        ('campaign', 1, 'За какво сайтът пише на екипа'),
    )

    def sections_menu(self, is_ai):
        return [
            {'name': name, 'icon': icon, 'tone': tone, 'about': about}
            for (name, _), (icon, tone, about) in zip(self.fieldsets, self.SECTIONS, strict=True)
            if (name in self.AI_SECTIONS) == is_ai
        ]

    def response_change(self, request, obj):
        """Back to the same half of the settings."""
        super().response_change(request, obj)  # its messages
        return redirect(self._address(obj, request))

    @staticmethod
    def _address(obj, request):
        return reverse('admin:blog_sitesettings_change', args=(obj.pk,)) + ('?part=ai' if request.GET.get('part') == 'ai' else '')

    @admin.display(description='Последна проверка на МОН')
    def school_calendar_status(self, obj):
        latest = SchoolCalendarImport.objects.order_by('-created_at').first()
        checked = (
            timezone.localtime(obj.school_calendar_checked_at).strftime('%d.%m.%Y %H:%M')
            if obj.school_calendar_checked_at else 'още не е проверявано'
        )
        if latest is None:
            return f'{checked}. Още няма намерен график.'
        return f'{checked}. Последен график: {latest.school_year} — {latest.get_status_display()}.'

    @admin.display(description='Знания на асистента')
    def ai_knowledge_status(self, obj):
        from django.db.models import Count, Max, Q
        from .ai.client import EMBEDDING_MODEL

        stats = KnowledgeChunk.objects.aggregate(
            total=Count('pk'),
            embedded=Count('pk', filter=Q(embedding_model=EMBEDDING_MODEL)),
            pages=Count('pk', filter=Q(source_type='page')),
            updated=Max('updated_at'),
        )
        if not stats['total']:
            return 'Още няма индекс. Създава се автоматично от `run_ai_tasks` (на всеки 5 минути).'
        updated = timezone.localtime(stats['updated']).strftime('%d.%m.%Y %H:%M') if stats['updated'] else '—'
        return (
            f"{stats['total']} части ({stats['embedded']} със семантично търсене, "
            f"{stats['pages']} от раздел „Сайт“). Последна промяна: {updated}."
        )

    def get_urls(self):
        opts = self.model._meta
        custom_urls = [
            path(
                'cleanup/',
                self.admin_site.admin_view(self.cleanup_view),
                name=f'{opts.app_label}_{opts.model_name}_cleanup',
            ),
            path(
                '<path:object_id>/delete-memes/',
                self.admin_site.admin_view(self.delete_memes_view),
                name=f'{opts.app_label}_{opts.model_name}_delete_memes',
            ),
            path(
                '<path:object_id>/delete-suggestions/',
                self.admin_site.admin_view(self.delete_suggestions_view),
                name=f'{opts.app_label}_{opts.model_name}_delete_suggestions',
            ),
            path(
                '<path:object_id>/delete-polls/',
                self.admin_site.admin_view(self.delete_polls_view),
                name=f'{opts.app_label}_{opts.model_name}_delete_polls',
            ),
        ]
        return custom_urls + super().get_urls()

    def _has_related_delete_permission(self, request, model):
        model_admin = self.admin_site._registry.get(model)
        if model_admin is not None:
            return model_admin.has_delete_permission(request)
        opts = model._meta
        return request.user.has_perm(f'{opts.app_label}.delete_{opts.model_name}')

    def _get_change_object(self, request, object_id):
        obj = self.get_object(request, object_id)
        if obj is None:
            raise Http404
        if not self.has_change_permission(request, obj):
            raise PermissionDenied
        return obj

    def _delete_selected_view(
        self,
        request,
        object_id,
        *,
        form_class,
        prefix,
        model,
        object_label,
    ):
        if request.method != 'POST':
            return HttpResponseNotAllowed(['POST'])

        obj = self._get_change_object(request, object_id)
        if not self._has_related_delete_permission(request, model):
            raise PermissionDenied

        form = form_class(request.POST, prefix=prefix)
        if not form.is_valid():
            self.message_user(
                request,
                'Избраните записи не са валидни. Нищо не беше изтрито.',
                messages.ERROR,
            )
            return redirect(reverse('admin:blog_sitesettings_cleanup'))

        selected_objects = list(form.get_selected_queryset())
        if not selected_objects:
            self.message_user(
                request,
                'Не сте избрали записи за изтриване.',
                messages.WARNING,
            )
            return redirect(reverse('admin:blog_sitesettings_cleanup'))

        selected_ids = [
            selected_object.pk for selected_object in selected_objects
        ]
        with transaction.atomic():
            selected_queryset = model.objects.filter(pk__in=selected_ids)
            related_admin = self.admin_site._registry.get(model)
            if related_admin is not None:
                related_admin.log_deletions(request, selected_queryset)
            selected_queryset.delete()
        self.message_user(
            request,
            f'Изтрити са {len(selected_objects)} {object_label}.',
            messages.SUCCESS,
        )
        return redirect(reverse('admin:blog_sitesettings_cleanup'))

    def delete_memes_view(self, request, object_id):
        return self._delete_selected_view(
            request,
            object_id,
            form_class=MemeSelectionForm,
            prefix='memes',
            model=MemeOfWeek,
            object_label='мем(а)',
        )

    def delete_suggestions_view(self, request, object_id):
        return self._delete_selected_view(
            request,
            object_id,
            form_class=SongSuggestionSelectionForm,
            prefix='suggestions',
            model=BellSongSuggestion,
            object_label='предложени(я) за песни',
        )

    def delete_polls_view(self, request, object_id):
        return self._delete_selected_view(
            request,
            object_id,
            form_class=PollQuestionSelectionForm,
            prefix='polls',
            model=PollQuestion,
            object_label='анкет(и)',
        )

    def _cleanup_permissions(self, request):
        return {
            'can_delete_memes': self._has_related_delete_permission(request, MemeOfWeek),
            'can_delete_suggestions': self._has_related_delete_permission(request, BellSongSuggestion),
            'can_delete_polls': self._has_related_delete_permission(request, PollQuestion),
        }

    def _can_cleanup(self, request):
        return self.has_change_permission(request) and any(self._cleanup_permissions(request).values())

    def cleanup_view(self, request):
        """„Почистване на записи“: delete old memes, song suggestions and polls.

        Moved here from the settings page, so irreversible actions are not
        next to everyday switches. Same rules as before: change permission for
        the settings plus delete permission for each kind of record.
        """
        if not self._can_cleanup(request):
            raise PermissionDenied
        # The deletion URLs carry the settings record's id (kept from before).
        settings_obj = self.model.objects.order_by('pk').first() or self.model.objects.create()
        permissions = self._cleanup_permissions(request)
        context = {
            **self.admin_site.each_context(request),
            **permissions,
            'title': 'Почистване на записи',
            'opts': self.model._meta,
            'original': settings_obj,
            'meme_selection_form': MemeSelectionForm(prefix='memes') if permissions['can_delete_memes'] else None,
            'suggestion_selection_form': (
                SongSuggestionSelectionForm(prefix='suggestions') if permissions['can_delete_suggestions'] else None
            ),
            'poll_selection_form': PollQuestionSelectionForm(prefix='polls') if permissions['can_delete_polls'] else None,
        }
        request.current_app = self.admin_site.name
        return TemplateResponse(request, 'admin/site_cleanup.html', context)

    def render_change_form(
        self,
        request,
        context,
        add=False,
        change=False,
        form_url='',
        obj=None,
    ):
        # The irreversible deletion lists live on their own page („Почистване“);
        # the settings page only links to it for people who may use it.
        context['can_cleanup'] = self._can_cleanup(request)
        is_ai = request.GET.get('part') == 'ai'
        context['settings_sections'] = self.sections_menu(is_ai)
        context['settings_part'] = 'ai' if is_ai else ''
        if is_ai:
            context['own_heading'] = context['title'] = 'Настройки на ИИ'
        return super().render_change_form(
            request,
            context,
            add=add,
            change=change,
            form_url=form_url,
            obj=obj,
        )

    def __str__(self):
        return "Настройки на сайта"

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied

        obj = SiteSettings.objects.order_by('pk').first()
        if obj is None:
            if not super().has_add_permission(request):
                raise PermissionDenied
            obj = SiteSettings.objects.create()
        return redirect(self._address(obj, request))

    def has_add_permission(self, request):
        return (
            not SiteSettings.objects.exists()
            and super().has_add_permission(request)
        )

    def has_delete_permission(self, request, obj=None):
        return False

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if isinstance(db_field, models.BooleanField):
            kwargs["widget"] = UnfoldBooleanSwitchWidget()
        return super().formfield_for_dbfield(db_field, request, **kwargs)


# One look for an empty cell everywhere („—“, as in the custom columns).
admin.site.empty_value_display = '—'

# The search finds the pages of the menu itself, with their names and icons (admin_search.py).
admin.site._search_apps = lambda app_list, search_term: []


# „Журнал на действията“: the django_admin_logs list, in Bulgarian and with
# Unfold's look. Importing it registers the original first, so swap it here.
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry  # noqa: E402
from django_admin_logs.admin import LogEntryAdmin as _BaseLogEntryAdmin  # noqa: E402

if admin.site.is_registered(LogEntry):
    admin.site.unregister(LogEntry)


@admin.register(LogEntry)
class LogEntryAdmin(_BaseLogEntryAdmin, ModelAdmin):
    list_select_related = ('user__userprofile', 'content_type')
    list_display = ('action_time_display', 'who', 'action_message', 'content_type_display', 'object_link')
    # The detail page: readable names and the change as text, not Django's
    # raw fields („Repr на обекта“ and the escaped JSON in „Промени съобщение“).
    fields = (
        'action_time_display', 'user_link', 'action_kind', 'content_type_display', 'object_link',
        'change_details',
    )
    readonly_fields = fields

    ACTION_KINDS = {ADDITION: 'Добавяне', CHANGE: 'Промяна', DELETION: 'Изтриване'}

    @admin.display(description='Вид действие')
    def action_kind(self, obj):
        return self.ACTION_KINDS.get(obj.action_flag, obj.get_action_flag_display())

    @admin.display(description='Подробности')
    def change_details(self, obj):
        return obj.get_change_message() or None

    def change_view(self, request, object_id, form_url='', extra_context=None):
        # The tab title shows the record's name, not the whole change text.
        obj = self.get_object(request, object_id)
        if obj is not None:
            extra_context = {**(extra_context or {}), 'subtitle': Truncator(obj.object_repr).chars(60)}
        return super().change_view(request, object_id, form_url, extra_context)

    @admin.display(description='Потребител', ordering='user__username')
    def who(self, obj):
        return person(obj.user)

    @admin.display(description='Кога', ordering='action_time')
    def action_time_display(self, obj):
        return date_format(timezone.localtime(obj.action_time), 'DATETIME_FORMAT')

    @admin.display(description='Вид запис', ordering='content_type')
    def content_type_display(self, obj):
        if obj.content_type is None:
            return None
        model = obj.content_type.model_class()
        return capfirst(model._meta.verbose_name) if model else obj.content_type.name

    @admin.display(description='Потребител', ordering='user__username')
    def user_link(self, obj):
        return super().user_link(obj)

    @admin.display(description='Действие')
    def action_message(self, obj):
        # Long change lists („Променени … и …“) are cut, so the other columns
        # stay on screen; the full text is in the tooltip.
        message = super().action_message(obj)
        short = Truncator(message).chars(80)
        if short == message:
            return message
        return format_html('<span title="{}">{}</span>', message, short)

    @admin.display(description='Запис')
    def object_link(self, obj):
        return super().object_link(obj)
