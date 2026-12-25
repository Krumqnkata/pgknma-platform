"""„Медийна библиотека“: the pictures, videos and files of all posts in one place, and those that
still wait for a post.

Files are dragged here first and chosen in a post later (static/admin/js/media_library.js).
Whatever is already in a post is shown from the post itself, so nothing is kept twice.
"""

from pathlib import Path

from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import CharField, Exists, F, OuterRef, Q, Value
from django.db.models.functions import Coalesce
from django.forms import ImageField
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.defaultfilters import filesizeformat
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from unfold.admin import ModelAdmin

from . import videos
from .admin_videos import site_settings
from .models import (
    DOCUMENT_EXTENSIONS, MediaItem, PostDocument, PostImage, Posts, PostVideo, calculate_file_sha256, validate_document_upload_size,
    validate_image_upload_size,
)
from .post_images import check_picture_size, make_post_image_variants
from .site_pages import UsedMedia

PAGE = 48
IMAGE_EXTENSIONS = ('jpg', 'jpeg', 'png', 'webp', 'gif', 'avif')
KINDS = (('', 'Всички', 'perm_media'), ('image', 'Снимки', 'image'), ('video', 'Видеа', 'movie'), ('file', 'Файлове', 'description'), ('free', 'Още неизползвани', 'inventory_2'))


def visible_posts(user, posts=None):
    """The posts this person may see in the admin."""
    posts = Posts.objects.all() if posts is None else posts
    if user.is_superuser or user.has_perm('blog.can_view_all_pnp_posts'):
        return posts
    if user.has_perm('blog.can_view_all_posts'):
        return posts.filter(published=True)
    if user.has_perm('blog.view_only_posts'):
        return posts.filter(author=user)
    return posts.filter(author=user, published=True)


def _sources(user, kind, words):
    """One query for each place where media is kept: (its letter, rows, their date)."""
    posts = visible_posts(user).order_by().values('pk')
    of_post = Coalesce('post__published_at', 'post__created_at')

    def named(rows, *fields):
        for word in words:
            wanted = Q()
            for field in fields:
                wanted |= Q(**{f'{field}__icontains': word})
            rows = rows.filter(wanted)
        return rows

    free = MediaItem.objects.exclude(Exists(PostImage.objects.filter(file_hash=OuterRef('file_hash'), post__in=posts)))
    free_videos = PostVideo.objects.filter(in_library=True, post__isnull=True).exclude(status=PostVideo.Status.UPLOADING)
    if kind in ('free', 'free-video'):
        # What stands on a page of the site is not free: a video would leave the page for the post.
        used = UsedMedia()
        if kind == 'free':
            yield 'm', named(free.exclude(pk__in=used.ids('file')), 'title', 'original_name'), F('created_at')
        yield 'v', named(free_videos.exclude(pk__in=used.ids('video')), 'title', 'original_name'), F('created_at')
        return
    if kind in ('', 'image'):
        yield 'i', named(PostImage.objects.filter(post__in=posts), 'title', 'alt_text', 'image', 'post__title'), of_post
        yield 'b', named(Posts.objects.filter(pk__in=posts).exclude(banner='').exclude(banner=None), 'title', 'banner'), Coalesce('published_at', 'created_at')
    if kind in ('', 'video'):
        yield 'v', named(PostVideo.objects.filter(Q(post__in=posts) | Q(pk__in=free_videos.values('pk'))), 'title', 'original_name', 'post__title'), F('created_at')
    if kind in ('', 'file'):
        yield 'd', named(PostDocument.objects.filter(post__in=posts), 'file', 'post__title'), F('uploaded_at')
    if kind != 'video':
        rows = free.filter(kind=kind) if kind else free
        yield 'm', named(rows, 'title', 'original_name'), F('created_at')


def _keys(user, kind='', search='', start=0):
    """[(letter, pk)] of one page, the newest first, and whether there are more."""
    parts = []
    for letter, rows, moment in _sources(user, kind, search.split()[:6]):
        parts.append(rows.order_by().annotate(letter=Value(letter, output_field=CharField()), moment=moment).values_list('letter', 'pk', 'moment'))
    rows = parts[0].union(*parts[1:], all=True) if len(parts) > 1 else parts[0]
    found = list(rows.order_by('-moment', '-pk')[start:start + PAGE + 1])
    return [(letter, pk) for letter, pk, _ in found[:PAGE]], len(found) > PAGE


MODELS = {'i': PostImage, 'b': Posts, 'v': PostVideo, 'd': PostDocument, 'm': MediaItem}


def _size(field):
    try:
        return filesizeformat(field.size)
    except (OSError, ValueError):
        return ''


