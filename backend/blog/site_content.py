"""The texts, menus and home page of the public site that are changed from the admin.

``site_content.json`` holds what the site shows when nobody has changed anything; the frontend
reads the same file. DOCUMENTS below says what each text is called, how long it may be and in which
group it stands: from it the admin draws the form, the server checks what was typed and the pencil on
the site knows what it edits. The database keeps only what is different from the file.

A new text on the site: add its key to site_content.json, describe it here and read it in the
frontend with ``useSiteContent()``. Nothing else.
"""

import copy
import hashlib
import json
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone

from . import letters

DEFAULTS = {
    **json.loads(Path(__file__).with_name('site_content.json').read_text(encoding='utf-8')),
    'mail': letters.FIRST_WORDS,  # only the server has a use for them, so they are not in the file of the site
}

# The drawings of the site (frontend/src/components/art/SiteArt.tsx) that suit a link or a page.
ART = {
    'newspaper': 'Вестник', 'calendar': 'Календар', 'schedule': 'Програма', 'photos': 'Снимки', 'bell': 'Звънец', 'poll': 'Анкета',
    'meme': 'Усмивка', 'trophy': 'Купа', 'gamepad': 'Игри', 'help': 'Въпрос', 'envelope': 'Писмо', 'laptop': 'Лаптоп', 'scroll': 'Свитък',
    'star': 'Звезда', 'box': 'Кутия', 'pencil': 'Молив', 'map': 'Карта', 'lock': 'Катинар', 'key': 'Ключ', 'badge': 'Значка',
    'comment': 'Разговор', 'document': 'Документ', 'rocket': 'Ракета', 'sun': 'Слънце', 'cap': 'Абсолвентска шапка', 'tree': 'Дърво',
    'magnifier': 'Лупа', 'robot': 'Робот', 'person': 'Човек', 'house': 'Къща',
}

COLOURED = 'Думите между звездички са в цвета на сайта: Последни *новини*'
LINK = 'Страница от сайта (/news) или цял адрес (https://…).'


# ---------- Kinds of fields ----------

def text(label, limit=120, **extra):
    return {'type': 'text', 'label': label, 'max': limit, **extra}


def long(label, limit=600, **extra):
    return {'type': 'long', 'label': label, 'max': limit, **extra}


def code(label, limit=8000, **extra):
    """Lines that a machine reads: they stay exactly as they were typed."""
    return {'type': 'code', 'label': label, 'max': limit, **extra}


def link(label='Води към', **extra):
    return {'type': 'link', 'label': label, 'max': 300, 'help': LINK, **extra}


def words(label, count, limit=40, **extra):
    """A short list of short texts."""
    return {'type': 'words', 'label': label, 'count': count, 'max': limit, **extra}


def rows(label, one, count, fields, **extra):
    """A list of the same kind of things: questions, links, people. `one` is „въпрос“ in „Добави въпрос“."""
    return {'type': 'rows', 'label': label, 'one': one, 'count': count, 'fields': fields, **extra}


def markdown(label, limit=3000, **extra):
    """A long text with bold words, lists and links, written in the text editor."""
    return {'type': 'markdown', 'label': label, 'max': limit, **extra}


def picture(label='Снимка', **extra):
    return {'type': 'picture', 'label': label, 'max': 300, 'optional': True, **extra}


def moment(label, **extra):
    """A day and an hour, kept as 2027-06-30T17:00:00+03:00."""
    return {'type': 'moment', 'label': label, **extra}


def day(label, **extra):
    """A day without an hour, kept as 2027-02-05."""
    return {'type': 'day', 'label': label, **extra}


def times(label, **extra):
    """The lessons of a day in their order: [{start: '08:00', end: '08:45'}, …]. The first one is 1. час."""
    return {'type': 'times', 'label': label, 'count': 12, **extra}


def choice(label, options, **extra):
    return {'type': 'choice', 'label': label, 'options': options, **extra}


def art(label='Рисунка'):
    return {'type': 'choice', 'label': label, 'options': ART}


def several(label, count=1000, **extra):
    """Addresses of pages or numbers of records, chosen from a list on a screen of its own."""
    return {'type': 'several', 'label': label, 'count': count, **extra}


def place(label='Място'):
    """A point on the map: {address, lat, lon}, found with site_places.py."""
    return {'type': 'place', 'label': label}


OPTIONAL = {'optional': True}

HOME_SECTIONS = {
    'news': 'Последни новини', 'events': 'Календар', 'meme': 'Меме на седмицата', 'gallery': 'Последни албуми',
    'benefits': 'Трите големи картички', 'final': 'Тъмната част накрая',
}
TV_SECTIONS = {'songs': 'Песните с най-много гласове', 'memes': 'Мемета на седмицата', 'poll': 'Най-добрите в анкетата', 'events': 'Предстоящи събития'}
MENU_PLACES = {'top': 'Най-горе', 'more': 'В „Още“'}
MOST_ON_TOP = 5
MOST_ON_PHONE = 3

_LINK_ROW = {'label': text('Име', 40), 'link': link()}
_JOKES = {'count': 25, 'limit': 160}
_RULE_ROW = {'title': text('Кратко', 120), 'text': long('Обяснение', 600)}

