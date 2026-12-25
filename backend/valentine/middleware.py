"""The valentines are plain Django pages, so the switch for maintenance has to be checked here for them too."""

from django.shortcuts import render

from blog import site_content
from blog.models import SiteSettings


class MaintenanceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            request.path.startswith('/valentines/')
            and not request.user.is_staff
            and SiteSettings.objects.filter(pk=1, maintenance_mode=True).exists()
        ):
            response = render(request, 'valentine/closed.html', {'closed': site_content.load('closed')}, status=503)
            response['Retry-After'] = '600'
            response['Cache-Control'] = 'no-store'
            return response
        return self.get_response(request)