def _describe(letter, row, user, used):
    """What the browser needs to show one thing and to put it in a post."""
    post = row if letter == 'b' else getattr(row, 'post', None)
    item = {
        'key': f'{letter}{row.pk}', 'kind': 'image', 'title': '', 'text': '', 'thumb': '', 'state': '', 'place': '', 'can_change': False,
        'post': {'title': post.title, 'url': reverse('admin:blog_posts_change', args=(post.pk,))} if post else None,
    }
    if letter in 'mv':
        places = used.of(row)
        item['place'] = places[0][:1].upper() + places[0][1:] if places else ''
    if letter == 'v':
        ready = row.status == PostVideo.Status.READY
        return {
            **item, 'kind': 'video', 'id': row.pk, 'url': row.video.url if row.video else '', 'thumb': row.poster.url if row.poster else '',
            'name': row.original_name, 'title': row.title, 'size': filesizeformat(row.size or row.original_size), 'date': f'{timezone.localtime(row.created_at):%d.%m.%Y}',
            'state': '' if ready else row.error or row.get_status_display(), 'can_change': post is None and may_change(user, row),
        }
    field, date = {
        'i': lambda: (row.image, post.published_at or post.created_at), 'b': lambda: (row.banner, row.published_at or row.created_at),
        'd': lambda: (row.file, row.uploaded_at), 'm': lambda: (row.file, row.created_at),
    }[letter]()
    item.update(url=field.url, name=field.name.rsplit('/', 1)[-1], size=_size(field), date=f'{timezone.localtime(date):%d.%m.%Y}')
    if letter == 'i':
        item.update(thumb=row.thumbnail_image.url if row.thumbnail_image else field.url, title=row.title, text=row.alt_text)
    elif letter == 'b':
        item.update(thumb=field.url, title=row.title, place='Корица')
    elif letter == 'd':
        item.update(kind='file')
    else:
        item.update(
            kind=row.kind, name=row.original_name, title=row.title, thumb=row.thumbnail.url if row.thumbnail else field.url if row.kind == 'image' else '',
            can_change=may_change(user, row), display=row.shown.url,
        )
    return item


def describe(keys, user):
    rows = {}
    for letter, model in MODELS.items():
        wanted = [pk for found, pk in keys if found == letter]
        if wanted:
            found = model.objects.filter(pk__in=wanted)
            rows.update({(letter, row.pk): row for row in (found.select_related('post') if letter in 'ivd' else found)})
    used = UsedMedia()
    return [_describe(letter, rows[letter, pk], user, used) for letter, pk in keys if (letter, pk) in rows]


def may_change(user, item):
    return item.uploaded_by_id == user.pk or user.has_perm('blog.can_edit_users_post')


def add_file(upload, user):
    """Check an uploaded file and keep it. The same file is kept once."""
    name = Path(upload.name).name[-200:]
    extension = Path(name).suffix.lower().lstrip('.')
    if extension in IMAGE_EXTENSIONS:
        kind = MediaItem.Kind.IMAGE
        validate_image_upload_size(upload)
        try:
            upload = ImageField().clean(upload)
        except ValidationError as exc:
            raise ValidationError('Снимката не може да се прочете. Отворете я и я запишете наново като JPG или PNG.') from exc
        check_picture_size(upload)
    elif extension in DOCUMENT_EXTENSIONS:
        kind = MediaItem.Kind.FILE
        validate_document_upload_size(upload)
    else:
        raise ValidationError('Този вид файл не се приема. Подходящи са снимки (JPG, PNG, WebP, GIF), видеа (MP4, MOV, WebM) и документи (PDF, Word, Excel, PowerPoint, ZIP).')
    digest = calculate_file_sha256(upload)
    same = MediaItem.objects.filter(file_hash=digest).first()
    if same:
        return same
    item = MediaItem(kind=kind, original_name=name, size=upload.size, file_hash=digest, uploaded_by=user)
    if kind == MediaItem.Kind.IMAGE:
        variants = make_post_image_variants(upload, digest)
        if variants:
            item.display, item.thumbnail = variants
    upload.seek(0)
    item.file.save(name, upload, save=False)
    item.save()
    return item