PAGE_FIELDS = {
    'label': text('Малкият ред над заглавието', 80, optional=True),
    'title': text('Заглавие на страницата', 120, help=COLOURED),
    'text': long('Изречението под заглавието', 300),
    'name': text('Име в раздела на браузъра и в Google', 70),
    'description': long('Описание за Google и при споделяне', 300, help='Най-добре едно-две изречения, до 160 знака.'),
    'picture': {'type': 'picture', 'label': 'Картинка при споделяне', 'max': 300, 'optional': True, 'shared': True, 'help': 'Излиза във Facebook, Viber и други. Празно: общата картинка на сайта.'},
}


# The pages that may be switched off here. „Предложи песен“ and three more have a switch in „Настройки“.
CAN_BE_OFF = ('/gallery', '/events', '/changelog', '/contact', '/developers', '/faq', '/gamification', '/games')


# ---------- The documents ----------

# name: (title, icon, about, the page on which it is seen, [(group, about, {key: field})])

def _letter(key, kind):
    """The four fields of one letter of the site."""
    places = ', '.join(f'{{{place}}}' for place in letters.places_of(f'{key}_text'))
    return kind.name, kind.about, {
        f'{key}_subject': text('Тема', 100), f'{key}_title': text('Заглавие', 60),
        f'{key}_text': long('Текст', 1200, help=f'Сами се попълват: {places}. Празен ред започва нов абзац, а **думите между звездички** са удебелени.'),
        f'{key}_button': text('Бутон', 40),
    }


