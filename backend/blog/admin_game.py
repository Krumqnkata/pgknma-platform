"""Badges, missions and digital rewards: a showcase instead of a table, and a form with the site next to it."""

from django.contrib import admin, messages
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from django.utils.text import Truncator
from unfold.admin import ModelAdmin

from .admin import CardsListMixin, status_badge
from .admin_forms import GAME_ART, IconWidget, OwnKeyMixin, PreviewFormMixin, RewardCardsWidget
from .forms import BadgeAdminForm, DigitalRewardAdminForm, MissionAdminForm
from .game_icons import badge_art, icon_svg, reward_art
from .gamification.catalog import badge_payload
from .gamification.config import ACTION_DESCRIPTIONS
from .gamification.services import evaluate_badge_for_all_users
from .models import Badge, DigitalReward, Mission


def _facts(*badges):
    return format_html('<span class="gf">{}</span>', format_html_join('', '{}', ((badge,) for badge in badges if badge)))


def _people(count, one, many):
    return status_badge(f'{count} {one if count == 1 else many}', 'muted') if count else ''


class ShowcaseAdmin(CardsListMixin, OwnKeyMixin, PreviewFormMixin, ModelAdmin):
    """Something that is never deleted, only switched off: somebody may have earned it already."""

    list_display = ('cover', 'title', 'about', 'facts')
    list_display_links = ('title',)
    actions = ('switch_on', 'switch_off')

    class Media:
        css = {'all': (GAME_ART,)}

    def _switch(self, request, queryset, active):
        changed = queryset.exclude(active=active)
        for obj in changed:
            obj.active = active
            obj.save(update_fields=('active',))
            self.log_change(request, obj, 'Включена.' if active else 'Изключена.')
            if active and isinstance(obj, Badge):
                evaluate_badge_for_all_users(obj)
        self.message_user(request, f'{"Включени" if active else "Изключени"}: {len(changed)}.', messages.SUCCESS)

    @admin.action(description='Включи избраните', permissions=['change'])
    def switch_on(self, request, queryset):
        self._switch(request, queryset, True)

    @admin.action(description='Изключи избраните', permissions=['change'])
    def switch_off(self, request, queryset):
        self._switch(request, queryset, False)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Badge)
class BadgeAdmin(ShowcaseAdmin):
    form = BadgeAdminForm
    preview_kind = 'badge'
    list_filter = ('active', 'hidden', 'repeatable', 'rarity')
    search_fields = ('title', 'slug', 'description')
    ordering = ('-active', 'title')
    chips = ('rarity',)
    show_when = {'condition_action': ('condition_type', ('action_count',)), 'condition_target': ('condition_type', ('action_count', 'active_days', 'total_points'))}
    field_words = {
        'title': 'Име', 'description': ('За какво се дава', 'Излиза под името, например „Участвай в три различни анкети“.'), 'icon': 'Картинка', 'rarity': 'Колко е рядка',
        'condition_type': 'Как се получава', 'condition_action': 'Кое действие се брои', 'condition_target': 'Колко пъти или колко точки',
        'points_reward': ('Точки към значката', '0, ако не носи точки.'), 'digital_rewards': 'Какво отключва',
        'active': ('Може да се получава', 'Изключената не се дава и не се вижда в каталога. Който я има, я пази.'),
        'hidden': ('Тайна', 'Не се вижда в каталога, докато някой не я получи.'), 'repeatable': ('Дава се и повторно', 'Един човек може да я получи няколко пъти.'),
        'starts_at': 'От', 'ends_at': 'До',
    }
    fieldsets = (
        ('Значката', {'fields': ('title', 'description', 'icon', 'rarity')}),
        ('Как се получава', {'fields': ('condition_type', ('condition_action', 'condition_target'))}),
        ('Какво носи', {'fields': ('points_reward', 'digital_rewards')}),
        ('Кога и дали се вижда', {'fields': ('active', 'hidden', 'repeatable', ('starts_at', 'ends_at'))}),
    )
    RARITY_LOOK = {'common': 'muted', 'rare': 'info', 'epic': 'ok', 'seasonal': 'warn'}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(owners=Count('awards__user', distinct=True))

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == 'icon':
            kwargs['widget'] = IconWidget()
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        return db_field.formfield(**{**kwargs, 'widget': RewardCardsWidget(), 'required': False})

    @admin.display(description='Картинка')
    def cover(self, obj):
        return badge_art(obj)

    @admin.display(description='За какво се дава')
    def about(self, obj):
        return Truncator(obj.description).chars(120)

    @admin.display(description='Още')
    def facts(self, obj):
        return _facts(
            '' if obj.active else format_html('<span class="ux-badge ux-badge-warn is-asleep">{}</span>', 'Изключена'),
            status_badge(obj.get_rarity_display(), self.RARITY_LOOK.get(obj.rarity, 'muted')), status_badge('Тайна', 'muted') if obj.hidden else '',
            status_badge(f'+{obj.points_reward} т.', 'info') if obj.points_reward else '', _people(obj.owners, 'човек я има', 'души я имат'),
        )

    def preview_data(self, request, obj):
        return {'actions': dict(ACTION_DESCRIPTIONS)}

    def save_related(self, request, form, formsets, change):
        # After its rewards are saved, or those who get the badge now would not get them.
        super().save_related(request, form, formsets, change)
        awarded = evaluate_badge_for_all_users(form.instance)
        if awarded:
            self.message_user(request, f'Значката беше дадена автоматично на {awarded} потребители.', messages.SUCCESS)


