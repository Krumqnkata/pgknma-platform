"""What people send and the team decides about: posts, comments, songs, memes and letters from the site.

The page of such a record is a big card with the decisions under it, not a form. „Преглед един по един“ shows
with the same card all that waits, one after another. A decision is a POST to the button of the list or to the
usual deletion, so the rights and the journal are in one place.
"""

import json
import re
from dataclasses import dataclass
from urllib.parse import quote, urlencode

from django import forms
from django.contrib import admin, messages
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import models, transaction
from django.db.models.functions import Coalesce
from django.http import Http404, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import Truncator
from django.views.decorators.http import require_POST
from unfold.admin import ModelAdmin

from .admin import CardsListMixin, status_badge, votes_count
from . import accounts, post_changes
from .bell_songs import play
from .forms import post_version
from .admin_people import PersonColumnMixin, ago, avatar, full_name, person_link, tile, user_avatar
from .admin_person import may_stop_writing
from .models import AIContentCheck, BellSongSuggestion, Comments, ContactSubmission, MemeOfWeek, PostChange, Posts, SiteSettings

YOUTUBE_LINK = re.compile(
    r'(?:https?://)?(?:www\.)?(?:m\.)?(?:youtube\.com|youtu\.be)/(?:watch\?v=|embed/|v/|)([a-zA-Z0-9_-]{11})(?:\S+)?'
)
SPOTIFY_LINK = re.compile(r'(?:https?://)?(?:www\.)?(?:open\.spotify\.com)/(?:track|episode)/([a-zA-Z0-9]{22})(?:\S+)?')


@dataclass(frozen=True)
class Decision:
    """A button under the card. With `name` and `value` it says what goes with the POST."""

    label: str
    done: str  # what is said after it, together with „Върни“
    url: str
    tone: str = 'ok'
    icon: str = 'check'
    key: str = ''  # the letter that presses it
    name: str = ''
    value: str = ''
    asks: tuple = ()  # ready answers to „Защо?“, which goes with the decision as `reason`
    why: str = ''  # what the question says

    @property
    def asks_json(self):
        return json.dumps(self.asks, ensure_ascii=False)


def reasons(field):
    """The ready answers to „Защо?“ from the settings, one on each line."""
    row = SiteSettings.objects.filter(pk=1).values_list(field, flat=True).first()
    text = SiteSettings._meta.get_field(field).default if row is None else row
    return tuple(line.strip() for line in text.splitlines() if line.strip())


WHY = 'Защо? Човекът ще го прочете.'


