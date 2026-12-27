"""„Сайт“ in the admin: the texts, the menus, the home page and the pages made from blocks.

Every form here is drawn by static/admin/js/site_editor.js from the description in site_content.py or
site_pages.py, with the real site next to it.
"""

import csv
import hashlib
import json

from django.apps import apps
from django.contrib import admin, messages
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Max, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.http import require_POST
from unfold.admin import ModelAdmin

from . import letters, mailing, old_texts, page_state, site_content, site_pages
from .admin_library import describe
from .admin_people import full_name
from .models import FormAnswer, Posts, PreviewLink, SiteContent, SitePage
from .admin_sitemap import sitemap_view
from .site_api import preview_link
from .site_places import PlaceNotFound, find_place
from .site_templates import TEMPLATES, page_from
from .team_bar import MANAGED, TEXT_OF, TEXTS_ON

NOT_IN_PAGES = ('/tv', '/easter-egg')  # they are in „Специални екрани“


PAGE_ICONS = {
    '/': 'home', '/news': 'newspaper', '/gallery': 'photo_library', '/events': 'event', '/program': 'calendar_month', '/bell-suggest': 'music_note', '/weekly-poll': 'ballot',
    '/meme-of-the-week': 'sentiment_very_satisfied', '/changelog': 'history', '/profile': 'account_circle', '/login': 'login', '/register': 'person_add', '/contact': 'call',
    '/privacy-policy': 'shield', '/terms-of-service': 'gavel', '/developers': 'groups', '/faq': 'help', '/gamification': 'flag', '/games': 'sports_esports', '/tv': 'tv',
    '/easter-egg': 'egg',
}


def site_links():
    """The addresses that may be chosen for a link: [(address, name)]."""
    pages = site_content.load('pages')
    own = [(page.path, page.title) for page in SitePage.objects.live()]
    return [*own, *((address, page['name']) for address, page in pages.items() if address not in ('/tv', '/easter-egg', '/login', '/register', '/profile'))]


def _body(request):
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        data = None
    return data if isinstance(data, dict) else {}


def _refuse(errors, **extra):
    return JsonResponse({'errors': errors, **extra}, status=400)


class PreviewLinkMixin:
    """„Таен линк“ in the form: somebody without an account sees the draft on the site itself."""

    def get_urls(self):
        name = f'{self.opts.app_label}_{self.opts.model_name}_preview_link'
        return [path('<int:pk>/preview-link/', self.admin_site.admin_view(require_POST(self.preview_link_view)), name=name)] + super().get_urls()

    def preview_link_view(self, request, pk):
        thing = self.get_queryset(request).filter(pk=pk).first()
        if thing is None or not self.has_change_permission(request, thing):
            raise PermissionDenied
        if request.POST.get('stop'):
            kind = 'post' if isinstance(thing, Posts) else 'page'
            PreviewLink.objects.filter(**{kind: thing}).delete()
            self.log_change(request, thing, 'Спрян таен линк за преглед.')
            return JsonResponse({'url': ''})
        link = preview_link(thing, request.user)
        if link.created_by_id == request.user.pk and (timezone.now() - link.created_at).total_seconds() < 5:
            self.log_change(request, thing, 'Направен таен линк за преглед.')
        return JsonResponse({
            'url': request.build_absolute_uri(f'/preview/{link.key}'), 'until': f'{timezone.localtime(link.expires_at):%d.%m.%Y}',
        })


