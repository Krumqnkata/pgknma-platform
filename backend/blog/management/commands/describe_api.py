"""python manage.py describe_api: writes schema.yml and the types of the site (frontend/src/lib/api-types.ts) from the code."""

import json
from pathlib import Path

import yaml
from django.conf import settings
from django.core.management import BaseCommand, call_command

SCHEMA = settings.BASE_DIR / 'schema.yml'
TYPES = settings.BASE_DIR.parent / 'frontend' / 'src' / 'lib' / 'api-types.ts'
_SIMPLE = {'string': 'string', 'integer': 'number', 'number': 'number', 'boolean': 'boolean'}
_EMPTY = {'NullEnum': 'null', 'BlankEnum': '""'}  # drf-spectacular's own names


def _name(shape):
    name = shape['$ref'].rsplit('/', 1)[1]
    return _EMPTY.get(name, name)


def _fields(shape, indent):
    required = shape.get('required', ())
    for name, field in shape['properties'].items():
        if about := ' '.join((field.get('description') or '').split()):
            yield f'{indent}/** {about} */'
        yield f'{indent}{name if name.isidentifier() else json.dumps(name)}{"" if name in required else "?"}: {type_of(field, indent)};'


def type_of(shape, indent=''):
    """What the shape is in TypeScript."""
    if shape.get('nullable'):
        return f'{type_of({**shape, "nullable": False}, indent)} | null'
    if '$ref' in shape:
        return _name(shape)
    if 'enum' in shape:
        return ' | '.join(json.dumps(value, ensure_ascii=False) for value in shape['enum'])
    if parts := shape.get('oneOf') or shape.get('allOf'):
        return (' | ' if 'oneOf' in shape else ' & ').join(type_of(part, indent) for part in parts)
    if shape.get('type') == 'array':
        item = type_of(shape['items'], indent)
        return f'({item})[]' if ' | ' in item or ' & ' in item else f'{item}[]'
    if shape.get('properties'):
        return '\n'.join(('{', *_fields(shape, indent + '  '), indent + '}'))
    if shape.get('type') == 'object':
        return f'Record<string, {type_of(shape.get("additionalProperties") or {}, indent)}>'
    return _SIMPLE.get(shape.get('type'), 'unknown')


def types_of(schema):
    written = ['// Made by `python manage.py describe_api` in backend/ from the views themselves. Not by hand: a test compares it.']
    for name, shape in schema['components']['schemas'].items():
        if name not in _EMPTY:
            written.append(f'export interface {name} {type_of(shape)}' if shape.get('properties') else f'export type {name} = {type_of(shape)};')
    return '\n\n'.join(written) + '\n'


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument('--folder', type=Path, help='Another place for both files (the test uses it).')

    def handle(self, *args, folder=None, **options):
        schema, types = (folder / SCHEMA.name, folder / TYPES.name) if folder else (SCHEMA, TYPES)
        call_command('spectacular', '--validate', '--fail-on-warn', file=str(schema))
        types.write_text(types_of(yaml.safe_load(schema.read_text(encoding='utf-8'))), encoding='utf-8', newline='\n')
        self.stdout.write(f'{schema}\n{types}')
