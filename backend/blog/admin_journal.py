"""„Журнал на действията“ as a feed: „Крум промени страницата „ИТ клуб“ преди 2 часа“, by days.

The rows are the usual LogEntry of Django; the search, the filters and the pages are those of its list. The history
of one record (templates/admin/object_history.html) is drawn with the same rows.
"""

import re
from datetime import timedelta

from django.contrib import admin
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.text import Truncator, capfirst
from django_admin_logs.admin import LogEntryAdmin as _BaseLogEntryAdmin  # it registers its own first
from unfold.admin import ModelAdmin

from .admin_people import ago, full_name, person, person_link, user_avatar
from .admin_titles import definite, lower_noun

TOGETHER = timedelta(minutes=30)  # the same kind of work, one thing after another, is one row
NAMES_SHOWN = 6
HISTORY_LENGTH = 200

# What Django writes says how the record was saved; these say what the person did.
DECISIONS = {
    'Одобрено.': ('одобри', 'check'),
    'Отказано.': ('отказа', 'close'),
    'Включена.': ('включи', 'toggle_on'),
    'Изключена.': ('изключи', 'toggle_off'),
    'Показано на сайта.': ('показа на сайта', 'visibility'),
    'Скрито от сайта.': ('скри от сайта', 'visibility_off'),
    'Отбелязано като готово.': ('отбеляза като готово', 'check'),
    'Отбелязан като наред след маркиране от ИИ.': ('прегледа и остави', 'check'),
}
STATUS = re.compile(r' \((?:Одобрено|Отхвърлено|Чакащо одобрение)\)$')  # songs and memes have it in their name
KINDS = {ADDITION: ('добави', 'add', 'is-added'), CHANGE: ('промени', 'edit', ''), DELETION: ('изтри', 'delete', 'is-deleted')}


def _words(entry):
    """The verb, its icon and look, and the details that are worth a line."""
    message = entry.get_change_message()
    if message in DECISIONS:
        verb, icon = DECISIONS[message]
        return verb, icon, {'check': 'is-added', 'close': 'is-deleted'}.get(icon, ''), ''
    verb, icon, look = KINDS.get(entry.action_flag, KINDS[CHANGE])
    if entry.action_flag != CHANGE:
        return verb, icon, look, '' if message in ('', 'Добавено.') else message
    for start in ('Променени: ', 'Променени ', 'Променено: '):
        if message.startswith(start) and message.count('.') < 2:
            message = capfirst(message.removeprefix(start).removesuffix('.'))
    return verb, icon, look, message


def day_title(day):
    today = timezone.localdate()
    if day == today:
        return 'Днес'
    if day == today - timedelta(days=1):
        return 'Вчера'
    return capfirst(date_format(day, 'l, j F' if day.year == today.year else 'l, j F Y').lower())


def _names(entry):
    """What the record is called: „страницата“, and many of them: „страници“."""
    model = entry.content_type and entry.content_type.model_class()
    if model is None:
        return 'запис', 'записи'
    return definite(model._meta.verbose_name), lower_noun(model._meta.verbose_name_plural)


def feed(entries, request):
    """[{'title': 'Днес', 'rows': […]}] from entries that come the newest first."""
    days = []
    for entry in entries:
        moment = timezone.localtime(entry.action_time)
        if not days or days[-1]['day'] != moment.date():
            days.append({'day': moment.date(), 'title': day_title(moment.date()), 'rows': []})
        rows = days[-1]['rows']
        verb, icon, look, details = _words(entry)
        key = (entry.user_id, entry.content_type_id, verb)
        if not rows or rows[-1]['key'] != key or rows[-1]['since'] - entry.action_time > TOGETHER:
            rows.append({
                'key': key, 'verb': verb, 'icon': icon, 'look': look, 'names': _names(entry), 'when': ago(entry.action_time), 'hour': f'{moment:%H:%M}',
                'user': entry.user, 'name': full_name(entry.user), 'picture': user_avatar(entry.user, 'is-medium'), 'url': person_link(request, entry.user),
                'records': {}, 'details': [], 'times': 0,
            })
        row = rows[-1]
        row['since'] = entry.action_time
        row['times'] += 1
        name = STATUS.sub('', entry.object_repr)
        row['records'].setdefault(name, {  # by name: some pages are logged with their address, some with a number
            'name': Truncator(name).chars(110), 'url': None if entry.is_deletion() else entry.get_admin_url(),
        })
        if details and details not in row['details']:
            row['details'].append(details)
    for day in days:
        for row in day['rows']:
            row['records'] = list(row['records'].values())
            row['shown'], row['more'] = row['records'][:NAMES_SHOWN], row['records'][NAMES_SHOWN:]
            row['details'] = row['details'] if len(row['records']) == 1 else []
    return days


def history(record, request):
    """The feed of one record, the newest first."""
    entries = LogEntry.objects.filter(
        object_id=str(record.pk), content_type=ContentType.objects.get_for_model(record, for_concrete_model=False),
    ).select_related('user__userprofile', 'content_type').order_by('-action_time', '-pk')
    return feed(entries[:HISTORY_LENGTH], request)


if admin.site.is_registered(LogEntry):
    admin.site.unregister(LogEntry)


@admin.register(LogEntry)
class LogEntryAdmin(_BaseLogEntryAdmin, ModelAdmin):
    list_select_related = ('user__userprofile', 'content_type')
    list_display = ('action_time_display', 'who', 'action_message', 'content_type_display', 'object_link')
    list_per_page = 60
    actions = None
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
        # Long change lists („Променени … и …“) are cut; the full text is in the tooltip.
        message = super().action_message(obj)
        short = Truncator(message).chars(80)
        if short == message:
            return message
        return format_html('<span title="{}">{}</span>', message, short)

    @admin.display(description='Запис')
    def object_link(self, obj):
        return super().object_link(obj)