class ReviewAdmin(ModelAdmin):
    """A record that is only read and decided."""

    change_form_template = 'admin/review_form.html'
    fieldsets = ((None, {'fields': ()}),)
    kind = ''  # in the addresses of the queue
    names = ('', '')  # „Песен за звънеца“, „Песни“
    icon = ''
    sent_field = 'created_at'
    badge = ''  # of blog/admin_badges.py: the number in the menu

    def waiting(self, request):
        """What somebody has to look at, the oldest first."""
        raise NotImplementedError

    def newest(self):
        return self.model.objects.aggregate(last=models.Max('pk'))['last'] or 0

    def sent_at(self, obj):
        return getattr(obj, self.sent_field)

    def list_address(self):
        return reverse(f'admin:{self.opts.app_label}_{self.opts.model_name}_changelist')

    def can_decide(self, request):
        return self.has_change_permission(request)

    def about(self, obj):
        """What only this kind has: title, text, media, quote, facts, state."""
        raise NotImplementedError

    def decisions(self, request, obj):
        raise NotImplementedError

    def deletion(self, request, obj, label='Изтрий', done='Изтрито'):
        """The usual deletion of Django as a decision, for those who may delete."""
        if not self.has_delete_permission(request, obj):
            return []
        address = reverse(f'admin:{self.opts.app_label}_{self.opts.model_name}_delete', args=(obj.pk,))
        return [Decision(label, done, address, 'no', 'delete', 'x', 'post', 'yes')]

    def card(self, request, obj):
        user = obj.user
        return {
            'kind': self.kind, 'pk': obj.pk, 'name': self.names[0], 'icon': self.icon, 'when': ago(self.sent_at(obj)),
            'person': full_name(user) if user else 'Без профил', 'username': user.get_username() if user else '',
            'picture': user_avatar(user, 'is-medium') if user else avatar('?', size='is-medium'), 'person_url': person_link(request, user),
            'writing': accounts.writing_stop(user) if user else None,
            'writing_url': f'{reverse("admin:auth_user_writing", args=(user.pk,))}?{urlencode({"next": request.get_full_path()})}' if user and may_stop_writing(request, user) else '',
            'decisions': self.decisions(request, obj), 'check': self.ai_note(obj), **self.about(obj),
        }

    def ai_note(self, obj):
        return None

    def answered(self, request, text, back=None):
        """After a decision: the words for a page that asked with JavaScript, or a message and the way back."""
        cache.delete(f'admin-badge:{self.badge}')
        if request.headers.get('Accept') == 'application/json':
            return JsonResponse({'text': text})
        self.message_user(request, text, messages.SUCCESS)
        back = back or request.META.get('HTTP_REFERER', '')
        if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            back = self.list_address()
        return redirect(back)

    def heading(self, obj):
        """The name of its page, without what the card says anyway."""
        return f'{self.names[0]} от {full_name(obj.user) if obj.user else "гост"}'

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        context.update(card=self.card(request, obj), own_heading=self.heading(obj))
        return super().render_change_form(request, context, add=add, change=change, form_url=form_url, obj=obj)

    def has_add_permission(self, request):
        return False  # these come from the site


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

    @staticmethod
    def ai_check(obj):
        return next(iter(obj.ai_checks.all()), None)

    def ai_note(self, obj):
        check = self.ai_check(obj)
        if check is None or check.verdict == AIContentCheck.VERDICT_ERROR:
            return None
        flagged = check.verdict == AIContentCheck.VERDICT_FLAGGED
        return {
            'flagged': flagged, 'reason': check.reason,
            'title': f'ИИ: {check.get_category_display() or "Възможно неподходящо"}' if flagged else 'ИИ: изглежда наред',
        }

    @admin.display(description='ИИ')
    def ai_check_display(self, obj):
        check = self.ai_check(obj)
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


