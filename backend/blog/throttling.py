from rest_framework.permissions import SAFE_METHODS
from rest_framework.throttling import (
    AnonRateThrottle,
    ScopedRateThrottle,
    UserRateThrottle,
)

from .network import get_client_ip


class TrustedProxyAnonRateThrottle(AnonRateThrottle):
    """Visitors without a profile, by address. Opening the site has a limit of its own, big enough for a school."""

    def allow_request(self, request, view):
        # An endpoint with its own limit is counted only there.
        if getattr(view, 'throttle_scope', None):
            return True
        if request.method in SAFE_METHODS:
            self.scope = 'anon_read'
            self.rate = self.get_rate()
            self.num_requests, self.duration = self.parse_rate(self.rate)
        return super().allow_request(request, view)

    def get_ident(self, request):
        return get_client_ip(request) or 'unknown'


class TrustedProxyUserRateThrottle(UserRateThrottle):
    """Signed-in people only: DRF counts the others here as well, by address."""

    def allow_request(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return True
        return super().allow_request(request, view)

    def get_ident(self, request):
        return get_client_ip(request) or 'unknown'


class TrustedProxyScopedRateThrottle(ScopedRateThrottle):
    def get_ident(self, request):
        return get_client_ip(request) or 'unknown'
