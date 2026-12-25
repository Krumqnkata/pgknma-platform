"""The short films in „Ръководство“: one for a topic, chosen from „Медийна библиотека“.

The films are not files of the code: whoever changes a screen of the admin uploads a new film and
picks it with „Смени видеото“ in the guide.
"""

import json

from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_POST

from .models import GuideVideo, PostVideo

# The places in templates/admin/_help_guide.html: {% guide_video 'tour' %}.
TOPICS = {
    'tour': 'Обиколка на админа',
    'stats': 'Как се чете статистиката',
    'post': 'Създаване на публикация',
    'photos': 'Снимки, видео и файлове',
    'preview': 'Преглед, таен линк и насрочване',
    'page': 'Нова страница от блокове',
    'forms': 'Форма за записване',
    'texts': 'Менюта, текстове и съобщение най-горе',
    'events': 'Събития в календара',
    'notify': 'Официални известия',
    'review': 'Коментари, песни и мемета',
    'users': 'Потребители, роли и права',
    'chat': 'Екипен чат и дискусии',
    'valentines': 'Валентинките от начало до край',
}


def may_change(user):
    return user.has_perm('blog.change_guidevideo') and user.has_perm('blog.view_mediaitem')


def shown_videos():
    """{topic: PostVideo} of the films that can be played."""
    rows = GuideVideo.objects.select_related('video').filter(video__status=PostVideo.Status.READY)
    return {row.topic: row.video for row in rows if row.video.video}


@require_POST
def choose_video(request, topic):
    """Puts a film of the library in a topic, or takes it away. Wrapped in admin_view in urls.py."""
    if topic not in TOPICS:
        raise Http404
    if not may_change(request.user):
        raise PermissionDenied
    try:
        pk = json.loads(request.body)['video']
    except (ValueError, KeyError, TypeError):
        return JsonResponse({'error': 'Не се разбра кое видео. Опитай пак.'}, status=400)
    if pk is None:
        GuideVideo.objects.filter(topic=topic).delete()
        return JsonResponse({'ok': True})
    video = PostVideo.objects.filter(pk=pk, in_library=True, post__isnull=True).first() if type(pk) is int else None
    if video is None:
        return JsonResponse({'error': 'Това видео го няма в библиотеката.'}, status=400)
    GuideVideo.objects.update_or_create(topic=topic, defaults={'video': video, 'updated_by': request.user})
    return JsonResponse({'ok': True, 'ready': video.status == PostVideo.Status.READY, 'help': reverse('admin-help')})
