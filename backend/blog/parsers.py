"""Every address of the API takes a JSON object.

A list or a bare value would reach `request.data.get(...)` in a view and end in a 500, so it is refused
here, once for all of them.
"""

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser


class ObjectJSONParser(JSONParser):
    def parse(self, stream, media_type=None, parser_context=None):
        data = super().parse(stream, media_type, parser_context)
        if not isinstance(data, dict):
            raise ParseError('Данните трябва да са обект в JSON, например {"име": "стойност"}.')
        return data