class EditorMixin:
    """A form with the site next to it instead of the usual one of Django."""

    def editor(self, request, *, title, config, target='', opened=None, **context):
        request.current_app = self.admin_site.name
        # An old text is only opened here: until „Запази“ the site shows the present one.
        config['unsaved'] = opened is not None
        return TemplateResponse(request, 'admin/site_editor.html', {
            **self.admin_site.each_context(request), 'title': title, 'content_title': title, 'art': list(site_content.ART), 'links': site_links(),
            'can_upload': request.user.has_perm('blog.add_mediaitem'), 'can_upload_video': request.user.has_perm('blog.add_postvideo'),
            'can_pick': request.user.has_perm('blog.view_mediaitem'), 'has_text_editor': True, 'config': config,
            'old_texts': old_texts.changes_of(target) if target and config['can_change'] else [], 'opened': opened, **context,
        })

    @staticmethod
    def _old(target):
        """The list of the old texts as it is after saving."""
        return render_to_string('admin/_old_texts.html', {'old_texts': old_texts.changes_of(target)})

    @staticmethod
    def _who_saved(row, sent):
        """The second of two people must not wipe out what the first one saved, without knowing."""
        if row is None or not sent or sent == row.updated_at.isoformat():
            return ''
        who = full_name(row.updated_by) if row.updated_by else 'Някой друг'
        return (
            f'{who} записа промени тук, докато редактираше ({timezone.localtime(row.updated_at):%d.%m.%Y %H:%M}). Твоите още НЕ са записани. '
            'Отвори страницата в нов раздел, за да видиш новите. Ако натиснеш „Запази“ още веднъж, твоите ще заменят техните.'
        )


@admin.register(SiteContent)
class SiteContentAdmin(EditorMixin, ModelAdmin):
    """„Общи части“, „Специални екрани“ and „Google и споделяне“, and the form of each text in them."""

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            *(path(f'{part}/', view(self.part_view), {'part': part}, name=f'blog_sitecontent_{part}') for part in site_content.PARTS),
            path('sitemap/', view(self.sitemap_view), name='blog_sitecontent_sitemap'),
            path('mail/letters/', view(self.letters_view), name='blog_sitecontent_letters'),
            path('<slug:name>/', view(self.edit_view), name='blog_sitecontent_edit'),
        ] + super().get_urls()

    def change_view(self, request, object_id, form_url='', extra_context=None):
        if object_id not in site_content.DOCUMENTS:
            raise Http404
        return redirect('admin:blog_sitecontent_edit', object_id)

    def changelist_view(self, request, extra_context=None):
        return self.part_view(request, 'common')

    def part_view(self, request, part):
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        title, about, names = site_content.PARTS[part]
        rows = {row.name: row for row in SiteContent.objects.select_related('updated_by')}
        cards = [
            {**{key: site_content.DOCUMENTS[name][key] for key in ('title', 'about', 'icon')}, 'url': reverse('admin:blog_sitecontent_edit', args=(name,)),
             'row': rows[name] if name in rows and rows[name].changes else None}
            for name in names
        ]
        if part == 'common' and request.user.has_perm('blog.view_headerlogo'):
            cards.append({'title': 'Празнични логота', 'about': 'Друго лого за Коледа, 24 май или друг ден', 'icon': 'palette', 'url': reverse('admin:blog_headerlogo_changelist')})
        if part == 'google' and request.user.has_perm('blog.view_sitepage'):
            cards.append({'title': 'Заглавия и картинки', 'about': 'Избери страница. Полетата са в „В браузъра, в Google и при споделяне“', 'icon': 'share', 'url': reverse('admin:blog_sitepage_changelist')})
        request.current_app = self.admin_site.name
        return TemplateResponse(request, 'admin/site_content.html', {**self.admin_site.each_context(request), 'title': title, 'content_title': title, 'about': about, 'cards': cards})

    def sitemap_view(self, request):
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        return sitemap_view(self, request)

    def letters_view(self, request):
        """The letters next to their form (static/admin/js/letters_preview.js). POST: with the words that are not kept yet."""
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        words = site_content.load('mail')
        if request.method == 'POST':
            words.update({key: value for key, value in _body(request).items() if key in words and isinstance(value, str)})
            return JsonResponse({'letters': letters.examples(words)})
        name, address = mailing.sender_of(mailing.current())
        return TemplateResponse(request, 'admin/letters_preview.html', {'letters': letters.examples(words), 'sender': f'{name} <{address}>'})

    @staticmethod
    def _page_with(request, name):
        """The form of the page to which these texts belong. The contacts stand at the bottom of every page, too."""
        address = next((address for address, own in TEXT_OF.items() if own == name and name != 'contact'), None)
        may = request.user.has_perm('blog.view_sitepage') or request.user.has_perm('blog.change_sitepage')
        return reverse('admin:blog_sitepage_built_in', args=(site_pages.built_in_slug(address),)) if address and may else ''

    def edit_view(self, request, name):
        if name not in site_content.DOCUMENTS:
            raise Http404
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        if request.method != 'POST':
            if name in ('pages', 'off') and request.user.has_perm('blog.view_sitepage'):
                return redirect('admin:blog_sitepage_changelist')
            if page := self._page_with(request, name):
                return redirect(page)
        if site_content.DOCUMENTS[name].get('own_screen'):
            raise Http404
        document, row = site_content.DOCUMENTS[name], SiteContent.objects.select_related('updated_by').filter(pk=name).first()
        if request.method == 'POST':
            return self._save(request, name, row)
        opened, parts = old_texts.before(f'content:{name}', request.GET.get('before'))
        if document.get('pages'):
            groups = [
                {'title': page['name'], 'about': address, 'path': address, 'fields': site_content.page_fields(address), 'page': address, 'closed': True}
                for address, page in site_content.load(name).items()
            ]
        else:
            groups = [{'title': title, 'about': about, 'fields': fields} for title, about, fields in document['groups']]
        part = next((part for part, (_, _, names) in site_content.PARTS.items() if name in names), None)
        return self.editor(request, title=document['title'], about=document['about'], when=document.get('when'), beside=document.get('beside'), up=part and reverse(f'admin:blog_sitecontent_{part}'), target=f'content:{name}', opened=opened, config={
            'kind': 'content', 'name': name, 'groups': groups, 'data': {key.removeprefix(f'{name}.'): value for key, value in parts.items()}, 'defaults': site_content.DEFAULTS[name],
            'version': row.updated_at.isoformat() if row else '', 'page': document['page'], 'can_change': self.has_change_permission(request),
            'hidden': site_content.hidden_links() if name == 'menus' else [], 'place_url': reverse('admin:blog_sitepage_place'),
        })

    def _save(self, request, name, row):
        if not self.has_change_permission(request):
            raise PermissionDenied
        body = _body(request)
        data, errors = site_content.clean_document(name, body.get('data'))
        if errors:
            return _refuse(errors)
        if warning := self._who_saved(row, body.get('version')):
            return _refuse({'': warning}, version=row.updated_at.isoformat())
        self.keep(request, name, data)
        row = SiteContent.objects.get(pk=name)
        return JsonResponse({
            'data': data, 'version': row.updated_at.isoformat(), 'message': site_content.DOCUMENTS[name].get('saved', 'Запазено. Вече е на сайта.'), 'old': self._old(f'content:{name}'),
        })

    def keep(self, request, name, data):
        """Keeps a checked document and writes in the journal what was changed."""
        before = site_content.load(name)
        if site_content.save(name, data, request.user):
            fields = {} if site_content.DOCUMENTS[name].get('pages') else site_content.fields_of(name)
            changed = [fields[key]['label'] if key in fields else str(key) for key in data if data[key] != before.get(key)]
            self.log_change(request, SiteContent.objects.get(pk=name), f'Променени: {", ".join(changed)}.'[:900])


