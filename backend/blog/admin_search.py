"""Ctrl+K in the admin: quick actions, pages, posts, events, polls and people.

Unfold adds the lists of models by itself. Everything here goes through the menu and the
ModelAdmin of each model, so nobody finds what they may not open.
"""

from django.contrib import admin
from django.contrib.auth.models import User
from django.urls import reverse
from unfold.dataclasses import SearchResult

from .admin_navigation import build_admin_navigation
from .models import Event, PollQuestion, Posts

RECORDS_PER_MODEL = 6
ACTIONS = (
    ('Нова публикация', Posts, 'edit_square'),
    ('Ново събитие', Event, 'event'),
    ('Нова анкета', PollQuestion, 'poll'),
)
RECORDS = (
    (Posts, 'Публикация', 'article'),
    (Event, 'Събитие', 'event'),
    (PollQuestion, 'Анкета', 'poll'),
    (User, 'Потребител', 'person'),
)


def _url(model, page, *args):
    return reverse(f'admin:{model._meta.app_label}_{model._meta.model_name}_{page}', args=args)


def _actions(request, term):
    for title, model, icon in ACTIONS:
        if term in title.lower() and admin.site.get_model_admin(model).has_add_permission(request):
            yield SearchResult(title=title, description='Действие', link=_url(model, 'add'), icon=icon)


def _pages(request, term):
    # Lists whose own name matches are already in Unfold's results.
    listed = {
        reverse(f'admin:{model._meta.app_label}_{model._meta.model_name}_changelist')
        for model in admin.site._registry
        if term in str(model._meta.verbose_name_plural).lower()
    }
    for section in build_admin_navigation(request):
        for item in section['items']:
            if term in item['title'].lower() and item['link'] not in listed:
                yield SearchResult(
                    title=item['title'], description=section.get('title', 'Страница'),
                    link=item['link'], icon=item['icon'],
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


def search(request, term):
    """UNFOLD["COMMAND"]["search_callback"]; the term is already in lower case."""
    term = term.strip()
    if len(term) < 2:
        return []
    return [*_actions(request, term), *_pages(request, term), *_records(request, term)]
