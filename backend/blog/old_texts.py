"""The texts as they were before the last changes: of posts, pages and everything in „Сайт“.

An old text is kept by itself with every change, from the admin or with the pencil on the site, so nobody
has to remember to do it. The form opens it with ?before=<number>, and it is back when the form is saved.
"""

from datetime import timedelta

from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.html import strip_tags

from . import site_content, site_pages
from .admin_people import full_name
from .models import OldText, Posts, SiteContent, SitePage
from .team_bar import TEXT_OF

KEPT = 10
KEPT_DAYS = 90
SNIPPET = 160

POST_PARTS = {'title': 'Заглавие', 'hook': 'Въведение', 'content': 'Текст'}
PAGE_PARTS = {'title': 'Заглавие', 'label': 'Малкият ред', 'text': 'Изречението под заглавието', 'blocks': 'Блокове'}
_PAGE_OF = {name: path for path, name in TEXT_OF.items()}  # the page to which a document belongs
_NOT_WORDS = {'type', 'art', 'key', 'id', 'link', 'picture', 'keep', 'who'}


def target_of(name):
    """The screen where a document of „Сайт“ is changed."""
    return f'site:{_PAGE_OF[name]}' if name in _PAGE_OF else f'content:{name}'


# ---------- What stands now ----------

def _parts_of(name, texts):
    return {f'{name}.{key}': value for key, value in texts.items()}


def now(target):
    """{part: value} of a screen as it is saved now."""
    kind, _, key = target.partition(':')
    if kind == 'post':
        return Posts.with_deleted.filter(pk=key).values(*POST_PARTS).first() or {}
    if kind == 'page':
        return SitePage.objects.filter(pk=key).values(*PAGE_PARTS).first() or {}
    if kind == 'site':
        documents = [name for name, path in _PAGE_OF.items() if path == key]
        parts = {**_parts_of('pages', site_content.load('pages')[key]), 'blocks': site_pages.around(key)}
        return {**parts, **{part: value for name in documents for part, value in _parts_of(name, site_content.load(name)).items()}}
    return _parts_of(key, site_content.load(key))


def _label(target, part):
    if target.startswith('post:'):
        return POST_PARTS[part]
    if part in PAGE_PARTS:
        return PAGE_PARTS[part]
    name, _, key = part.partition('.')
    return (site_content.PAGE_FIELDS if name == 'pages' else site_content.fields_of(name))[key]['label']


# ---------- Keeping ----------

def _overwritten(instance):
    """[(target, {part: old value})]: what this save is about to replace."""
    if isinstance(instance, Posts):
        old = Posts.with_deleted.filter(pk=instance.pk).values(*POST_PARTS).first()
        return [(f'post:{instance.pk}', {part: old[part] for part in POST_PARTS if old[part] != getattr(instance, part)})] if old else []
    if isinstance(instance, SitePage):
        old = SitePage.objects.filter(pk=instance.pk).values(*PAGE_PARTS).first()
        if instance.built_in:
            blocks = old['blocks'] if old else [site_pages.ITSELF]
            return [(f'site:{instance.built_in}', {'blocks': blocks} if blocks != instance.blocks else {})]
        return [(f'page:{instance.pk}', {part: old[part] for part in PAGE_PARTS if old[part] != getattr(instance, part)})] if old else []
    name = instance.name
    if name not in site_content.DOCUMENTS:
        return []
    before = site_content.merged(name, SiteContent.objects.filter(pk=name).values_list('changes', flat=True).first())
    after = site_content.merged(name, instance.changes)
    if name == 'pages':
        return [
            (f'site:{path}', {f'pages.{key}': value for key, value in page.items() if value != after[path].get(key)}) for path, page in before.items()
        ]
    return [(target_of(name), {f'{name}.{key}': value for key, value in before.items() if value != after[key]})]


def _keep(target, parts, user):
    last = OldText.objects.filter(target=target).first()
    # One press of „Запази“ may write in several places: for people it is one change.
    if last and last.replaced_by == user and timezone.now() - last.replaced_at < timedelta(seconds=3) and not last.parts.keys() & parts.keys():
        last.parts.update(parts)
        last.save(update_fields=('parts',))
        return
    OldText.objects.create(target=target, parts=parts, replaced_by=user)
    stale = list(OldText.objects.filter(target=target).values_list('pk', flat=True)[KEPT:])
    OldText.objects.filter(pk__in=stale).delete()