@admin.register(SitePage)
class SitePageAdmin(PreviewLinkMixin, EditorMixin, ModelAdmin):
    whole_page = True
    search_fields = ('title', 'slug', 'text')
    ordering = ('-updated_at',)

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path('place/', view(require_POST(self.place_view)), name='blog_sitepage_place'),
            path('site/<slug:name>/', view(self.built_in_view), name='blog_sitepage_built_in'),
            path('<int:pk>/copy/', view(require_POST(self.copy_view)), name='blog_sitepage_copy'),
        ] + super().get_urls()

    def place_view(self, request):
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        try:
            return JsonResponse(find_place(_body(request).get('address', '')))
        except PlaceNotFound as exc:
            return JsonResponse({'error': exc.words}, status=400)

    def copy_view(self, request, pk):
        page = get_object_or_404(self.get_queryset(request), pk=pk)
        if not self.has_add_permission(request) or not self.has_view_permission(request, page):
            raise PermissionDenied
        copy = site_pages.copy_page(page, request.user)
        self.log_addition(request, copy, f'Копие на „{page.title}“.')
        messages.success(request, f'Това е копие на „{page.title}“. Чернова е: смени каквото трябва и я пусни.')
        return redirect('admin:blog_sitepage_change', copy.pk)

    @staticmethod
    def _state(page):
        from .admin import status_badge

        name, tone, when = {
            'live': ('На сайта', 'ok', page.visible_until and f' до {timezone.localtime(page.visible_until):%d.%m.%Y}'), 'draft': ('Чернова', 'muted', ''),
            'later': ('Насрочена', 'info', page.visible_from and f' за {timezone.localtime(page.visible_from):%d.%m.%Y %H:%M}'),
            'over': ('Скрита', 'muted', page.visible_until and f' от {timezone.localtime(page.visible_until):%d.%m.%Y}'),
        }[page.stage]
        return status_badge(format_html('{}<span class="pl-when">{}</span>', name, when or ''), tone)

    def get_queryset(self, request):
        return super().get_queryset(request).made().select_related('updated_by')

    def changelist_view(self, request, extra_context=None):
        """All pages in one list: the ones made by the team and the ones that the site has anyway."""
        from .admin import status_badge

        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        off, rules = page_state.off_pages(), site_content.load('sitemap')
        own = [
            {'url': reverse('admin:blog_sitepage_change', args=(page.pk,)), 'path': page.path, 'icon': 'draft', 'name': page.title, 'own': True, 'state': self._state(page), 'is_on': page.stage == 'live',
             'hidden': page.stage == 'live' and (not rules['own'] or page.pk in rules['hidden_own']), 'when': page.updated_at, 'who': page.updated_by}
            for page in self.get_queryset(request)
        ]
        around = {page.built_in: page for page in SitePage.objects.exclude(built_in='').select_related('updated_by')}
        texts = {row.name: row for row in SiteContent.objects.select_related('updated_by') if row.changes}
        built_in = []
        for address, page in site_content.load('pages').items():
            if address in NOT_IN_PAGES:
                continue
            last = max(filter(None, (around.get(address), texts.get(TEXT_OF.get(address)))), key=lambda row: row.updated_at, default=None)
            built_in.append({
                'url': reverse('admin:blog_sitepage_built_in', args=(site_pages.built_in_slug(address),)), 'path': address, 'icon': PAGE_ICONS.get(address, 'web'), 'name': page['name'],
                'state': status_badge('Спряна', 'muted') if address in off else status_badge('На сайта', 'ok'), 'is_on': address not in off, 'hidden': address in rules['hidden'] and address not in off,
                'changed': bool(last) or address in (texts['pages'].changes if 'pages' in texts else {}), 'when': last and last.updated_at, 'who': last and last.updated_by,
            })
        request.current_app = self.admin_site.name
        return TemplateResponse(request, 'admin/site_pages.html', {
            **self.admin_site.each_context(request), 'title': 'Страници', 'content_title': 'Страници', 'opts': self.opts, 'may_add': self.has_add_permission(request),
            'pages': [*built_in[:1], *own, *built_in[1:]],
        })

    # ---------- The pages that the site has anyway: „Новини“, „Контакти“ ----------

    def _built_in_address(self, name):
        return next((address for address in site_content.DEFAULTS['pages'] if site_pages.built_in_slug(address) == name), None)

    def built_in_view(self, request, name):
        address = self._built_in_address(name)
        if address is None:
            raise Http404
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        row, texts_row = SitePage.objects.select_related('updated_by').filter(built_in=address).first(), SiteContent.objects.filter(pk='pages').select_related('updated_by').first()
        if request.method == 'POST':
            return self._save_built_in(request, address, row, texts_row)
        pages = site_content.load('pages')
        opened, parts = old_texts.before(f'site:{address}', request.GET.get('before'))
        shown = {name: {key: parts[f'{name}.{key}'] for key in texts} for name, texts in (('pages', pages[address]), *((name, site_content.load(name)) for name in self._own_texts(address)))}
        blocks, names, on = parts['blocks'], self._own_texts(address), address not in page_state.off_pages()
        media = [(('v' if block['type'] == 'video' else 'm'), item['id']) for block in blocks for item in block.get('items', ())]
        return self.editor(request, title=pages[address]['name'], opts=self.opts, up=reverse('admin:blog_sitecontent_special') if address in NOT_IN_PAGES else None, target=f'site:{address}', opened=opened, config={
            'kind': 'page', 'built_in': address, 'fields': site_content.page_fields(address), 'dates': [], 'data': {**shown['pages'], 'blocks': blocks},
            'defaults': site_content.DEFAULTS['pages'][address], 'pages': pages, 'blocks': site_pages.AROUND, 'most_blocks': site_pages.MOST_BLOCKS,
            'with_blocks': address not in site_pages.WITHOUT_BLOCKS, 'media': {item['key']: item for item in describe(media, request.user)}, 'more': self._more(request, address),
            'documents': [
                {'name': name, 'groups': [{'title': title, 'about': about, 'fields': fields} for title, about, fields in site_content.DOCUMENTS[name]['groups']],
                 'data': shown[name], 'defaults': site_content.DEFAULTS[name]}
                for name in names
            ],
            'switch': {'on': on, 'may': self._may_switch(request, address)} if page_state.can_be_off(address) else None,
            'version': self._built_in_version(address), 'page': address if address != '/profile' else '/', 'can_change': self._may_change_built_in(request),
            'was_published': True, 'live': True, 'status': 'Всичко е запазено.', 'place_url': reverse('admin:blog_sitepage_place'),
            'answers_url': f"{reverse('admin:blog_formanswer_changelist')}?page={row.pk}" if row and request.user.has_perm('blog.view_formanswer') and row.form_answers.exists() else '',
        })

    def _may_change_built_in(self, request):
        return self.has_change_permission(request) and request.user.has_perm('blog.change_sitecontent')

    def _may_switch(self, request, address):
        return self._may_change_built_in(request) and (address not in page_state.SETTING_OF or request.user.has_perm('blog.change_sitesettings'))

    @staticmethod
    def _own_texts(address):
        """The document whose texts are only on this page: the questions of „Често задавани въпроси“."""
        return [TEXT_OF[address]] if address in TEXT_OF else []

    def _built_in_version(self, address):
        """What stands now. The titles of all pages are kept together, so their time says nothing about one page."""
        now = [site_content.load('pages')[address], site_pages.around(address), [site_content.load(name) for name in self._own_texts(address)], address in page_state.off_pages()]
        return hashlib.sha256(json.dumps(now, sort_keys=True).encode()).hexdigest()[:16]

    def _more(self, request, address):
        """What else stands on this page and where it is changed."""
        found = []
        if request.user.has_perm('blog.change_sitecontent'):
            found += [
                {'title': site_content.DOCUMENTS[name]['title'], 'about': site_content.DOCUMENTS[name]['about'], 'icon': site_content.DOCUMENTS[name]['icon'], 'url': reverse('admin:blog_sitecontent_edit', args=(name,))}
                for name in TEXTS_ON.get(address, ()) if name not in self._own_texts(address)
            ]
        if address in MANAGED:
            title, app_label, model_name = MANAGED[address]
            model_admin = self.admin_site._registry.get(apps.get_model(app_label, model_name))
            if model_admin and model_admin.has_view_or_change_permission(request):
                found.append({'title': title, 'about': 'В отделен списък', 'icon': 'list_alt', 'url': reverse(f'admin:{app_label}_{model_name}_changelist')})
        return found

    def _save_built_in(self, request, address, row, texts_row):
        if not self._may_change_built_in(request):
            raise PermissionDenied
        body = _body(request)
        data = body.get('data') if isinstance(body.get('data'), dict) else {}
        pages, errors = site_content.clean_document('pages', {**site_content.load('pages'), address: data})
        errors = {key.removeprefix(f'{address}.'): message for key, message in errors.items()}
        blocks = before = site_pages.around(address)
        if address not in site_pages.WITHOUT_BLOCKS:
            blocks, wrong = site_pages.clean_around(data.get('blocks'))
            errors.update(wrong)
        own, sent = {}, data.get('docs') if isinstance(data.get('docs'), dict) else {}
        for name in self._own_texts(address):
            if name in sent:
                own[name], wrong = site_content.clean_document(name, sent[name])
                errors.update({f'docs.{name}.{key}' if key else '': message for key, message in wrong.items()})
        if errors:
            return _refuse(errors)
        now = self._built_in_version(address)
        if body.get('version') != now:
            last = max(filter(None, (row, texts_row, *SiteContent.objects.filter(pk__in=self._own_texts(address)).select_related('updated_by'))), key=lambda found: found.updated_at, default=None)
            return _refuse({'': self._who_saved(last, 'друга') or 'Страницата е променена междувременно. Натисни „Запази“ още веднъж, ако искаш твоята да остане.'}, version=now)
        texts_admin = admin.site._registry[SiteContent]
        on = bool(data.get('published', True)) if page_state.can_be_off(address) and 'published' in data else None
        if on is not None and on != (address not in page_state.off_pages()):
            if not self._may_switch(request, address):
                raise PermissionDenied
            page_state.switch_page(address, on, request.user)
            texts_admin.log_change(request, SiteContent.objects.get_or_create(pk='off')[0], f'{"Пусната" if on else "Спряна"} страница: {pages[address]["name"]}.')
        for own_name, texts in own.items():
            texts_admin.keep(request, own_name, texts)
        name = pages[address]['name']
        texts, around = site_content.save('pages', pages, request.user), site_pages.keep_around(address, name, blocks, request.user)
        if around:
            page = SitePage.objects.get(built_in=address)
            self.log_change(request, page, 'Променени блокове.')
        if texts:
            texts_admin.log_change(request, SiteContent.objects.get(pk='pages'), f'Променена страница: {name}.')
        is_off = address in page_state.off_pages()
        return JsonResponse({
            'data': {**pages[address], 'blocks': blocks}, 'version': self._built_in_version(address), 'title': name, 'path': address, 'published': not is_off, 'live': not is_off,
            'url': '', 'message': 'Запазено. Страницата е спряна и посетителите не я виждат.' if is_off else 'Запазено. Вече е на сайта.', 'old': self._old(f'site:{address}'),
        })

    def add_view(self, request, form_url='', extra_context=None):
        if not self.has_add_permission(request):
            raise PermissionDenied
        if request.method == 'POST':
            return self._save(request, None)
        chosen = request.GET.get('from')
        if chosen is None:
            request.current_app = self.admin_site.name
            return TemplateResponse(request, 'admin/site_new_page.html', {
                **self.admin_site.each_context(request), 'title': 'Нова страница', 'content_title': 'Нова страница', 'opts': self.opts, 'templates': TEMPLATES,
                'pages': self.get_queryset(request)[:30],
            })
        return self._form(request, None, page_from(chosen))

    def change_view(self, request, object_id, form_url='', extra_context=None):
        page = self.get_queryset(request).filter(pk=object_id if str(object_id).isdigit() else 0).first()
        if page is None and (around := SitePage.objects.exclude(built_in='').filter(pk=object_id if str(object_id).isdigit() else 0).first()):
            return redirect('admin:blog_sitepage_built_in', around.slug)
        if page is None:
            return self._get_obj_does_not_exist_redirect(request, self.opts, object_id)
        if not self.has_view_or_change_permission(request, page):
            raise PermissionDenied
        return self._save(request, page) if request.method == 'POST' else self._form(request, page)

    @staticmethod
    def _status(page):
        """The line next to „Запази“."""
        if page is None:
            return 'Още не е запазена.'
        date = lambda moment: f'{timezone.localtime(moment):%d.%m.%Y %H:%M}'  # noqa: E731
        return {
            'draft': 'Чернова: на сайта не се вижда.', 'later': f'Насрочена: излиза на {date(page.visible_from)}.' if page.visible_from else '',
            'live': f'На сайта е до {date(page.visible_until)}.' if page.visible_until else 'На сайта е.',
            'over': f'Скрита е от {date(page.visible_until)}. Смени деня, за да се види пак.' if page.visible_until else '',
        }[page.stage]

    def _form(self, request, page, start=None):
        data = site_pages.as_data(page) if page else start or {
            **{key: '' for key in (*site_pages.FIELDS, *site_pages.DATES)}, 'slug': '', 'art': 'document', 'blocks': [{'type': 'text', 'text': ''}], 'published': False,
        }
        opened, parts = old_texts.before(f'page:{page.pk}', request.GET.get('before')) if page else (None, {})
        data.update(parts)
        media = [(('v' if block['type'] == 'video' else 'm'), row['id']) for block in data['blocks'] for row in block.get('items', ())]
        menus = site_content.load('menus')
        return self.editor(request, title=page.title if page else 'Нова страница', original=page, opts=self.opts, add=page is None, target=page and f'page:{page.pk}', opened=opened, config={
            'kind': 'page', 'fields': {**site_pages.FIELDS, **site_pages.DATES}, 'dates': list(site_pages.DATES), 'blocks': site_pages.BLOCKS, 'most_blocks': site_pages.MOST_BLOCKS, 'data': data,
            'media': {item['key']: item for item in describe(media, request.user)}, 'version': page.updated_at.isoformat() if page else '',
            'page': '/preview/draft', 'can_change': self.has_change_permission(request, page) if page else True, 'was_published': bool(page and page.published),
            'in_menu': bool(page) and page.path in {row['link'] for rows in menus.values() for row in rows}, 'menus_url': reverse('admin:blog_sitecontent_edit', args=('menus',)),
            'link_url': reverse('admin:blog_sitepage_preview_link', args=(page.pk,)) if page else '',
            'delete_url': reverse('admin:blog_sitepage_delete', args=(page.pk,)) if page and self.has_delete_permission(request, page) else '',
            'may_see_menus': request.user.has_perm('blog.change_sitecontent'), 'status': self._status(page), 'live': bool(page and page.stage == 'live'),
            'place_url': reverse('admin:blog_sitepage_place'), 'copy_url': reverse('admin:blog_sitepage_copy', args=(page.pk,)) if page and self.has_add_permission(request) else '',
            'answers_url': f"{reverse('admin:blog_formanswer_changelist')}?page={page.pk}" if page and request.user.has_perm('blog.view_formanswer') and page.form_answers.exists() else '',
        })

    def _save(self, request, page):
        if page is not None and not self.has_change_permission(request, page):
            raise PermissionDenied
        body = _body(request)
        data, errors = site_pages.clean_page(body.get('data'), page)
        if errors:
            return _refuse(errors)
        if warning := self._who_saved(page, body.get('version')):
            return _refuse({'': warning}, version=page.updated_at.isoformat())
        is_new, was_published = page is None, bool(page and page.published)
        page = site_pages.keep(page or SitePage(), data, request.user)
        if is_new:
            self.log_addition(request, page, 'Направена страница.')
        else:
            self.log_change(request, page, 'Променена страница.' if was_published == page.published else 'Пусната на сайта.' if page.published else 'Скрита от сайта.')
        return JsonResponse({
            'data': site_pages.as_data(page), 'version': page.updated_at.isoformat(), 'title': page.title, 'path': page.path, 'published': page.published, 'live': page.stage == 'live',
            'url': reverse('admin:blog_sitepage_change', args=(page.pk,)) if is_new else '',
            'message': f'Запазено. {self._status(page)}', 'old': self._old(f'page:{page.pk}'),
        })


