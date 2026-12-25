"""Pages made in the admin from ready blocks, for example „Прием 2027“ on /priem-2027.

A block is {'type': 'text', …}. BLOCKS says what each kind has; the admin draws its form from here
and the site draws the block itself (frontend/src/components/pages/PageBlocks.tsx).
"""

import re

from django.apps import apps
from django.core.exceptions import ValidationError
from django.utils import timezone

from . import site_forms
from .models import GuideVideo, MediaItem, OldPageAddress, PostVideo, SiteContent, SitePage
from .site_content import ART, DEFAULTS, choice, clean, link, long, markdown, moment, picture, read_moment, rows, text

MOST_BLOCKS = 60
SCHOOL = DEFAULTS['contact']['map']


def _media(kind, count, words, empty):
    """Things from „Медийна библиотека“, kept as [{'id', 'text'}]."""
    return {'type': 'media', 'kind': kind, 'label': '', 'count': count, 'words': words, 'empty': empty}


# `default` is what a new block starts with.
BLOCKS = {
    'text': {'title': 'Текст', 'icon': 'notes', 'fields': {'text': markdown('', 20000)}},
    'images': {'title': 'Снимки', 'icon': 'photo_library', 'fields': {'items': _media('image', 40, 'Какво се вижда на снимката', 'Добави поне една снимка или махни блока.')}},
    'video': {'title': 'Видео', 'icon': 'movie', 'fields': {'items': _media('video', 6, 'Надпис под видеото', 'Добави поне едно видео или махни блока.')}},
    'files': {'title': 'Файлове', 'icon': 'attach_file', 'fields': {'items': _media('file', 20, 'Име, което се вижда', 'Добави поне един файл или махни блока.')}},
    'button': {'title': 'Бутон', 'icon': 'smart_button', 'fields': {'label': text('Надпис', 60), 'link': link()}},
    'columns': {'title': 'Колони', 'icon': 'view_column', 'about': 'Две или три неща едно до друго', 'fields': {
        'rows': rows('', 'колона', 3, {'title': text('Заглавие', 80, optional=True), 'picture': picture(), 'text': markdown('Текст', optional=True)}, least=2, default=[{}, {}]),
    }},
    'questions': {'title': 'Въпроси', 'icon': 'quiz', 'about': 'Отговорът се отваря с натискане', 'fields': {
        'title': text('Заглавие над въпросите', 100, optional=True),
        'rows': rows('', 'въпрос', 40, {'question': text('Въпрос', 160), 'answer': markdown('Отговор', 2000)}, least=1, default=[{}]),
    }},
    'timeline': {'title': 'Хронология', 'icon': 'timeline', 'about': 'Срокове или стъпки по ред', 'fields': {
        'rows': rows('', 'стъпка', 40, {'when': text('Кога', 40, placeholder='Например: 5 – 9 юли'), 'title': text('Какво', 120), 'text': long('Подробности', 600, optional=True)}, least=1, default=[{}]),
    }},
    'people': {'title': 'Хора', 'icon': 'groups', 'about': 'Учители, отбор или екип със снимки', 'fields': {
        'rows': rows('', 'човек', 40, {'name': text('Име', 80), 'role': text('Какъв е', 120, optional=True), 'picture': picture(), 'text': long('Още за човека', 300, optional=True)}, least=1, default=[{}]),
    }},
    'countdown': {'title': 'Отброяване', 'icon': 'timer', 'about': 'Колко остава до избран ден', 'fields': {
        'title': text('Какво идва', 100, placeholder='Например: Ден на отворените врати'), 'date': moment('Кога'), 'after': text('Какво пише, след като дойде', 100, optional=True),
    }},
    'map': {'title': 'Карта', 'icon': 'map', 'about': 'Къде се намира нещо', 'fields': {'place': {'type': 'place', 'label': 'Място', 'default': SCHOOL}}},
    'form': {'title': 'Форма за записване', 'icon': 'assignment', 'about': 'Отговорите идват в „Отговори от форми“', 'fields': site_forms.FIELDS},
}
# In a page that the site has anyway this is the page itself: blocks stand above and below it.
ITSELF = {'type': 'itself'}
AROUND = {'itself': {'title': 'Самата страница', 'icon': 'web', 'about': 'Блоковете над нея излизат отгоре, останалите отдолу', 'fields': {}, 'fixed': True}, **BLOCKS}
# Small forms and the screen in the school have no place for more.
WITHOUT_BLOCKS = ('/tv', '/login', '/register', '/profile')

