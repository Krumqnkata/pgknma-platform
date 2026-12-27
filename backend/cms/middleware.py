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


class AdminAddressesMiddleware:
    """Asks Cloudflare to leave the e-mail addresses in the admin as they are.

    Cloudflare writes „[email protected]“ over every address and its script puts the real one back when a page
    opens. The lists of the admin renew themselves afterwards, and then nobody puts it back.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith('/admin/') and not response.streaming and response.get('Content-Type', '').startswith('text/html'):
            before, body, rest = response.content.partition(b'<body')
            inside, end, after = rest.rpartition(b'</body>')
            if body and end:
                response.content = b''.join((before, b'<!--email_off-->', body, inside, b'<!--/email_off-->', end, after))
        return response
