"""The page that opens the site, with the title, description and picture of the exact address.

React draws everything on the page, but Facebook and Viber read only what the server sends. So Django
takes the built index.html and puts in it the head of the opened page and the changed texts of the
site; the first thing on the screen is then already right.
"""

import hashlib
import json
import logging
import mimetypes
import re
import secrets
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.http import FileResponse, HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import render
from django.utils.cache import get_conditional_response
from django.utils.html import escape, json_script
from django.utils import timezone
from django.utils.text import Truncator
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_safe

from . import page_state, site_content, site_pages
from .ai.summaries import markdown_to_text
from .automatic_notifications import event_moment
from .models import OldPageAddress, SiteSettings, SitePage
from .public_content import public_events_queryset, public_posts_queryset

logger = logging.getLogger(__name__)

SITE = 'ПГКНМА Блог'
COMMON_PICTURE = '/social-preview.jpg'
OWN_HEAD = (
    re.compile(r'<title\b[^>]*>.*?</title>\s*', re.IGNORECASE | re.DOTALL),
    re.compile(r'<meta\s+name=["\']description["\'][^>]*>\s*', re.IGNORECASE),
    re.compile(r'<link\s+rel=["\']canonical["\'][^>]*>\s*', re.IGNORECASE),
    re.compile(r'<meta\s+property=["\'](?:og:|article:)[^"\']+["\'][^>]*>\s*', re.IGNORECASE),
    re.compile(r'<meta\s+name=["\'](?:twitter:[^"\']+|robots)["\'][^>]*>\s*', re.IGNORECASE),
)


@lru_cache(maxsize=2)
def _bare_index(path, changed_at):
    """The built index.html without its general head; read again only when a new version comes."""
    html = Path(path).read_text(encoding='utf-8')
    if not re.search(r'</head>', html, re.IGNORECASE):
        raise ValueError('no head')
    for pattern in OWN_HEAD:
        html = pattern.sub('', html)
    return html


def _whole(address):
    return urljoin(f'{settings.PUBLIC_SITE_URL}/', address.lstrip('/')) if not address.startswith('https://') else address


# ---------- What each address is ----------

def _post(pk):
    return public_posts_queryset().prefetch_related('categories').filter(pk=pk).first()


def _shown_profile(username):
    user = get_user_model().objects.filter(username__iexact=username, is_active=True).select_related('userprofile').order_by('pk').first()
    profile = getattr(user, 'userprofile', None) if user else None
    return user is not None and (profile is None or profile.public_profile_enabled)


def _event(pk):
    """An event that was shared opens with its own title: /events?event=12."""
    event = public_events_queryset().filter(pk=pk).first() if re.fullmatch(r'\d{1,9}', pk or '') else None
    if event is None:
        return None
    return {
        'title': event.shown_title, 'description': f'{event_moment(event).capitalize()}, {event.location}. {Truncator(markdown_to_text(event.description)).chars(120)}',
        'picture': site_content.load('pages')['/events']['picture'], 'address': f'/events?event={event.pk}', 'private': True,
    }


def describe(path):
    """{'title', 'description', …} of a page of the site, or None when there is no such page."""
    if path in site_content.DEFAULTS['pages']:
        page = site_content.load('pages')[path]
        return {
            'title': SITE if path == '/' else page['name'], 'description': page['description'], 'picture': page['picture'],
            'private': not page_state.may_be_listed(path),
        }
    if found := re.fullmatch(r'/(post|gallery)/(\d{1,9})', path):
        post = _post(int(found.group(2)))
        if post is None:
            return None
        category = next(iter(post.categories.all()), None)
        return {
            'title': post.title if found.group(1) == 'post' else f'Албум: {post.title}', 'description': post.hook or 'Новини и събития от ПГКНМА.',
            'picture': post.banner.url if post.banner else '', 'picture_alt': post.title, 'kind': 'article',
            'published': (post.published_at or post.created_at).isoformat(), 'section': category.full_name if category else '',
            'private': not page_state.may_be_listed(path, post=post),
        }
    if found := re.fullmatch(r'/games/([a-z-]{1,40})', path):
        from .games.definitions import GAMES

        game = GAMES.get(found.group(1))
        return {'title': f'Игра: {game[0]}', 'description': game[1], 'picture': '', 'private': not page_state.may_be_listed(path)} if game else None
    if found := re.fullmatch(r'/users/([^/]{1,150})', path):
        # A profile is for the people of the site, not for Google; one that is missing or hidden is not there.
        return {'title': 'Профил', 'description': 'Профил в блога на ПГКНМА.', 'picture': '', 'private': True} if _shown_profile(unquote(found.group(1))) else None
    if path == '/verify-email' or re.fullmatch(r'/(notification|preview)/[\w-]{1,64}', path):
        return {'title': 'Преглед' if path.startswith('/preview/') else SITE, 'description': '', 'picture': '', 'private': True}
    page = SitePage.objects.live().filter(slug=path.strip('/')).first() if path.count('/') == 1 else None
    if page:
        return {'title': page.title, 'description': page.text or f'{page.title}: информация от ПГКНМА.', 'picture': page.picture, 'private': not page_state.may_be_listed(path, page=page)}
    return None