@admin.register(Mission)
class MissionAdmin(ShowcaseAdmin):
    form = MissionAdminForm
    preview_kind = 'mission'
    list_filter = ('active', 'start_date', 'end_date')
    search_fields = ('title', 'slug', 'description')
    field_words = {
        'title': 'Име', 'description': ('С две думи', 'Излиза под името.'), 'start_date': 'Начало', 'end_date': 'Край',
        'reward_points': 'Колко точки носи', 'requirements': 'Какво трябва да се направи', 'active': ('Тече', 'Изключената мисия не се вижда и не се отчита.'),
    }
    fieldsets = (
        ('Мисията', {'fields': ('title', 'description', ('start_date', 'end_date'), 'reward_points')}),
        ('Условия', {'fields': ('requirements',)}),
        (None, {'fields': ('active',)}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(finished=Count('user_progress', filter=Q(user_progress__completed_at__isnull=False), distinct=True))

    @admin.display(description='Картинка')
    def cover(self, obj):
        return format_html('<span class="ga is-mission" style="--one:#7c3aed">{}</span>', icon_svg('target'))

    @admin.display(description='Какво се прави')
    def about(self, obj):
        dates = f'{timezone.localtime(obj.start_date):%d.%m} – {timezone.localtime(obj.end_date):%d.%m.%Y}'
        return f'{dates}. {Truncator(obj.description).chars(100)}'

    @admin.display(description='Още')
    def facts(self, obj):
        now = timezone.now()
        if not obj.active:
            state = format_html('<span class="ux-badge ux-badge-warn is-asleep">{}</span>', 'Изключена')
        elif obj.end_date < now:
            state = format_html('<span class="ux-badge ux-badge-muted is-asleep">{}</span>', 'Приключила')
        else:
            state = status_badge('Предстои', 'info') if obj.start_date > now else status_badge('Тече', 'ok')
        return _facts(state, status_badge(f'+{obj.reward_points} т.', 'info') if obj.reward_points else '', _people(obj.finished, 'я завърши', 'я завършиха'))


@admin.register(DigitalReward)
class DigitalRewardAdmin(ShowcaseAdmin):
    form = DigitalRewardAdminForm
    key_field = 'key'
    preview_kind = 'reward'
    list_filter = ('kind', 'active')
    search_fields = ('title', 'key')
    ordering = ('-active', 'kind', 'title')
    chips = ('kind',)
    show_when = {
        'display_text': ('kind', ('user_title',)), 'display_icon': ('kind', ('special_icon',)),
        'effect_style': ('kind', ('avatar_frame', 'profile_border')), 'secondary_color': ('kind', ('avatar_frame', 'profile_border', 'profile_theme')),
    }
    field_words = {
        'title': 'Име', 'kind': 'Какво е', 'visual_color': 'Цвят', 'secondary_color': 'Втори цвят', 'effect_style': 'Вид на рамката',
        'display_text': ('Текст на титлата', 'До 60 знака.'), 'display_icon': 'Картинка', 'active': ('Може да се ползва', 'Изключената се сваля от профилите.'),
    }
    fieldsets = (
        ('Наградата', {'fields': ('title', 'kind', 'display_text', 'display_icon')}),
        ('Как изглежда', {'fields': (('visual_color', 'secondary_color'), 'effect_style')}),
        (None, {'fields': ('active',)}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(owned=Count('owners', distinct=True)).prefetch_related('badges')

    @admin.display(description='Картинка')
    def cover(self, obj):
        return reward_art(obj)

    @admin.display(description='Как се отключва')
    def about(self, obj):
        names = [f'„{badge.title}“' for badge in obj.badges.all()]
        return f'Идва със значка {", ".join(names)}' if names else 'Още не идва с никоя значка'

    @admin.display(description='Още')
    def facts(self, obj):
        return _facts(
            '' if obj.active else format_html('<span class="ux-badge ux-badge-warn is-asleep">{}</span>', 'Изключена'),
            status_badge(obj.get_kind_display(), 'info'), _people(obj.owned, 'човек я има', 'души я имат'),
        )

    def preview_data(self, request, obj):
        return {'badges': [{**badge_payload(badge), 'ends_at': None} for badge in obj.badges.all()] if obj else []}