DOCUMENTS = {
    'notice': {
        'title': 'Съобщение най-горе', 'icon': 'campaign', 'page': '/', 'about': 'Лента най-горе на всяка страница, например за ден без занятия',
        'groups': [
            ('Съобщението', 'Всеки може да го затвори за себе си. Ако смениш текста, пак се показва на всички.', {
                'visible': {'type': 'switch', 'label': 'Показва се на сайта'},
                'text': text('Текст', 160, optional=True, placeholder='Например: Утре няма учебни занятия'),
                'tone': choice('Вид', {'info': 'Новина (синьо-зелено)', 'good': 'Добра новина (зелено)', 'warn': 'Внимание (жълто)', 'urgent': 'Спешно (червено)'}),
                'until': moment('Скрива се само на', optional=True, help='Празно: стои, докато не го спреш.'),
            }),
            ('Връзка', 'Ако има къде да се прочете повече.', {
                'link': link(optional=True), 'button': text('Надпис на връзката', 30, optional=True, placeholder='Виж повече'),
            }),
        ],
    },
    'closed': {
        'title': 'Поддръжка и спрени части', 'icon': 'construction', 'page': '/preview/maintenance', 'about': 'Какво пише, докато сайтът е спрян или някоя страница е изключена',
        'groups': [
            ('Целият сайт е в поддръжка', 'Включва се от „Настройки“ → „Сайт“ → „Режим на поддръжка“.', {
                'label': text('Малкият ред над заглавието', 60), 'title': text('Заглавие', 80), 'text': long('Обяснение', 600),
                'until': moment('Кога очакваме да сме готови', optional=True, help='Излиза под обяснението. Празно: не пише час. Сайтът не се включва сам.'),
                'thanks': text('Последният ред', 120, optional=True),
            }),
            ('Една изключена страница', 'Например „Меме на седмицата“, когато е спряна от „Настройки“.', {
                'off_title': text('Заглавие', 80), 'off_text': long('Обяснение', 300),
            }),
        ],
    },
    'home': {
        'title': 'Начална страница', 'icon': 'home', 'page': '/', 'about': 'Подредбата на частите и всички текстове в тях',
        'groups': [
            ('Подредба', 'Хвани част и я премести. Скритата част не се вижда на сайта, но текстовете ѝ се пазят.', {
                'sections': {'type': 'order', 'label': 'Части на страницата', 'options': HOME_SECTIONS},
            }),
            ('Най-отгоре', '', {
                'hero_label': text('Малкият ред над заглавието', 80), 'hero_title': text('Голямото заглавие', 160, help=COLOURED),
                'hero_text': long('Изречението под него', 300),
                'hero_button': text('Цветният бутон', 40), 'hero_button_link': link('Цветният бутон води към'),
                'hero_second': text('Вторият бутон', 40), 'hero_second_link': link('Вторият бутон води към'),
                'hero_points': words('Трите отметки под бутоните', 4),
                'video_label': text('Етикет върху видеото', 40), 'video_line': text('Малък ред върху видеото', 60),
                'video_title': text('Надпис върху видеото', 60), 'video_points': words('Думите под надписа', 3, 20),
            }),
            ('Последни новини', 'Публикациите излизат сами.', {
                'news_title': text('Заглавие', 60, help=COLOURED), 'news_text': long('Текст под него', 300), 'news_button': text('Връзка към всички', 40),
            }),
            ('Календар', 'Събитията излизат сами.', {
                'events_title': text('Заглавие', 60, help=COLOURED), 'events_text': long('Текст под него', 300), 'events_button': text('Връзка към всички', 40),
            }),
            ('Последни албуми', 'Албумите излизат сами.', {
                'gallery_label': text('Малкият ред над заглавието', 80), 'gallery_title': text('Заглавие', 60), 'gallery_button': text('Връзка към всички', 40),
            }),
            ('Трите големи картички', '', {
                'benefits_label': text('Малкият ред над заглавието', 80), 'benefits_title': text('Заглавие', 120), 'benefits_text': long('Текст под него', 300),
                'benefits': rows('Картички', 'картичка', 6, {
                    'title': text('Заглавие', 60), 'text': long('Текст', 200), 'button': text('Надпис на връзката', 40), 'link': link(), 'art': art(),
                }, least=1),
            }),
            ('Тъмната част накрая', '', {
                'final_label': text('Малкият ред над заглавието', 80), 'final_title': text('Заглавие', 120), 'final_text': long('Текст под него', 300),
                'final_button': text('Белият бутон', 40), 'final_button_link': link('Белият бутон води към'),
                'final_second': text('Връзката до него', 40), 'final_second_link': link('Връзката води към'), 'final_points': words('Трите отметки', 4),
            }),
            ('Поздрав за нов профил', 'Излиза веднъж, след като някой се регистрира.', {
                'welcome_text': text('Текст', 160),
                'welcome_steps': rows('С какво да започне', 'стъпка', 3, {'label': text('Какво', 40), 'hint': text('Пояснение', 60), 'link': link(), 'art': art()}, least=1),
            }),
        ],
    },
    'menus': {
        'title': 'Менюта', 'icon': 'menu', 'page': '/', 'about': 'Горното меню, лентата на телефона и връзките най-долу',
        'groups': [
            ('Главно меню', f'Най-горе се побират до {MOST_ON_TOP} страници, другите са в „Още“. На телефона долу са „Начало“, до {MOST_ON_PHONE} избрани и „Още“.', {
                'main': rows('Страници в менюто', 'страница', 24, {
                    'label': text('Име', 28), 'link': link(), 'art': art(), 'place': {'type': 'choice', 'label': 'На компютър', 'options': MENU_PLACES},
                    'phone': {'type': 'switch', 'label': 'Долу на телефона'},
                }, least=1),
            }),
            ('Най-долу: Бързи връзки', '', {'quick': rows('Бързи връзки', 'връзка', 8, _LINK_ROW)}),
            ('Най-долу: Ресурси', '', {'resources': rows('Ресурси', 'връзка', 8, _LINK_ROW)}),
        ],
    },
    'faq': {
        'title': 'Често задавани въпроси', 'icon': 'help', 'page': '/faq', 'about': 'Въпросите и отговорите. По тях отговаря и ИИ асистентът',
        'groups': [
            ('Въпроси', 'Подреждат се с влачене.', {
                'questions': rows('Въпроси', 'въпрос', 80, {'question': text('Въпрос', 160), 'answer': long('Отговор', 1500)}, least=1, keep=('id',)),
            }),
            ('Каретата под въпросите', '', {
                'more_title': text('Заглавие', 80), 'more_text': long('Текст', 300), 'more_button': text('Бутон', 40),
            }),
        ],
    },
    'contact': {
        'title': 'Контакти и долна част', 'icon': 'call', 'page': '/contact', 'about': 'Адрес, телефон, имейли, социални мрежи и текстът най-долу',
        'groups': [
            ('Контакти', 'Виждат се в „Контакти“ и най-долу на всяка страница.', {
                'address': text('Адрес', 160), 'phone': {'type': 'phone', 'label': 'Телефон', 'max': 30},
                'school_email': {'type': 'email', 'label': 'Имейл на училището', 'max': 120},
                'support_email': {'type': 'email', 'label': 'Имейл за помощ със сайта', 'max': 120},
                'school_site': link('Сайт на гимназията'),
            }),
            ('Карта', 'Вижда се в „Контакти“.', {'map': place()}),
            ('Форма за контакт', '', {
                'reasons': words('Причини, от които се избира', 12, 60, help='Старите съобщения пазят причината, с която са пратени.'), 'form_note': text('Бележката под формата', 200, optional=True),
            }),
            ('Най-долу на сайта', '', {
                'footer_text': long('Изречението под името', 300), 'rights': text('До годината', 120), 'made_by': text('Връзката към екипа', 120),
                'logos': rows('Знаци на програми и партньори', 'знак', 8, {
                    'name': text('Име', 80), 'picture': {'type': 'picture', 'label': 'Картинка', 'max': 300, 'help': 'Най-добре с прозрачен фон.'}, 'link': link(optional=True),
                }),
            }),
            ('Социални мрежи', 'Празно поле скрива знака.', {
                'facebook': link('Facebook', **OPTIONAL), 'tiktok': link('TikTok', **OPTIONAL), 'instagram': link('Instagram', **OPTIONAL), 'youtube': link('YouTube', **OPTIONAL),
            }),
        ],
    },
    'team': {
        'title': 'Екипът', 'icon': 'groups', 'page': '/developers', 'about': 'Хората зад сайта и поканата към нови',
        'groups': [
            ('Хора', '', {
                'members': rows('Хора', 'човек', 30, {
                    'name': text('Име', 80), 'role': text('Какво прави', 80), 'picture': {'type': 'picture', 'label': 'Снимка', 'max': 300, 'optional': True},
                    'github': link('Страница в GitHub', **OPTIONAL), 'skills': words('Умения', 8, 30, optional=True),
                }, least=1),
            }),
            ('Покана към нови хора', '', {
                'join_title': text('Заглавие', 80), 'join_text': long('Текст', 400), 'join_button': text('Бутон', 40), 'note': text('Бележката най-долу', 160),
            }),
            ('Какво се прави по сайта', 'Приетите промени и дните, в които се работи, идват сами от GitHub на половин час.', {
                'code_show': {'type': 'switch', 'label': 'Показва се на страницата'},
                'code_repository': text('Хранилище в GitHub', 140, placeholder='Krumqnkata/pgknma-platform', help='Това, което е след github.com/. Трябва да е публично.'),
                'code_label': text('Малкият ред над заглавието', 80), 'code_title': text('Заглавие', 80), 'code_text': long('Текст под него', 400),
                'code_button': text('Бутон към GitHub', 40),
                'code_bulgarian': {'type': 'switch', 'label': 'ИИ превежда английските заглавия на български'},
            }),
        ],
    },
    'rules': {
        'title': 'Правила на общността', 'icon': 'gavel', 'page': '/preview/rules', 'about': 'Какво може и какво не може. Виждат се в профила на всеки',
        'groups': [
            ('Правила', '', {
                'title': text('Заглавие', 80), 'allowed': rows('Може', 'правило', 20, _RULE_ROW, least=1), 'forbidden': rows('Не може', 'правило', 20, _RULE_ROW, least=1),
                'consequences': long('Последици от нарушения', 600), 'contact_note': text('Към кого да се обърнат', 200),
            }),
            ('Кратки бележки при писане', 'Виждат се точно там, където се пише или качва.', {
                'comment_note': text('Над полето за коментар', 200, optional=True), 'song_note': text('Под предложението за песен', 200, optional=True),
                'meme_note': text('Над качването на меме', 200, optional=True),
            }),
        ],
    },
    'points': {
        'title': 'Обяснения за точките', 'icon': 'stars', 'page': '/gamification', 'about': 'Въпросите в „Мисии и награди“ и обяснението в „Игри“',
        'groups': [
            ('Въпроси в „Мисии и награди“', '', {'questions': rows('Въпроси', 'въпрос', 20, {'question': text('Въпрос', 160), 'answer': long('Отговор', 1500)}, least=1)}),
            ('Обяснение в „Игри“', '', {'games_title': text('Заглавие', 80), 'games_text': long('Текст', 600)}),
        ],
    },
    'patron': {
        'title': 'За патрона', 'icon': 'history_edu', 'page': '/easter-egg', 'about': 'Биографията на проф. Минко Балкански в тайната страница',
        'groups': [
            ('Биография', '', {
                'title': text('Заглавие', 120), 'intro': long('Начало', 1500), 'career_title': text('Втора част: заглавие', 80), 'career': long('Втора част', 1500),
                'charity_title': text('Трета част: заглавие', 80), 'charity': long('Трета част', 1500), 'picture': {'type': 'picture', 'label': 'Портрет', 'max': 300},
            }),
            ('Гатанката на входа', 'Който отговори вярно, вижда страницата.', {
                'riddle': text('Въпрос', 160), 'riddle_answers': words('Верни отговори', 6, 60, help='Всеки от тях се приема. Големи и малки букви няма значение.'),
            }),
        ],
    },
    'lessons': {
        'title': 'Кой час кога е', 'icon': 'schedule', 'page': '/program', 'about': 'От колко до колко е всеки час. По него сайтът брои минутите до звънеца',
        'groups': [
            ('Кой час кога е', 'Междучасията се смятат сами.', {'times': times('Часовете', least=1)}),
            ('Намалени часове', 'Важат само в дните, които избереш, например преди празник или в жегите.', {
                'short': times('Кога са намалените часове', like='times'),
                'short_days': rows('В кои дни', 'ден', 60, {'day': day('Ден'), 'until': day('До (ако са няколко)', optional=True)}),
            }),
            ('Броячът до звънеца', 'Стои в „Програма“ и показва колко остава от часа или от междучасието. В почивни дни пише защо няма часове.', {
                'on_home': {'type': 'switch', 'label': 'В учебно време се вижда и на началната страница'},
            }),
        ],
    },
    'tv': {
        'title': 'Екранът в училище', 'icon': 'tv', 'page': '/tv', 'about': 'Какво се сменя на телевизора в коридора, в какъв ред и за колко време',
        'groups': [
            ('Подредба', 'Хвани част и я премести. Скритата част не се показва.', {
                'sections': {'type': 'order', 'label': 'Части на екрана', 'options': TV_SECTIONS},
                'seconds': {'type': 'number', 'label': 'Всяка част стои (секунди)', 'least': 5, 'max': 120},
            }),
            ('Най-горе', '', {'title': text('Заглавие', 60), 'line': text('Редът под него', 100, optional=True)}),
            ('Песни', '', {'songs_title': text('Заглавие', 60), 'songs_text': text('Поканата отдолу', 140)}),
            ('Мемета', '', {'memes_title': text('Заглавие', 60), 'memes_text': text('Поканата отдолу', 140)}),
            ('Анкета', '', {'poll_title': text('Заглавие', 60), 'poll_text': text('Поканата отдолу', 140)}),
            ('Събития', '', {'events_title': text('Заглавие', 60), 'events_text': text('Поканата отдолу', 140)}),
        ],
    },
    'assistant': {
        'title': 'Поздрав на ИИ асистента', 'icon': 'forum', 'page': '/preview/assistant', 'about': 'Как се представя и какви въпроси предлага. Как отговаря се избира от „Настройки на ИИ“',
        'groups': [
            ('Поздрав', '', {
                'bubble': text('Балончето до робота', 80, help='Излиза веднъж при посещение.'), 'greeting': long('Как се представя', 400),
                'examples': words('Примерни въпроси', 6, 80),
            }),
        ],
    },
    'jokes': {
        'title': 'Шеги и закачки', 'icon': 'mood', 'page': '/preview/jokes', 'about': 'Случайното изречение при липсваща страница, грешка, игра и анкета',
        'groups': [
            ('Когато нещо го няма', 'Всеки път излиза едно от изреченията.', {
                'not_found': words('Страницата липсва (404)', **_JOKES), 'errors': words('Нещо не се зареди', **_JOKES),
            }),
            ('Игри', '', {
                'game_won': words('Спечелена игра', **_JOKES), 'game_lost': words('Загубена игра', **_JOKES), 'game_expired': words('Времето изтече', **_JOKES),
            }),
            ('Анкета на седмицата', '', {'poll_right': words('Верен отговор', **_JOKES), 'poll_wrong': words('Грешен отговор', **_JOKES)}),
        ],
    },
    'mail': {
        'title': 'Имейли от сайта', 'icon': 'mail', 'page': '/admin/blog/sitecontent/mail/letters/', 'about': 'Какво пише в имейлите при регистрация, спиране на профил и смяна на адреса',
        'when': 'Промените важат от следващия имейл.', 'saved': 'Запазено. Важи от следващия имейл.', 'beside': 'В пощата',
        'groups': [
            *(_letter(key, kind) for key, kind in letters.KINDS.items()),
            ('Във всеки имейл', '', {'hello': text('Поздрав', 80, help='{име} се сменя с потребителското име.'), 'foot': long('Най-долу', 300)}),
        ],
    },
    'robots': {
        'title': 'robots.txt', 'icon': 'smart_toy', 'page': '/preview/robots', 'about': 'Какво да четат и какво да не четат Google и другите търсачки',
        'groups': [
            ('Правила за търсачките', 'Файлът е на pgknma.space/robots.txt. Редът „User-agent“ казва за коя търсачка е правилото, а „Allow“ и „Disallow“ кои адреси може и не може да чете.', {
                'text': code('Съдържание', help='Редовете с # са бележки и търсачките ги пропускат. Така не се крие нищо тайно: файлът се вижда от всички.'),
            }),
        ],
    },
    # The next two are changed on screens of their own (blog/page_state.py, blog/admin_sitemap.py).
    'off': {
        'title': 'Спрени страници', 'icon': 'visibility_off', 'page': '/', 'about': 'Кои страници на сайта са спрени', 'own_screen': True,
        'groups': [('Спрени страници', '', {'pages': several('Спрени', options=CAN_BE_OFF)})],
    },
    'sitemap': {
        'title': 'Sitemap', 'icon': 'account_tree', 'page': '/', 'about': 'Списъкът с адреси за Google: какво да влиза и какво да се скрие от търсенето', 'own_screen': True,
        'groups': [('Sitemap', '', {
            'posts': {'type': 'switch', 'label': 'Публикации'}, 'albums': {'type': 'switch', 'label': 'Албуми'}, 'own': {'type': 'switch', 'label': 'Страници на екипа'},
            'hidden': several('Скрити страници'), 'hidden_own': several('Скрити страници на екипа', of=int), 'hidden_posts': several('Скрити публикации', of=int), 'extra': several('Свои адреси', 100),
        })],
    },
    'pages': {
        'title': 'Заглавия и споделяне', 'icon': 'share', 'page': '/news', 'about': 'Името, описанието и картинката на всяка страница, за Google и Facebook',
        'pages': True, 'groups': [],
    },
}

