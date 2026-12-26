"""A change in a post that is on the site, by somebody who may not approve.

The site keeps what was approved. The new text waits in PostChange, and the new photos, files and videos wait
beside the old ones with `waiting`, until somebody with the right says yes or gives them back with a few words.
What only takes something away happens at once: there is nothing in it to read.
"""

import re
from datetime import timedelta
from difflib import SequenceMatcher

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.formats import date_format
from django.utils.html import format_html, format_html_join
from django.utils.text import Truncator

from .automatic_notifications import create_notification_once
from .models import Category, PostChange, PostDocument, PostImage, Posts, PostVideo
from .notification_categories import SUBMISSION_STATUS
from .old_texts import POST_PARTS

TEXTS = {**POST_PARTS, 'ai_summary': 'Резюме „Накратко“'}
PHOTO_WORDS = {'title': 'Под снимка', 'alt_text': 'Описание на снимка'}
WORDS_OF = {'photos': PostImage, 'videos': PostVideo, 'replaced': PostImage}
KEPT_DAYS = 90  # a change that was given back and nobody has touched since
PLACES = 8  # of a long text in the card of the review; the rest is on the secret address


# ---------- Who and what waits ----------

def waiting_posts(posts=None):
    """All that an editor has to look at: new posts, and approved ones with a change."""
    return (Posts.objects if posts is None else posts).filter(published=True).filter(
        Q(allowed=False) | Q(waiting_change__isnull=False, waiting_change__given_back_at__isnull=True),
    )


def must_wait(user, post):
    """This post is approved, so what this person changes in it has to be approved first."""
    return bool(post.pk) and not user.has_perm('blog.can_allow_posts') and Posts.objects.filter(pk=post.pk, published=True, allowed=True).exists()


def of(post):
    return PostChange.objects.select_related('author', 'given_back_by').filter(post=post).first() if post and post.pk else None


def _files(post):
    return [model.objects.filter(post=post, waiting=True) for model in (PostImage, PostDocument, PostVideo)]


def _now(post):
    """What an approved post has now, in the words of `parts`."""
    row = Posts.objects.filter(pk=post.pk).values(*TEXTS, 'published_at').get()
    row['published_at'] = row['published_at'].isoformat() if row['published_at'] else None
    # Not from the post itself: it may be opened with the change.
    return {**row, 'categories': sorted(Posts.categories.through.objects.filter(posts_id=post.pk).values_list('category_id', flat=True))}


def parts_of(values):
    """What a form gives, as `parts` keep it."""
    found = {name: values[name] for name in TEXTS if name in values}
    if 'published_at' in values:
        found['published_at'] = values['published_at'].isoformat() if values['published_at'] else None
    if 'categories' in values:
        found['categories'] = sorted(category.pk for category in values['categories'])
    return found


# ---------- Putting aside ----------

def _same(one, other):
    # A form sends its lines with \r\n, the pencil with \n.
    return one == other or isinstance(one, str) and isinstance(other, str) and one.replace('\r\n', '\n') == other.replace('\r\n', '\n')


@transaction.atomic
def keep(post, user, values, *, banner=None, held=None):
    """Puts aside what this person has changed. Returns the change, or None when all is as it is on the site."""
    change = of(post) or PostChange(post=post)
    now = _now(post)
    for name, value in values.items():
        if _same(value, now[name]):
            change.parts.pop(name, None)
        else:
            change.parts[name] = value
    for name, model in WORDS_OF.items():  # {'photos': {'12': {'title': …}}, 'videos': …, 'replaced': …}
        there = set(model.objects.filter(post=post).values_list('pk', flat=True))
        rows = {**change.parts.pop(name, {}), **(held or {}).get(name, {})}
        rows = {pk: row for pk, row in rows.items() if int(pk) in there and row not in ({}, None) and (name != 'replaced' or row in there)}
        if rows:
            change.parts[name] = rows
    if banner is not None:
        change.banner = banner
    if not change.parts and not change.banner and not any(rows.exists() for rows in _files(post)):
        if change.pk:
            change.delete()
        return None
    change.author, change.changed_at = user, timezone.now()
    change.note, change.given_back_at, change.given_back_by = '', None, None
    change.save()
    return change