def head(page, path):
    title = page['title'] if SITE in page['title'] else f'{page["title"]} | {SITE}'
    address, picture = _whole(page.get('address', path)), _whole(page['picture'] or COMMON_PICTURE)
    tags = [
        ('name', 'description', page['description']), ('name', 'robots', 'noindex, nofollow' if page.get('private') else 'index, follow'),
        ('property', 'og:title', title), ('property', 'og:description', page['description']), ('property', 'og:type', page.get('kind', 'website')),
        ('property', 'og:url', address), ('property', 'og:site_name', SITE), ('property', 'og:locale', 'bg_BG'),
        ('property', 'og:image', picture), ('property', 'og:image:secure_url', picture),
        ('property', 'og:image:type', mimetypes.guess_type(picture)[0] or 'image/jpeg'), ('property', 'og:image:alt', page.get('picture_alt') or page['title']),
    ]
    if 'published' in page:
        tags += [('property', 'article:published_time', page['published']), ('property', 'article:section', page['section'])]
    tags += [
        ('name', 'twitter:card', 'summary_large_image'), ('name', 'twitter:title', title), ('name', 'twitter:description', page['description']),
        ('name', 'twitter:image', picture), ('name', 'twitter:image:alt', page.get('picture_alt') or page['title']),
    ]
    lines = [f'<title>{escape(title)}</title>', f'<link rel="canonical" href="{escape(address)}">']
    return '\n  '.join([*lines, *(f'<meta {kind}="{name}" content="{escape(value)}">' for kind, name, value in tags)])


def _around(path):
    """The blocks of the team around this page, so that they are there from the first moment."""
    if path not in site_content.DEFAULTS['pages']:
        return ''
    page = SitePage.objects.shown().filter(built_in=path).first()
    return f'  {json_script(site_pages.show_page(page), "site-around")}\n' if page else ''


@require_safe
def robots(request):
    response = HttpResponse(site_content.load('robots')['text'] + '\n', content_type='text/plain; charset=utf-8')
    response['Cache-Control'] = 'no-cache'  # Cloudflare would keep the old one
    return response


