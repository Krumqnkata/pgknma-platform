"""Rights as a table: what a role sees, adds, changes and deletes, in the order of the menu."""

from django import forms
from django.contrib.auth.models import Permission
from django.template.loader import render_to_string

from .admin_navigation import ADMIN_NAVIGATION, AREAS

ACTIONS = (('view', 'Вижда'), ('add', 'Добавя'), ('change', 'Променя'), ('delete', 'Изтрива'))


def _menu_places():
    """{(app, model): (area, title in the menu)}"""
    areas = {area['key']: area['title'] for area in AREAS}
    places, shortest = {}, {}
    for section in ADMIN_NAVIGATION:
        for item in section['items']:
            for permission in item['_permissions']:
                app_label, codename = permission.split('.')
                model = codename.split('_', 1)[1]
                # The main page of several: „Статистика“, not „Месечен отчет“.
                if (app_label, model) not in places or len(item['link']) < shortest[app_label, model]:
                    places[app_label, model] = (areas[section['area']], item['title'])
                    shortest[app_label, model] = len(item['link'])
    return places


def permission_table(chosen):
    """[{'title', 'rows': [{'name', 'cells', 'extra'}]}] with all permissions; `chosen` are ids as text."""
    places, areas, other = _menu_places(), {area['title']: {} for area in AREAS}, {}
    for permission in Permission.objects.select_related('content_type').order_by('content_type__app_label', 'content_type__model', 'pk'):
        kind = permission.content_type
        place = places.get((kind.app_label, kind.model))
        rows = areas[place[0]] if place else other
        model = kind.model_class()
        name = place[1] if place else str(model._meta.verbose_name_plural) if model else kind.model
        row = rows.setdefault((kind.app_label, kind.model), {'name': name, 'cells': dict.fromkeys((key for key, _ in ACTIONS)), 'extra': []})
        cell = {'id': permission.pk, 'checked': str(permission.pk) in chosen, 'label': str(permission.name)}
        action = permission.codename.split('_', 1)[0]
        if permission.codename == f'{action}_{kind.model}' and action in row['cells']:
            row['cells'][action] = cell
        else:
            row['extra'].append(cell)
    sections = [{'title': title, 'rows': list(rows.values())} for title, rows in areas.items() if rows]
    sections.append({'title': 'Служебни (рядко нужни)', 'rows': list(other.values()), 'rare': True})
    for section in sections:
        cells = [cell for row in section['rows'] for cell in [*row['cells'].values(), *row['extra']] if cell]
        section['total'], section['checked'] = len(cells), sum(cell['checked'] for cell in cells)
        for row in section['rows']:
            row['cells'] = [{**cell, 'action': title} if cell else None for (_, title), cell in zip(ACTIONS, row['cells'].values())]
    return sections


class _ProjectTemplateWidget(forms.CheckboxSelectMultiple):
    """Drawn with a template of the project; the form renderer looks only inside the apps."""

    def render(self, name, value, attrs=None, renderer=None):
        return render_to_string(self.template_name, self.get_context(name, value, attrs))


class PermissionTableWidget(_ProjectTemplateWidget):
    """All rights are in the page, also the rare ones, so saving never drops one in silence."""

    template_name = 'admin/permission_table.html'

    def get_context(self, name, value, attrs):
        chosen = {str(item) for item in (value or [])}
        return {'widget': {'name': name, 'attrs': attrs or {}}, 'sections': permission_table(chosen), 'actions': [title for _, title in ACTIONS]}


class RoleCardsWidget(_ProjectTemplateWidget):
    template_name = 'admin/role_cards.html'

    def get_context(self, name, value, attrs):
        from django.contrib.auth.models import Group

        from .admin_roles import ADMIN_ROLE_BY_NAME

        chosen = {str(item) for item in (value or [])}
        return {'widget': {'name': name, 'attrs': attrs or {}}, 'roles': [
            {
                'id': group.pk, 'name': group.name, 'checked': str(group.pk) in chosen,
                'about': ADMIN_ROLE_BY_NAME[group.name].description if group.name in ADMIN_ROLE_BY_NAME else 'Роля, направена от вас.',
            }
            for group in Group.objects.order_by('name')
        ]}
