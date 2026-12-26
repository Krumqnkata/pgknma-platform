"""The search of the site: by the words and their forms, in any order, instead of by the exact phrase.

„събрание“ finds „събранието“, „фото конкурс“ finds „фотоконкурс“, and „it club“ finds „ИТ клуб“: the endings and the
letters are the work of ai/text.py, as for the assistant. When nothing has all the words, what is nearest is given.

Everything public is read into the memory of the server at most once a minute: under a hundred posts, some hundreds of
events and the texts of the pages. A change in the admin is found at once by the process that has saved it.
"""

import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from difflib import get_close_matches
from functools import lru_cache

from django.db.models.functions import Coalesce
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.utils import timezone
from django.utils.html import strip_tags
from django.utils.text import Truncator

from . import site_content
from .accounts import seen
from .ai.knowledge_index import site_texts
from .ai.summaries import markdown_to_text
from .ai.text import STOPWORDS, normalize, stem
from .models import BellSongSuggestion, Category, Event, MemeOfWeek, Posts, SiteContent, SitePage, SiteSettings
from .public_content import public_events_queryset, public_posts_queryset
from .site_pages import written

KEPT = 60  # seconds
MOST = {'post': 6, 'event': 5, 'page': 6, 'question': 4, 'song': 4, 'meme': 4}  # of one kind in the window of the search
FEW = 4
SNIPPET = 140
IN_TITLE, NEAR_TITLE, IN_TEXT = 6, 3, 1
# In „Сайт“, but not places that somebody looks for, or not for everybody.
_NOT_FOUND = {'site-map', 'home', 'footer-links', 'games-points', 'community-rules'}
_SECRET = {'/easter-egg', '/tv'}

_cached_stem = lru_cache(maxsize=60_000)(stem)


def _plain(text):
    # „club“ and „Discord“ have a „к“; only „ch“ is „ч“.
    return normalize(re.sub(r'c(?!h)', 'k', (text or '').lower()))


def _stems(text):
    return {_cached_stem(word) for word in _plain(text).split() if len(word) > 1 or word.isdigit()}


@dataclass
class Thing:
    """Something that can be found, with all that the window shows about it."""

    kind: str
    pk: int
    title: str
    url: str
    parts: list  # the texts, the most important first
    about: str = ''  # shown when the word is in the title
    near: str = ''  # the category, the place, the author
    image: str = ''
    meta: str = ''
    when: datetime | None = None
    ends: datetime | None = None
    in_title: set = field(init=False)
    in_near: set = field(init=False)
    words: set = field(init=False)
    whole: str = field(init=False)
    whole_title: str = field(init=False)

    def __post_init__(self):
        self.in_title, self.in_near = _stems(self.title), _stems(self.near)
        self.words = self.in_title.union(self.in_near, *(_stems(part) for part in self.parts))
        self.whole_title = _plain(self.title).replace(' ', '')
        self.whole = '\n'.join([self.whole_title, *(_plain(part).replace(' ', '') for part in self.parts)])


# ---------- What can be found ----------

def _posts():
    for post in public_posts_queryset().select_related('author', 'author__userprofile').prefetch_related('categories'):
        categories = sorted(post.categories.all(), key=lambda category: category.pk)
        author = seen(post.author)
        yield Thing(
            'post', post.pk, post.title, f'/post/{post.pk}', [post.hook, markdown_to_text(post.content)], about=post.hook,
            near=' '.join([*(category.full_name for category in categories), author.username if author else '']),
            image=post.banner.url if post.banner else '', meta=categories[0].full_name if categories else '', when=post.visible_at,
        )


def _events():
    for event in public_events_queryset().annotate(ends=Coalesce('end_datetime', 'start_datetime')):
        text = markdown_to_text(event.description)
        yield Thing(
            'event', event.pk, event.shown_title, f'/events?event={event.pk}', [text], about=text, near=f'{event.location} {event.get_category_display()} {event.attendees_text}',
            meta=f'{event.location} · {event.start_datetime.isoformat()}', when=event.start_datetime, ends=event.ends,
        )


def _pages():
    hidden = _SECRET.union(site_content.load('off')['pages'])
    for number, (name, title, url, text) in enumerate(site_texts()):
        if name in _NOT_FOUND or url in hidden or name.startswith(('own-page-', 'around-')):
            continue
        kind = 'page'
        # „Въпрос: … Отговор: …“ is written for the assistant.
        text = text.partition('\nОтговор: ')[2] or text
        if name.startswith('page-'):
            page = site_content.load('pages')[url]
            title, text = page['name'], page['description']
        elif url == '/faq':
            kind, url = 'question', f'/faq#{name}'
        yield Thing(kind, -number - 1, title, url, [markdown_to_text(text)], about=text, meta='Страница')
    for page in SitePage.objects.shown():
        # The page of the site itself is above; here are only the blocks added to it.
        texts = [markdown_to_text(part) for part in written(page)]
        yield Thing('page', page.pk, '' if page.built_in else page.title, page.path, texts[1:], about=page.text or ' '.join(texts[1:]), meta='Страница')


