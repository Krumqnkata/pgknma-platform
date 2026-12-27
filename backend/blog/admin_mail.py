"""„Имейли“ in the settings: who sends the letters of the site, with which key, and whether they go out.

The words of the letters are with the other texts of the site (admin_site.py, letters.py).
"""

from email.utils import parseaddr

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from unfold.admin import ModelAdmin
from unfold.decorators import action as unfold_action
from unfold.widgets import UnfoldAdminPasswordWidget, UnfoldBooleanSwitchWidget

from . import mailing
from .ai.secrets import decrypt, encrypt
from .models import MailSettings
from .system_status import ago

TESTS_AN_HOUR = 5  # they count towards the letters that may be sent in a day


def may_test(user):
    cache.add(f'mail-test:{user.pk}', 0, 3600)
    return cache.incr(f'mail-test:{user.pk}') <= TESTS_AN_HOUR


class MailSettingsForm(forms.ModelForm):
    api_key = forms.CharField(
        required=False, label='Ключ на Resend', max_length=300, strip=True, widget=UnfoldAdminPasswordWidget(attrs={'autocomplete': 'new-password'}),
    )
    forget_key = forms.BooleanField(
        required=False, label='Махни ключа', help_text='Пак се ползва този от настройките на сървъра.', widget=UnfoldBooleanSwitchWidget,
    )
    person = None  # who has the form open (MailSettingsAdmin.get_form)
    key_works = False

    class Meta:
        model = MailSettings
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        name, address = mailing.sender_of(self.instance)
        for field, value in (('sender_name', name), ('sender_address', address), ('reply_to', mailing.reply_to_of(self.instance))):
            if field in self.fields:
                self.initial[field] = value
                self.fields[field].required = True
        if 'sender_address' in self.fields:
            self.fields['sender_address'].help_text = f'Само адрес @{self.domain()}. Друг домейн Resend не пуска.'
        if 'api_key' in self.fields:
            own = self.instance.api_key_encrypted
            if own and decrypt(own):
                self.fields['api_key'].help_text = 'Има записан ключ. Не се показва. Попълни само ако искаш да го смениш.'
            elif own:
                self.fields['api_key'].help_text = 'Записаният ключ не може да се прочете (сменен е SECRET_KEY). Въведи го отново.'
            else:
                self.fields['api_key'].help_text = (
                    'Сега се ползва ключът от настройките на сървъра. Попълни само ако искаш друг.' if settings.RESEND_API_KEY else 'Взима се от resend.com → API Keys. Пази се шифрован и след запис не се показва.'
                )

    @staticmethod
    def domain():
        return parseaddr(settings.DEFAULT_FROM_EMAIL)[1].partition('@')[2]

    def clean_sender_name(self):
        name = ' '.join(self.cleaned_data['sender_name'].split())
        if any(sign in name for sign in '<>"@\\'):
            raise ValidationError('Без знаците < > " @ и \\.')
        return name

    def clean_sender_address(self):
        address = self.cleaned_data['sender_address'].strip().lower()
        if address.partition('@')[2] != self.domain():
            raise ValidationError(f'Адресът трябва да завършва на @{self.domain()}.')
        return address

    def clean(self):
        """A new key is kept only when a letter has gone with it, so that a mistake does not stop the letters."""
        cleaned = super().clean()
        key = cleaned.get('api_key')
        if not key or self.errors:
            return cleaned
        if not self.person.email:
            self.add_error('api_key', 'Ключът се проверява с пробен имейл до теб, а в профила ти няма адрес. Сложи го и опитай пак.')
        elif not may_test(self.person):
            self.add_error('api_key', 'Твърде много проби за един час. Опитай по-късно.')
        else:
            try:
                mailing.send_test(self.person.email, self.person.username, key=key)
                self.key_works = True
            except Exception as exc:  # noqa: BLE001 - whatever the service answers
                self.add_error('api_key', f'С този ключ пробният имейл не тръгна, затова не е записан. {mailing.trouble_of(exc).words}')
        return cleaned

    def save(self, commit=True):
        if self.cleaned_data.get('api_key'):
            self.instance.api_key_encrypted = encrypt(self.cleaned_data['api_key'])
        elif self.cleaned_data.get('forget_key'):
            self.instance.api_key_encrypted = ''
        mailing.leave_to_server(self.instance)
        return super().save(commit)


