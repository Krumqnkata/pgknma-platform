"""
WSGI config for cms project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.0/howto/deployment/wsgi/
"""

import os

from django.conf import settings
from django.core.wsgi import get_wsgi_application
from waitress.adjustments import Adjustments

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cms.settings')

application = get_wsgi_application()

# waitress-serve loads this file before it starts, so what is not said in the command of the service comes from here.
# Its own value is 4: four slow answers stopped the whole site.
Adjustments.threads = settings.SERVER_THREADS
