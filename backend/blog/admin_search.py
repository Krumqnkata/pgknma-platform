"""Ctrl+K in the admin: quick actions, pages, the texts of the site, the settings and the records.

Everything here goes through the menu and the ModelAdmin of each model, so nobody finds what they
may not open. The lists of models that Unfold adds by itself are turned off at the end of admin.py:
the menu has the same lists with the names people know.
"""

from django.contrib import admin
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils.text import Truncator
from unfold.dataclasses import SearchResult

from . import site_content, site_pages
from .admin_navigation import AREAS, build_admin_navigation
from .models import Event, PollQuestion, Posts, SitePage, SiteSettings
from .team_bar import TEXT_OF

RECORDS_PER_MODEL = 6
MOST_TEXTS = 8
ACTIONS = (
    ('Нова публикация', Posts, 'edit_square'),
    ('Ново събитие', Event, 'event'),
    ('Нова анкета', PollQuestion, 'poll'),
    ('Нова страница', SitePage, 'web_stories'),
)
RECORDS = (
    (Posts, 'Публикация', 'article'),
    (Event, 'Събитие', 'event'),
    (PollQuestion, 'Анкета', 'poll'),
    (User, 'Потребител', 'person'),
)


def _url(model, page, *args):
    return reverse(f'admin:{model._meta.app_label}_{model._meta.model_name}_{page}', args=args)


def _has(term, *texts):
    """Every word of the search is somewhere in the texts: „лимит коментари“."""
    whole = ' '.join(map(str, texts)).lower()
    return all(word in whole for word in term.split())


def _actions(request, term):
    for title, model, icon in ACTIONS:
        if _has(term, title) and admin.site.get_model_admin(model).has_add_permission(request):
            yield SearchResult(title=title, description='Действие', link=_url(model, 'add'), icon=icon)


def _pages(request, term):
    areas = {area['key']: area['title'] for area in AREAS}
    for section in build_admin_navigation(request):
        for item in section['items']:
            if _has(term, item['title']):
                area, part = areas[section['area']], section.get('title')
                yield SearchResult(title=item['title'], description=area if part in (None, area) else f'{area} · {part}', link=item['link'], icon=item['icon'])


# ---------- The texts of the site ----------

def _words(value):
    """All texts inside a value: the questions and answers of a list, too."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        value = value.values()
    return [text for inner in value for text in _words(inner)] if isinstance(value, (list, tuple, type({}.values()))) else []


def _around(text, term):
    """The piece of a long text in which the first word of the search stands."""
    text = ' '.join(text.split())
    start = max(text.lower().find(term.split()[0]) - 25, 0)
    start = text.rfind(' ', 0, start) + 1 if start else 0
    return ('…' if start else '') + Truncator(text[start:]).chars(70)


def _document_url(name):
    address = next((address for address, own in TEXT_OF.items() if own == name), None)
    if address and name != 'contact':
        return reverse('admin:blog_sitepage_built_in', args=(site_pages.built_in_slug(address),)), f'docs.{name}.'
    return reverse('admin:blog_sitecontent_edit', args=(name,)), ''


def _site_texts(request, term):
    """The fields of „Сайт“: (found by their names, found by what is written in them)."""
    if not request.user.has_perm('blog.change_sitecontent'):
        return [], []
    may_open_pages = request.user.has_perm('blog.change_sitepage')
    by_name, by_text = [], []
    if may_open_pages:
        for address, page in site_content.load('pages').items():
            url = reverse('admin:blog_sitepage_built_in', args=(site_pages.built_in_slug(address),))
            if _has(term, 'страница', page['name'], address):
                by_name.append(SearchResult(title=page['name'], description=f'Страница на сайта · {address}', link=url, icon='web'))
            elif _has(term, *page.values()):
                by_text.append(SearchResult(title=page['name'], description=f'Пише в страницата · {address}', link=url, icon='web'))
    for name, document in site_content.DOCUMENTS.items():
        if document.get('pages') or name == 'off':
            continue
        if document.get('own_screen'):
            if _has(term, document['title'], document['about'], 'карта на сайта'):
                by_name.append(SearchResult(title=document['title'], description=document['about'], link=reverse(f'admin:blog_sitecontent_{name}'), icon=document['icon']))
            continue
        (url, before), values = _document_url(name), None
        if not may_open_pages:
            url, before = reverse('admin:blog_sitecontent_edit', args=(name,)), ''
        if _has(term, document['title']):
            by_name.append(SearchResult(title=document['title'], description=document['about'], link=url, icon=document['icon']))
        for group, _, fields in document['groups']:
            for key, field in fields.items():
                label = field['label'] or group
                place = document['title'] if label == group else f'{document["title"]} · {group}'  # every letter has a „Тема“
                result = {'title': label, 'link': f'{url}#{before}{key}', 'icon': document['icon']}
                if _has(term, label, group, field.get('help', '')):
                    by_name.append(SearchResult(description=place, **result))
                    continue
                values = values or site_content.load(name)
                found = next((text for text in _words(values[key]) if _has(term, text)), None)
                if found:
                    by_text.append(SearchResult(description=f'{place} · „{_around(found, term)}“', **result))
    return by_name[:MOST_TEXTS], by_text[:MOST_TEXTS]


# ---------- The settings ----------

def _settings(request, term):
    model_admin = admin.site.get_model_admin(SiteSettings)
    if not model_admin.has_view_or_change_permission(request):
        return
    record = SiteSettings.objects.order_by('pk').first()
    if record is None:
        return
    url = _url(SiteSettings, 'change', record.pk)
    for (section, options), (icon, _, about) in zip(model_admin.fieldsets, model_admin.SECTIONS, strict=True):
        is_ai = section in model_admin.AI_SECTIONS
        for name in options['fields']:
            if name in model_admin.readonly_fields:
                continue
            field = SiteSettings._meta.get_field(name)
            if _has(term, field.verbose_name, field.help_text, section):
                yield SearchResult(
                    title=str(field.verbose_name), description=f'{"Настройки на ИИ" if is_ai else "Настройки"} · {section}',
                    link=f'{url}{"?part=ai" if is_ai else ""}#id_{name}', icon=icon,
                )


def _records(request, term):
    for model, description, icon in RECORDS:
        model_admin = admin.site.get_model_admin(model)
        if not model_admin.has_view_permission(request):
            continue
        rows, may_repeat = model_admin.get_search_results(request, model_admin.get_queryset(request), term)
        if may_repeat:
            rows = rows.distinct()
        # A word in the title says more than one in the text.
        found = sorted(rows.order_by('-pk')[:50], key=lambda row: term not in str(row).lower())
        for row in found[:RECORDS_PER_MODEL]:
            yield SearchResult(title=str(row), description=description, link=_url(model, 'change', row.pk), icon=icon)
    pages = admin.site.get_model_admin(SitePage)
    if pages.has_view_or_change_permission(request):
        for page in pages.get_queryset(request)[:200]:
            if _has(term, page.title, page.path):
                yield SearchResult(title=page.title, description=f'Наша страница · {page.path}', link=_url(SitePage, 'change', page.pk), icon='draft')


def search(request, term):
    """UNFOLD["COMMAND"]["search_callback"]; the term is already in lower case."""
    term = ' '.join(term.split())
    if len(term) < 2:
        return []
    by_name, by_text = _site_texts(request, term)
    found = [*_actions(request, term), *_pages(request, term), *by_name, *_settings(request, term), *_records(request, term), *by_text]
    return list({result.link: result for result in reversed(found)}.values())[::-1]  # one row for each address, the first one
