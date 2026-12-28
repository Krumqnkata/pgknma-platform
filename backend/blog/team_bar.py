"""The bar the staff see on the public site: edit this page, its analysis, something new.

Every link is given only when the admin itself would let this person in, so the bar never
leads to „Нямате право“.
"""

import re
from urllib.parse import urlencode

from django.apps import apps
from django.contrib import admin
from django.urls import reverse

from .admin_navigation import new_links
from .models import SitePage
from .site_content import DEFAULTS, DOCUMENTS
from .site_pages import built_in_slug
from .visit_stats import counted_path

# What is managed from each page of the site: (what it is called, app, model).
MANAGED = {
    '/': ('Публикации', 'blog', 'posts'), '/news': ('Публикации', 'blog', 'posts'), '/gallery': ('Публикации', 'blog', 'posts'),
    '/events': ('Събития', 'blog', 'event'), '/program': ('Учебна програма', 'blog', 'scheduleentry'),
    '/bell-suggest': ('Предложения за песни', 'blog', 'bellsongsuggestion'), '/meme-of-the-week': ('Мемета', 'blog', 'memeofweek'),
    '/weekly-poll': ('Анкети', 'blog', 'pollquestion'), '/gamification': ('Мисии', 'blog', 'mission'), '/changelog': ('Новости в сайта', 'blog', 'changelog'),
    '/contact': ('Съобщения', 'blog', 'contactsubmission'), '/privacy-policy': ('Политика за поверителност', 'blog', 'privacypolicy'),
    '/terms-of-service': ('Условия', 'blog', 'termsofservice'),
}


# The texts of one page: they are changed together with it.
TEXT_OF = {'/': 'home', '/faq': 'faq', '/contact': 'contact', '/developers': 'team', '/gamification': 'points', '/easter-egg': 'patron', '/tv': 'tv', '/program': 'lessons'}
# Texts of other screens with words on this page.
TEXTS_ON = {'/games': ('points', 'jokes'), '/weekly-poll': ('jokes',), '/bell-suggest': ('rules',), '/meme-of-the-week': ('rules',)}


def _model_admin(app_label, model_name):
    return admin.site._registry.get(apps.get_model(app_label, model_name))


def _edit(request, path, post, page):
    if post is not None:
        if not _model_admin('blog', 'posts').has_change_permission(request, post):
            return None
        return {'label': 'Редактирай', 'title': f'Редактирай „{post.title}“', 'url': reverse('admin:blog_posts_change', args=(post.pk,))}
    if page is not None:
        return {'label': 'Редактирай', 'title': f'Редактирай „{page.title}“', 'url': reverse('admin:blog_sitepage_change', args=(page.pk,))}
    if path in DEFAULTS['pages'] and request.user.has_perm('blog.change_sitecontent') and request.user.has_perm('blog.change_sitepage'):
        return {'label': 'Редактирай', 'title': 'Редактирай тази страница', 'url': reverse('admin:blog_sitepage_built_in', args=(built_in_slug(path),))}
    if path in TEXT_OF and request.user.has_perm('blog.change_sitecontent'):
        name = TEXT_OF[path]
        return {'label': 'Редактирай', 'title': f'Редактирай: {DOCUMENTS[name]["title"]}', 'url': reverse('admin:blog_sitecontent_edit', args=(name,))}
    if path not in MANAGED:
        return None
    title, app_label, model_name = MANAGED[path]
    model_admin = _model_admin(app_label, model_name)
    if model_admin is None or not model_admin.has_view_or_change_permission(request):
        return None
    return {'label': 'Управлявай', 'title': f'Управлявай: {title}', 'url': reverse(f'admin:{app_label}_{model_name}_changelist')}


def _statistics(request, path, post):
    if not request.user.has_perm('blog.view_pageview'):
        return None
    if post is not None:
        return reverse('admin:blog_pageview_post', args=(post.pk,))
    if counted_path(path) is None:
        return reverse('admin:blog_pageview_changelist')
    return f'{reverse("admin:blog_pageview_journeys")}?{urlencode({"page": path})}'


def team_bar(request, path):
    from .post_changes import must_wait  # it needs the list of the texts above

    path = path.split('?')[0].rstrip('/') or '/'
    found = re.fullmatch(r'/(?:post|gallery)/(\d{1,9})', path)
    post = _model_admin('blog', 'posts').get_queryset(request).filter(pk=found.group(1)).first() if found else None
    page = SitePage.objects.made().filter(slug=path[1:]).first() if path.count('/') == 1 and request.user.has_perm('blog.change_sitepage') else None
    return {
        'edit': _edit(request, path, post, page), 'statistics': _statistics(request, path, post),
        # What the pencil may change here.
        'pencil': {
            'content': request.user.has_perm('blog.change_sitecontent'), 'page': page is not None or (path in DEFAULTS['pages'] and request.user.has_perm('blog.change_sitepage')),
            'post': post is not None and path.startswith('/post/') and _model_admin('blog', 'posts').has_change_permission(request, post),
            'post_waits': post is not None and must_wait(request.user, post),
        },
        'new': [{'title': row['title'], 'url': row['link']} for row in new_links(request)], 'admin': reverse('admin:index'),
    }
