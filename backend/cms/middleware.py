from django.conf import settings
from django.template.loader import render_to_string


class AdminDroppedFilesMiddleware:
    """Puts the protection against dropped files first on every admin page.

    It must come before all styles and scripts, and Unfold's page has no block there.
    What it does is explained in templates/admin/_dropped_files.html.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # The worker is a file of the site, so a local server does not have it.
        if (
            settings.DEBUG
            or not request.path.startswith('/admin/')
            or response.streaming
            or not response.get('Content-Type', '').startswith('text/html')
        ):
            return response
        start, head, rest = response.content.partition(b'<head>')
        if head:
            script = render_to_string('admin/_dropped_files.html', {'can_reload': request.method == 'GET'})
            response.content = start + head + script.encode() + rest
        return response