@admin.register(MailSettings)
class MailSettingsAdmin(ModelAdmin):
    form = MailSettingsForm
    readonly_fields = ('health', 'words')
    actions_submit_line = ('save_and_try',)
    fieldsets = (
        ('Тръгват ли', {'fields': ('health',)}),
        ('Кой ги праща', {'fields': ('sender_name', 'sender_address', 'reply_to')}),
        ('Какво пише в тях', {'fields': ('words',)}),
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @staticmethod
    def _key_fields(request, obj):
        """Only for people with full access: with their own key somebody could read the letters that open other accounts."""
        if not request.user.is_superuser:
            return ()
        both = obj is not None and obj.api_key_encrypted and settings.RESEND_API_KEY  # so there is one to go back to
        return ('api_key', 'forget_key') if both else ('api_key',)

    def get_fieldsets(self, request, obj=None):
        fields = self._key_fields(request, obj)
        return (*self.fieldsets, ('Връзка с Resend', {
            'description': 'Resend е услугата, която доставя имейлите. Новият ключ се записва само ако пробният имейл с него тръгне.', 'fields': fields,
        })) if fields else self.fieldsets

    def get_form(self, request, obj=None, change=False, **kwargs):
        """A field that is not shown must not be there at all, or it would be taken from a request made by hand."""
        hidden = {name: None for name in ('api_key', 'forget_key') if name not in self._key_fields(request, obj)}
        return type('PersonsForm', (super().get_form(request, obj, change=change, **kwargs),), {'person': request.user, **hidden})

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        MailSettings.objects.get_or_create(pk=1)
        return redirect('admin:blog_mailsettings_change', 1)

    @admin.display(description='Състояние')
    def health(self, obj):
        from .admin import status_badge

        now = timezone.now()
        if not mailing.key_of(obj):
            state, text = status_badge('Липсва ключ', 'danger'), 'Без ключ за Resend не тръгва нито един имейл.'
        elif mailing.is_failing(obj):
            state, text = status_badge('Не тръгват', 'danger'), f'Последният опит {ago(obj.last_error_at, now)} не успя. {obj.last_error}'
        elif obj.last_sent_at:
            state, text = status_badge('Тръгват', 'ok'), f'Последният тръгна {ago(obj.last_sent_at, now)}. Днес: {mailing.sent_today(obj, now)}.'.replace('..', '.')  # „преди 5 мин.“
        else:
            state, text = status_badge('Още няма', 'muted'), 'Още не е пращан имейл. Натисни „Запази и ми прати пробен“.'
        return format_html(
            '<span class="mail-state">{} <span>{}</span></span><small class="mail-note">{}</small>', state, text,
            'Безплатният план на Resend пуска по 100 имейла на ден и 3000 на месец. Денят им започва в 2 часа през нощта, лятото в 3.',
        )

    @admin.display(description='Текстове')
    def words(self, obj):
        return format_html(
            '<a class="mail-words" href="{}"><span class="material-symbols-outlined" aria-hidden="true">edit_note</span>Промени текстовете</a><small class="mail-note">{}</small>',
            reverse('admin:blog_sitecontent_edit', args=('mail',)), 'Шест имейла: при регистрация, спиране и изтриване на профил, и смяна на имейла.',
        )

    # ---------- „Запази и ми прати пробен“ ----------

    @unfold_action(description='Запази и ми прати пробен', permissions=['try_sending'])
    def save_and_try(self, request, obj):
        request._try_sending = True  # Unfold calls this before the form is saved

    def has_try_sending_permission(self, request, object_id=None):
        return self.has_change_permission(request)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        request._key_works = form.key_works

    def response_change(self, request, obj):
        if request._key_works:
            self.message_user(request, f'Новият ключ работи и е записан. Пробният имейл тръгна към {request.user.email}.', messages.SUCCESS)
        elif getattr(request, '_try_sending', False):
            self._try(request)
        return super().response_change(request, obj)

    def _try(self, request):
        address = request.user.email
        if not address:
            return self.message_user(request, 'В профила ти няма имейл, затова няма къде да пратим пробния.', messages.WARNING)
        if not may_test(request.user):
            return self.message_user(request, 'Твърде много проби за един час. Опитай по-късно.', messages.WARNING)
        try:
            mailing.send_test(address, request.user.username)
        except Exception as exc:  # noqa: BLE001 - whatever the service answers
            return self.message_user(request, f'Пробният имейл не тръгна. {mailing.trouble_of(exc).words}', messages.ERROR)
        return self.message_user(request, f'Пробният имейл тръгна към {address}. Ако го няма до минута, виж в „Спам“.', messages.SUCCESS)
