"""Per-client request limits for the single API process.

State is in memory: it resets on restart and would need a shared store if the
API ever ran more than one process. This bounds one abusive client; it is not
protection against a distributed flood.
"""
from collections import OrderedDict
import ipaddress
import math
import threading
import time

from starlette.responses import JSONResponse

# (burst, refill per second). Generous because mobile carriers put many
# readers behind one address. The feed is far costlier than other reads.
LIMITS = {'feed': (60, 1.0), 'write': (60, 2.0), 'read': (120, 5.0), 'static': (300, 10.0)}
MAX_TRACKED = 20_000
# Only the reverse proxy on an internal network may report a visitor's address.
PROXY_NETWORKS = tuple(ipaddress.ip_network(value) for value in
                       ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '127.0.0.0/8', 'fc00::/7', '::1/128'))


def request_group(method: str, path: str) -> str:
    if not path.startswith(('/v1/', '/admin/')):
        return 'static'
    if method not in ('GET', 'HEAD', 'OPTIONS'):
        return 'write'
    return 'feed' if path.rstrip('/') == '/v1/feed' else 'read'


def client_key(scope) -> str | None:
    """Return the client address, or None for the container's own health check.

    Caddy replaces X-Forwarded-For with the address it saw. Only the last entry
    is used, and only from an internal peer, so a caller cannot choose its key.
    """
    peer = (scope.get('client') or ('unknown',))[0]
    forwarded = [value for name, value in scope.get('headers', []) if name == b'x-forwarded-for']
    try:
        address = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    if forwarded and any(address in network for network in PROXY_NETWORKS):
        try:
            address = ipaddress.ip_address(forwarded[-1].decode('latin-1').rsplit(',', 1)[-1].strip())
        except ValueError:
            pass
    elif address.is_loopback:
        return None
    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        # One subscriber normally controls a whole /64.
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


class RateLimitMiddleware:
    def __init__(self, app, *, limits=None, clock=time.monotonic, max_tracked: int = MAX_TRACKED):
        self.app = app
        self.limits = limits or LIMITS
        self.clock = clock
        self.max_tracked = max_tracked
        self.buckets = OrderedDict()
        self.lock = threading.Lock()

    def wait_seconds(self, key: str, group: str) -> float:
        """Take one token; return 0 when allowed, else seconds until the next."""
        burst, rate = self.limits[group]
        stamp = self.clock()
        with self.lock:
            tokens, updated = self.buckets.pop((key, group), (burst, stamp))
            tokens = min(burst, tokens + (stamp - updated) * rate)
            allowed = tokens >= 1
            self.buckets[(key, group)] = (tokens - 1 if allowed else tokens, stamp)
            while len(self.buckets) > self.max_tracked:
                self.buckets.popitem(last=False)
        return 0 if allowed else (1 - tokens) / rate

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'http':
            key = client_key(scope)
            if key is not None:
                wait = self.wait_seconds(key, request_group(scope['method'], scope['path']))
                if wait:
                    response = JSONResponse({'detail': 'Too many requests. Please wait a moment and try again.'},
                                            status_code=429, headers={'Retry-After': str(math.ceil(wait)),
                                                                      'Cache-Control': 'no-store'})
                    await response(scope, receive, send)
                    return
        await self.app(scope, receive, send)