FIELDS = {
    'title': text('Заглавие', 100),
    'text': long('Изречението под заглавието', 300, optional=True, help='Излиза и в Google, и при споделяне.'),
    'label': text('Малкият ред над заглавието', 80, optional=True),
    'art': {'type': 'choice', 'label': 'Рисунка', 'options': ART},
    'picture': picture('Картинка при споделяне', shared=True, help='Излиза във Facebook, Viber и други. Празно: общата картинка на сайта.'),
}
DATES = {
    'visible_from': moment('Излиза на сайта на', optional=True, help='Празно: веднага.'),
    'visible_until': moment('Скрива се от сайта на', optional=True, help='Празно: стои, докато не я скриеш. Не се изтрива, само не се вижда.'),
}

# Addresses that belong to the site itself.
RESERVED = {path.strip('/').split('/')[0] for path in DEFAULTS['pages']} | {
    'admin', 'api', 'static', 'files', 'valentines', 'hqs', 'sitemap', 'post', 'users', 'notification', 'verify-email', 'preview', 'assets',
    'index', 'landscape', 'home', 'search', 'cdn-cgi',
}


def _clean_slug(value, page):
    value = str(value or '').strip().strip('/').lower()
    if not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', value) or len(value) > 60:
        raise ValidationError('Само малки латински букви, цифри и тирета, например priem-2027.')
    if value.isdigit() or value in RESERVED:
        raise ValidationError(f'/{value} вече е друга част от сайта. Избери друг адрес.')
    if SitePage.objects.filter(slug=value).exclude(pk=page.pk if page else None).exists():
        raise ValidationError(f'Вече има страница на /{value}.')
    return value


def _clean_media(field, value):
    if not isinstance(value, list) or not all(isinstance(row, dict) and isinstance(row.get('id'), int) for row in value):
        raise ValidationError('Избери от библиотеката.')
    if not value:
        raise ValidationError(field['empty'])
    if len(value) > field['count']:
        raise ValidationError(f'Най-много {field["count"]} в един блок.')
    ids = [row['id'] for row in value]
    rows = PostVideo.objects.all() if field['kind'] == 'video' else MediaItem.objects.filter(kind=field['kind'])
    missing = set(ids) - set(rows.filter(pk__in=ids).values_list('pk', flat=True))
    if missing:
        raise ValidationError('Нещо от избраното вече е изтрито от библиотеката. Махни го и избери друго.')
    return [{'id': row['id'], 'text': ' '.join(str(row.get('text') or '').split())[:200]} for row in value]


OWN_KINDS = {'media': _clean_media}


def clean_blocks(value, errors, kinds=BLOCKS):
    if not isinstance(value, list) or not all(isinstance(block, dict) and block.get('type') in kinds for block in value):
        errors['blocks'] = 'Блоковете не пристигнаха цели. Презареди страницата.'
        return []
    if len(value) > MOST_BLOCKS:
        errors['blocks'] = f'Най-много {MOST_BLOCKS} блока в една страница.'
    cleaned = []
    for index, block in enumerate(value):
        found = {'type': block['type']}
        for key, field in kinds[block['type']]['fields'].items():
            path = ('blocks', index, key)
            if field['type'] in OWN_KINDS:
                try:
                    found[key] = OWN_KINDS[field['type']](field, block.get(key))
                except ValidationError as exc:
                    errors['.'.join(map(str, path))] = exc.messages[0]
            else:
                found[key] = clean(field, block.get(key, ''), path, errors)
        if block['type'] == 'form':
            site_forms.prepare(found, block, ('blocks', index), errors)
        cleaned.append(found)
    return cleaned


def clean_page(data, page=None):
    """The checked page and what is wrong in it."""
    errors = {}
    if not isinstance(data, dict):
        return {}, {'': 'Данните не пристигнаха цели. Презареди страницата.'}
    cleaned = {key: clean(field, data.get(key, ''), (key,), errors) for key, field in FIELDS.items()}
    try:
        cleaned['slug'] = _clean_slug(data.get('slug'), page)
    except ValidationError as exc:
        errors['slug'] = exc.messages[0]
    cleaned['blocks'] = clean_blocks(data.get('blocks', []), errors)
    cleaned['published'] = bool(data.get('published'))
    for key, field in DATES.items():
        cleaned[key] = read_moment(clean(field, data.get(key) or '', (key,), errors))
    if cleaned['visible_from'] and cleaned['visible_until'] and cleaned['visible_until'] <= cleaned['visible_from'] and not errors.keys() & DATES.keys():
        errors['visible_until'] = 'Скрива се преди да е излязла. Избери по-късен ден.'
    return cleaned, errors