# „Сайт“ in the menu, besides „Страници“: {address: (title, about, documents)}. The texts of one page are
# changed in the page itself; „Поздрав на ИИ асистента“ is in „ИИ“.
PARTS = {
    'common': ('Общи части', 'Това стои на всяка страница.', ('notice', 'menus', 'contact')),
    'special': ('Специални екрани', 'Виждат се само понякога или само на едно място.', ('tv', 'closed', 'mail', 'rules', 'jokes', 'patron')),
    'google': ('Google и споделяне', 'Какво намират търсачките и какво излиза, когато някой сподели страница.', ('sitemap', 'robots')),
}

# Pages that search engines should not list, and what they are for.
PRIVATE_PAGES = ('/login', '/register', '/profile', '/tv', '/easter-egg')


def fields_of(name):
    """{key: field} of a document, without its groups."""
    return {key: field for _, _, fields in DOCUMENTS[name]['groups'] for key, field in fields.items()}


def page_fields(path):
    """A page without a heading of its own (the home page, the screen in the school) has only the last three."""
    has = DEFAULTS['pages'][path]
    return {key: field for key, field in PAGE_FIELDS.items() if key in has}


# ---------- Checking ----------

_PHONE = re.compile(r'\+?[\d\s()/-]{5,30}')
_HOUR = re.compile(r'([01]\d|2[0-3]):[0-5]\d')


