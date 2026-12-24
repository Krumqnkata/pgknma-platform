"""What the site counts about its visitors, without knowing who they are.

A visit keeps: the page, the time, where the visitor came from, the kind of device, how long
the page was open and how far it was read. It keeps no account, no IP address and no browser
text. Finished days are summed into DailyTotal, which stays after the visits are deleted.
"""

import hashlib
import hmac
import re
import secrets
from collections import Counter
from datetime import datetime, time, timedelta
from urllib.parse import urlsplit

from django.core import signing
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from .models import DailyTotal, PageView, SiteAction, VisitorSalt
from .network import get_client_ip

FINISHED_PERCENT = 90  # read at least this far = read to the end
DEPTHS = (25, 50, 75, 90)
LONGEST_SECONDS = 30 * 60
UPDATE_HOURS = 3  # a page may report its reading time this long after it was opened
_TOKEN = signing.TimestampSigner(salt='page-view')

# ---------- Where from ----------

SOURCES = {
    'instagram': 'Instagram', 'tiktok': 'TikTok', 'facebook': 'Facebook', 'google': 'Google',
    'youtube': 'YouTube', 'viber': 'Viber', 'search': 'Други търсачки', 'school': 'pgknma.com',
    'ai': 'ИИ чатове (ChatGPT и др.)', 'direct': 'Направо или без следа',
}
_HOSTS = (
    ('instagram', ('instagram.com', 'ig.me')),
    ('tiktok', ('tiktok.com',)),
    ('facebook', ('facebook.com', 'fb.com', 'fb.me', 'messenger.com')),
    ('google', ('google.com', 'google.bg')),
    ('youtube', ('youtube.com', 'youtu.be')),
    ('viber', ('viber.com',)),
    ('search', ('bing.com', 'duckduckgo.com', 'yahoo.com', 'ecosia.org', 'yandex.ru', 'search.brave.com')),
    ('school', ('pgknma.com',)),
    ('ai', ('chatgpt.com', 'claude.ai', 'gemini.google.com', 'perplexity.ai', 'copilot.microsoft.com')),
)
# The apps open links in a browser of their own, which often sends no address.
_APPS = (
    ('instagram', re.compile(r'Instagram')),
    ('tiktok', re.compile(r'musical_ly|BytedanceWebview|TikTok', re.I)),
    ('facebook', re.compile(r'FBAN|FBAV|FB_IAB')),
    ('viber', re.compile(r'Viber')),
)


def source_of(referrer, campaign, user_agent, own_host=''):
    """A key from SOURCES, the name of another site, or 'direct'."""
    campaign = (campaign or '').strip().lower()
    for key in SOURCES:
        if campaign and campaign.startswith(key):
            return key
    host = (urlsplit(referrer or '').hostname or '').lower().removeprefix('www.')
    if host and host != own_host.split(':')[0].lower().removeprefix('www.'):
        # The longest match first: gemini.google.com is not a Google search.
        matches = [
            (len(name), key) for key, names in _HOSTS for name in names if host == name or host.endswith(f'.{name}')
        ]
        if matches:
            return max(matches)[1]
        if re.fullmatch(r'[a-z0-9.-]+\.[a-z0-9-]{2,}', host):
            return host[:80]
    for key, pattern in _APPS:
        if pattern.search(user_agent or ''):
            return key
    return 'direct'


# ---------- With what ----------

DEVICES = {'phone': 'Телефон', 'computer': 'Компютър', 'tablet': 'Таблет'}
BROWSERS = {
    'chrome': 'Chrome', 'safari': 'Safari', 'samsung': 'Samsung Internet', 'firefox': 'Firefox', 'edge': 'Edge',
    'opera': 'Opera', 'app': 'В приложение (Instagram и др.)', 'other': 'Друг',
}
_BROWSERS = (
    ('app', re.compile(r'Instagram|FBAN|FBAV|FB_IAB|musical_ly|BytedanceWebview|TikTok|Viber', re.I)),
    ('edge', re.compile(r'Edg(?:e|A|iOS)?/')),
    ('opera', re.compile(r'OPR/|Opera|OPiOS')),
    ('samsung', re.compile(r'SamsungBrowser')),
    ('firefox', re.compile(r'Firefox|FxiOS')),
    ('chrome', re.compile(r'Chrome|CriOS')),
    ('safari', re.compile(r'Safari')),
)
_ROBOT = re.compile(r'bot\b|crawl|spider|slurp|headless|lighthouse|preview|python-|curl/|axios|monitor', re.I)


