from django import template
from django.contrib.admin.templatetags.admin_urls import add_preserved_filters
from django.urls import NoReverseMatch, reverse
from django.utils.text import Truncator

from blog.admin_navigation import build_areas, new_links
from blog.admin_titles import add_label
from blog.admin_shortcuts import clean_link, page_title, recent_records
from blog.models import AdminShortcut

register = template.Library()

# Pages with a large title of their own.
OWN_HEADING = ('/admin/', '/admin/content-calendar/', '/admin/team-chat/')


def _heading(context, cl):
    if cl is not None:
        return str(cl.opts.verbose_name_plural)
    if context.get('add') and context.get('opts'):
        return add_label(context['opts'])
    original = context.get('original')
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
    inside = cl is None and opts is not None  # a form, not a list
    frame = {
        'areas': build_areas(context.get('sidebar_navigation') or []),
        'new': new_links(request),
        'shortcuts': shortcuts,
        'recent': recent_records(request.user),
        'link': link,
        'current': current,
        'title': current.title if current else page_title(context),
        'is_view': bool(link and '?' in link),
        'inside': inside,
        'back': _list_address(context, opts) if inside else '',
        'heading': '' if request.path in OWN_HEADING else _heading(context, cl),
    }
    request.admin_frame = frame
    return frame
