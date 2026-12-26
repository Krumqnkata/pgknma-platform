"""What the site asks for: its changed texts, the pages from blocks, a preview and the pencil."""

import json
import secrets
from datetime import timedelta

from django.contrib import admin
from django.core.exceptions import ValidationError as DjangoValidationError
from django.forms import modelform_factory
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import code_activity, old_texts, post_changes, site_content
from .forms import post_version
from .models import OldPageAddress, Posts, PreviewLink, SiteContent, SitePage
from .permissions import SiteIsAvailable
from .site_forms import FormRefused, send
from .site_pages import as_data, clean_around, clean_page, field_at, keep, show_page

CHANGED_ON_SITE = 'Променено с молива на сайта: {}.'


class SiteContentView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    def get(self, request):
        return Response(site_content.public_content())


class CodeActivityView(APIView):
    """The accepted changes and the days of work in /developers. Empty while there is nothing to show."""

    authentication_classes = ()
    permission_classes = (SiteIsAvailable, AllowAny)

    def get(self, request):
        return Response(code_activity.public())


class SitePageView(APIView):
    permission_classes = (SiteIsAvailable, AllowAny)

    def get(self, request, slug):
        page = SitePage.objects.shown().filter(slug=slug).first()
        if page is None:  # the answer has the new address, and the site goes there
            old = OldPageAddress.objects.filter(slug=slug).first()
            page = get_object_or_404(SitePage.objects.live(), pk=old.page_id if old else 0)
        return Response(show_page(page))


class SiteFormView(APIView):
    """„Запиши се“ in a form of a page."""

    permission_classes = (SiteIsAvailable, AllowAny)
    throttle_scope = 'site_form'

    def post(self, request, slug, key):
        page = get_object_or_404(SitePage.objects.shown(), slug=slug)
        given = request.data.get('answers')
        if not isinstance(given, dict):
            raise ValidationError('Отговорите не пристигнаха цели. Презаредете страницата.')
        if request.data.get('website'):  # a field that people do not see
            return Response({'ok': True}, status=status.HTTP_201_CREATED)
        try:
            send(page, key, given, request.user if request.user.is_authenticated else None)
        except FormRefused as exc:
            return Response({'detail': exc.words, 'refused': True}, status=status.HTTP_400_BAD_REQUEST)
        except DjangoValidationError as exc:
            return Response({'detail': 'Провери отбелязаните полета.', 'fields': {name: found[0] for name, found in exc.message_dict.items()}}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'ok': True}, status=status.HTTP_201_CREATED)


# ---------- The secret address ----------

def preview_link(thing, user):
    """The working secret address of a post or a page; a new one when there is none."""
    kind = 'post' if isinstance(thing, Posts) else 'page'
    now = timezone.now()
    PreviewLink.objects.filter(expires_at__lte=now).delete()
    link = PreviewLink.objects.filter(**{kind: thing}, expires_at__gt=now + timedelta(days=1)).order_by('-expires_at').first()
    return link or PreviewLink.objects.create(
        key=secrets.token_urlsafe(24), created_by=user, expires_at=now + timedelta(days=PreviewLink.DAYS), **{kind: thing},
    )


def _name(user):
    return user.get_full_name() or user.get_username()


def _may_approve(request, post):
    # The rights are those of the admin: only a post that this person may open there.
    return (
        request.user.is_authenticated and request.user.is_staff and request.user.has_perm('blog.can_allow_posts')
        and _admin_of(Posts).get_queryset(request._request).filter(pk=post.pk).exists()
    )


def _admin_of(model):
    return admin.site._registry[model]


class PreviewView(APIView):
    permission_classes = (AllowAny,)

    def _link(self, key):
        link = PreviewLink.objects.select_related('post__author__userprofile', 'page', 'created_by').filter(key=key, expires_at__gt=timezone.now()).first()
        if link is None or (link.post and link.post.deleted_at):
            raise Http404('Линкът е изтекъл или е спрян. Поискайте нов.')
        return link

    def get(self, request, key):
        from .serializer import PostSerializer

        link = self._link(key)
        answer = {'expires_at': link.expires_at, 'sent_by': _name(link.created_by)}
        if link.post:
            change = post_changes.of(link.post)
            waits = link.post.allowed and change is not None and change.given_back_at is None
            if waits:  # the post is on the site; here it is as it will be with the change
                post_changes.show_on(link.post)
            answer.update(
                kind='post', post=PostSerializer(link.post, context={'request': request}).data, change=waits,
                approved=link.post.allowed and not waits, can_approve=(waits or not link.post.allowed) and _may_approve(request, link.post),
                version=post_version(link.post.pk),
            )
        else:
            answer.update(kind='page', page=show_page(link.page))
        return Response(answer, headers={'Cache-Control': 'no-store'})

    def post(self, request, key):
        """„Одобри“ under the preview."""
        post = self._link(key).post
        if post is None or not _may_approve(request, post):
            raise PermissionDenied('Нямате право да одобрявате публикации.')
        if request.data.get('version') not in (None, post_version(post.pk)):
            raise ValidationError('Публикацията е променена, докато я гледаше. Презаредете страницата, за да видите новото.')
        change = post_changes.of(post)
        if not post.allowed or change is not None and change.given_back_at is None:
            post_changes.approve(post, request.user)
            _admin_of(Posts).log_change(request._request, post, 'Одобрена от прегледа с таен линк.')
        return self.get(request, key)


# ---------- The pencil ----------