def is_robot(user_agent):
    return not user_agent or bool(_ROBOT.search(user_agent))


def device_of(user_agent):
    if re.search(r'iPad|Tablet|PlayBook|Silk', user_agent) or ('Android' in user_agent and 'Mobile' not in user_agent):
        return 'tablet'
    return 'phone' if re.search(r'Mobi|iPhone|iPod|Android', user_agent) else 'computer'


def browser_of(user_agent):
    return next((key for key, pattern in _BROWSERS if pattern.search(user_agent)), 'other')


# ---------- How many different people ----------

def visitor_code(request, day=None):
    """The same for one device within a day. The secret of the day is deleted afterwards, so
    later nobody can check which address or browser a code came from."""
    day = day or timezone.localdate()
    salt = VisitorSalt.objects.filter(day=day).first()
    if salt is None:
        VisitorSalt.objects.filter(day__lt=day).delete()
        try:
            with transaction.atomic():
                salt = VisitorSalt.objects.create(day=day, value=secrets.token_hex(32))
        except IntegrityError:  # another visitor opened the day in the same moment
            salt = VisitorSalt.objects.get(day=day)
    text = f'{get_client_ip(request)}|{request.META.get("HTTP_USER_AGENT", "")}'
    return hmac.new(salt.value.encode(), text.encode(), hashlib.sha256).hexdigest()[:16]


# ---------- Recording ----------

# Pages whose address has a name or a number in it are counted together.
_GROUPS = ((re.compile(r'^/users/.+'), '/users/*'), (re.compile(r'^/notification/.+'), '/notification/*'))
_NOT_COUNTED = re.compile(r'^/tv/?$')  # the screen in the school, not a person


def counted_path(path):
    """The address to keep, or None when the page is not counted."""
    if _NOT_COUNTED.match(path):
        return None
    for pattern, name in _GROUPS:
        if pattern.match(path):
            return name
    return path.rstrip('/') or '/'


def record_view(request, *, path, post=None, entry=False, referrer='', campaign=''):
    """Store one opened page. Returns the token with which it may report its reading time."""
    user_agent = request.META.get('HTTP_USER_AGENT', '')
    path = counted_path(path)
    if path is None or is_robot(user_agent):
        return None
    view = PageView.objects.create(
        path=path, post=post, visitor=visitor_code(request), entry=entry,
        source=source_of(referrer, campaign, user_agent, request.get_host()) if entry else '',
        device=device_of(user_agent), browser=browser_of(user_agent),
    )
    return _TOKEN.sign(view.pk)


def record_progress(token, *, seconds, read_percent=None):
    """Later reports about the same page only add to the earlier ones."""
    try:
        pk = int(_TOKEN.unsign(token, max_age=timedelta(hours=UPDATE_HOURS)))
    except (signing.BadSignature, ValueError):
        return False
    view = PageView.objects.filter(pk=pk).first()
    if view is None:
        return False
    view.seconds = max(view.seconds or 0, min(int(seconds), LONGEST_SECONDS))
    if read_percent is not None and view.post_id:
        view.read_percent = max(view.read_percent or 0, min(int(read_percent), 100))
    view.save(update_fields=('seconds', 'read_percent'))
    return True


# ---------- Sums ----------

def day_bounds(day):
    start = timezone.make_aware(datetime.combine(day, time.min))
    return start, timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min))


def count_day(day):
    """All sums of one day as {(metric, key, post id): value}. In Python: grouping by hour in
    the database needs MySQL's time zone tables, which may be missing."""
    start, end = day_bounds(day)
    sums, people = Counter(), {}
    views = PageView.objects.filter(created_at__gte=start, created_at__lt=end).values_list(
        'path', 'post_id', 'visitor', 'entry', 'source', 'device', 'browser', 'seconds', 'read_percent', 'created_at',
    )
    for path, post, visitor, entry, source, device, browser, seconds, read, moment in views.iterator():
        path = counted_path(path)
        if path is None:
            continue
        sums['views', '', 0] += 1
        sums['hour', str(timezone.localtime(moment).hour), 0] += 1
        if visitor:
            people[visitor] = (device, browser)
        if entry:
            sums['visits', '', 0] += 1
            sums['source', source, 0] += 1
        if seconds is not None:
            sums['timed', '', 0] += 1
            sums['seconds', '', 0] += seconds
        if not post:
            sums['page', path[:100], 0] += 1
            continue
        sums['post_views', '', post] += 1
        if entry:
            sums['post_source', source, post] += 1
        if seconds is not None:
            sums['post_timed', '', post] += 1
            sums['post_seconds', '', post] += seconds
        if read is not None:
            sums['post_read', '', post] += 1
            for depth in DEPTHS:
                if read >= depth:
                    sums['post_depth', str(depth), post] += 1
    if people:
        sums['visitors', '', 0] = len(people)
        for device, browser in people.values():
            sums['device', device, 0] += 1
            sums['browser', browser, 0] += 1

    actions = SiteAction.objects.filter(created_at__gte=start, created_at__lt=end).values_list(
        'kind', 'detail', 'post_id', 'value',
    )
    for kind, detail, post, value in actions.iterator():
        # What was searched for is not summed: a name may be in it, and the sums stay forever.
        sums['action', kind, post or 0] += 1
        if kind == SiteAction.Kind.SHARE:
            sums['share', detail, 0] += 1
        if kind == SiteAction.Kind.VIDEO_END:
            sums['video_percent', '', post or 0] += value or 0
    return sums