@receiver(pre_save, sender=Posts)
@receiver(pre_save, sender=SitePage)
@receiver(pre_save, sender=SiteContent)
def keep_old_text(sender, instance, raw=False, update_fields=None, **kwargs):
    texts = {Posts: POST_PARTS, SitePage: PAGE_PARTS, SiteContent: ('changes',)}[sender]
    if raw or (update_fields is not None and not set(update_fields) & set(texts)):
        return
    user = getattr(instance, 'changed_by', None) or getattr(instance, 'updated_by', None)
    for target, parts in _overwritten(instance):
        if parts:
            _keep(target, parts, user)


@receiver(post_delete, sender=Posts)
@receiver(post_delete, sender=SitePage)
def forget_old_texts(sender, instance, **kwargs):
    """What was deleted for good must not stay here."""
    if sender is Posts:
        OldText.objects.filter(target=f'post:{instance.pk}').delete()
    elif not instance.built_in:
        OldText.objects.filter(target=f'page:{instance.pk}').delete()


# ---------- Showing ----------

def before(target, number):
    """(the change, {part: value} just before it), or (None, what stands now)."""
    parts = now(target)
    changes = list(OldText.objects.filter(target=target, pk__gte=number).order_by('pk').select_related('replaced_by')) if str(number or '').isdigit() else []
    if not changes or changes[0].pk != int(number):
        return None, parts
    # Each change keeps only what it replaced; the rest was replaced later, or never.
    for change in reversed(changes):
        parts.update({part: value for part, value in change.parts.items() if part in parts})
    return changes[0], parts


def _words(value):
    if isinstance(value, str):
        return strip_tags(value).split()
    if isinstance(value, bool):
        return ['включено' if value else 'изключено']
    if isinstance(value, dict):
        return [word for key, item in value.items() if key not in _NOT_WORDS for word in _words(item)]
    if isinstance(value, list):
        return [word for item in value for word in _words(item)]
    return []


def _short(words):
    text = ' '.join(words)
    return text if len(text) <= SNIPPET else f'{text[:SNIPPET].rsplit(" ", 1)[0]}…'


def difference(old, new):
    """(what is gone, what came instead), without the same beginning and end."""
    old, new = _words(old), _words(new)
    start = next((place for place, (one, two) in enumerate(zip(old, new)) if one != two), min(len(old), len(new)))
    old, new = old[start:], new[start:]
    end = next((place for place, (one, two) in enumerate(zip(reversed(old), reversed(new))) if one != two), min(len(old), len(new)))
    return _short(old[:len(old) - end]), _short(new[:len(new) - end])


def changes_of(target):
    """The last changes for people, the newest first: when, who, what, and the difference."""
    later, found = now(target), []
    for change in OldText.objects.filter(target=target).select_related('replaced_by'):
        parts = {part: value for part, value in change.parts.items() if part in later}
        if not parts:
            continue
        gone, came = zip(*(difference(value, later[part]) for part, value in parts.items()))
        found.append({
            'pk': change.pk, 'when': change.replaced_at, 'who': full_name(change.replaced_by) if change.replaced_by else '',
            'what': ', '.join(_label(target, part) for part in parts), 'gone': _short(' '.join(filter(None, gone)).split()), 'came': _short(' '.join(filter(None, came)).split()),
        })
        later.update(parts)
    return found


def place_of(target, path):
    """The part and the way inside it for a text of the pencil: ('content:faq', ['questions', 3, 'answer'])."""
    kind, _, key = target.partition(':')
    if kind != 'content':
        return target, path[0], path[1:]
    if key == 'pages':
        return f'site:{path[0]}', f'pages.{path[1]}', path[2:]
    return target_of(key), f'{key}.{path[0]}', path[1:]


def texts_at(target, path):
    """The earlier texts of one place, the newest first, each of them once, and what its change took away and added."""
    screen, part, inside = place_of(target, path)
    found, seen, later = [], set(), ''
    try:
        later = site_content.value_at(now(screen)[part], inside)
        seen.add(later)
    except (KeyError, IndexError, TypeError):
        pass
    for change in OldText.objects.filter(target=screen).select_related('replaced_by'):
        if part not in change.parts:
            continue
        try:
            text = site_content.value_at(change.parts[part], inside)
        except (KeyError, IndexError, TypeError):  # the list was shorter then
            continue
        if isinstance(text, str) and text not in seen:
            seen.add(text)
            gone, came = difference(text, later)
            found.append({'when': change.replaced_at, 'who': full_name(change.replaced_by) if change.replaced_by else '', 'text': text, 'gone': gone, 'came': came})
            later = text
    return found