def hold_photo(photo, held):
    """A photo that is on the site is about to be saved: its new words go in `held`, a new file waits as a photo of its own."""
    now = PostImage.objects.get(pk=photo.pk)
    if now.waiting:
        return
    words = {name: getattr(photo, name) for name in PHOTO_WORDS}
    if photo.image and not getattr(photo.image, '_committed', True):
        new = PostImage.objects.create(
            post=now.post, image=photo.image, waiting=True, is_featured=photo.is_featured, position=photo.position,
            focus_x=photo.focus_x, focus_y=photo.focus_y, **words,
        )
        held.setdefault('replaced', {})[str(photo.pk)] = new.pk
        for name in ('image', 'display_image', 'thumbnail_image', 'file_hash', 'is_featured'):
            setattr(photo, name, getattr(now, name))
        words = {}
    held.setdefault('photos', {})[str(photo.pk)] = {name: text for name, text in words.items() if text != getattr(now, name)}
    for name in PHOTO_WORDS:
        setattr(photo, name, getattr(now, name))


def with_waiting_words(thing):
    """A photo or a video opened by itself: its author goes on from the words that wait."""
    change = of(thing.post)
    words = change.parts.get('videos' if isinstance(thing, PostVideo) else 'photos', {}).get(str(thing.pk)) if change else None
    for name, text in ({'title': words} if isinstance(words, str) else words or {}).items():
        setattr(thing, name, text)
    return thing


def hold(thing, user):
    """The same rule for a photo or a video that is saved outside the form of its post."""
    held = {}
    if isinstance(thing, PostImage):
        hold_photo(thing, held)
    else:
        now = PostVideo.objects.get(pk=thing.pk)
        if not now.waiting:
            held['videos'] = {str(thing.pk): thing.title if thing.title != now.title else None}
            thing.title = now.title
    return keep(thing.post, user, {}, held=held)


def _copy(field):
    """The same picture as a new file: django-cleanup deletes the one of the change together with it."""
    with field.open('rb') as file:
        return ContentFile(file.read(), name=field.name.rsplit('/', 1)[-1])


def put_on(post, change):
    """Opens the post as it will be with the change. Nothing is saved."""
    post.opened_change = change
    parts = change.parts
    for name in TEXTS:
        if name in parts:
            setattr(post, name, parts[name])
    if 'published_at' in parts:
        post.published_at = parse_datetime(parts['published_at']) if parts['published_at'] else None
    if change.banner:
        post.banner = change.banner
    return post


def opened(post, name):
    """{'12': …}: the words of the photos or the videos that wait, for the form."""
    change = getattr(post, 'opened_change', None)
    return change.parts.get(name, {}) if change else {}


def show_on(post):
    """The same only for looking, with the photos and the categories, too: for the preview and the secret address."""
    change = of(post)
    if change is None:
        return None
    put_on(post, change)
    replaced, words = change.parts.get('replaced', {}), change.parts.get('photos', {})
    photos = [photo for photo in PostImage.objects.filter(post=post) if str(photo.pk) not in replaced]
    for photo in photos:
        photo.waiting = False
        for name, text in words.get(str(photo.pk), {}).items():
            setattr(photo, name, text)
    documents, videos = ([*model.objects.filter(post=post)] for model in (PostDocument, PostVideo))
    for file in (*documents, *videos):
        file.waiting = False
    for video in videos:
        video.title = change.parts.get('videos', {}).get(str(video.pk), video.title)
    seen = {'images': photos, 'documents': documents, 'videos': videos}
    if 'categories' in change.parts:
        seen['categories'] = [*Category.objects.filter(pk__in=change.parts['categories'])]
    post._prefetched_objects_cache = seen
    return change


@transaction.atomic
def drop(post):
    """The change is given up. A video of the library goes back there."""
    PostVideo.objects.filter(post=post, waiting=True, in_library=True).update(post=None, waiting=False)
    for rows in _files(post):
        for row in rows:
            row.delete()
    PostChange.objects.filter(post=post).delete()