def _songs_and_memes():
    settings_row = SiteSettings.objects.filter(pk=1).first() or SiteSettings()
    if settings_row.enable_bell_suggestions:
        for song in BellSongSuggestion.objects.filter(status='approved'):
            note = strip_tags(song.note or '')
            yield Thing(
                'song', song.pk, song.title, '/bell-suggest#approved-songs', [note], about=note or 'Одобрено предложение за училищния звънец.',
                meta=song.get_slot_display(), when=song.submitted_at,
            )
    if settings_row.enable_meme_of_the_week:
        for meme in MemeOfWeek.objects.filter(status='approved'):
            yield Thing(
                'meme', meme.pk, meme.title or 'Меме на седмицата', '/meme-of-the-week', [], about='Одобрено меме от училищната общност.', meta='Меме', when=meme.created_at,
            )


class Index:
    def __init__(self):
        self.made = time.monotonic()
        self.things = [*_posts(), *_events(), *_pages(), *_songs_and_memes()]
        self.known = set().union(*(thing.words for thing in self.things))

    def forms(self, word):
        """All the forms of a word that stand somewhere, and for a mistake in it the nearest words."""
        wanted = _cached_stem(word)
        found = {other for other in self.known if other == wanted or len(wanted) > 3 and len(other) > 3 and (other.startswith(wanted) or wanted.startswith(other))}
        return found or (set(get_close_matches(wanted, self.known, n=4, cutoff=0.8)) if len(wanted) > 3 else set())


_index = None


def index():
    global _index
    now = _index
    if now is None or time.monotonic() - now.made > KEPT:
        now = _index = Index()
    return now


def _forget(sender, **kwargs):
    global _index
    _index = None


for _model in (Posts, Event, SitePage, SiteContent, SiteSettings, BellSongSuggestion, MemeOfWeek, Category):
    for _signal in (post_save, post_delete):
        _signal.connect(_forget, sender=_model, dispatch_uid=f'blog.search_{_model.__name__}_{id(_signal)}')
m2m_changed.connect(_forget, sender=Posts.categories.through, dispatch_uid='blog.search_categories')


# ---------- Searching ----------

def find(query):
    """(things, the best first; whether they have everything that was asked for)."""
    words = [word for word in _plain(query).split() if len(word) > 1 or word.isdigit()]
    words = [word for word in words if word not in STOPWORDS] or words
    if not words:
        return [], True
    here = index()
    forms = [here.forms(word) for word in words]
    together = _plain(query).replace(' ', '')  # the same phrase, also when a word is written as two
    now, found = timezone.now(), []
    for thing in here.things:
        score = has = 0
        for form in forms:
            place = IN_TITLE if not form.isdisjoint(thing.in_title) else NEAR_TITLE if not form.isdisjoint(thing.in_near) else IN_TEXT if not form.isdisjoint(thing.words) else 0
            score, has = score + place, has + bool(place)
        if len(together) > 3 and together in thing.whole:
            score, has = score + (12 if together in thing.whole_title else 4), len(words)
        if has:
            is_ahead = thing.ends is not None and thing.ends >= now
            # What is coming before what is over; a page that answers before an old post; then the newest, the
            # nearest of the events, and the shortest of the pages.
            day = thing.when.timestamp() if thing.when else -len(thing.words)
            found.append((has, score + 2 * is_ahead + (thing.kind in ('page', 'question')), -day if is_ahead else day, thing))
    found.sort(key=lambda row: row[1:3], reverse=True)
    whole = [row for row in found if row[0] == len(words)]
    best = max((row[0] for row in found if row not in whole), default=0)
    near = [row for row in found if row[0] == best and best < len(words) <= best * 2]
    if whole:  # with only one or two, what has the word in its title is worth seeing as well
        near = [row for row in near if row[1] >= IN_TITLE][:max(0, FEW - len(whole))]
    return _once([row[3] for row in whole + near]), bool(whole)


def _once(things):
    """One page may have several answers; the best of them leads there."""
    seen_pages = set()
    return [thing for thing in things if thing.kind != 'page' or not (thing.url in seen_pages or seen_pages.add(thing.url))]


def _snippet(thing, query):
    """The place where the words stand, if that is not the title."""
    forms = [form for form in map(index().forms, _plain(query).split()) if form]
    if any(not form.isdisjoint(thing.in_title) for form in forms) or not forms:
        return Truncator(thing.about or ' '.join(thing.parts)).chars(SNIPPET)
    text = max(thing.parts, key=lambda part: sum(not form.isdisjoint(_stems(part)) for form in forms), default='')
    words = text.split()
    place = next((number for number, word in enumerate(words) if any(not form.isdisjoint(_stems(word)) for form in forms)), 0)
    if place < 12:
        return Truncator(text).chars(SNIPPET)
    return Truncator(f'…{" ".join(words[place - 6:])}').chars(SNIPPET)


def results(query):
    """What the window of the search shows."""
    things, is_whole = find(query)
    left, shown = dict(MOST), []
    for thing in things:
        if left[thing.kind]:
            left[thing.kind] -= 1
            shown.append({
                'kind': thing.kind, 'id': thing.pk, 'title': thing.title or site_content.load('pages')[thing.url]['name'], 'description': _snippet(thing, query),
                'url': thing.url, 'image_url': thing.image, 'meta': thing.meta,
            })
    return shown, is_whole


def post_ids(query):
    return [thing.pk for thing in find(query)[0] if thing.kind == 'post']
