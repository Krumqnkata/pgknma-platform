"""Every answer of the API that a test gets is compared with schema.yml, so the description stays true."""

import json
import re
from functools import cache

import yaml
from django.conf import settings

_KINDS = {'string': str, 'integer': int, 'number': (int, float), 'boolean': bool, 'array': list, 'object': dict}


@cache
def _schema():
    return yaml.load((settings.BASE_DIR / 'schema.yml').read_text(encoding='utf-8'), Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader))


@cache
def _addresses():
    """(pattern, operations); /notifications/preferences/ comes before /notifications/{id}/."""
    paths = sorted(_schema()['paths'].items(), key=lambda row: row[0].count('{'))
    return [(re.compile(re.sub(r'\\\{\w+\\\}', '[^/]+', re.escape(path))), operations) for path, operations in paths]


def differences(value, shape, where='answer'):
    """What in the value is not as the shape says."""
    if '$ref' in shape:
        shape = _schema()['components']['schemas'][shape['$ref'].rsplit('/', 1)[1]]
    if value is None and shape.get('nullable') or not shape:
        return
    for part in shape.get('allOf', ()):
        yield from differences(value, part, where)
    if 'oneOf' in shape:
        found = [list(differences(value, part, where)) for part in shape['oneOf']]
        if all(found):
            yield from min(found, key=len)
        return
    kind = shape.get('type')
    if 'enum' in shape and value not in shape['enum']:
        yield f'{where} is {value!r}, not one of {shape["enum"]}'
    elif kind and (not isinstance(value, _KINDS[kind]) or kind != 'boolean' and isinstance(value, bool)):
        yield f'{where} is {json.dumps(value, ensure_ascii=False)[:60]}, not {kind}'
    elif kind == 'array':
        for number, item in enumerate(value):
            yield from differences(item, shape['items'], f'{where}[{number}]')
    elif kind == 'object':
        properties, others = shape.get('properties', {}), shape.get('additionalProperties', 'properties' not in shape)
        for name in shape.get('required', ()):
            if name not in value:
                yield f'{where}.{name} is missing'
        for name, item in value.items():
            if name in properties:
                yield from differences(item, properties[name], f'{where}.{name}')
            elif others is False:
                yield f'{where}.{name} is not described'
            elif isinstance(others, dict):
                yield from differences(item, others, f'{where}.{name}')


def undescribed(method, path, status, answer):
    operations = next((operations for pattern, operations in _addresses() if pattern.fullmatch(path)), None)
    if operations is None or method.lower() not in operations:
        return [f'{method} {path} is not in schema.yml']
    responses = operations[method.lower()]['responses']
    if str(status) not in responses:
        return [f'the answer {status} is not in schema.yml, only {", ".join(responses)}']
    content = responses[str(status)].get('content', {}).get('application/json')
    return list(differences(answer, content['schema'])) if content else ['schema.yml says that this answer is empty']


def checked(request):
    """`Client.request` that does not let a good answer pass when it is not as described."""
    def ask(self, **environ):
        response = request(self, **environ)
        method, path = environ.get('REQUEST_METHOD', 'GET'), environ.get('PATH_INFO', '')
        if path.startswith('/api/') and method != 'OPTIONS' and response.status_code < 300 and response.get('Content-Type', '').startswith('application/json'):
            if found := undescribed(method, path, response.status_code, json.loads(response.content)):
                raise AssertionError(
                    f'{method} {path}: ' + '; '.join(found[:5])
                    + '. Repair the view or its description, then: python manage.py spectacular --file schema.yml (see blog/api_description.py)'
                )
        return response
    return ask
