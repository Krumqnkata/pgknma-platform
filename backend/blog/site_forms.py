"""„Форма за записване“: a block of a page with questions, for a club, a competition or an event.

The questions stand in the block; what people send is in FormAnswer and is seen only in the admin
(„Отговори от форми“). Every answer is deleted by itself after the days chosen in the form.
"""

import re
import secrets
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import FormAnswer, SitePage
from .site_content import _PHONE, choice, is_email, long, moment, read_moment, rows, text, words

KINDS = {
    'short': 'Кратък отговор', 'long': 'Дълъг отговор', 'email': 'Имейл', 'phone': 'Телефон', 'choice': 'Избор на едно', 'many': 'Избор на няколко', 'yes': 'Отметка „да“',
}
KEEP = {'30': '1 месец', '90': '3 месеца', '180': '6 месеца', '365': '1 година'}
LONGEST = {'short': 200, 'long': 2000, 'email': 120, 'phone': 30}
MOST_ANSWERS = 2000

FIELDS = {
    'title': text('Заглавие', 100, placeholder='Например: Запишете се за клуба по роботика'),
    'text': long('Обяснение', 600, optional=True),
    'questions': rows('Въпроси', 'въпрос', 20, {
        'label': text('Въпрос', 160), 'kind': choice('Как се отговаря', KINDS),
        'options': words('Отговори за избор', 15, 80, optional=True, help='Само за „Избор на едно“ и „Избор на няколко“.'),
        'required': {'type': 'switch', 'label': 'Задължителен'},
    }, least=1, keep=('key',), default=[{'label': 'Име и фамилия', 'kind': 'short', 'required': True}, {'label': 'Клас', 'kind': 'short', 'required': True}]),
    'button': text('Надпис на бутона', 40, default='Запишете се'),
    'thanks': long('Какво пише след изпращане', 300, default='Получихме записването ви. Ще се свържем с вас.'),
    'closes': moment('Приема отговори до', optional=True, help='Празно: докато страницата е на сайта.'),
    'most': {'type': 'number', 'label': 'Най-много записани', 'max': MOST_ANSWERS, 'optional': True, 'help': 'Празно: без ограничение.'},
    'who': choice('Кой може да попълва', {'all': 'Всеки', 'members': 'Само с профил в сайта, по веднъж'}),
    'keep': choice('Колко се пазят отговорите', KEEP, default='90', help='След това се изтриват сами. Избери най-краткото, което ти стига.'),
}

# The policy forbids asking for these on the site.
_FORBIDDEN = re.compile(r'\bегн\b|парол|лична карта|номер на карта|банков|диагноз|заболяван', re.IGNORECASE)


def prepare(found, given, path, errors):
    """The parts of a checked block that a person does not type: names for the form and its questions."""
    key = str(given.get('key') or '')
    found['key'] = key if re.fullmatch(r'[0-9a-f]{8}', key) else secrets.token_hex(4)
    used = set()
    for index, question in enumerate(found['questions'] if isinstance(found.get('questions'), list) else ()):
        if not re.fullmatch(r'[0-9a-f]{6}', question.get('key', '')) or question['key'] in used:
            question['key'] = secrets.token_hex(3)
        used.add(question['key'])
        place = '.'.join(map(str, (*path, 'questions', index)))
        if _FORBIDDEN.search(str(question['label'])):
            errors[f'{place}.label'] = 'Такива данни не се събират през сайта. Поискай ги на място в училището.'
        if question['kind'] in ('choice', 'many') and len(question['options']) < 2 and f'{place}.options' not in errors:
            errors[f'{place}.options'] = 'Напиши поне два отговора.'


def _whole(block):
    """A form saved before a field was added here has its first value."""
    return {**{key: field.get('default', '') for key, field in FIELDS.items()}, **block}


def _state(block, page):
    """„open“, „closed“ (its time has passed) or „full“."""
    closes = read_moment(block['closes'])
    if closes and closes <= timezone.now():
        return 'closed'
    if block['most'] and page is not None and page.pk and FormAnswer.objects.filter(page=page, form=block['key']).count() >= block['most']:
        return 'full'
    return 'open'


def shown(block, page):
    """The form as the site draws it."""
    block = _whole(block)
    return {
        **{key: block[key] for key in ('type', 'key', 'title', 'text', 'questions', 'button', 'thanks', 'closes', 'who')},
        'keep': KEEP[block['keep']], 'state': _state(block, page),
    }


def _read(question, value):
    kind = question['kind']
    if kind == 'many':
        chosen = [option for option in question['options'] if isinstance(value, list) and option in value]
        if question['required'] and not chosen:
            raise ValidationError('Изберете поне едно.')
        return chosen
    if kind == 'yes':
        if question['required'] and value is not True:
            raise ValidationError('Нужна е отметката.')
        return 'Да' if value is True else 'Не'
    value = value.strip() if isinstance(value, str) else ''
    if not value:
        if question['required']:
            raise ValidationError('Изберете отговор.' if kind == 'choice' else 'Попълнете това поле.')
        return ''
    if kind == 'choice':
        if value not in question['options']:
            raise ValidationError('Изберете от списъка.')
        return value
    if len(value) > LONGEST[kind]:
        raise ValidationError(f'Най-много {LONGEST[kind]} знака.')
    if kind == 'email' and not is_email(value):
        raise ValidationError('Този имейл изглежда непълен. Проверете за @.')
    if kind == 'phone' and not _PHONE.fullmatch(value):
        raise ValidationError('Телефонът може да има само цифри, интервали и „+“.')
    return value if kind == 'long' else ' '.join(value.split())


class FormRefused(Exception):
    """The whole form is refused; `words` are for the person."""

    def __init__(self, words):
        super().__init__(words)
        self.words = words


def send(page, key, given, user):
    """Check and keep an answer. Raises ValidationError with {question: message} or FormRefused."""
    block = next((_whole(block) for block in page.blocks if block['type'] == 'form' and block['key'] == key), None)
    if block is None:
        raise FormRefused('Тази форма вече я няма. Презаредете страницата.')
    if block['who'] == 'members' and user is None:
        raise FormRefused('Влезте в профила си, за да попълните формата.')
    answers, errors = [], {}
    for question in block['questions']:
        try:
            answers.append({'question': question['label'], 'answer': _read(question, given.get(question['key']))})
        except ValidationError as exc:
            errors[question['key']] = exc.messages
    if errors:
        raise ValidationError(errors)
    with transaction.atomic():
        SitePage.objects.select_for_update().get(pk=page.pk)  # the last free place is only one
        state = _state(block, page)
        if state != 'open':
            raise FormRefused('Местата свършиха.' if state == 'full' else 'Записването приключи.')
        if block['who'] == 'members' and FormAnswer.objects.filter(page=page, form=key, user=user).exists():
            raise FormRefused('Вече си попълнил(а) тази форма с този профил.')
        return FormAnswer.objects.create(
            page=page, form=key, title=block['title'], answers=answers, user=user, delete_on=timezone.localdate() + timedelta(days=int(block['keep'])),
        )