def off_the_site(post, user):
    """The post is not on the site any more, or is not there yet: nothing waits beside it, the whole post waits."""
    change = of(post)
    # An editor saw the post without the change, so for them it goes on waiting.
    if change is None or user.has_perm('blog.can_allow_posts') and (change.parts or change.banner or any(rows.exists() for rows in _files(post))):
        return
    if change.banner and post.banner and post.banner.name == change.banner.name:
        post.banner = _copy(change.banner)
    _settle_files(post, change)
    if post.published or not change.note:
        change.delete()
    else:  # still a draft, so its author goes on reading why it was given back
        change.parts, change.banner = {}, ''
        change.save()


def forget_given_back(now):
    for change in PostChange.objects.select_related('post').filter(given_back_at__lt=now - timedelta(days=KEPT_DAYS)):
        drop(change.post) if change.post.allowed else change.delete()


# ---------- Deciding ----------

@transaction.atomic
def settle(post):
    """What waits is a part of the post from now on. Saves everything except the post itself."""
    change = of(post)
    if change is None:
        return
    if change.given_back_at and not post.allowed:  # what was given back is not approved together with the post
        drop(post)
        return
    put_on(post, change)
    parts = change.parts
    if change.banner:
        post.banner = _copy(change.banner)
    if 'ai_summary' in parts:
        post.set_summary(parts['ai_summary'])
    if 'categories' in parts:
        post.categories.set(Category.objects.filter(pk__in=parts['categories']))
    _settle_files(post, change)
    change.delete()


def _settle_files(post, change):
    parts = change.parts
    for pk, words in parts.get('photos', {}).items():
        PostImage.objects.filter(pk=pk, post=post).update(**{name: text for name, text in words.items() if name in PHOTO_WORDS})
    for pk, title in parts.get('videos', {}).items():
        PostVideo.objects.filter(pk=pk, post=post).update(title=title)
    for photo in PostImage.objects.filter(post=post, pk__in=parts.get('replaced', {})):
        photo.delete()
    photos, documents, videos = _files(post)
    for photo in photos:  # one by one: save() leaves a single featured photo
        photo.waiting = False
        photo.save(update_fields=('waiting',))
    documents.update(waiting=False)
    videos.update(waiting=False)


@transaction.atomic
def approve(post, user):
    """„Одобри“: from now on the site shows what waited."""
    post = Posts.objects.select_for_update().get(pk=post.pk)
    change = of(post)
    is_new = not post.allowed
    settle(post)
    # Unless the change was dropped meanwhile, the list of old texts says who has written the new one.
    post.changed_by = change.author if change and change.author else user
    if is_new:
        post.allowed = True
        if post.published:
            post.published_at = post.published_at or timezone.now()  # the day on which people can read it
    post.save()
    tell_approved(post, user, change=None if is_new else change)
    return post


def _writer(post, change):
    return change.author if change and change.author_id else post.author


def _tell(user, by, text, address):
    if user is None or user == by or not user.is_active:
        return
    create_notification_once(
        key=f'post-review:{user.pk}:{timezone.now().isoformat()}', text=text, category=SUBMISSION_STATUS, action_url=address, user=user,
    )


def tell_approved(post, by, change=None):
    form = reverse('admin:blog_posts_change', args=(post.pk,))
    what = f'Промяната Ви в „{post.title}“ е одобрена' if change else f'Публикацията Ви „{post.title}“ е одобрена'
    if not post.published:
        text, address = f'{what}. Остава да я публикувате.', form
    elif post.published_at and post.published_at > timezone.now():
        local = timezone.localtime(post.published_at)
        text, address = f'{what} и ще излезе на {date_format(local, "j E").lower()} в {local:%H:%M}.', form
    else:
        text, address = f'{what} и вече е на сайта.', f'/post/{post.pk}'
    _tell(_writer(post, change), by, text, address)


