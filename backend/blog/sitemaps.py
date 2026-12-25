from django.contrib.sitemaps import Sitemap
from django.conf import settings
from . import site_content
from .models import SitePage, SiteSettings
from .public_content import public_posts_queryset

# The pages with a switch in the settings (frontend: hooks/use-shown-links.ts).
PAGE_SWITCHES = {
    '/bell-suggest': 'enable_bell_suggestions', '/weekly-poll': 'enable_weekly_poll',
    '/meme-of-the-week': 'enable_meme_of_the_week', '/program': 'enable_program_page',
}


class CanonicalSitemap(Sitemap):
    """Sitemap base that never derives the public host from the proxy request."""

    def get_domain(self, site=None):
        return settings.SITEMAP_DOMAIN

    def get_protocol(self, protocol=None):
        return settings.SITEMAP_PROTOCOL


class PostSitemap(CanonicalSitemap):
    changefreq = 'weekly'
    priority = 0.9

    def items(self):
        return public_posts_queryset().order_by('pk')  # without the drafts and the ones for later

    def location(self, post):
        return f'/post/{post.pk}'

    def lastmod(self, post):
        return post.published_at or post.created_at


class AlbumSitemap(CanonicalSitemap):
    """A post with photos is an album in „Галерия“, too."""

    changefreq = 'monthly'
    priority = 0.6

    def items(self):
        return public_posts_queryset().filter(images__isnull=False).distinct().order_by('pk')

    def location(self, post):
        return f'/gallery/{post.pk}'


class SitePageSitemap(CanonicalSitemap):
    """The pages made from blocks in the admin."""

    changefreq = 'weekly'
    priority = 0.8

    def items(self):
        return SitePage.objects.live().order_by('pk')

    def location(self, page):
        return page.path

    def lastmod(self, page):
        return page.updated_at


class StaticSitemap(CanonicalSitemap):
    """The pages of the site itself, without what is switched off and what is not for search engines."""

    IMPORTANT = {'/': 1.0, '/news': 1.0, '/events': 0.8, '/program': 0.8, '/gallery': 0.8, '/privacy-policy': 0.3, '/terms-of-service': 0.3}

    def items(self):
        settings_record = SiteSettings.objects.filter(pk=1).first()
        off = {path for path, switch in PAGE_SWITCHES.items() if settings_record and not getattr(settings_record, switch)}
        return [path for path in site_content.DEFAULTS['pages'] if path not in site_content.PRIVATE_PAGES and path not in off]

    def location(self, path):
        return path

    def priority(self, path):
        return self.IMPORTANT.get(path, 0.6)

    def changefreq(self, path):
        return 'daily' if path in ('/', '/news') else 'weekly' if path in ('/events', '/program', '/gallery') else 'monthly'
