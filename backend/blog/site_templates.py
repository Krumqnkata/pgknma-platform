"""Ready pages from which a new one starts: „Прием“, „Клуб“, „Проект“, „Събитие“.

Each is ordinary data of a page (blog/site_pages.py). The texts say what should be written there, so
that a person who has never made a page only replaces them. `{year}` is the year of the coming summer.
"""

import copy
from datetime import datetime, time, timedelta

from django.utils import timezone

from .site_pages import BLOCKS

TEMPLATES = {
    'priem': {
        'name': 'Прием', 'art': 'cap', 'about': 'Срокове, документи и въпроси за кандидатстване',
        'data': {
            'title': 'Прием {year}', 'label': 'За седмокласници', 'text': 'Срокове, документи и всичко, което трябва да знаете, за да учите в ПГКНМА.', 'art': 'cap',
            'blocks': [
                {'type': 'text', 'text': '## Какво предлагаме\n\nНапишете с две-три изречения кои специалности има през {year} г. и с какво са различни.\n\n> [!IMPORTANT]\n> Тук сложи най-важното, например минималния бал от миналата година.'},
                {'type': 'columns', 'rows': [
                    {'title': 'Първа специалност', 'text': 'Какво се учи и за какво подготвя.'}, {'title': 'Втора специалност', 'text': 'Какво се учи и за какво подготвя.'},
                ]},
                {'type': 'timeline', 'rows': [
                    {'when': 'Юли', 'title': 'Подаване на документи', 'text': 'Къде, в колко часа и какво да носите.'}, {'when': 'Юли', 'title': 'Обявяване на класирането', 'text': ''},
                    {'when': 'Юли', 'title': 'Записване', 'text': 'Срокът и нужните оригинали.'},
                ]},
                {'type': 'questions', 'title': 'Често питат', 'rows': [
                    {'question': 'Какъв бал ми трябва?', 'answer': 'Отговорът.'}, {'question': 'Има ли общежитие?', 'answer': 'Отговорът.'},
                ]},
                {'type': 'map', 'place': None}, {'type': 'button', 'label': 'Попитай ни', 'link': '/contact'},
            ],
        },
    },
    'klub': {
        'name': 'Клуб', 'art': 'robot', 'about': 'За какво е клубът, кога се събира и форма за записване',
        'data': {
            'title': 'Клуб по …', 'label': 'Извънкласна дейност', 'text': 'Едно изречение за клуба: какво правим и за кого е.', 'art': 'robot',
            'blocks': [
                {'type': 'text', 'text': '## Какво правим\n\nОпишете с няколко изречения какво се случва на една сбирка.\n\n- Първо нещо\n- Второ нещо\n\n> [!TIP]\n> Не е нужно да имате опит. Елате и вижте.'},
                {'type': 'columns', 'rows': [{'title': 'Кога', 'text': 'Всеки вторник от 14:00 ч.'}, {'title': 'Къде', 'text': 'Кабинет 204'}, {'title': 'За кого', 'text': 'От 8. до 12. клас'}]},
                {'type': 'people', 'rows': [{'name': 'Име и фамилия', 'role': 'Ръководител на клуба'}]},
                {'type': 'form', 'title': 'Запишете се за клуба'},
            ],
        },
    },
    'proekt': {
        'name': 'Проект', 'art': 'rocket', 'about': 'Цели, етапи, екип и документи на проект',
        'data': {
            'title': 'Проект „…“', 'label': 'Проекти', 'text': 'Едно изречение: какво променя проектът и докога е.', 'art': 'rocket',
            'blocks': [
                {'type': 'text', 'text': '## За проекта\n\nПрограма, номер на договор, срок и стойност.\n\n## Цели\n\n1. Първа цел\n2. Втора цел'},
                {'type': 'timeline', 'rows': [{'when': 'Етап 1', 'title': 'Подготовка', 'text': ''}, {'when': 'Етап 2', 'title': 'Изпълнение', 'text': ''}, {'when': 'Етап 3', 'title': 'Резултати', 'text': ''}]},
                {'type': 'people', 'rows': [{'name': 'Име и фамилия', 'role': 'Ръководител на проекта'}]},
            ],
        },
    },
    'sabitie': {
        'name': 'Събитие', 'art': 'calendar', 'about': 'Отброяване, програма, място и записване',
        'data': {
            'title': 'Ден на …', 'label': 'Събитие', 'text': 'Кога, къде и защо да дойдете, с едно изречение.', 'art': 'calendar',
            'blocks': [
                {'type': 'countdown', 'title': 'Започваме след', 'date': '{date}', 'after': 'Събитието започна. Очакваме те!'},
                {'type': 'text', 'text': '## Какво ще има\n\nНяколко изречения за събитието.\n\n> [!DEADLINE]\n> Записването е до …'},
                {'type': 'timeline', 'rows': [{'when': '10:00', 'title': 'Откриване', 'text': ''}, {'when': '10:30', 'title': 'Първа част', 'text': ''}, {'when': '12:00', 'title': 'Закриване', 'text': ''}]},
                {'type': 'map', 'place': None}, {'type': 'form', 'title': 'Запишете се за събитието'},
            ],
        },
    },
}


def _start(schema, given):
    """A field with what it starts with where the template says nothing."""
    if schema['type'] == 'rows':
        rows = given if given is not None else schema.get('default', [])
        return [{key: _start(inner, row.get(key)) for key, inner in schema['fields'].items()} for row in rows]
    if given is not None:
        return given
    if schema['type'] in ('media', 'words'):
        return []
    if schema['type'] == 'switch':
        return False
    return copy.deepcopy(schema.get('default', next(iter(schema['options'])) if schema['type'] == 'choice' else ''))


def page_from(name):
    """The data of a new page from a template, or None when there is no such."""
    if name not in TEMPLATES:
        return None
    today = timezone.localdate()
    year = str(today.year + (today.month > 8))
    day = timezone.make_aware(datetime.combine(today + timedelta(days=30), time(10, 0))).isoformat()

    def fill(value):
        if isinstance(value, str):
            return value.replace('{year}', year).replace('{date}', day)
        if isinstance(value, list):
            return [fill(item) for item in value]
        return {key: fill(item) for key, item in value.items()} if isinstance(value, dict) else value

    data = fill(copy.deepcopy(TEMPLATES[name]['data']))
    data['blocks'] = [
        {'type': block['type'], **{key: _start(schema, block.get(key)) for key, schema in BLOCKS[block['type']]['fields'].items()}} for block in data['blocks']
    ]
    return {'picture': '', 'slug': '', 'published': False, 'visible_from': '', 'visible_until': '', **data}