def _finished(day, now):
    """A page opened just before midnight may still report how long it was read."""
    return now >= day_bounds(day)[1] + timedelta(hours=UPDATE_HOURS)


def keep_totals(now=None):
    """Sum every finished day that is not summed yet. Safe to run again and again."""
    now = now or timezone.now()
    first = PageView.objects.order_by('created_at').values_list('created_at', flat=True).first()
    if first is None:
        return 0
    day, made = timezone.localdate(first), 0
    known = set(DailyTotal.objects.filter(metric='views', day__gte=day).values_list('day', flat=True))
    while _finished(day, now):
        if day not in known:
            sums = count_day(day)
            sums.setdefault(('views', '', 0), 0)  # a day without visits is also a known day
            DailyTotal.objects.bulk_create([
                DailyTotal(day=day, metric=metric, key=key, object_id=post, value=value)
                for (metric, key, post), value in sums.items()
            ], ignore_conflicts=True)
            made += 1
        day += timedelta(days=1)
    return made


class Period:
    """The sums between two days (both included), from the kept days and from today's visits."""

    def __init__(self, first, last, now=None):
        self.first, self.last = first, last
        now = now or timezone.now()
        self.sums = Counter()
        self.by_day = {first + timedelta(days=index): 0 for index in range((last - first).days + 1)}
        self.by_hour = Counter()  # (weekday, hour)
        rows = DailyTotal.objects.filter(day__gte=first, day__lte=last)
        for metric, key, post, value in rows.values_list('metric', 'key', 'object_id').annotate(total=Sum('value')):
            self.sums[metric, key, post] = value
        for day, value in rows.filter(metric='views').values_list('day', 'value'):
            self.by_day[day] = value
        for day, hour, value in rows.filter(metric='hour').values_list('day', 'key', 'value'):
            self.by_hour[day.weekday(), int(hour)] += value
        self.visitor_days = rows.filter(metric='visitors').count()
        kept = set(rows.filter(metric='views').values_list('day', flat=True))
        self.known = kept
        for day in self.by_day:
            # Not summed yet: today and, in the first hours of the night, yesterday.
            if day not in kept and day <= timezone.localdate(now) and not _finished(day, now):
                live = count_day(day)
                self.known.add(day)
                self.sums.update(live)
                self.by_day[day] = live['views', '', 0]
                self.visitor_days += bool(live['visitors', '', 0])
                for (metric, key, _), value in live.items():
                    if metric == 'hour':
                        self.by_hour[day.weekday(), int(key)] += value

    def __getitem__(self, metric):
        return self.sums[metric, '', 0]

    def split(self, metric, post=0):
        """[(key, value)] of one metric, the largest first."""
        rows = [(key, value) for (name, key, owner), value in self.sums.items() if name == metric and owner == post and value]
        return sorted(rows, key=lambda row: (-row[1], row[0]))

    def posts(self, metric, key=''):
        return {post: value for (name, own, post), value in self.sums.items() if name == metric and own == key and post}

    @property
    def visitors_a_day(self):
        """The code of a person changes every day, so only days can be compared, not a total."""
        return round(self['visitors'] / self.visitor_days) if self.visitor_days else None

    @property
    def average_seconds(self):
        return round(self['seconds'] / self['timed']) if self['timed'] else None

    @property
    def finished_percent(self):
        read = sum(self.posts('post_read').values())
        return round(100 * sum(self.posts('post_depth', str(FINISHED_PERCENT)).values()) / read) if read else None
