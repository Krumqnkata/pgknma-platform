"""Forms with the site next to them, and the fields that such a form has instead of plain lists.

The site itself draws the preview (frontend/src/components/preview/RecordPreview.tsx) from what
static/admin/js/record_preview.js reads in the form.
"""

from itertools import count

from django import forms
from django.conf import settings
from django.template.loader import render_to_string
from django.utils.text import slugify

from .game_icons import game_icons, icon_svg, reward_art

GAME_ART = f'{settings.STATIC_URL}admin/css/game_art.css?v=20261226b'
_LATIN = str.maketrans({
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o',
    'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'h', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'sht', 'ъ': 'a', 'ь': 'y', 'ю': 'yu', 'я': 'ya',
})


def own_key(model, field, title):
    """A free key from the name: „Гласът на учениците“ → „glasat-na-uchenitsite“."""
    base = slugify(title.lower().translate(_LATIN))[:model._meta.get_field(field).max_length - 5].strip('-') or model._meta.model_name
    taken = set(model._default_manager.filter(**{f'{field}__startswith': base}).values_list(field, flat=True))
    return base if base not in taken else next(key for key in (f'{base}-{number}' for number in count(2)) if key not in taken)


class _TemplateWidget:
    """Drawn with a template of the project; the renderer of the forms looks only inside the apps."""

    def render(self, name, value, attrs=None, renderer=None):
        return render_to_string(self.template_name, self.get_context(name, value, attrs))


class ChipsWidget(_TemplateWidget, forms.RadioSelect):
    """A few choices, all of them seen at once, instead of a list that has to be opened."""

    template_name = 'admin/chips.html'


class IconWidget(_TemplateWidget, forms.TextInput):
    template_name = 'admin/icon_picker.html'

    def get_context(self, name, value, attrs):
        icons = [{'name': key, 'label': icon['label'], 'svg': icon_svg(key)} for key, icon in game_icons().items()]
        if value and value not in game_icons():  # typed by hand once: it stays, until somebody chooses another
            icons.insert(0, {'name': value, 'label': f'Сегашната ({value})', 'svg': icon_svg(value)})
        return {'widget': {'name': name}, 'icons': icons, 'chosen': value or 'award'}


class RewardCardsWidget(_TemplateWidget, forms.CheckboxSelectMultiple):
    """The rewards with their look, instead of two lists with arrows between them."""

    template_name = 'admin/reward_cards.html'

    def get_context(self, name, value, attrs):
        from .models import DigitalReward

        chosen = {str(item) for item in value or ()}
        return {'widget': {'name': name}, 'rewards': [
            {'id': reward.pk, 'title': reward.title, 'kind': reward.get_kind_display(), 'art': reward_art(reward), 'checked': str(reward.pk) in chosen, 'off': not reward.active}
            for reward in DigitalReward.objects.order_by('kind', 'title')
        ]}


class PreviewFormMixin:
    """The site next to the form. `preview_kind` is what it draws: event, poll, notification, mission, badge or reward."""

    change_form_template = 'admin/form_with_preview.html'
    whole_page = True  # never in the panel on the side: the preview needs the room
    preview_kind = ''
    # The words of a field where those of the model are not enough: {'title': 'Име'} or {'title': ('Име', 'какво се пише')}.
    # The help is always the one from here, so „Име на събитието.“ is not under „Име“.
    field_words = {}
    chips = ()  # fields with a few choices, shown as buttons
    show_when = {}  # {'display_text': ('kind', ('user_title',))}: the field is there only for these choices

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if field is not None:
            self._put_words(db_field.name, field)
        return field

    def formfield_for_choice_field(self, db_field, request, **kwargs):
        if db_field.name in self.chips:
            choices = db_field.get_choices(include_blank=False)
            kwargs.update(widget=ChipsWidget(), choices=choices)
            if not db_field.has_default():
                kwargs['initial'] = choices[0][0]  # as the first row of a list is chosen by itself
        return super().formfield_for_choice_field(db_field, request, **kwargs)

    def _put_words(self, name, field):
        words = self.field_words.get(name, ())
        label, help_text = (words, '') if isinstance(words, str) else (*words, '', '')[:2]
        field.help_text = help_text
        if label:
            field.label = label

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)
        for name in form.declared_fields:  # those that the form adds by itself
            if name in self.field_words and name in form.base_fields:
                self._put_words(name, form.base_fields[name])
        return form

    def preview_data(self, request, obj):
        """What the preview needs and the form does not have."""
        return {}

    def site_link(self, obj):
        """Where the record is on the site, or '' while it is not there."""
        return ''

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        context.update(
            preview_kind=self.preview_kind, preview_data=self.preview_data(request, obj), show_when=self.show_when,
            site_link=self.site_link(obj) if obj else '',
        )
        return super().render_change_form(request, context, add=add, change=change, form_url=form_url, obj=obj)


class OwnKeyMixin:
    """The key of a badge, a mission or a reward is made from its name. People never see it."""

    key_field = 'slug'

    def get_exclude(self, request, obj=None):
        return (*(super().get_exclude(request, obj) or ()), self.key_field)

    def save_model(self, request, obj, form, change):
        if not getattr(obj, self.key_field):
            setattr(obj, self.key_field, own_key(self.model, self.key_field, obj.title))
        super().save_model(request, obj, form, change)