def safe_link(value, *, files=False):
    """A page of the site or https. Never „javascript:“ or another site without its name in sight."""
    if re.fullmatch(r'/(?!/)[^\s\\<>"]*', value):
        return True
    if not files and re.fullmatch(r'(mailto:|tel:)[^\s<>"]+', value):
        return True
    parts = urlsplit(value)
    return parts.scheme == 'https' and bool(parts.hostname) and not re.search(r'[\s\\<>"]', value)


def is_email(value):
    try:
        validate_email(value)
    except ValidationError:
        return False
    return True


def read_moment(value):
    """A kept moment as a time, or None."""
    try:
        found = datetime.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None
    return timezone.make_aware(found) if found and timezone.is_naive(found) else found


def _clean_text(field, value):
    if not isinstance(value, str):
        raise ValidationError('Очаква се текст.')
    if field['type'] == 'code':
        value = '\n'.join(line.rstrip() for line in value.replace('\r\n', '\n').split('\n')).strip('\n')
    else:
        value = value.replace('\r\n', '\n').strip()
    if field['type'] not in ('long', 'markdown', 'code'):
        value = ' '.join(value.split())
    if not value and not field.get('optional'):
        raise ValidationError('Попълни това поле.')
    if len(value) > field['max']:
        raise ValidationError(f'Най-много {field["max"]} знака, а сега са {len(value)}.')
    if not value:
        return ''
    kind = field['type']
    if kind == 'link' and not safe_link(value):
        raise ValidationError('Напиши страница от сайта (/news) или цял адрес, който започва с https://.')
    if kind == 'picture' and not safe_link(value, files=True):
        raise ValidationError('Избери снимка от библиотеката или адрес, който започва с https://.')
    if kind == 'email' and not is_email(value):
        raise ValidationError('Това не прилича на имейл.')
    if kind == 'phone' and not _PHONE.fullmatch(value):
        raise ValidationError('Телефонът може да има само цифри, интервали и „+“.')
    return value


