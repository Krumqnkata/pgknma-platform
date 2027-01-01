"""The letters that the site sends: the first words of each one and how a letter is put together.

The words are changed in the admin like the other texts of the site („Сайт“ → „Специални екрани“ →
„Имейли от сайта“): site_content.py takes the fields and the first words from here. Who sends the
letters and whether they go out is in mailing.py.
"""

import re
from dataclasses import dataclass

from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import escape
from django.utils.safestring import mark_safe


@dataclass(frozen=True)
class Kind:
    name: str  # in the admin
    about: str
    places: dict  # what may stand in the words between { and }, with an example for the preview
    subject: str
    title: str
    text: str
    button: str


KINDS = {
    'verify': Kind(
        'При регистрация', 'Тръгва веднага, щом някой се регистрира. Бутонът активира профила.', {'до': '28 декември, 14:30'},
        'Потвърдете имейла си в ПГКНМА Блог', 'Потвърждение на имейл',
        'Благодарим ви за регистрацията в **ПГКНМА Блог**. За да активирате профила си, натиснете бутона.\n\nБутонът работи до **{до}**.\n\n'
        'Ако нещо не стане, просто отговорете на този имейл и ще ви помогнем.', 'Активирайте профила си',
    ),
    'stopped': Kind(
        'Спрян профил', 'За човек, който сам е спрял профила си. Бутонът го връща.', {},
        'Спряхте профила си в ПГКНМА Блог', 'Профилът ви е спрян',
        'Профилът ви беше спрян от настройките му. Името ви вече не се вижда в сайта и известията са спрени.\n\n'
        'Щом влезете пак, всичко се връща. Нищо не е изтрито.\n\nАко не сте го направили вие, върнете профила си с бутона и веднага сменете паролата си.',
        'Не бях аз, върнете го',
    ),
    'deleting': Kind(
        'Поискано изтриване', 'За човек, който е поискал профилът му да се изтрие. Бутонът го връща.', {'дата': '26 януари 2027 г.'},
        'Профилът ви в ПГКНМА Блог ще бъде изтрит', 'Профилът ви чака изтриване',
        'Профилът ви вече е скрит и на **{дата}** ще бъде изтрит завинаги.\n\nАко размислите, просто влезте в него преди този ден и всичко се връща.\n\n'
        'Ако не сте го направили вие, върнете профила си с бутона и веднага сменете паролата си.', 'Не бях аз, върнете го',
    ),
    'reminder': Kind(
        'Последно напомняне', 'Три дни преди профилът да се изтрие.', {'дата': '26 януари 2027 г.'},
        'След няколко дни профилът ви се изтрива', 'Последно напомняне',
        'На **{дата}** профилът ви ще бъде изтрит завинаги, както поискахте. След това няма как да го върнем.\n\nАко не сте размислили, не правете нищо.',
        'Върнете профила ми',
    ),
    'new_email': Kind(
        'Нов имейл', 'Отива на новия адрес, когато някой сменя имейла си. Без бутона нищо не се променя.', {'до': '28 декември, 14:30'},
        'Потвърдете новия си имейл в ПГКНМА Блог', 'Това вашият имейл ли е?',
        'Някой поиска това да е новият имейл на профила **{име}**. Ако сте вие, натиснете бутона до **{до}**.\n\nАко не сте вие, не правете нищо. Без бутона нищо не се променя.',
        'Да, потвърждавам го',
    ),
    'email_changed': Kind(
        'Сменен имейл', 'Отива на стария адрес. Бутонът връща стария имейл и отписва всички устройства.', {'нов имейл': 'ani@example.com'},
        'Имейлът на профила ви в ПГКНМА Блог е сменен', 'Имейлът ви е сменен',
        'Имейлът на профила ви вече е **{нов имейл}**. Ако сте го сменили вие, не правете нищо.\n\n'
        'Ако не сте вие, върнете стария с бутона в следващите 14 дни. Това отписва всички устройства. После влезте и веднага сменете паролата си.', 'Не бях аз, върнете стария',
    ),
}
NAME = 'име'  # stands in every letter
PARTS = ('subject', 'title', 'text', 'button')

# „verify_subject“ and the others, as site_content.py keeps them.
FIRST_WORDS = {
    **{f'{key}_{part}': getattr(kind, part) for key, kind in KINDS.items() for part in PARTS},
    'hello': 'Здравейте, {име}!',
    'foot': 'Имейлът е от училищния блог на ПГКНМА. Ако нещо не е ясно, просто отговорете на него.',
}

_PLACE = re.compile(r'\{([^{}\n]*)\}')


def moment(value):
    """„28 декември, 14:30“"""
    return date_format(timezone.localtime(value), 'j E, H:i').lower()


def day(value):
    """„26 януари 2027 г.“"""
    return f'{date_format(value, "j E Y").lower()} г.'


def places_of(key):
    """What may stand between { and } in the field „verify_text“."""
    kind = next((KINDS[name] for name in KINDS if key.startswith(f'{name}_') and key[len(name) + 1:] in PARTS), None)
    return (NAME, *(kind.places if kind else ()))


def wrong_places(key, text):
    """What stands between { and } and the site does not know."""
    return [found for found in _PLACE.findall(text) if found not in places_of(key)]


def _plain(text, values):
    return _PLACE.sub(lambda found: str(values.get(found[1], found[0])), text.replace('**', ''))


def _html(text, values):
    safe = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', escape(text))
    return mark_safe(_PLACE.sub(lambda found: escape(values.get(found[1], found[0])), safe).replace('\n', '<br>'))  # noqa: S308 - escaped above


def write(kind, username, link, values=None, words=None):
    """(subject, HTML, plain text) of a letter."""
    from . import site_content

    words, values = words or site_content.load('mail'), {NAME: username, **(values or {})}
    subject, title, text, button = (words[f'{kind}_{part}'] for part in PARTS)
    return put_together(_plain(subject, values), title, text, button, link, values, words)


def put_together(subject, title, text, button, link, values, words):
    paragraphs = [part for part in re.split(r'\n\s*\n', text) if part.strip()]
    html = render_to_string('email/letter.html', {
        'title': _plain(title, values), 'hello': _html(words['hello'], values), 'paragraphs': [_html(part, values) for part in paragraphs],
        'button': _plain(button, values), 'link': link, 'foot': _html(words['foot'], values), 'site': settings.PUBLIC_SITE_URL.rstrip('/'),
    })
    lines = [words['hello'], *paragraphs, *([f'{button}: {link}'] if link else []), words['foot']]
    return subject, html, '\n\n'.join(_plain(line, values) for line in lines)


def examples(words):
    """Every letter with made-up names, for the preview in the admin: [(key, name, subject, HTML)]."""
    link, found = f'{settings.PUBLIC_SITE_URL.rstrip("/")}/verify-email', []
    for key, kind in KINDS.items():
        subject, html, _ = write(key, 'ani', link, kind.places, words)
        found.append({'key': key, 'name': kind.name, 'subject': subject, 'html': html})
    return found