def built_in_slug(path):
    """The name of a page of the site in the address of its form: all of them are in RESERVED."""
    return path.strip('/') or 'home'


def around(path):
    """The blocks around a page of the site, with the page itself among them."""
    return SitePage.objects.filter(built_in=path).values_list('blocks', flat=True).first() or [ITSELF]


def clean_around(value):
    errors = {}
    blocks = clean_blocks(value, errors, AROUND)
    if not errors and blocks.count(ITSELF) != 1:
        errors['blocks'] = 'Самата страница липсва между блоковете. Презареди и опитай пак.'
    return blocks, errors


def keep_around(path, name, blocks, user):
    """Save the blocks around a page of the site. Without any the row stays only for the answers of its forms."""
    page = SitePage.objects.filter(built_in=path).first()
    if page is None and blocks == [ITSELF]:
        return False
    page = page or SitePage(built_in=path, slug=built_in_slug(path))
    if page.pk and page.blocks == blocks:
        return False
    page.title, page.blocks, page.published, page.updated_by = name[:100], blocks, blocks != [ITSELF], user
    page.save()
    return True


def as_data(page):
    """A page as its form sends it: a new one, a copy and a change with the pencil start from here."""
    return {
        **{key: getattr(page, key) for key in FIELDS}, 'slug': page.slug, 'blocks': page.blocks, 'published': page.published,
        **{key: timezone.localtime(getattr(page, key)).isoformat() if getattr(page, key) else '' for key in DATES},
    }


def keep(page, data, user):
    """Save checked data. An address that people may already have goes on working."""
    before = SitePage.objects.filter(pk=page.pk).values_list('slug', 'published').first() if page.pk else None
    for key, value in data.items():
        setattr(page, key, value)
    page.updated_by = user
    page.save()
    OldPageAddress.objects.filter(slug=page.slug).delete()
    if before and before[0] != page.slug and (before[1] or page.old_addresses.exists()):
        OldPageAddress.objects.update_or_create(slug=before[0], defaults={'page': page})
    return page


def _next_year(value):
    """„Прием 2027“ -> „Прием 2028“."""
    return re.sub(r'(?<!\d)20\d\d(?!\d)', lambda year: str(int(year[0]) + 1), value)


def copy_page(page, user):
    """A draft with the same blocks. A year in its name becomes the next one."""
    title, slug = _next_year(page.title), _next_year(page.slug)
    if title == page.title:
        title = f'{page.title} (копие)' if len(page.title) <= 91 else page.title
    base, number = slug[:55].rstrip('-'), 1
    while slug == page.slug or SitePage.objects.filter(slug=slug).exists() or OldPageAddress.objects.filter(slug=slug).exists():
        number += 1
        slug = f'{base}-{number}'
    return SitePage.objects.create(
        title=title, slug=slug, blocks=page.blocks, updated_by=user, **{key: getattr(page, key) for key in FIELDS if key != 'title'},
    )


def _size(field):
    try:
        return field.size
    except OSError:
        return 0


def show_blocks(blocks, page=None):
    """The blocks as the site draws them: the chosen things with their addresses."""
    wanted = {'file': set(), 'video': set()}
    for block in blocks:
        for row in block.get('items', ()):
            wanted['video' if block['type'] == 'video' else 'file'].add(row['id'])
    files = MediaItem.objects.in_bulk(wanted['file'])
    videos = PostVideo.objects.in_bulk(wanted['video'])
    shown = []
    for block in blocks:
        kind = block['type']
        if 'items' not in block:
            shown.append(site_forms.shown(block, page) if kind == 'form' else block)
            continue
        items = []
        for row in block['items']:
            item = (videos if kind == 'video' else files).get(row['id'])
            if item is None:
                continue
            if kind == 'video':
                if item.status == PostVideo.Status.READY and item.video:
                    items.append({
                        'id': item.pk, 'title': row['text'] or item.title, 'video_url': item.video.url, 'poster_url': item.poster.url if item.poster else None,
                        'duration': item.duration, 'width': item.width, 'height': item.height,
                    })
            elif kind == 'images':
                items.append({'id': item.pk, 'url': item.shown.url, 'thumbnail': item.thumbnail.url if item.thumbnail else item.file.url, 'text': row['text'] or item.title})
            else:
                items.append({'id': item.pk, 'url': item.file.url, 'name': row['text'] or item.title or item.original_name, 'size': _size(item.file)})
        if items:
            shown.append({'type': kind, 'items': items})
    return shown