def _clean_times(field, value):
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise ValidationError('Очаква се списък.')
    found = [{key: str(row.get(key) or '') for key in ('start', 'end')} for row in value]
    found = [row for row in found if row['start'] or row['end']]
    if len(found) < field.get('least', 0):
        raise ValidationError('Остави поне един час.')
    if len(found) > field['count']:
        raise ValidationError(f'Най-много {field["count"]} часа.')
    bell = ''
    for number, row in enumerate(found, 1):
        if not _HOUR.fullmatch(row['start']) or not _HOUR.fullmatch(row['end']):
            raise ValidationError(f'{number}. час: напиши кога почва и кога свършва.')
        if row['end'] <= row['start']:
            raise ValidationError(f'{number}. час свършва, преди да е почнал.')
        if row['start'] < bell:
            raise ValidationError(f'{number}. час почва, преди да е свършил {number - 1}. час.')
        bell = row['end']
    return found


def clean(field, value, path=(), errors=None):
    """The checked value. What is wrong goes in `errors` as {path: message}."""
    errors = {} if errors is None else errors
    try:
        return _clean(field, value, path, errors)
    except ValidationError as exc:
        errors['.'.join(map(str, path))] = exc.messages[0]
        return value


def _clean(field, value, path, errors):
    kind = field['type']
    if kind == 'choice':
        if value not in field['options']:
            raise ValidationError('Избери от списъка.')
        return value
    if kind == 'switch':
        return bool(value)
    if kind == 'moment':
        if not value and field.get('optional'):
            return ''
        found = read_moment(value)
        if found is None:
            raise ValidationError('Избери ден и час.')
        return timezone.localtime(found).replace(second=0, microsecond=0).isoformat()
    if kind == 'day':
        if not value and field.get('optional'):
            return ''
        try:
            return date.fromisoformat(value).isoformat()
        except (TypeError, ValueError):
            raise ValidationError('Избери ден.') from None
    if kind == 'times':
        return _clean_times(field, value)
    if kind == 'number':
        if value in ('', None) and field.get('optional'):
            return ''
        least = field.get('least', 1)
        if not str(value).isdigit() or not least <= int(value) <= field['max']:
            raise ValidationError(f'Напиши число от {least} до {field["max"]}.')
        return int(value)
    if kind == 'place':
        try:
            address = ' '.join(str(value['address']).split())[:160]
            lat, lon = round(float(value['lat']), 6), round(float(value['lon']), 6)
        except (KeyError, TypeError, ValueError):
            address = ''
        if not address or not -90 <= lat <= 90 or not -180 <= lon <= 180:
            raise ValidationError('Напиши мястото и натисни „Намери“.')
        return {'address': address, 'lat': lat, 'lon': lon}
    if kind == 'several':
        if not isinstance(value, list) or len(value) > field['count']:
            raise ValidationError('Очаква се списък.')
        return [item for item in dict.fromkeys(value) if type(item) is field.get('of', str) and item in field.get('options', (item,))]
    if kind == 'order':
        # Every part once, in the wanted order; a part added to the site later comes at the end.
        given = {row.get('key'): bool(row.get('visible', True)) for row in value if isinstance(row, dict)} if isinstance(value, list) else {}
        order = [key for key in given if key in field['options']] + [key for key in field['options'] if key not in given]
        return [{'key': key, 'visible': given.get(key, True)} for key in order]
    if kind == 'words':
        if not isinstance(value, list):
            raise ValidationError('Очаква се списък.')
        found = [_clean_text({**field, 'type': 'text', 'optional': True}, item) for item in value]
        found = [item for item in found if item]
        if not found and not field.get('optional'):
            raise ValidationError('Остави поне едно.')
        if len(found) > field['count']:
            raise ValidationError(f'Най-много {field["count"]}.')
        return found
    if kind == 'rows':
        if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
            raise ValidationError('Очаква се списък.')
        if len(value) > field['count']:
            raise ValidationError(f'Най-много {field["count"]}.')
        if len(value) < field.get('least', 0):
            raise ValidationError('Остави поне едно.')
        return [
            {
                **{key: str(row[key])[:40] for key in field.get('keep', ()) if row.get(key)},
                **{key: clean(inner, row.get(key, ''), (*path, index, key), errors) for key, inner in field['fields'].items()},
            }
            for index, row in enumerate(value)
        ]
    return _clean_text(field, value)


