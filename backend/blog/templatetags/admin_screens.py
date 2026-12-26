"""What the forms of the admin share: „Запази“, and the menu „⋯“ with everything else that can be done with a record."""

from django import template
from django.contrib.admin.templatetags.admin_urls import add_preserved_filters, admin_urlname, admin_urlquote
from django.urls import NoReverseMatch, reverse

from blog.admin_titles import add_label, lower_noun

register = template.Library()

# What can be done with the ticked rows: the short name, the icon, the look, and what is said after it. With words
# after it „Върни“ is offered for a few seconds; without them the action has a screen of its own or acts at once.
BULK = {
    'approve_selected': ('Одобри', 'check', 'ok', 'Одобрени'),
    'reject_selected': ('Откажи', 'close', 'no', 'Отказани'),
    'approve_rules': ('Одобри', 'check', 'ok', 'Одобрени'),
    'reject_rules': ('Отхвърли', 'close', 'no', 'Отхвърлени'),
    'publish_selected': ('Одобри и публикувай', 'check', 'ok', ''),
    'mark_reviewed': ('Наред са', 'check', 'ok', 'Отбелязани като наред'),
    'mark_handled': ('Готово', 'check', 'ok', 'Отбелязани като готови'),
    'mark_resolved': ('Решени', 'check', 'ok', 'Отбелязани като решени'),
    'show_on_site': ('Покажи на сайта', 'visibility', '', 'Показани на сайта'),
    'hide_from_site': ('Скрий от сайта', 'visibility_off', '', 'Скрити от сайта'),
    'switch_on': ('Включи', 'toggle_on', '', 'Включени'),
    'switch_off': ('Изключи', 'toggle_off', '', 'Изключени'),
    'activate': ('Включи', 'toggle_on', '', 'Включени'),
    'deactivate': ('Изключи', 'toggle_off', '', 'Изключени'),
    'hide_reported': ('Скрий', 'visibility_off', 'no', 'Скрити'),
    'restore_messages': ('Възстанови', 'restore', '', 'Възстановени'),
    'delete_selected': ('Изтрий', 'delete', 'no', 'Изтрити'),
    'delete_by_date': ('Изтрий по-старите…', 'event_busy', '', ''),
    'revoke_selected_sessions': ('Прекрати', 'logout', 'no', ''),
    'revoke_sessions': ('Прекрати', 'logout', 'no', ''),
    'delete_expired_sessions': ('Изтрий изтеклите', 'delete_sweep', '', ''),
    'adjust_points': ('Дай или вземи точки', 'stars', '', ''),
    'award_selected_badge': ('Дай значка', 'workspace_premium', '', ''),
    'reset_selected_avatars': ('Махни снимката', 'no_photography', '', ''),
    'regenerate_ai_summary': ('ИИ резюме наново', 'auto_awesome', '', ''),
    'process_again': ('Обработи пак', 'refresh', '', ''),
    'share_selected_in_team_chat': ('Сподели в екипния чат', 'send', '', ''),
    'share_selected_in_team_chat_discussion': ('Сподели в дискусия', 'forum', '', ''),
    'export_selected_profiles_pdf': ('Изтегли PDF', 'picture_as_pdf', '', ''),
    'promote_to_next_academic_year': ('Към следващата учебна година', 'upgrade', '', ''),
    'deactivate_profiles': ('Деактивирай', 'person_off', '', ''),
    'reactivate_profiles': ('Възстанови', 'person_check', '', ''),
    'send_system_valentine': ('Изпрати валентинка', 'favorite', '', ''),
    'regenerate_access_codes': ('Нов код за достъп', 'key', '', ''),
    'reset_pins': ('Нулирай PIN', 'pin', '', ''),
    'make_active': ('Направи активна', 'check_circle', '', ''),
    'archive_campaigns': ('Архивирай', 'archive', '', ''),
    'restore_campaigns': ('Извади от архива', 'unarchive', '', ''),
    'export_reported_valentines': ('Модерираните в CSV', 'download', '', ''),
    'export_valentine_stats': ('Статистика в CSV', 'download', '', ''),
}


