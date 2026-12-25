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
from .visit_stats import counted_path

# What is managed from each page of the site: (what it is called, app, model).
_MANAGED = {
    '/': ('Публикации', 'blog', 'posts'), '/news': ('Публикации', 'blog', 'posts'), '/gallery': ('Публикации', 'blog', 'posts'),
    '/events': ('Събития', 'blog', 'event'), '/program': ('Учебна програма', 'blog', 'scheduleentry'),
    '/bell-suggest': ('Предложения за песни', 'blog', 'bellsongsuggestion'), '/meme-of-the-week': ('Мемета', 'blog', 'memeofweek'),
    '/weekly-poll': ('Анкети', 'blog', 'pollquestion'), '/gamification': ('Мисии', 'blog', 'mission'), '/changelog': ('Новости в сайта', 'blog', 'changelog'),
    '/contact': ('Съобщения', 'blog', 'contactsubmission'), '/privacy-policy': ('Политика за поверителност', 'blog', 'privacypolicy'),
    '/terms-of-service': ('Условия', 'blog', 'termsofservice'),
}


def _model_admin(app_label, model_name):
    return admin.site._registry.get(apps.get_model(app_label, model_name))


def _edit(request, path, post):
    if post is not None:
        if not _model_admin('blog', 'posts').has_change_permission(request, post):
            return None
        return {'label': 'Редактирай', 'title': f'Редактирай „{post.title}“', 'url': reverse('admin:blog_posts_change', args=(post.pk,))}
    if path not in _MANAGED:
        return None
    title, app_label, model_name = _MANAGED[path]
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
    path = path.split('?')[0].rstrip('/') or '/'
    found = re.fullmatch(r'/(?:post|gallery)/(\d{1,9})', path)
    post = _model_admin('blog', 'posts').get_queryset(request).filter(pk=found.group(1)).first() if found else None
    return {
        'edit': _edit(request, path, post), 'statistics': _statistics(request, path, post),
        'new': [{'title': row['title'], 'url': row['link']} for row in new_links(request)], 'admin': reverse('admin:index'),
    }