@admin.register(FormAnswer)
class FormAnswerAdmin(ModelAdmin):
    """What people have sent through the forms: one table for each form."""

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path('table.csv', view(self.csv_view), name='blog_formanswer_csv'),
            path('remove/', view(require_POST(self.remove_view)), name='blog_formanswer_remove'),
        ] + super().get_urls()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def change_view(self, request, object_id, form_url='', extra_context=None):
        answer = get_object_or_404(FormAnswer, pk=object_id if str(object_id).isdigit() else 0)
        return redirect(f"{reverse('admin:blog_formanswer_changelist')}?page={answer.page_id}&form={answer.form}")

    @staticmethod
    def _forms():
        """Every form that stands in a page or has answers: the newest answers first."""
        found = {}
        for page in SitePage.objects.all():
            for block in page.blocks:
                if block['type'] == 'form':
                    found[page.pk, block['key']] = {'page': page, 'form': block['key'], 'title': block['title'], 'count': 0, 'new': 0, 'last': None, 'in_page': True}
        rows = FormAnswer.objects.order_by().values('page', 'form').annotate(count=Count('pk'), new=Count('pk', filter=Q(seen=False)), last=Max('created_at'), title=Max('title'))
        pages = SitePage.objects.in_bulk({row['page'] for row in rows})
        for row in rows:
            old = {'page': pages[row['page']], 'form': row['form'], 'title': row['title'], 'in_page': False}
            found[row['page'], row['form']] = {**found.get((row['page'], row['form']), old), **{key: row[key] for key in ('count', 'new', 'last')}}
        return sorted(found.values(), key=lambda form: (form['last'] is not None, form['last'] or form['page'].updated_at), reverse=True)

    @staticmethod
    def _table(answers):
        """The questions of all answers in the order in which they stood, and a row for each answer."""
        questions = []
        for answer in answers:
            for row in answer.answers:
                if row['question'] not in questions:
                    questions.append(row['question'])
        rows = []
        for answer in answers:
            given = {row['question']: ', '.join(row['answer']) if isinstance(row['answer'], list) else row['answer'] for row in answer.answers}
            rows.append({'answer': answer, 'cells': [given.get(question, '') for question in questions]})
        return questions, rows

    def _chosen(self, request, data):
        page, form = data.get('page', ''), data.get('form', '')
        forms = self._forms()
        wanted = [row for row in forms if str(row['page'].pk) == page and (not form or row['form'] == form)]
        return forms, wanted[0] if wanted else None

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_permission(request):
            raise PermissionDenied
        forms, chosen = self._chosen(request, request.GET)
        context = {'forms': forms, 'chosen': chosen}
        if chosen:
            answers = list(FormAnswer.objects.filter(page=chosen['page'], form=chosen['form']).select_related('user__userprofile'))
            context['questions'], context['rows'] = self._table(answers)
            context['new'] = {answer.pk for answer in answers if not answer.seen}
            if context['new']:
                FormAnswer.objects.filter(pk__in=context['new']).update(seen=True)
                cache.delete('admin-badge:form-answers')
        request.current_app = self.admin_site.name
        title = chosen['title'] if chosen else 'Отговори от форми'
        return TemplateResponse(request, 'admin/form_answers.html', {
            **self.admin_site.each_context(request), 'title': title, 'content_title': title, 'can_delete': self.has_delete_permission(request), **context,
        })

    def csv_view(self, request):
        """A table for Excel."""
        if not self.has_view_permission(request):
            raise PermissionDenied
        _, chosen = self._chosen(request, request.GET)
        if not chosen:
            raise Http404
        questions, rows = self._table(FormAnswer.objects.filter(page=chosen['page'], form=chosen['form']).order_by('created_at', 'pk'))
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="{chosen["page"].slug}-{timezone.localdate():%Y-%m-%d}.csv"'
        response['Cache-Control'] = 'no-store'
        response.write('\ufeff')  # Excel reads Bulgarian letters only with this sign in front
        table = csv.writer(response, delimiter=';')
        # A cell that begins with one of these signs would be run by Excel as a formula.
        safe = lambda text: f"'{text}" if text[:1] in '=+-@\t\r' and text[:1] else text  # noqa: E731
        table.writerow(['Изпратен на', *map(safe, questions)])
        for row in rows:
            table.writerow([f'{timezone.localtime(row["answer"].created_at):%d.%m.%Y %H:%M}', *map(safe, row['cells'])])
        self.log_change(request, chosen['page'], f'Свалени отговори от „{chosen["title"]}“.')
        return response

    def remove_view(self, request):
        """One answer, or all of a form."""
        if not self.has_delete_permission(request):
            raise PermissionDenied
        _, chosen = self._chosen(request, request.POST)
        if not chosen:
            raise Http404
        rows = FormAnswer.objects.filter(page=chosen['page'], form=chosen['form'])
        if request.POST.get('answer', '').isdigit():
            rows = rows.filter(pk=request.POST['answer'])
        elif request.POST.get('all') != 'yes':
            raise Http404
        count, _ = rows.delete()
        cache.delete('admin-badge:form-answers')
        self.log_change(request, chosen['page'], f'Изтрити отговори от „{chosen["title"]}“: {count}.')
        messages.success(request, 'Отговорът е изтрит.' if count == 1 else f'Изтрити отговори: {count}.')
        return redirect(f"{reverse('admin:blog_formanswer_changelist')}?page={chosen['page'].pk}&form={chosen['form']}" if request.POST.get('answer') else 'admin:blog_formanswer_changelist')
