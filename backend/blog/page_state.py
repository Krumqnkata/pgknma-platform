"""Which pages of the site are on, and which of them search engines may list.

Four parts of the site have had a switch in „Настройки“ from the start. The other pages are kept in the
document „off“. What search engines may not list is in the document „sitemap“: such an address is left
out of the sitemap and its page says „noindex“, because Google finds pages by their links, too.
"""

import re

from . import site_content
from .models import SiteSettings

SETTING_OF = {
    '/bell-suggest': 'enable_bell_suggestions', '/weekly-poll': 'enable_weekly_poll', '/meme-of-the-week': 'enable_meme_of_the_week',
    '/program': 'enable_program_page', '/register': 'enable_user_registration',
}
# Without the home page, the news, the signing in and the documents the law asks for.
IN_OFF = site_content.CAN_BE_OFF


def can_be_off(path):
    return path in SETTING_OF or path in IN_OFF


def off_pages():
    """The addresses of the pages that are switched off now."""
    settings = SiteSettings.objects.filter(pk=1).first()
    return {
        *(path for path, name in SETTING_OF.items() if settings and not getattr(settings, name)),
        *site_content.load('off')['pages'],
    }


def switch_page(path, on, user):
    """Returns whether something changed."""
    if path in SETTING_OF:
        settings, _ = SiteSettings.objects.get_or_create(pk=1)
        if getattr(settings, SETTING_OF[path]) == on:
            return False
        setattr(settings, SETTING_OF[path], on)
        settings.save(update_fields=[SETTING_OF[path]])
        return True
    off = [other for other in site_content.load('off')['pages'] if other != path]
    return site_content.save('off', {'pages': sorted(off if on else [*off, path])}, user)


def base_of(path):
    """„/games/sudoku“ and „/gallery/12“ are parts of a page."""
    found = re.match(r'/(games|gallery)/', path)
    return f'/{found[1]}' if found else path


def may_be_listed(path, *, post=None, page=None):
    """Whether a search engine may show this address. `post` and `page` are the record behind it."""
    if path in site_content.PRIVATE_PAGES or base_of(path) in off_pages():
        return False
    rules = site_content.load('sitemap')
    if post is not None:
        return post.pk not in rules['hidden_posts'] and rules['albums' if path.startswith('/gallery/') else 'posts']
    if page is not None:
        return rules['own'] and page.pk not in rules['hidden_own']
    return base_of(path) not in rules['hidden']  # with „/games“ hidden, every game is hidden, too
