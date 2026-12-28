#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys


def write_bulgarian():
    """On Windows what goes to a file, not to the screen, cannot hold Bulgarian letters by itself."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')


def main():
    """Run administrative tasks."""
    write_bulgarian()
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cms.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
