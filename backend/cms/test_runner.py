"""No test may depend on the internet, or send something there."""

import socket
from ipaddress import ip_address
from unittest.mock import patch

from django.test.runner import DiscoverRunner


def _is_here(host):
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return host in (None, '', 'localhost', socket.gethostname())


class OfflineRunner(DiscoverRunner):
    def run_suite(self, suite, **kwargs):
        ask, connect = socket.getaddrinfo, socket.socket.connect

        def getaddrinfo(host, *args, **more):
            if not _is_here(host):
                raise socket.gaierror(f'The tests have no internet: {host}. Use a mock.')
            return ask(host, *args, **more)

        def connect_here(self, address):
            if isinstance(address, tuple) and not _is_here(address[0]):
                raise OSError(f'The tests have no internet: {address[0]}. Use a mock.')
            return connect(self, address)

        with patch('socket.getaddrinfo', getaddrinfo), patch('socket.socket.connect', connect_here):
            return super().run_suite(suite, **kwargs)
