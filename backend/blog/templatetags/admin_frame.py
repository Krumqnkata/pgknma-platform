import re

from django import template
from django.apps import apps
from django.contrib.admin.templatetags.admin_urls import add_preserved_filters
from django.urls import NoReverseMatch, reverse
from django.utils.text import Truncator

from blog.admin_navigation import build_areas, new_links
from blog.admin_titles import add_label, list_title, lower_noun
from blog.admin_shortcuts import clean_link, page_title
from blog.models import AdminRoleBaseline, AdminShortcut

register = template.Library()

# Pages with a large title of their own.
OWN_HEADING = re.compile(r'/admin/(content-calendar/|team-chat/.*)?')


def _heading(context, cl, areas):
    if 'deleted_objects' in context or 'deletable_objects' in context:
        return ''  # the question on the page is the title
    if cl is not None:
        # A list is called as in the menu. „Валентинки“ has a menu of its own with short names.
        path = context['request'].path
        named = (item['title'] for area in areas for item in area['items'] if item.get('active') and item['link'].partition('?')[0] == path)
        title = next(named, None) if cl.opts.app_label != 'valentine' else None
        return str(title or list_title(cl.opts))
    if context.get('own_heading'):
        return context['own_heading']
    original = context.get('original')
    if context.get('add') and context.get('opts') and original is None:  # „add“ is also in the page for the password of somebody
        return add_label(context['opts'])
    if original is not None and not isinstance(original, str):
        return Truncator(str(original)).chars(110)
    return str(context.get('content_title') or context.get('title') or '')


def _list_address(context, opts):
    """Back to the list, with the filters it had."""
    try:
        address = reverse(f'admin:{opts.app_label}_{opts.model_name}_changelist')
    except NoReverseMatch:
        return '/admin/'
    return add_preserved_filters({'opts': opts, 'preserved_filters': context.get('preserved_filters')}, address)


@register.simple_tag
def deleted_together(model_count, opts, selected=None):
    """[„коментари: 3“] – what goes with the record, without the technical tables."""
    technical = {
        str(model._meta.verbose_name_plural) for model in apps.get_models(include_auto_created=True) if model._meta.auto_created
    } | {str(AdminRoleBaseline._meta.verbose_name_plural)}
    own = len(selected) if selected else 1  # an unknown variable in a template is ''
    counts = []
    for name, count in model_count or ():
        if str(name) == str(opts.verbose_name_plural):
            count -= own
        if count > 0 and str(name) not in technical:
            counts.append(f'{lower_noun(str(name))}: {count}')
    return counts


@register.simple_tag(takes_context=True)
def admin_frame(context):
    """Everything the menu and the star need, once for each page."""
    request = context['request']
    if hasattr(request, 'admin_frame'):  # the menu and the top bar are two templates
        return request.admin_frame
    link = clean_link(request.get_full_path())
    shortcuts = list(AdminShortcut.objects.filter(user=request.user).order_by('position', 'pk'))
    current = next((item for item in shortcuts if item.link == link), None)
    cl, opts = context.get('cl'), context.get('opts')
    up = context.get('up')  # a screen that is not in a list of Django says itself where it belongs
    inside = bool(up) or (cl is None and opts is not None)  # a form, not a list
    profile = getattr(request.user, 'userprofile', None)
    navigation, is_full = context.get('sidebar_navigation') or [], bool(profile and profile.admin_full_menu)
    areas = build_areas(navigation, request.GET, full=is_full)
    frame = {
        'areas': areas,
        'is_full': is_full,
        'has_rare': any(item['full'] for section in navigation for item in section['items']),
        'new': new_links(request),
        'shortcuts': shortcuts,
        'link': link,
        'current': current,
        'title': current.title if current else page_title(context),
        'is_view': bool(link and '?' in link),
        'inside': inside,
        'back': up or (_list_address(context, opts) if inside else ''),
        'heading': '' if OWN_HEADING.fullmatch(request.path) else _heading(context, cl, areas),
    }
    request.admin_frame = frame
    return frame