def show_page(page):
    return {
        'id': page.pk, 'path': page.path, 'title': page.title, 'label': page.label, 'text': page.text, 'art': page.art, 'picture': page.picture,
        'published': page.published, 'updated_at': page.updated_at, 'blocks': show_blocks(page.blocks, page),
    }


# ---------- What is written in a page ----------

def _written(schema, value):
    if schema['type'] in ('text', 'long', 'markdown'):
        yield value or ''
    elif schema['type'] == 'rows':
        for row in value or ():
            for key, inner in schema['fields'].items():
                yield from _written(inner, row.get(key))
    elif schema['type'] == 'place':
        yield (value or {}).get('address', '')
    elif schema['type'] == 'media':
        for row in value or ():
            yield row.get('text', '')


def written(page):
    """All words of a page, for the search and for the assistant."""
    parts = [page.title, page.text]
    for block in page.blocks:
        for key, schema in AROUND[block['type']]['fields'].items():
            if block['type'] == 'form' and key not in ('title', 'text'):
                continue
            parts += _written(schema, block.get(key))
        if block['type'] == 'countdown' and (when := read_moment(block.get('date'))):
            parts.append(f'{timezone.localtime(when):%d.%m.%Y %H:%M}')
    return [part for part in parts if part]


def field_at(page_blocks, path):
    """The text that `path` leads to: ('blocks', 2, 'rows', 0, 'title'). None when it is not one of the pencil."""
    if len(path) == 1:
        field = FIELDS.get(path[0]) if path[0] in ('title', 'text', 'label') else None
    elif len(path) in (3, 5) and path[0] == 'blocks' and isinstance(path[1], int):
        field = AROUND[page_blocks[path[1]]['type']]['fields'].get(path[2])
        if len(path) == 5:
            field = field['fields'].get(path[4]) if field and field['type'] == 'rows' and isinstance(path[3], int) else None
    else:
        return None
    return field if field and field['type'] in ('text', 'long', 'markdown') else None


# (model, what it is called, the field with the text)
WRITTEN_WITH_EDITOR = (
    ('blog.Posts', 'в публикацията', 'content'), ('blog.Event', 'в събитието', 'description'), ('blog.Changelog', 'в промяната', 'content'), ('blog.Notification', 'в известието', 'text'),
    ('blog.PrivacyPolicy', 'в политиката', 'content'), ('blog.TermsOfService', 'в условията', 'content'),
)


class UsedMedia:
    """Where on the site the things of the library stand, read once for a whole screen of them.
    A post has its own copy; a page and the texts of the site show the thing itself."""

    def __init__(self):
        self.places = []  # [(where, ids of files, ids of videos, everything written there)]
        for page in SitePage.objects.all():
            ids = {'video': set(), 'file': set()}
            for block in page.blocks:
                ids['video' if block['type'] == 'video' else 'file'].update(row['id'] for row in block.get('items', ()))
            self.places.append((f'на страницата „{page.title}“', ids['file'], ids['video'], f'{page.picture} {page.blocks}'))
        self.places += [(f'в „{row}“', set(), set(), str(row.changes)) for row in SiteContent.objects.all()]
        guide = set(GuideVideo.objects.values_list('video_id', flat=True))
        if guide:
            self.places.append(('в „Ръководство“', set(), guide, ''))
        # A picture put between two paragraphs with the text editor.
        for model, name, field in WRITTEN_WITH_EDITOR:
            rows_ = apps.get_model(model)
            rows_ = getattr(rows_, 'with_deleted', rows_._default_manager)
            self.places += [
                (f'{name} „{title}“', set(), set(), words)
                for title, words in ((str(row), getattr(row, field)) for row in rows_.filter(**{f'{field}__contains': '/library/'}))
            ]

    def of(self, item):
        if isinstance(item, PostVideo):
            return [title for title, _, videos, _ in self.places if item.pk in videos]
        addresses = [field.url for field in (item.file, item.display) if field]
        return [title for title, files, _, words in self.places if item.pk in files or any(address in words for address in addresses)]

    def ids(self, kind):
        return set().union(*(place[2 if kind == 'video' else 1] for place in self.places)) if self.places else set()