class SubmissionAdmin(PersonColumnMixin, AICheckAdminMixin, ReviewAdmin):
    """A song or a meme: it waits, until somebody approves or rejects it.

    The status is changed with save(), so the usual signals still notify the student.
    """

    list_display_links = ('title',)
    list_select_related = ('user__userprofile',)
    search_fields = ('title', 'user__username')
    actions = ('approve_selected', 'reject_selected')
    STATE_LOOK = {'pending': 'warn', 'approved': 'ok', 'rejected': 'danger'}
    QUICK_STATUSES = {'approved': 'Одобрено', 'rejected': 'Отказано'}
    QUICK_BUTTONS = (
        ('approved', 'ux-quick-ok', '✓ Одобри'),
        ('rejected', 'ux-quick-no', '✕ Откажи'),
    )
    refusals = ''  # the field of the settings with the ready reasons

    def get_urls(self):
        return [path(
            '<path:object_id>/quick-status/<str:status>/', self.admin_site.admin_view(self.quick_status_view),
            name=f'{self.opts.app_label}_{self.opts.model_name}_quick_status',
        )] + super().get_urls()

    def quick_address(self, obj, status):
        return reverse(f'admin:{self.opts.app_label}_{self.opts.model_name}_quick_status', args=(obj.pk, status))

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
        self._decide(request, [obj], status, request.POST.get('reason', ''))
        return self.answered(request, f'{self.QUICK_STATUSES[status]}: „{obj.title or obj}“.')

    def _decide(self, request, found, status, reason=''):
        changed = [obj for obj in found if obj.status != status]
        reason = reason.strip()[:300] if status == 'rejected' else ''
        for obj in changed:
            obj.status, obj.refusal = status, reason
            obj.save(update_fields=('status', 'refusal'))
            self.log_change(request, obj, f'{self.QUICK_STATUSES[status]}{f": {reason}" if reason else "."}')
        return len(changed)

    asks_why = format_html(' data-why="{}"', WHY)  # on the buttons of the list; the ready reasons are once on the page

    def refusal_reasons(self):
        return json.dumps(reasons(self.refusals), ensure_ascii=False)

    def _decide_many(self, request, queryset, status):
        with transaction.atomic():
            count = self._decide(request, list(queryset.select_for_update()), status, request.POST.get('reason', ''))
        cache.delete(f'admin-badge:{self.badge}')
        word = {'approved': 'Одобрени', 'rejected': 'Отказани'}[status]
        self.message_user(request, f'{word}: {count}.' if count else 'Избраните вече са с това решение.', messages.SUCCESS if count else messages.INFO)

    @admin.action(description='Одобри избраните', permissions=['change'])
    def approve_selected(self, request, queryset):
        self._decide_many(request, queryset, 'approved')

    @admin.action(description='Откажи избраните', permissions=['change'])
    def reject_selected(self, request, queryset):
        self._decide_many(request, queryset, 'rejected')

    def waiting(self, request):
        return self.get_queryset(request).filter(status='pending').select_related('user__userprofile').order_by(self.sent_field, 'pk')

    def get_ordering(self, request):
        # What waits comes first, then the newest. An expression, not an annotation:
        # ModelAdmin.get_queryset orders before subclasses could annotate.
        pending_first = models.Case(
            models.When(status='pending', then=models.Value(0)),
            default=models.Value(1),
            output_field=models.IntegerField(),
        )
        return (pending_first.asc(), f'-{self.sent_field}')

    def decisions(self, request, obj):
        if not self.has_change_permission(request, obj):
            return []
        both = (
            Decision(
                'Откажи', 'Отказано', self.quick_address(obj, 'rejected'), 'no', 'close', 'x', asks=reasons(self.refusals), why=WHY,
            ),
            Decision('Одобри', 'Одобрено', self.quick_address(obj, 'approved'), key='a'),
        )
        return [decision for decision, status in zip(both, ('rejected', 'approved')) if status != obj.status]

    def about(self, obj):
        why = [{'name': 'Защо е отказано', 'value': obj.refusal}] if obj.refusal else []
        return {'title': obj.title, 'state': None if obj.status == 'pending' else self.state(obj), 'facts': why}

    @admin.display(description='Състояние', ordering='status')
    def state(self, obj):
        return status_badge(obj.get_status_display(), self.STATE_LOOK.get(obj.status, 'muted'))

    @admin.display(description='Състояние', ordering='status')
    def state_and_check(self, obj):
        """The AI is there only when it has marked something."""
        check = self.ai_note(obj)
        flagged = format_html('<small class="ux-flag" title="{}">⚠️ {}</small>', check['reason'], check['title']) if check and check['flagged'] else ''
        return format_html('{}{}', self.state(obj), flagged)

    @admin.display(description='Гласове', ordering='votes')
    def votes_count(self, obj):
        return votes_count(obj.votes)

    @admin.display(description='Бързо решение')
    def quick_status_buttons(self, obj):
        # Pending items get both buttons; decided ones keep the opposite one, so a decision can be changed
        # with one click. The buttons post the list's own form (it carries the CSRF token) to their own
        # address, so no nested <form> is needed; admin_lists.js adds „Върни“.
        buttons = format_html_join(
            '',
            '<button type="submit" class="ux-quick-btn {}" formaction="{}" formmethod="post" formnovalidate data-done="{}: „{}“"{}>{}</button>',
            (
                (css, self.quick_address(obj, status), self.QUICK_STATUSES[status], obj.title or obj, self.asks_why if status == 'rejected' else '', label)
                for status, css, label in self.QUICK_BUTTONS
                if status != obj.status
            ),
        )
        return format_html('<span class="ux-quick">{}{}</span>', buttons, self.more_buttons(obj))

    def more_buttons(self, obj):
        return ''