def _local_file(path):
    """`runserver` alone gives the whole site, also its scripts and pictures. On the server Apache does it."""
    folder = settings.FRONTEND_INDEX_PATH.parent.resolve()
    file = (folder / path.lstrip('/')).resolve()
    if settings.DEBUG and path != '/' and file.is_relative_to(folder) and file.is_file():
        return FileResponse(file.open('rb'), content_type=mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
    return None


# ---------- What the browser may run on a page (Content-Security-Policy) ----------

PROTECTION_HEADER = {'report': 'Content-Security-Policy-Report-Only', 'on': 'Content-Security-Policy'}
INLINE_SCRIPT = re.compile(r'<script(?=[\s>])(?![^>]*\bsrc\s*=)(?![^>]*application/json)', re.IGNORECASE)
REPORTS_A_DAY = 200


def _policy(nonce):
    """Our own inline scripts carry the nonce, and Cloudflare puts it on the scripts it adds too.

    Google sign-in and Turnstile bring their own scripts. A frame in a text may come from any https site,
    because MarkdownRenderer.tsx keeps it in a sandbox; pictures may too.
    """
    return '; '.join((
        "default-src 'self'",
        f"script-src 'self' 'nonce-{nonce}' https://accounts.google.com/gsi/client https://challenges.cloudflare.com",
        "style-src 'self' 'unsafe-inline' https://accounts.google.com/gsi/style",
        "img-src 'self' data: blob: https:",
        "media-src 'self' blob: https:",
        "font-src 'self' data:",
        "connect-src 'self' https://accounts.google.com/gsi/ https://challenges.cloudflare.com",
        'frame-src https:',
        "worker-src 'self' blob:",
        "manifest-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'self'",
        'report-uri /api/csp-report/',
    ))


def _for_the_journal(value, limit):
    """Visible ASCII only: what a browser sends must not start lines of its own in the journal."""
    return re.sub(r'[^\x21-\x7e]', '?', value.replace('\n', ' ')[:limit])


@csrf_exempt
@require_POST
def csp_report(request):
    """What the policy stopped or would have stopped, for the journal of the server (Ръководство → runbook).

    Only the kind and the site it came from, never the rest of the address; the same thing once a day.
    """
    try:
        report = json.loads(request.body[:16384]).get('csp-report') or {}
        directive = (str(report.get('effective-directive') or report.get('violated-directive') or '').split() or ['?'])[0]
        directive = _for_the_journal(directive, 40)
        blocked = str(report.get('blocked-uri') or '?')
        blocked = _for_the_journal(urlsplit(blocked).netloc or blocked.split(':')[0], 80)
        page = _for_the_journal(urlsplit(str(report.get('document-uri') or '')).path, 120)
    except (ValueError, AttributeError, TypeError):
        return HttpResponse(status=204)
    day = timezone.localdate().isoformat()
    key = 'csp:' + hashlib.sha256(f'{day}|{directive}|{blocked}'.encode()).hexdigest()[:32]
    if cache.add(key, 1, 24 * 60 * 60) and cache.get_or_set(f'csp-count:{day}', 0, 24 * 60 * 60) < REPORTS_A_DAY:
        cache.incr(f'csp-count:{day}')
        logger.warning('CSP: %s от „%s“ на %s', directive, blocked, page or '?')
    return HttpResponse(status=204)


def _closed_for(request, site_settings):
    """While „Режим на поддръжка“ is on, the site is open only for the team (blog/permissions.py)."""
    if request.user.is_authenticated and request.user.is_staff:
        return False
    return bool(site_settings and site_settings.maintenance_mode)


@require_safe
def site_page(request, path=''):
    path = f'/{path}'.rstrip('/') or '/'
    local = _local_file(path)
    if local is not None:
        return local
    page = path == '/events' and _event(request.GET.get('event')) or describe(path)
    if page is None and path.count('/') == 1:
        old = OldPageAddress.objects.select_related('page').filter(slug=path[1:], page__in=SitePage.objects.live()).first()
        if old:
            response = HttpResponsePermanentRedirect(old.page.path)
            response['Cache-Control'] = 'no-cache'  # the address may change again
            return response
    try:
        index = settings.FRONTEND_INDEX_PATH
        html = _bare_index(str(index), index.stat().st_mtime_ns)
    except (OSError, ValueError):
        logger.error('The frontend build is missing or broken: %s', settings.FRONTEND_INDEX_PATH)
        return render(request, 'error_page.html', {'heading': 'Сайтът се обновява', 'message': 'Опитайте пак след минута-две.'}, status=503)

    missing = page is None
    if missing:
        page = {'title': 'Страницата не е намерена', 'description': '', 'picture': '', 'private': True}
    inside = f'  {head(page, path)}\n  {json_script(site_content.public_content(), "site-content")}\n{_around(path)}</head>'
    html = re.sub(r'</head>', lambda _: inside, html, count=1, flags=re.IGNORECASE)

    site_settings = SiteSettings.objects.filter(pk=1).only('maintenance_mode', 'page_protection').first()
    protection = PROTECTION_HEADER.get(site_settings.page_protection if site_settings else 'report')
    nonce = secrets.token_urlsafe(18) if protection else ''
    if protection:
        html = INLINE_SCRIPT.sub(lambda _: f'<script nonce="{nonce}"', html)
    closed = _closed_for(request, site_settings)
    response = HttpResponse(html, status=503 if closed else 404 if missing else 200)
    if protection:
        response[protection] = _policy(nonce)
    if closed:
        # The page is the same, React shows that the site is closed; Google waits instead of taking that page.
        response['Retry-After'] = '3600'
    # Asked for again every time, but sent again only when something has changed.
    response['Cache-Control'] = 'no-cache'
    # As a page opened straight from Apache: the window of Google for signing in and YouTube need these two.
    response['Cross-Origin-Opener-Policy'] = 'same-origin-allow-popups'
    response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response['X-Frame-Options'] = 'SAMEORIGIN'  # the preview next to the forms of the admin
    # A page with a nonce is new every time: a 304 would keep the old page with the new policy.
    if missing or closed or protection:
        return response
    response['ETag'] = f'"{hashlib.sha256(html.encode()).hexdigest()[:32]}"'
    return get_conditional_response(request, etag=response['ETag'], response=response)


def post_page(request, pk):
    return site_page(request, f'post/{pk}')
