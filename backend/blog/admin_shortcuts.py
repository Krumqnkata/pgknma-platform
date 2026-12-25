"""„Любими“ in the menu of the admin.

A shortcut is any page of the admin that somebody has starred. With a filter or a search in its
address it is a saved view, for example „Моите чернови“. Everyone has their own.
"""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from django.contrib import admin, messages
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect
from django.utils.text import Truncator
from django.views.decorators.http import require_POST

from .admin_navigation import ADMIN_NAVIGATION
from .models import AdminShortcut

LIMIT = 20
_NOT_KEPT = {'p', 'all', '_popup', '_to_field', '_changelist_filters', 'copy'}  # the place in a list, not the view


def clean_link(address):
    """The address of a page of this admin without its host, or None for anything else."""
    parts = urlsplit((address or '').strip())
    if parts.scheme or parts.netloc or not re.fullmatch(r'/admin/[\w./-]*', parts.path) or '//' in parts.path or '..' in parts.path:
        return None
    query = urlencode([(key, value) for key, value in parse_qsl(parts.query) if key not in _NOT_KEPT])
    link = parts.path + (f'?{query}' if query else '')
    return link if len(link) <= 500 else None


def icon_for(link):
    """The icon of the menu item to which the page belongs."""
    path = link.split('?')[0]
    items = [item for section in ADMIN_NAVIGATION for item in section['items'] if path.startswith(item['link'].split('?')[0])]
    return max(items, key=lambda item: len(item['link'].split('?')[0]))['icon'] if items else 'star'


@require_POST
def shortcut_save(request):
    """Star a page or give it another name; back to the same page afterwards."""
    link = clean_link(request.POST.get('link'))
    title = ' '.join(request.POST.get('title', '').split())[:80]
    if link is None:
        return HttpResponseBadRequest('Тази страница не може да се добави в любими.')
    own = AdminShortcut.objects.filter(user=request.user)
    if not title:
        messages.error(request, 'Напишете име за любимата страница.')
    elif not own.filter(link=link).exists() and own.count() >= LIMIT:
        messages.error(request, f'Може да имате до {LIMIT} любими. Махнете някоя и опитайте пак.')
    else:
        AdminShortcut.objects.update_or_create(
            user=request.user, link=link, defaults={'title': title, 'icon': icon_for(link)},
            create_defaults={'title': title, 'icon': icon_for(link), 'position': own.count()},
        )
        messages.success(request, f'„{title}“ е в любими.')
    return redirect(link)


@require_POST
def shortcut_remove(request, pk):
    shortcut = AdminShortcut.objects.filter(user=request.user, pk=pk).first()
    if shortcut:
        shortcut.delete()
        messages.success(request, f'„{shortcut.title}“ вече не е в любими.')
    return redirect(clean_link(request.POST.get('next')) or 'admin:index')


@require_POST
def shortcut_order(request):
    """The ids in their new order, after dragging in the menu."""
    ids = [int(value) for value in request.POST.get('ids', '').split(',') if value.isdigit()][:LIMIT]
    for shortcut in AdminShortcut.objects.filter(user=request.user, pk__in=ids):
        shortcut.position = ids.index(shortcut.pk)
        shortcut.save(update_fields=('position',))
    return JsonResponse({'ok': True})


def page_title(context):
    """A suggested name for the open page: the list with its filters, or the record."""
    cl = context.get('cl')
    if cl is not None:
        parts = [str(cl.opts.verbose_name_plural)]
        for spec in getattr(cl, 'filter_specs', ()):
            try:
                chosen = [str(choice['display']) for choice in list(spec.choices(cl))[1:] if choice.get('selected')]
            except Exception:  # noqa: BLE001 - some filters have fields instead of choices
                chosen = []
            parts += chosen[:1]
        if getattr(cl, 'query', ''):
            parts.append(f'„{cl.query}“')
        return Truncator(' · '.join(parts)).chars(80)
    original = context.get('original')
    if original is not None and not isinstance(original, str):
        return Truncator(str(original)).chars(80)
    return Truncator(str(context.get('content_title') or context.get('title') or '')).chars(80)