@admin.register(Comments)
class CommentsAdmin(AICheckAdminMixin, ReviewAdmin):
    kind, names, icon, badge = 'comment', ('Коментар', 'Коментари'), 'comment', 'comments'

    def delete_model(self, request, obj):
        obj.remove()

    def delete_queryset(self, request, queryset):
        for comment in queryset:
            if Comments.objects.filter(pk=comment.pk).exists():  # an empty place goes with its last answer
                comment.remove()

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

    def has_moderate_permission(self, request):
        """Who may delete a comment may also say that it is fine."""
        return self.has_change_permission(request) or self.has_delete_permission(request)

    can_decide = has_moderate_permission

    def waiting(self, request):
        return self.get_queryset(request).filter(
            ai_checks__verdict=AIContentCheck.VERDICT_FLAGGED,
        ).select_related('user__userprofile', 'post', 'parent__user', 'reply_to__user').order_by('created_at', 'pk').distinct()

    def is_flagged(self, obj):
        check = self.ai_check(obj)
        return check is not None and check.verdict == AIContentCheck.VERDICT_FLAGGED

    def about(self, obj):
        answered = obj.reply_to or obj.parent
        return {
            'text': obj.content,
            'quote': {'name': full_name(answered.user) if answered.user else 'Гост', 'text': answered.content} if answered else None,
            'facts': [{'name': 'Под публикацията', 'value': obj.post.title, 'url': f'/post/{obj.post_id}#comment-{obj.pk}'}],
        }

    def decisions(self, request, obj):
        fine = Decision('Наред е', 'Отбелязан като наред', reverse('admin:blog_comments_reviewed', args=(obj.pk,)), key='a')
        return self.deletion(request, obj, done='Коментарът е изтрит') + ([fine] if self.is_flagged(obj) and self.has_moderate_permission(request) else [])

    @admin.display(description='Бързо решение')
    def review_button(self, obj):
        if not self.is_flagged(obj):
            return ''
        # Posts the list's own form, like the quick buttons of the songs.
        return format_html(
            '<span class="ux-quick"><button type="submit" class="ux-quick-btn ux-quick-ok" formaction="{}" '
            'formmethod="post" formnovalidate data-done="{}">✓ Наред е</button></span>',
            reverse('admin:blog_comments_reviewed', args=(obj.pk,)), 'Отбелязан като наред',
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
        cache.delete(f'admin-badge:{self.badge}')
        if not marked:
            return 'ИИ не е маркирал тези коментари, затова няма какво да се отбележи.'
        return 'Коментарът е отбелязан като наред.' if len(marked) == 1 else f'Отбелязани като наред: {len(marked)} коментара.'

    @admin.action(description='Отбележи като наред (махни знака от ИИ)', permissions=['moderate'])
    def mark_reviewed(self, request, queryset):
        self.message_user(request, self._mark_reviewed(request, list(queryset)), messages.SUCCESS)

    def mark_one_reviewed(self, request, pk):
        if not self.has_moderate_permission(request):
            raise PermissionDenied
        return self.answered(request, self._mark_reviewed(request, [get_object_or_404(self.get_queryset(request), pk=pk)]))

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


class DateSelectionForm(forms.Form):
    delete_before_date = forms.DateField(
        label="Изтрий записите, създадени преди дата",
        widget=forms.DateInput(attrs={'type': 'date'})
    )


@admin.register(BellSongSuggestion)
class BellSongSuggestionAdmin(SubmissionAdmin):
    kind, names, icon, badge = 'song', ('Песен за звънеца', 'Песни'), 'music_note', 'songs'
    refusals = 'song_refusals'
    sent_field = 'submitted_at'
    list_display = ('song', 'state_and_check', 'quick_status_buttons', 'votes_count', 'person')
    list_display_links = ('song',)
    list_filter = ('status', 'slot', AICheckListFilter)
    search_fields = ('title', 'link', 'user__username')
    actions = ('approve_selected', 'reject_selected', 'delete_by_date')

    def about(self, obj):
        both = super().about(obj)
        return {
            **both, 'media': self.embedded_media_display(obj), 'text': obj.note,
            'facts': [
                {'name': 'Кога да звучи', 'value': obj.get_slot_display()},
                *([{'name': 'Гласове', 'value': obj.votes}] if obj.votes else []),
                *([{'name': 'Звучи в училище', 'value': f'от {obj.playing_since:%d.%m.%Y}'}] if obj.playing_since else []),
                *both['facts'],
            ],
        }

    # ---------- „Сега звучи“ ----------

    def get_urls(self):
        return [path(
            '<int:pk>/playing/<str:answer>/', self.admin_site.admin_view(require_POST(self.playing_view)), name='blog_bellsongsuggestion_playing',
        )] + super().get_urls()

    def playing_view(self, request, pk, answer):
        song = get_object_or_404(self.get_queryset(request), pk=pk, status='approved')
        if not self.has_change_permission(request, song):
            raise PermissionDenied
        play(song) if answer == 'on' else BellSongSuggestion.objects.filter(pk=pk).update(playing_since=None)
        text = f'„{song.title}“ вече звучи в училище.' if answer == 'on' else f'„{song.title}“ вече не звучи.'
        self.log_change(request, song, 'Звучи в училище.' if answer == 'on' else 'Вече не звучи в училище.')
        return self.answered(request, text)

    def playing_address(self, obj):
        return reverse('admin:blog_bellsongsuggestion_playing', args=(obj.pk, 'off' if obj.playing_since else 'on'))

    def decisions(self, request, obj):
        found = super().decisions(request, obj)
        if found and obj.status == 'approved':
            on = not obj.playing_since
            found.append(Decision(
                'Сложи я да звучи' if on else 'Вече не звучи', 'Сега звучи' if on else 'Вече не звучи', self.playing_address(obj), 'ok', 'notifications_active' if on else 'notifications_off', 'a',
            ))
        return found

    def more_buttons(self, obj):
        if obj.status != 'approved':
            return ''
        return format_html(
            '<button type="submit" class="ux-quick-btn ux-quick-play" formaction="{}" formmethod="post" formnovalidate data-done="{}: „{}“">{}</button>',
            self.playing_address(obj), *(('Вече не звучи', obj.title, 'Спри я') if obj.playing_since else ('Сега звучи', obj.title, '♪ Да звучи')),
        )

    @admin.action(description='Изтрий по-старите от дата…', permissions=['delete'])
    def delete_by_date(self, request, queryset):
        if not self.has_delete_permission(request):
            raise PermissionDenied

        if 'apply' in request.POST:
            form = DateSelectionForm(request.POST)
            if form.is_valid():
                date = form.cleaned_data['delete_before_date']
                selected_for_deletion = queryset.filter(submitted_at__date__lt=date)
                selected_objects = list(selected_for_deletion)
                with transaction.atomic():
                    self.log_deletions(request, selected_for_deletion)
                    selected_for_deletion.delete()
                self.message_user(
                    request,
                    f'Успешно бяха изтрити {len(selected_objects)} от избраните записи преди дата {date}.',
                    messages.SUCCESS,
                )
                return redirect(request.get_full_path())
        else:
            form = DateSelectionForm()

        # A page between: it asks for the date.
        return TemplateResponse(request, 'admin/delete_confirmation_by_date.html', {
            'form': form,
            'title': 'Избор на дата за изтриване',
            'opts': self.opts,
            'queryset': queryset,
            'action': 'delete_by_date',
            'selected_count': queryset.count(),
        })

    @admin.display(description='Песен', ordering='submitted_at')
    def song(self, obj):
        video = YOUTUBE_LINK.search(obj.link or '')
        cover = format_html(
            '<img class="ux-song-cover" src="https://i.ytimg.com/vi/{}/mqdefault.jpg" alt="" loading="lazy" decoding="async">',
            video.group(1),
        ) if video else tile('music_note', 3)
        return format_html(
            '<span class="ux-person">{}<span><b>{}</b><small>{} · {}{}</small></span></span>',
            cover, obj.title, obj.get_slot_display(), ago(obj.submitted_at),
            format_html(' <strong class="ux-playing">{}</strong>', '♪ Сега звучи') if obj.playing_since else '',
        )

    @staticmethod
    def embedded_media_display(obj):
        """The song itself, so that it can be heard before the decision."""
        video, track = YOUTUBE_LINK.search(obj.link or ''), SPOTIFY_LINK.search(obj.link or '')
        if video:
            return format_html(
                '<button type="button" class="rv-video" data-embed="https://www.youtube-nocookie.com/embed/{0}?autoplay=1" data-title="{1}" aria-label="Пусни {1}">'
                '<img src="https://i.ytimg.com/vi/{0}/hqdefault.jpg" alt="" loading="lazy" decoding="async"><span class="material-symbols-outlined" aria-hidden="true">play_arrow</span></button>'
                '<a href="https://www.youtube.com/watch?v={0}" target="_blank" rel="noopener noreferrer">Отвори в YouTube</a>',
                video.group(1), obj.title,
            )
        if track:
            return format_html(
                '<iframe src="https://open.spotify.com/embed/track/{}" height="152" allow="encrypted-media" loading="lazy" title="Spotify: {}"></iframe>',
                track.group(1), obj.title,
            )
        return format_html('<a href="{0}" target="_blank" rel="noopener noreferrer">{0}</a>', obj.link) if obj.link else ''


@admin.register(MemeOfWeek)
class MemeOfWeekAdmin(CardsListMixin, SubmissionAdmin):
    kind, names, icon, badge = 'meme', ('Меме', 'Мемета'), 'sentiment_very_satisfied', 'memes'
    refusals = 'meme_refusals'
    list_display = ('cover', 'title', 'state', 'person', 'votes_count', 'quick_status_buttons', 'ai_check_display')
    list_filter = ('status', 'week_start', 'created_at', AICheckListFilter)

    def about(self, obj):
        both = super().about(obj)
        week = [{'name': 'Седмица', 'value': f'от {obj.week_start:%d.%m.%Y}'}] if obj.week_start and obj.status == 'approved' else []
        return {
            **both, 'media': self.image_preview(obj),
            'facts': week + ([{'name': 'Гласове', 'value': obj.votes}] if obj.votes else []) + both['facts'],
        }

    @admin.display(description='Меме')
    def cover(self, obj):
        if not obj.image:
            return format_html('<span class="pl-no-cover">{}</span>', 'Без снимка')
        return format_html(
            '<img src="{}" alt="" loading="lazy" decoding="async">', reverse('meme-image', kwargs={'pk': obj.pk}),
        )

    @staticmethod
    def image_preview(obj):
        if not obj.pk or not obj.image:
            return ''
        return format_html(
            '<a href="{0}" target="_blank" rel="noopener" title="Отвори в цял размер"><img src="{0}" alt="Мемето" loading="lazy" decoding="async"></a>',
            reverse('meme-image', kwargs={'pk': obj.pk}),
        )


@admin.register(ContactSubmission)
class ContactSubmissionAdmin(ReviewAdmin):
    kind, names, icon, badge = 'letter', ('Писмо от сайта', 'Писма'), 'mail', 'contact'
    sent_field = 'submitted_at'
    list_display = ('letter', 'handled_display')
    list_select_related = ('user__userprofile',)
    list_filter = ('handled', 'reason', 'submitted_at')
    search_fields = ('name', 'email', 'message')
    ordering = ('handled', '-submitted_at')
    actions = ('mark_handled',)

    def get_urls(self):
        return [path(
            '<int:pk>/handled/', self.admin_site.admin_view(require_POST(self.handled_view)), name='blog_contactsubmission_handled',
        )] + super().get_urls()

    def can_decide(self, request):
        return self.has_view_permission(request)

    def waiting(self, request):
        return self.get_queryset(request).filter(handled=False).select_related('user__userprofile').order_by('submitted_at', 'pk')

    def heading(self, obj):
        return f'Писмо от {obj.name}'

    def about(self, obj):
        subject, body = f'Отговор от ПГКНМА Блог: {obj.reason}', f'\n\n\n{obj.name} написа:\n{Truncator(obj.message).chars(600)}'
        return {
            'title': obj.reason, 'text': obj.message, 'state': status_badge('Готово', 'ok') if obj.handled else None,
            'person': obj.name, 'picture': user_avatar(obj.user, 'is-medium') if obj.user else avatar(obj.name, tone=sum(map(ord, obj.name)), size='is-medium'),
            'facts': [{'name': 'Имейл', 'value': obj.email}],
            'answer': f'mailto:{quote(obj.email, safe="@")}?subject={quote(subject)}&body={quote(body)}',
        }

    def decisions(self, request, obj):
        done = Decision('Готово', 'Писмото е отбелязано като готово', reverse('admin:blog_contactsubmission_handled', args=(obj.pk,)), key='a')
        return self.deletion(request, obj, done='Писмото е изтрито') + ([] if obj.handled else [done])

    def _mark(self, request, letters):
        letters = [letter for letter in letters if not letter.handled]
        for letter in letters:
            letter.handled = True
            letter.save(update_fields=('handled',))
            self.log_change(request, letter, 'Отбелязано като готово.')
        cache.delete(f'admin-badge:{self.badge}')
        return len(letters)

    def handled_view(self, request, pk):
        if not self.can_decide(request):
            raise PermissionDenied
        letter = get_object_or_404(self.get_queryset(request), pk=pk)
        self._mark(request, [letter])
        return self.answered(request, f'Готово: писмото от {letter.name}.')

    @admin.action(description='Отбележи като готови', permissions=['view'])
    def mark_handled(self, request, queryset):
        self.message_user(request, f'Отбелязани като готови: {self._mark(request, queryset)}.', messages.SUCCESS)

    @admin.display(description='Състояние', ordering='handled')
    def handled_display(self, obj):
        if obj.handled:
            return status_badge('Готово', 'ok')
        return format_html(
            '<span class="ux-quick"><button type="submit" class="ux-quick-btn ux-quick-ok" formaction="{}" formmethod="post" formnovalidate '
            'data-done="Готово: писмото от {}">✓ Готово</button></span>',
            reverse('admin:blog_contactsubmission_handled', args=(obj.pk,)), obj.name,
        )

    @admin.display(description='Съобщение', ordering='submitted_at')
    def letter(self, obj):
        picture = user_avatar(obj.user, 'is-medium') if obj.user else avatar(obj.name, tone=sum(map(ord, obj.name)), size='is-medium')
        return format_html(
            '<span class="ux-comment">{}<span><span class="ux-comment-head"><b>{}</b> {}</span>'
            '<span class="ux-comment-text">{}</span><small>{}, {}</small></span></span>',
            picture, obj.name, ago(obj.submitted_at), Truncator(obj.message).chars(280), obj.reason, obj.email,
        )

    def has_change_permission(self, request, obj=None):
        return False


class WaitingPosts(ReviewAdmin):
    """The posts in the queue: new ones, and changes in posts that are on the site. The post itself has its usual form."""

    kind, names, icon, badge = 'post', ('Нова публикация', 'Публикации'), 'article', 'posts'

    def get_queryset(self, request):
        return admin.site._registry[Posts].get_queryset(request)

    def can_decide(self, request):
        return request.user.has_perm('blog.can_allow_posts')

    def waiting(self, request):
        return post_changes.waiting_posts(self.get_queryset(request)).order_by(
            Coalesce('waiting_change__changed_at', 'created_at'), 'pk',
        )

    def newest(self):
        last = PostChange.objects.filter(given_back_at=None).aggregate(last=models.Max('changed_at'))['last']
        return f'{super().newest()} {last or ""}'

    def sent_at(self, obj):
        change = getattr(obj, 'waiting_change', None)
        return change.changed_at if change else obj.created_at

    def list_address(self):
        return f'{super().list_address()}?post_state=pending'

    def card(self, request, obj):
        change = post_changes.of(obj) if obj.allowed else None
        writer = change.author if change and change.author else obj.author
        pictures, files = post_changes.new_files(obj, change)
        if not change:
            pictures = [obj.banner.url] if obj.banner else []
            counts = ((obj.images.count(), 'снимка', 'снимки'), (obj.documents.count(), 'файл', 'файла'), (obj.videos.count(), 'видео', 'видеа'))
            files = [f'{number} {one if number == 1 else many}' for number, one, many in counts if number]
        when = timezone.localtime(obj.published_at) if obj.published_at and obj.published_at > timezone.now() else None
        read = reverse('admin:blog_posts_see', args=(obj.pk,))
        facts = [{'name': 'Нови файлове' if change else 'В нея има', 'value': ', '.join(files)}] if files else []
        if not change:
            facts.append({'name': 'Излиза', 'value': f'на {when:%d.%m.%Y в %H:%M}' if when else 'щом я одобриш'})
        return {
            'kind': self.kind, 'pk': obj.pk, 'name': 'Промяна в публикация' if change else self.names[0], 'icon': 'edit_document' if change else self.icon,
            'when': ago(self.sent_at(obj)), 'person': full_name(writer) if writer else 'Без профил', 'username': writer.get_username() if writer else '',
            'picture': user_avatar(writer, 'is-medium') if writer else avatar('?', size='is-medium'), 'person_url': person_link(request, writer),
            'title': obj.title, 'text': '' if change else obj.hook, 'pictures': pictures[:6], 'more_pictures': max(0, len(pictures) - 6), 'facts': facts,
            'changes': post_changes.differences(obj, change) if change else [], 'read': read, 'decisions': self.decisions(request, obj, change),
        }

    def decisions(self, request, obj, change=None):
        seen = post_version(obj.pk)  # what is on the card: a later change of the author is not approved unread
        what = 'Промяната' if change else 'Публикацията'
        return [
            Decision(
                'Върни', f'{what} е върната на автора', reverse('admin-review-post', args=(obj.pk, 'give-back')), 'no', 'undo', 'x', 'seen', seen,
                asks=reasons('post_returns'), why='Какво да поправи авторът?',
            ),
            Decision('Одобри', f'{what} е одобрена', reverse('admin-review-post', args=(obj.pk, 'approve')), key='a', name='seen', value=seen),
        ]


@require_POST
def decide_post(request, pk, answer):
    """The two buttons under a post."""
    posts, own = WaitingPosts(Posts, admin.site), admin.site._registry[Posts]
    if answer not in ('approve', 'give-back'):
        raise Http404
    if not posts.can_decide(request):
        raise PermissionDenied
    post = get_object_or_404(posts.waiting(request), pk=pk)
    if request.POST.get('seen') != post_version(pk):
        text = 'Авторът я промени, докато я гледаше. Прочети я пак.'
        if request.headers.get('Accept') == 'application/json':
            return JsonResponse({'text': text, 'changed': True}, status=409)
        own.message_user(request, text, messages.WARNING)
        return redirect('admin-review')
    is_change = post.allowed
    if answer == 'approve':
        post = post_changes.approve(post, request.user)
        own.log_change(request, post, 'Одобрена промяна.' if is_change else 'Одобрена.')
        return posts.answered(request, f'Одобрено: „{post.title}“.')
    note = request.POST.get('reason', '')
    post_changes.give_back(post, request.user, note)
    own.log_change(request, post, f'Върната на автора: {note}' if note else 'Върната на автора.')
    return posts.answered(request, f'Върнато на автора: „{post.title}“.')


# ---------- „Преглед един по един“ ----------

QUEUE = 30  # cards on the page at once; the rest come when these are done


def review_admins(request):
    """Of what this person may decide."""
    found = [WaitingPosts(Posts, admin.site), *(admin.site._registry.get(model) for model in (Comments, BellSongSuggestion, MemeOfWeek, ContactSubmission))]
    return [model_admin for model_admin in found if model_admin is not None and model_admin.has_view_permission(request) and model_admin.can_decide(request)]


def can_review(request):
    return bool(review_admins(request))


def review_page(request):
    admins = review_admins(request)
    if not admins:
        raise PermissionDenied
    kinds = [{
        'key': item.kind, 'name': item.names[1], 'icon': item.icon, 'count': item.waiting(request).count(), 'admin': item, 'list': item.list_address(),
    } for item in admins]
    chosen = next((kind for kind in kinds if kind['key'] == request.GET.get('kind')), None)
    # Marked comments are on the site already, so they come first; then what has waited the longest.
    waiting = sorted((
        (kind['key'] != 'comment', kind['admin'].sent_at(obj), kind['admin'], obj)
        for kind in kinds if chosen in (None, kind) for obj in kind['admin'].waiting(request)[:QUEUE]
    ), key=lambda row: row[:2])
    return TemplateResponse(request, 'admin/review.html', {
        **admin.site.each_context(request),
        'title': 'Преглед един по един',
        'kinds': kinds,
        'chosen': chosen,
        'total': sum(kind['count'] for kind in kinds),
        'in_queue': chosen['count'] if chosen else sum(kind['count'] for kind in kinds),
        'cards': [model_admin.card(request, obj) for _, _, model_admin, obj in waiting[:QUEUE]],
    })


def waiting_now(request):
    """For the open pages: how much waits, and the newest record of each kind."""
    return JsonResponse({
        item.kind: {'count': item.waiting(request).count(), 'newest': item.newest()}
        for item in review_admins(request)
    })
