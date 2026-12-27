"""„Google и споделяне → Sitemap“: what the search engines hear about and what is hidden from them.

The list itself is made by the site (blog/sitemaps.py), so a new post is in it at once. Here are only
the exceptions; they are kept in the document „sitemap“ and used by blog/page_state.py as well.
"""

import re
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import reverse

from . import page_state, site_content
from .models import Posts, SiteContent, SitePage
from .public_content import public_posts_queryset
from .sitemaps import SITEMAPS

NOT_FOR_GOOGLE = re.compile(r'/(admin|api|preview|sitemap|notification|verify-email)(/|$)')


def _numbers(values):
    return [int(value) for value in values if value.isdigit()]


def _own_addresses(values, listed):
    """The checked addresses written by hand and what is wrong with them."""
    found, problem = [], ''
    for value in values:
        value = value.strip()
        if not value:
            continue
        parts = urlsplit(value)
        if parts.scheme == 'https' and parts.hostname == settings.SITEMAP_DOMAIN:
            value = f'{parts.path or "/"}{f"?{parts.query}" if parts.query else ""}'
        if not value.startswith('/') or not site_content.safe_link(value) or len(value) > 200:
            problem = f'„{value[:60]}“ не става. Напиши адрес от този сайт, например /files/pravilnik.pdf.'
        elif NOT_FOR_GOOGLE.match(value) or value in site_content.PRIVATE_PAGES:
            problem = f'{value} не е за Google: отваря се само от хора с профил или от екипа.'
        elif value in listed:
            problem = f'{value} вече е в sitemap-а.'
        elif value not in found:
            found.append(value)
    return found, problem


def _addresses(name):
    """What one part of the sitemap gives now."""
    part = SITEMAPS[name]()
    return [part.location(item) for item in part.items()]


def sitemap_view(model_admin, request):
    rules, off = site_content.load('sitemap'), page_state.off_pages()
    pages = {path: page['name'] for path, page in site_content.load('pages').items() if path not in site_content.PRIVATE_PAGES}
    own_pages = list(SitePage.objects.live().order_by('title'))
    may_change, problem = model_admin.has_change_permission(request), ''

    if request.method == 'POST':
        if not may_change:
            raise PermissionDenied
        sent = request.POST
        shown, own_shown = set(sent.getlist('page')), set(_numbers(sent.getlist('own_page')))
        rules = {
            **{name: name in sent for name in ('posts', 'albums', 'own')},
            # A page that is switched off cannot be ticked here: it stays as it was.
            'hidden': [path for path in pages if (path in rules['hidden'] if path in off else path not in shown)],
            'hidden_own': [*(page.pk for page in own_pages if page.pk not in own_shown), *(pk for pk in rules['hidden_own'] if pk not in {page.pk for page in own_pages})],
            'hidden_posts': list(Posts.objects.filter(pk__in=_numbers(sent.getlist('hidden_post'))).order_by('-pk').values_list('pk', flat=True)),
        }
        rules['extra'], problem = _own_addresses(sent.getlist('extra'), {address for name in SITEMAPS if name != 'extra' for address in _addresses(name)})
        if not problem:
            data, errors = site_content.clean_document('sitemap', rules)
            problem = next(iter(errors.values()), '')
        if not problem:
            model_admin.keep(request, 'sitemap', data)
            messages.success(request, 'Запазено. Google ще го види, когато пак прочете sitemap-а: обикновено до няколко дни.')
            return redirect('admin:blog_sitecontent_sitemap')
        messages.error(request, f'Не е запазено. {problem}')
        rules['extra'] = [value for value in sent.getlist('extra') if value.strip()]

    posts = public_posts_queryset()
    request.current_app = model_admin.admin_site.name
    return TemplateResponse(request, 'admin/sitemap.html', {
        **model_admin.admin_site.each_context(request), 'title': 'Sitemap', 'content_title': 'Sitemap', 'up': reverse('admin:blog_sitecontent_google'), 'rules': rules, 'can_change': may_change, 'problem': problem,
        'total': sum(len(_addresses(name)) for name in SITEMAPS), 'address': f'{settings.SITEMAP_PROTOCOL}://{settings.SITEMAP_DOMAIN}/sitemap/',
        'groups': [
            {'name': 'posts', 'title': 'Публикации', 'icon': 'article', 'about': 'Всяка нова влиза сама, щом излезе на сайта', 'count': posts.count(), 'on': rules['posts']},
            {'name': 'albums', 'title': 'Албуми', 'icon': 'photo_library', 'about': 'Страницата в „Галерия“ на всяка публикация със снимки', 'count': posts.filter(images__waiting=False).distinct().count(), 'on': rules['albums']},
            {'name': 'own', 'title': 'Страници на екипа', 'icon': 'draft', 'about': 'Направените от „Страници“', 'count': len(own_pages), 'on': rules['own']},
        ],
        'pages': [{'value': path, 'name': name, 'path': path, 'on': path not in rules['hidden'] and path not in off, 'off': path in off} for path, name in pages.items()],
        'own_pages': [{'value': page.pk, 'name': page.title, 'path': page.path, 'on': page.pk not in rules['hidden_own']} for page in own_pages],
        'hidden_posts': Posts.objects.filter(pk__in=rules['hidden_posts']).order_by('-pk'),
        'posts': posts.order_by('-pk').values_list('pk', 'title') if may_change else [],
        'last': SiteContent.objects.filter(pk='sitemap').exclude(changes={}).select_related('updated_by').first(),
        'told_in_robots': '/sitemap/' in site_content.load('robots')['text'],
    })
