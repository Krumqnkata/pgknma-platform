from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import SimpleTestCase

from blog.management.commands.describe_api import SCHEMA, TYPES, type_of
from cms.described_answers import differences, undescribed

_COMMENT = {'type': 'object', 'required': ['id', 'text'], 'properties': {
    'id': {'type': 'integer'}, 'text': {'type': 'string', 'nullable': True}, 'kind': {'type': 'string', 'enum': ['a', 'b']},
}}


class WrittenFilesTests(SimpleTestCase):
    def test_the_description_and_the_types_of_the_site_are_as_the_code_is_now(self):
        with TemporaryDirectory() as folder:
            call_command('describe_api', folder=Path(folder), stdout=StringIO())
            for file in (SCHEMA, TYPES):
                if not file.exists():  # on the server there is no frontend/src
                    continue
                self.assertTrue(
                    (Path(folder) / file.name).read_text(encoding='utf-8') == file.read_text(encoding='utf-8'),
                    f'{file.name} is old. Run: python manage.py describe_api',
                )


class DifferencesTests(SimpleTestCase):
    """The tests compare every answer of the API (cms/test_runner.py). Here: that it notices."""

    def test_an_answer_as_it_is_described(self):
        self.assertEqual(list(differences([{'id': 1, 'text': None, 'kind': 'a'}, {'id': 2, 'text': 'x'}], {'type': 'array', 'items': _COMMENT})), [])

    def test_what_is_not_as_described(self):
        for answer, found in (
            ({'id': 1}, 'answer.text is missing'),
            ({'id': None, 'text': 'x'}, 'answer.id is null, not integer'),
            ({'id': True, 'text': 'x'}, 'answer.id is true, not integer'),
            ({'id': 1, 'text': 'x', 'more': 2}, 'answer.more is not described'),
            ({'id': 1, 'text': 'x', 'kind': 'c'}, "answer.kind is 'c', not one of ['a', 'b']"),
            ([], 'answer is [], not object'),
        ):
            with self.subTest(found=found):
                self.assertEqual(list(differences(answer, _COMMENT)), [found])

    def test_an_address_or_an_answer_that_nobody_has_described(self):
        self.assertEqual(undescribed('GET', '/api/nowhere/', 200, {}), ['GET /api/nowhere/ is not in schema.yml'])
        self.assertIn('the answer 201 is not in schema.yml', undescribed('GET', '/api/program/', 201, {})[0])


class TypesTests(SimpleTestCase):
    def test_what_a_shape_is_in_typescript(self):
        for shape, written in (
            ({'type': 'integer', 'nullable': True}, 'number | null'),
            ({'type': 'array', 'items': {'type': 'string', 'enum': ['a', 'b']}}, '("a" | "b")[]'),
            ({'allOf': [{'$ref': '#/components/schemas/Event'}], 'nullable': True}, 'Event | null'),
            ({'oneOf': [{'$ref': '#/components/schemas/SiteRole'}, {'$ref': '#/components/schemas/NullEnum'}]}, 'SiteRole | null'),
            ({'type': 'object', 'additionalProperties': {}}, 'Record<string, unknown>'),
            (_COMMENT, '{\n  id: number;\n  text: string | null;\n  kind?: "a" | "b";\n}'),
            ({}, 'unknown'),
        ):
            with self.subTest(shape=shape):
                self.assertEqual(type_of(shape), written)
