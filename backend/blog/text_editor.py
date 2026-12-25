"""The text editor of the admin: the field and what the editor asks the server for.

The editor itself is in frontend/src/admin-editor (`npm run build:editor` puts it in static/admin/).
Whatever it shows, the field holds Markdown.
"""

import json
import logging
import re

from django import forms
from django.conf import settings
from django.core.cache import cache
from django.forms.widgets import Script
from django.http import JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from .ai import config, prompts
from .ai.client import AIQuotaExceeded, AIUnavailable, run_chat

logger = logging.getLogger(__name__)

VERSION = '20261225a'  # raise it after `npm run build:editor`, or browsers keep the old one
SCRIPT = f'{settings.STATIC_URL}admin/js/text_editor.js?v={VERSION}'
STYLE = f'{settings.STATIC_URL}admin/css/text_editor.css?v={VERSION}'

MOST_CHARACTERS = 7000
MOST_PER_HOUR = 40


class TextEditorWidget(forms.Textarea):
    """A long text with headings, lists, pictures and videos."""

    class Media:
        css = {'all': (STYLE,)}
        js = (Script(SCRIPT, defer=True),)

    def __init__(self, attrs=None):
        super().__init__({'data-text-editor': '', 'rows': 10, **(attrs or {})})


def editor_config(user):
    """Addresses for the editor; what a person may not do is missing."""
    found = {'links': reverse('admin-text-editor-links')}
    if user.has_perm('blog.add_mediaitem'):
        found['upload'] = reverse('admin:blog_mediaitem_upload')
    if user.has_perm('blog.view_mediaitem'):
        found['library'] = reverse('admin:blog_mediaitem_items')
        found['libraryScript'] = f'{settings.STATIC_URL}admin/js/media_library.js?v=20261225c'
        found['libraryStyle'] = f'{settings.STATIC_URL}admin/css/media_library.css?v=20261225e'
    if config.ai_feature_enabled(config.EDITOR):
        found['assist'] = reverse('admin-text-editor-assist')
    return found


@require_GET
def links(request):
    """The pages of the site and the newest posts, for the field „Води към“."""
    from .admin_site import site_links
    from .public_content import public_posts_queryset

    posts = public_posts_queryset().order_by('-published_at', '-pk').values_list('pk', 'title')[:150]
    return JsonResponse({'links': [*map(list, site_links()), *([f'/post/{pk}', title] for pk, title in posts)]})


def _too_many(user):
    key = f'text-editor-ai:{user.pk}'
    cache.add(key, 0, 3600)
    return cache.incr(key) > MOST_PER_HOUR


@require_POST
def assist(request):
    """„Поправи грешките“, „Скъси“, „Направи го по-ясно“: gives back a text, changes nothing."""
    try:
        data = json.loads(request.body)
        action, text = data['action'], data['text'].strip()
        system = prompts.EDITOR_SYSTEM[action]
    except (ValueError, KeyError, TypeError, AttributeError):
        return JsonResponse({'error': 'Текстът не пристигна цял. Опитай пак.'}, status=400)
    if not text or len(text) > MOST_CHARACTERS:
        return JsonResponse({'error': 'Маркирай по-малка част от текста и опитай пак.'}, status=400)
    if not config.ai_feature_enabled(config.EDITOR):
        return JsonResponse({'error': 'ИИ помощникът е изключен от „Настройки“.'}, status=403)
    if _too_many(request.user):
        return JsonResponse({'error': f'Пита ИИ {MOST_PER_HOUR} пъти за последния час. Почакай малко.'}, status=429)
    try:
        answer = run_chat(
            model=config.public_model(), temperature=0.2, max_tokens=min(4000, 400 + len(text)),
            messages=[{'role': 'system', 'content': system}, {'role': 'user', 'content': f'<<<ТЕКСТ>>>\n{text}\n<<<КРАЙ>>>'}],
        ).text
    except AIQuotaExceeded:
        return JsonResponse({'error': 'Безплатните питания към ИИ за днес свършиха. Опитай утре.'}, status=503)
    except AIUnavailable:
        logger.warning('The AI did not answer the text editor.')
        return JsonResponse({'error': 'ИИ не отговори. Опитай пак след малко.'}, status=503)
    answer = answer.replace('<<<ТЕКСТ>>>', '').replace('<<<КРАЙ>>>', '').strip()
    answer = answer.replace('\u2011', '-').replace('\u202f', ' ')  # signs that some models like and nobody can type
    if '  \n' not in text:
        answer = re.sub(r'[ \t]+$', '', answer, flags=re.MULTILINE)  # two spaces at the end are a new line in Markdown
    if not answer:
        return JsonResponse({'error': 'ИИ не отговори. Опитай пак след малко.'}, status=503)
    return JsonResponse({'text': answer})