@transaction.atomic
def give_back(post, user, note):
    """„Върни“: the author reads why. A new post is a draft again, a change stays for the author to correct."""
    post = Posts.objects.select_for_update().get(pk=post.pk)
    change = of(post) or PostChange(post=post, author=post.author)
    is_new = not post.allowed
    if is_new:
        post.published = False
        post.save(update_fields=('published',))
    change.note, change.given_back_at, change.given_back_by = note.strip()[:500], timezone.now(), user
    change.save()
    what = f'Публикацията Ви „{post.title}“ е върната за поправка' if is_new else f'Промяната Ви в „{post.title}“ е върната за поправка'
    _tell(_writer(post, change), user, f'{what}: {change.note}' if change.note else f'{what}.', reverse('admin:blog_posts_change', args=(post.pk,)))
    return post


# ---------- Showing ----------

def _day(value):
    return date_format(timezone.localtime(parse_datetime(value)), 'j E, H:i').lower() if value else 'веднага'


def _names(pks):
    return ', '.join(Category.objects.filter(pk__in=pks).values_list('full_name', flat=True)) or 'без категория'


def _marked(old, new):
    """The two texts with <mark> around the words that differ, unless nearly all of them do."""
    old, new = Truncator(old).chars(900), Truncator(new).chars(900)
    if SequenceMatcher(None, old.split(), new.split(), autojunk=False).ratio() < 0.4:
        return old, new
    one, two = re.findall(r'\s+|\S+', old), re.findall(r'\s+|\S+', new)
    steps = SequenceMatcher(None, one, two, autojunk=False).get_opcodes()
    side = lambda words, start, end: format_html_join(  # noqa: E731
        '', '{}', ((''.join(words[step[start]:step[end]]) if step[0] == 'equal' else format_html('<mark>{}</mark>', ''.join(words[step[start]:step[end]])),) for step in steps if step[start] < step[end]),
    )
    return side(one, 1, 2), side(two, 3, 4)


def _places(old, new):
    """Every paragraph that is not the same, whole: „39“ instead of „42“ says nothing without the words around it."""
    old, new = ([line.strip() for line in (text or '').splitlines() if line.strip()] for text in (old, new))
    steps = [step for step in SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if step[0] != 'equal']
    if not steps:
        return [{'gone': '', 'came': 'Само интервали и празни редове.'}], 0
    return [dict(zip(('gone', 'came'), _marked('\n'.join(old[a:b]), '\n'.join(new[c:d])))) for _, a, b, c, d in steps[:PLACES]], max(len(steps) - PLACES, 0)


def differences(post, change):
    """[{what, places: [{gone, came}], more}]: what the change does with the post that is on the site now."""
    now, parts, found = _now(post), change.parts, []
    add = lambda what, gone, came: found.append({'what': what, 'places': [{'gone': gone, 'came': came}], 'more': 0})  # noqa: E731
    for name, label in TEXTS.items():
        if name in parts and not _same(parts[name], now[name]):
            places, more = _places(now[name], parts[name])
            found.append({'what': label, 'places': places, 'more': more})
    if 'categories' in parts:
        add('Категории', _names(now['categories']), _names(parts['categories']))
    if 'published_at' in parts:
        add('Излиза', _day(now['published_at']), _day(parts['published_at']))
    photos = PostImage.objects.filter(post=post).in_bulk([int(pk) for pk in parts.get('photos', {})])
    for pk, words in parts.get('photos', {}).items():
        for name, text in words.items():
            if int(pk) in photos:
                add(PHOTO_WORDS[name], getattr(photos[int(pk)], name), text)
    videos = PostVideo.objects.filter(post=post).in_bulk([int(pk) for pk in parts.get('videos', {})])
    for pk, title in parts.get('videos', {}).items():
        if int(pk) in videos:
            add('Под видео', videos[int(pk)].title, title)
    return found


def new_files(post, change):
    """The pictures, and in words how many files and videos wait."""
    photos, documents, videos = _files(post)
    pictures = [*([change.banner.url] if change and change.banner else []), *((photo.thumbnail_image or photo.image).url for photo in photos if photo.image)]
    counts = [(photos.count(), 'нова снимка', 'нови снимки'), (documents.count(), 'нов файл', 'нови файла'), (videos.count(), 'ново видео', 'нови видеа')]
    words = [f'{number} {one if number == 1 else many}' for number, one, many in counts if number]
    return pictures, (['нов банер'] if change and change.banner else []) + words