@admin.register(MediaItem)
class MediaItemAdmin(ModelAdmin):
    search_fields = ('title', 'original_name')

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path('items/', view(require_GET(self.items_view)), name='blog_mediaitem_items'),
            path('upload/', view(require_POST(self.upload_view)), name='blog_mediaitem_upload'),
            path('<str:key>/keep/', view(require_POST(self.keep_view)), name='blog_mediaitem_keep'),
            path('<str:key>/rename/', view(require_POST(self.rename_view)), name='blog_mediaitem_rename'),
            path('<str:key>/remove/', view(require_POST(self.remove_view)), name='blog_mediaitem_remove'),
        ] + super().get_urls()

    def has_add_permission(self, request):
        return False  # files are dropped on the page, there is no form

    def _open(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        request.current_app = self.admin_site.name

    def changelist_view(self, request, extra_context=None):
        self._open(request)
        return TemplateResponse(request, 'admin/media_library.html', {
            **self.admin_site.each_context(request), 'title': 'Медийна библиотека', 'content_title': 'Медийна библиотека',
            'kinds': KINDS, 'can_add': request.user.has_perm('blog.add_mediaitem'), 'can_add_video': request.user.has_perm('blog.add_postvideo'),
            'can_post': request.user.has_perm('blog.add_posts'), 'video_extensions': ','.join(videos.EXTENSIONS), 'video_max_mb': site_settings().video_max_mb,
        })

    def change_view(self, request, object_id, form_url='', extra_context=None):
        return redirect('admin:blog_mediaitem_changelist')

    def items_view(self, request):
        self._open(request)
        if 'keys' in request.GET:  # exactly these, for a new post with chosen pictures
            wanted = [(key[0], int(key[1:])) for key in request.GET['keys'].split(',')[:40] if key[:1] in MODELS and key[1:].isdigit()]
            allowed = {
                letter: set(rows.filter(pk__in=[pk for found, pk in wanted if found == letter]).values_list('pk', flat=True))
                for letter, rows, _ in _sources(request.user, '', ())
            }
            return JsonResponse({'items': describe([(letter, pk) for letter, pk in wanted if pk in allowed.get(letter, ())], request.user), 'next': None})
        start = int(request.GET['start']) if request.GET.get('start', '').isdigit() else 0
        kind = request.GET.get('kind', '')
        kind = kind if kind in {'free-video', *(key for key, _, _ in KINDS)} else ''
        keys, more = _keys(request.user, kind, request.GET.get('q', ''), start)
        return JsonResponse({'items': describe(keys, request.user), 'next': start + PAGE if more else None})

    def upload_view(self, request):
        if not request.user.has_perm('blog.add_mediaitem'):
            raise PermissionDenied
        upload = request.FILES.get('file')
        if upload is None:
            return JsonResponse({'error': 'Файлът не пристигна. Опитайте пак.'}, status=400)
        try:
            item = add_file(upload, request.user)
        except ValidationError as exc:
            return JsonResponse({'error': ' '.join(exc.messages)}, status=400)
        return JsonResponse({'item': describe([('m', item.pk)], request.user)[0]})

    def keep_view(self, request, key):
        """A picture or a file of a post, copied in the library so that a page of the site can use it."""
        self._open(request)
        if not request.user.has_perm('blog.add_mediaitem'):
            raise PermissionDenied
        letter, pk = key[:1], key[1:]
        rows = dict((found, rows) for found, rows, _ in _sources(request.user, '', ()) if found in 'ibd').get(letter)
        row = get_object_or_404(rows, pk=int(pk)) if rows is not None and pk.isdigit() else None
        if row is None:
            raise PermissionDenied
        field = {'i': 'image', 'b': 'banner', 'd': 'file'}[letter]
        try:
            with getattr(row, field).open('rb') as source:
                item = add_file(SimpleUploadedFile(source.name.rsplit('/', 1)[-1], source.read()), request.user)
        except (OSError, ValidationError) as exc:
            return JsonResponse({'error': ' '.join(getattr(exc, 'messages', ['Файлът не се чете.']))}, status=400)
        if letter == 'i' and not item.title and (row.title or row.alt_text):
            item.title = (row.title or row.alt_text)[:150]
            item.save(update_fields=('title',))
        return JsonResponse({'item': describe([('m', item.pk)], request.user)[0]})

    def _own(self, request, key):
        """A thing that is only in the library and that this person may change."""
        model = {'m': MediaItem, 'v': PostVideo}.get(key[:1])
        if model is None or not key[1:].isdigit():
            raise PermissionDenied
        rows = model.objects.filter(in_library=True, post__isnull=True) if model is PostVideo else model.objects.all()
        item = get_object_or_404(rows, pk=int(key[1:]))
        if not self.has_view_permission(request) or not may_change(request.user, item):
            raise PermissionDenied
        return item

    def rename_view(self, request, key):
        item = self._own(request, key)
        item.title = ' '.join(request.POST.get('title', '').split())[:150]
        item.save(update_fields=('title',))
        return JsonResponse({'title': item.title})

    def remove_view(self, request, key):
        item = self._own(request, key)
        places = UsedMedia().of(item)
        if places:
            return JsonResponse({'error': f'Използва се {", ".join(places)}. Първо го махни оттам.'}, status=400)
        self.log_deletions(request, [item])
        item.delete()
        return JsonResponse({'ok': True})