def _check_menus(data, errors):
    main = data.get('main') if isinstance(data.get('main'), list) else []
    if sum(row.get('place') == 'top' for row in main) > MOST_ON_TOP:
        errors['main'] = f'Най-горе се побират до {MOST_ON_TOP} страници. Премести някоя в „Още“.'
    elif sum(bool(row.get('phone')) for row in main) > MOST_ON_PHONE:
        errors['main'] = f'Долу на телефона се побират до {MOST_ON_PHONE} страници освен „Начало“ и „Още“.'
    links = [row.get('link') for row in main]
    double = next((link for link in links if links.count(link) > 1), None)
    if double and 'main' not in errors:
        errors['main'] = f'{double} е два пъти в главното меню.'


def _check_notice(data, errors):
    until = read_moment(data['until'])
    if data['visible'] and not data['text']:
        errors['text'] = 'Напиши съобщението или спри показването му.'
    if data['visible'] and until and until <= timezone.now():
        errors['until'] = 'Този ден вече мина. Избери друг или остави празно.'
    if data['button'] and not data['link']:
        errors['link'] = 'Избери към какво води връзката.'


def _check_lessons(data, errors):
    if data['short_days'] and not data['short']:
        errors['short'] = 'Напиши и намалените часове, иначе сайтът няма да знае кога звъни в тези дни.'
    for index, row in enumerate(data['short_days']):
        if row['until'] and row['until'] < row['day']:
            errors[f'short_days.{index}.until'] = 'Този ден е преди първия.'


_ROBOTS_LINE = re.compile(r'(user-agent|allow|disallow|sitemap|crawl-delay|host|clean-param|content-signal)\s*:\s*(.*)', re.IGNORECASE)


_REPOSITORY = re.compile(r'[A-Za-z0-9-]{1,39}/(?!\.+$)[A-Za-z0-9._-]{1,100}')


def _check_team(data, errors):
    """The name of the repository. People copy its whole address."""
    data['code_repository'] = re.sub(r'^(https?://)?(www\.)?github\.com/|(\.git)?/*$', '', data['code_repository'])
    if not _REPOSITORY.fullmatch(data['code_repository']):
        errors['code_repository'] = 'Напиши го като име/хранилище, например Krumqnkata/pgknma-platform.'


def _check_mail(data, errors):
    """A place that the site does not know would go out as it is: „Здравей, {имее}!“"""
    for key, value in data.items():
        if wrong := letters.wrong_places(key, value):
            known = ', '.join(f'{{{place}}}' for place in letters.places_of(key))
            errors[key] = f'Сайтът не знае какво е {{{wrong[0]}}}. Тук може: {known}.'


def _check_robots(data, errors):
    """One wrong line can take the whole site out of Google, and nobody would notice for weeks."""
    agents, in_rules = [], False
    for number, line in enumerate(data['text'].split('\n'), 1):
        line = line.split('#')[0].strip()
        if not line:
            continue
        found = _ROBOTS_LINE.fullmatch(line)
        if not found:
            errors['text'] = f'Ред {number} не е правило: „{line[:40]}“. Започни го с # или напиши например „Disallow: /adres/“.'
            return
        name, value = found[1].lower(), found[2].strip()
        if name == 'user-agent':
            agents, in_rules = ([] if in_rules else agents) + [value.lower()], False
        elif name in ('allow', 'disallow'):
            in_rules = True
            if not agents:
                errors['text'] = f'Ред {number} е преди първото „User-agent“. Кажи първо за коя търсачка е, например „User-agent: *“.'
                return
            if value and not value.startswith(('/', '*')):
                errors['text'] = f'Ред {number}: адресът започва с /, например „Disallow: /adres/“.'
                return
            if name == 'disallow' and value in ('/', '/*', '*') and set(agents) & {'*', 'googlebot', 'bingbot'}:
                errors['text'] = f'Ред {number} скрива целия сайт от Google. Напиши кой адрес да не се чете, например „Disallow: /adres/“.'
                return
        elif name == 'sitemap' and not value.startswith('https://'):
            errors['text'] = f'Ред {number}: картата на сайта е цял адрес, който започва с https://.'
            return


def clean_document(name, data):
    """The checked document and what is wrong in it."""
    errors = {}
    if not isinstance(data, dict):
        return {}, {'': 'Данните не пристигнаха цели. Презареди страницата.'}
    if DOCUMENTS[name].get('pages'):
        cleaned = {
            path: {key: clean(field, (data.get(path) or {}).get(key, ''), (path, key), errors) for key, field in page_fields(path).items()}
            for path in DEFAULTS['pages']
        }
        return cleaned, errors
    cleaned = {key: clean(field, data.get(key), (key,), errors) for key, field in fields_of(name).items()}
    if name == 'tv' and not any(section['visible'] for section in cleaned['sections']):
        errors['sections'] = 'Остави поне една част, иначе екранът ще е празен.'
    if name == 'menus' and not errors:
        _check_menus(cleaned, errors)
    if name == 'notice' and not errors:
        _check_notice(cleaned, errors)
    if name == 'lessons' and not errors:
        _check_lessons(cleaned, errors)
    if name == 'mail' and not errors:
        _check_mail(cleaned, errors)
    if name == 'robots' and not errors:
        _check_robots(cleaned, errors)
    if name == 'team' and not errors:
        _check_team(cleaned, errors)
    return cleaned, errors


