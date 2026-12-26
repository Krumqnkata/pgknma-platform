from django.contrib.sitemaps import Sitemap
from django.conf import settings
from . import page_state, site_content
from .models import SitePage
from .public_content import public_posts_queryset


class CanonicalSitemap(Sitemap):
    """Sitemap base that never derives the public host from the proxy request.

    What is left out is chosen in „Google и споделяне“ in the admin (blog/admin_sitemap.py).
    """

    def __init__(self):
        self.rules = site_content.load('sitemap')

    def get_domain(self, site=None):
        return settings.SITEMAP_DOMAIN

    def get_protocol(self, protocol=None):
        return settings.SITEMAP_PROTOCOL


class PostSitemap(CanonicalSitemap):
    changefreq = 'weekly'
    priority = 0.9

    def items(self):
        if not self.rules['posts']:
            return []
        return public_posts_queryset().exclude(pk__in=self.rules['hidden_posts']).order_by('pk')  # without the drafts and the ones for later

    def location(self, post):
        return f'/post/{post.pk}'

    def lastmod(self, post):
        return post.published_at or post.created_at


class AlbumSitemap(CanonicalSitemap):
    """A post with photos is an album in „Галерия“, too."""

    changefreq = 'monthly'
    priority = 0.6

    def items(self):
        if not self.rules['albums'] or '/gallery' in page_state.off_pages():
            return []
        return public_posts_queryset().filter(images__waiting=False).exclude(pk__in=self.rules['hidden_posts']).distinct().order_by('pk')

    def location(self, post):
        return f'/gallery/{post.pk}'


class SitePageSitemap(CanonicalSitemap):
    """The pages made from blocks in the admin."""

    changefreq = 'weekly'
    priority = 0.8

    def items(self):
        return SitePage.objects.live().exclude(pk__in=self.rules['hidden_own']).order_by('pk') if self.rules['own'] else []

    def location(self, page):
        return page.path

    def lastmod(self, page):
        return page.updated_at


class StaticSitemap(CanonicalSitemap):
    """The pages of the site itself, without what is switched off and what is not for search engines."""

    IMPORTANT = {'/': 1.0, '/news': 1.0, '/events': 0.8, '/program': 0.8, '/gallery': 0.8, '/privacy-policy': 0.3, '/terms-of-service': 0.3}

    def items(self):
        left_out = {*site_content.PRIVATE_PAGES, *page_state.off_pages(), *self.rules['hidden']}
        return [path for path in site_content.DEFAULTS['pages'] if path not in left_out]

    def location(self, path):
        return path

    def priority(self, path):
        return self.IMPORTANT.get(path, 0.6)

    def changefreq(self, path):
        return 'daily' if path in ('/', '/news') else 'weekly' if path in ('/events', '/program', '/gallery') else 'monthly'


class ExtraSitemap(CanonicalSitemap):
    """Addresses written by hand: a file or another part of the server."""

    changefreq = 'monthly'
    priority = 0.5

    def items(self):
        return self.rules['extra']

    def location(self, path):
        return path


SITEMAPS = {'posts': PostSitemap, 'albums': AlbumSitemap, 'pages': SitePageSitemap, 'static': StaticSitemap, 'extra': ExtraSitemap}