class PencilView(APIView):
    """Changes one text from the page on which it stands.

    {'target': 'content:faq' | 'post:94' | 'page:3', 'path': ['questions', 3, 'answer'], 'before', 'value'}.
    `before` is what the person saw: if somebody has changed it meanwhile, nothing is overwritten.
    """

    permission_classes = (IsAuthenticated,)

    def _asked(self, request, target, path):
        """(kind, key), when this person may change this text."""
        kind, _, key = str(target or '').partition(':')
        if not request.user.is_staff or not isinstance(path, list) or not 1 <= len(path) <= 5 or not all(isinstance(step, (str, int)) for step in path):
            raise PermissionDenied('Моливът е само за екипа на сайта.')
        if kind not in ('content', 'post', 'page'):
            raise ValidationError('Този текст не се сменя оттук.')
        if kind == 'content' and not request.user.has_perm('blog.change_sitecontent'):
            raise PermissionDenied('Нямате право да сменяте текстовете на сайта.')
        if kind == 'page' and not request.user.has_perm('blog.change_sitepage'):
            raise PermissionDenied('Нямате право да променяте страниците.')
        return kind, key

    def get(self, request):
        """The earlier texts of one place, the newest first."""
        try:
            path = json.loads(request.query_params.get('path', ''))
        except ValueError:
            path = None
        target = request.query_params.get('target', '')
        kind, key = self._asked(request, target, path)
        if kind == 'post':
            self._post_of(request, key)
        try:
            return Response(old_texts.texts_at(target, path))
        except (KeyError, IndexError, TypeError) as exc:
            raise ValidationError('Този текст вече го няма. Презаредете страницата.') from exc

    def post(self, request):
        path, before, value = request.data.get('path'), request.data.get('before'), request.data.get('value')
        kind, key = self._asked(request, request.data.get('target'), path)
        change = {'content': self._content, 'post': self._post, 'page': self._page}[kind]
        try:
            new = change(request, key, path, before, value)
        except (KeyError, IndexError, TypeError) as exc:
            raise ValidationError('Този текст вече го няма. Презаредете страницата.') from exc
        if isinstance(new, Response):
            return new
        return Response({'value': new, 'version': site_content.version()})

    def _changed_meanwhile(self, now, before):
        if now == before:
            return None
        return Response({'detail': 'Някой промени този текст междувременно. Ето какво пише сега.', 'value': now}, status=status.HTTP_409_CONFLICT)

    def _content(self, request, name, path, before, value):
        field = site_content.field_at(name, path)
        if field is None:
            raise ValidationError('Този текст не се сменя оттук.')
        data = site_content.load(name)
        if answer := self._changed_meanwhile(site_content.value_at(data, path), before):
            return answer
        errors = {}
        value = site_content.clean(field, value, ('value',), errors)
        if errors:
            raise ValidationError(errors['value'])
        site_content.put_at(data, path, value)
        if site_content.save(name, data, request.user):
            _admin_of(SiteContent).log_change(request._request, SiteContent.objects.get(pk=name), CHANGED_ON_SITE.format(field['label']))
        return value

    def _post_of(self, request, key):
        posts = _admin_of(Posts)
        post = get_object_or_404(posts.get_queryset(request._request), pk=key if key.isdigit() else 0)
        if not posts.has_change_permission(request._request, post):
            raise PermissionDenied('Нямате право да променяте тази публикация.')
        return posts, post

    def _post(self, request, key, path, before, value):
        posts, post = self._post_of(request, key)
        if len(path) != 1 or path[0] not in ('title', 'hook', 'content'):
            raise ValidationError('Този текст не се сменя оттук.')
        name = path[0]
        waits, shown = post_changes.must_wait(request.user, post), getattr(post, name)
        change = post_changes.of(post) if waits else None
        now = change.parts.get(name, shown) if change else shown
        if answer := self._changed_meanwhile(now, before):
            if now != shown:
                answer.data['detail'] = 'Вече има промяна на този текст, която чака одобрение. Ето я, продължи от нея.'
            return answer
        form = modelform_factory(Posts, fields=(name,))({name: value}, instance=post)
        if not form.is_valid():
            raise ValidationError(form.errors[name][0])
        if waits:
            post_changes.keep(post, request.user, {name: form.cleaned_data[name]})
            posts.log_change(request._request, post, f'Промяна с молива, която чака одобрение: {form.fields[name].label}.')
            return Response({'value': shown, 'version': site_content.version(), 'waiting': True})
        if form.has_changed():
            post.changed_by = request.user  # for old_texts.py
            form.save()
            posts.log_change(request._request, post, CHANGED_ON_SITE.format(form.fields[name].label))
        return getattr(post, name)

    def _page(self, request, key, path, before, value):
        page = get_object_or_404(SitePage, pk=key if key.isdigit() else 0)
        data = as_data(page)
        field = field_at(page.blocks, path)
        if field is None or not isinstance(value, str):
            raise ValidationError('Този текст не се сменя оттук.')
        if answer := self._changed_meanwhile(site_content.value_at(data, path), before):
            return answer
        site_content.put_at(data, path, value)
        if page.built_in:
            blocks, errors = clean_around(data['blocks'])
            cleaned = {'blocks': blocks}
        else:
            cleaned, errors = clean_page(data, page)
        place = '.'.join(map(str, path))
        if place in errors:
            raise ValidationError(errors[place])
        site_content.put_at(data, path, site_content.value_at(cleaned, path))
        for name in ('title', 'label', 'text', 'blocks'):
            setattr(page, name, data[name])
        page.updated_by = request.user
        page.save()
        _admin_of(SitePage).log_change(request._request, page, CHANGED_ON_SITE.format(field['label'] or 'Текст'))
        return site_content.value_at(data, path)