def without_colour(value):
    """„Последни *новини*“ -> „Последни новини“."""
    return re.sub(r'\*([^*]+)\*', r'\1', value)


# ---------- Reading and keeping ----------

def merged(name, changes):
    """The default texts with the changes over them. What the file no longer has is left out."""
    whole = copy.deepcopy(DEFAULTS[name])
    if DOCUMENTS[name].get('pages'):
        for path, page in (changes or {}).items():
            if path in whole:
                whole[path].update({key: value for key, value in page.items() if key in whole[path]})
        return whole
    whole.update({key: value for key, value in (changes or {}).items() if key in whole})
    for key, field in fields_of(name).items():
        if field['type'] == 'order':  # with the parts that were added to the site later
            whole[key] = clean(field, whole[key])
    return whole


def _changes(name, data):
    """Only what differs from the file."""
    default = DEFAULTS[name]
    if DOCUMENTS[name].get('pages'):
        pages = {path: {key: value for key, value in page.items() if value != default[path].get(key)} for path, page in data.items()}
        return {path: page for path, page in pages.items() if page}
    return {key: value for key, value in data.items() if value != default[key]}


def load(name):
    from .models import SiteContent

    return merged(name, SiteContent.objects.filter(pk=name).values_list('changes', flat=True).first())


def load_all():
    from .models import SiteContent

    changes = dict(SiteContent.objects.values_list('name', 'changes'))
    return {name: merged(name, changes.get(name)) for name in DOCUMENTS}


def save(name, data, user):
    """Keep a checked document. Returns whether something changed."""
    from .models import SiteContent

    row, _ = SiteContent.objects.get_or_create(name=name)
    changes = _changes(name, data)
    if changes == row.changes:
        return False
    row.changes, row.updated_by = changes, user
    row.save()
    return True


def _version(latest, hidden):
    moment = f'{latest.timestamp():.3f}' if latest else ''
    return f'{moment}-{hashlib.sha256(" ".join(hidden).encode()).hexdigest()[:8]}' if hidden else moment


def hidden_links(menus=None):
    """Links in the menus that lead nowhere now: a deleted page, a draft, or one whose day has not come or has passed."""
    from .models import OldPageAddress, SitePage
    from .site_pages import RESERVED

    menus = menus or load('menus')
    links = {row['link'] for rows_ in menus.values() for row in rows_}
    slugs = {link[1:] for link in links if re.fullmatch(r'/[a-z0-9-]+', link) and link[1:] not in RESERVED}
    if not slugs:
        return []
    live = SitePage.objects.live()
    open_now = {*live.filter(slug__in=slugs).values_list('slug', flat=True), *OldPageAddress.objects.filter(slug__in=slugs, page__in=live).values_list('slug', flat=True)}
    return sorted(f'/{slug}' for slug in slugs - open_now)


def version():
    """Changes with every change of the site's content; the open pages ask for it."""
    from django.db.models import Max

    from .models import SiteContent, SitePage

    texts = SiteContent.objects.aggregate(latest=Max('updated_at'))['latest']
    around = SitePage.objects.exclude(built_in='').aggregate(latest=Max('updated_at'))['latest']
    return _version(max(filter(None, (texts, around)), default=None), hidden_links())


def public_content():
    """What the site needs besides site_content.json: only the changes."""
    from .models import SiteContent, SitePage

    rows_ = {row.name: row for row in SiteContent.objects.all() if row.name in DOCUMENTS}
    built_in = SitePage.objects.exclude(built_in='').values_list('built_in', 'published', 'updated_at')
    around = sorted(path for path, published, _ in built_in if published)
    latest = max((*(row.updated_at for row in rows_.values()), *(moment for _, _, moment in built_in)), default=None)
    hidden = hidden_links(merged('menus', rows_['menus'].changes if 'menus' in rows_ else None))
    return {
        'version': _version(latest, hidden),
        # The site has no use for the rules of the search engines and the words of the letters.
        'changes': {name: row.changes for name, row in rows_.items() if row.changes and name not in ('robots', 'sitemap', 'mail')},
        **({'hidden': hidden} if hidden else {}),
        **({'around': around} if around else {}),  # the pages with blocks from the team above or below them
    }


# ---------- One text, for the pencil on the site ----------

def field_at(name, path):
    """The field that `path` leads to: ('questions', 3, 'answer')."""
    if name not in DOCUMENTS or not path:
        return None
    if DOCUMENTS[name].get('pages'):
        return page_fields(path[0]).get(path[1]) if len(path) == 2 and path[0] in DEFAULTS['pages'] else None
    field = fields_of(name).get(path[0])
    if len(path) == 1:
        return field if field and field['type'] not in ('rows', 'words', 'order', 'several', 'times') else None
    if len(path) == 2 and field and field['type'] == 'words' and isinstance(path[1], int):
        return {'type': 'text', 'label': field['label'], 'max': field['max']}
    if len(path) == 3 and field and field['type'] == 'rows' and isinstance(path[1], int):
        inner = field['fields'].get(path[2])
        return inner if inner and inner['type'] not in ('words',) else None
    return None


def value_at(data, path):
    for step in path:
        data = data[step]
    return data


def put_at(data, path, value):
    for step in path[:-1]:
        data = data[step]
    data[path[-1]] = value