@register.simple_tag(takes_context=True)
def can_be_saved(context):
    """False for a record that is only looked at: „Запази“ would have nothing to save."""
    form = context.get('adminform')
    if form is None or form.form.fields:
        return True
    for inline in context.get('inline_admin_formsets') or ():
        technical = {'id', 'DELETE', getattr(getattr(inline.formset, 'fk', None), 'name', '')}
        if inline.has_add_permission or any(set(row.fields) - technical for row in inline.formset.forms):
            return True
    return False


def _shares(context, original):
    """„Сподели в екипния чат“ and the discussions about the record (blog/templatetags/team_chat.py)."""
    from .team_chat import team_chat_discussion_url, team_chat_share_to_discussion_url, team_chat_share_url

    request = context['request']
    return [
        {'title': title, 'icon': icon, 'link': link} for title, icon, link in (
            ('Сподели в екипния чат', 'send', team_chat_share_url(request, original)),
            ('Сподели в дискусия', 'quick_phrases', team_chat_share_to_discussion_url(request, original)),
            ('Дискусии за записа', 'forum', team_chat_discussion_url(request, original)),
        ) if link
    ]


@register.simple_tag(takes_context=True)
def record_menu(context):
    """The rows of „⋯“ next to „Запази“, the dangerous one last."""
    original, opts = context.get('original'), context.get('opts')
    rows = [
        {'title': action['title'], 'icon': action.get('icon') or 'bolt', 'link': action['path']}
        for action in context.get('actions_detail') or () if action.get('path')
    ]
    if not context.get('change') or original is None or opts is None:
        return rows

    def address(name, *args):
        try:
            return add_preserved_filters(context, reverse(admin_urlname(opts, name), args=args))
        except NoReverseMatch:  # a screen that has no such page
            return None

    if context.get('has_absolute_url') and context.get('show_view_on_site'):
        rows.append({'title': 'Виж на сайта', 'icon': 'open_in_new', 'link': context['absolute_url'], 'blank': True})
    if context.get('show_history'):
        rows.append({'title': 'История на промените', 'icon': 'history', 'link': address('history', admin_urlquote(original.pk))})
    rows += _shares(context, original)
    if context.get('has_add_permission') and getattr(context['adminform'].model_admin, 'show_add_link', True):
        rows.append({'title': add_label(opts), 'icon': 'add', 'link': address('add')})
    if context.get('has_delete_permission') and context.get('show_delete', True):
        rows.append({
            'title': f'Изтрий {lower_noun(opts.verbose_name)}', 'icon': 'delete', 'danger': True, 'link': address('delete', admin_urlquote(original.pk)),
        })
    return [row for row in rows if row['link']]


@register.simple_tag
def bulk_buttons(action_form):
    """The actions for the ticked rows: a few as buttons, the rest in „Още“. „Изтрий“ is always seen."""
    rows = []
    for name, description in action_form.fields['action'].choices:
        if name:
            label, icon, tone, done = BULK.get(name, (str(description), 'bolt', '', ''))
            rows.append({'name': name, 'title': str(description), 'label': label, 'icon': icon, 'tone': tone, 'done': done})
    shares = [row for row in rows if row['name'].startswith('share_')]
    deletion = [row for row in rows if row['name'] == 'delete_selected']
    own = [row for row in rows if row not in shares and row not in deletion]
    return {'shown': own[:2] + deletion, 'more': own[2:] + shares}


@register.simple_tag
def newest_record(model_admin):
    """The list asks later whether something newer has come (admin_lists.js)."""
    return model_admin.newest()


@register.simple_tag(takes_context=True)
def journal_days(context, entries):
    from blog.admin_journal import feed

    return feed(entries, context['request'])


@register.simple_tag(takes_context=True)
def record_history(context, record):
    from blog.admin_journal import history

    return history(record, context['request'])
