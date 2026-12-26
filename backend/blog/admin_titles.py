"""Bulgarian page titles and „+ Нов …“ labels for every admin screen.

Django builds titles like „Изберете Публикация за промяна“ and „Добави
Публикация“. These helpers give „Публикации“ and „Нова публикация“ instead,
from the model's own verbose names, so a new model needs nothing extra.
"""

import re

from django.utils.text import capfirst

_CYRILLIC_WORD = re.compile(r'[а-яёА-ЯЁ]+')


def _is_cyrillic_word(word):
    return bool(_CYRILLIC_WORD.fullmatch(word))


def _head_word(name):
    """The first ordinary Bulgarian word, skipping „ИИ“ or „Push“."""
    for word in name.split():
        if _is_cyrillic_word(word) and not word.isupper():
            return word.lower()
    return ''


def _new_word(opts):
    name = str(opts.verbose_name)
    if name == str(opts.verbose_name_plural):
        return 'Нови'  # „Настройки“ is the same in both forms
    word = _head_word(name)
    if word.endswith(('ски', 'шки', 'цки')):
        return 'Нов'  # adjective: „Потребителски профил“
    if word.endswith(('а', 'я', 'ост', 'ест')):
        return 'Нова'  # „-ост“: „активност“
    if word.endswith(('о', 'е')):
        return 'Ново'
    return 'Нов'


def lower_noun(name):
    """„Публикация“ -> „публикация“; „ИИ чернова“ and „Push абонамент“ stay."""
    name = str(name)
    first = name.split(' ', 1)[0]
    if _is_cyrillic_word(first) and first[1:] == first[1:].lower():
        return name[:1].lower() + name[1:]
    return name


def add_label(opts):
    """„Нова публикация“, „Ново събитие“, „Нов коментар“."""
    return f'{_new_word(opts)} {lower_noun(opts.verbose_name)}'


def list_title(opts):
    """„Публикации“."""
    return capfirst(str(opts.verbose_name_plural))


def item_title(opts):
    """„Публикация“ (the record's own name is shown before it)."""
    return capfirst(str(opts.verbose_name))


# What does not follow the rule below: a whole name or its first word.
_DEFINITE = {'ден': 'деня', 'час': 'часа', 'текстове и менюта на сайта': 'текстовете и менютата на сайта'}


def definite(name):
    """„Страница“ -> „страницата“, „Коментар“ -> „коментара“, „Потребителски профил“ -> „потребителския профил“."""
    name = lower_noun(name)
    if name in _DEFINITE:
        return _DEFINITE[name]
    words = name.split(' ')
    for index, word in enumerate(words):
        if not _is_cyrillic_word(word) or word.isupper():
            continue  # „ИИ“, „Push“
        if word in _DEFINITE:
            words[index] = _DEFINITE[word]
        elif word.endswith(('ски', 'шки', 'цки')):
            words[index] = f'{word[:-1]}ия'
        elif word.endswith('ван'):
            words[index] = f'{word}ия'
        elif word.endswith('ен') and len(words) > 1:
            words[index] = f'{word[:-2]}ния'
        elif word.endswith(('а', 'я', 'ст')):
            words[index] = f'{word}та'
        elif word.endswith(('о', 'е')):
            words[index] = f'{word}то'
        elif word.endswith('и'):
            words[index] = f'{word}те'
        elif word.endswith('й'):
            words[index] = f'{word[:-1]}я'
        elif word.endswith('тел'):
            words[index] = f'{word}я'
        else:
            words[index] = f'{word}а'
        break
    return ' '.join(words)
