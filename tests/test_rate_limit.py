import asyncio

from backend.rate_limit import LIMITS, RateLimitMiddleware, client_key, request_group


def scope(path='/v1/catalog', method='GET', peer='172.18.0.9', forwarded=None):
    headers = [(b'x-forwarded-for', value.encode()) for value in ([forwarded] if isinstance(forwarded, str) else forwarded or [])]
    return {'type': 'http', 'method': method, 'path': path, 'headers': headers, 'client': (peer, 1234)}


def harness(**options):
    clock = [0.0]

    async def app(scope, receive, send):
        await send({'type': 'http.response.start', 'status': 200, 'headers': []})

    limiter = RateLimitMiddleware(app, clock=lambda: clock[0], **options)

    def call(**request):
        sent = []

        async def send(message):
            sent.append(message)
        asyncio.run(limiter(scope(**request), None, send))
        return sent[0]['status'], dict(sent[0]['headers'])
    return limiter, clock, call


def test_client_is_limited_then_recovers_without_affecting_others():
    _, clock, call = harness(limits={**LIMITS, 'read': (3, 1.0)})
    assert [call(forwarded='203.0.113.5')[0] for _ in range(4)] == [200, 200, 200, 429]
    assert call(forwarded='203.0.113.5')[1][b'retry-after'] == b'1'
    assert call(forwarded='203.0.113.6')[0] == 200
    assert call(forwarded='203.0.113.5', path='/v1/feed')[0] == 200
    clock[0] += 1
    assert call(forwarded='203.0.113.5')[0] == 200
    assert call(forwarded='203.0.113.5')[0] == 429


def test_client_cannot_choose_its_own_address():
    assert client_key(scope(forwarded='1.1.1.1, 203.0.113.5')) == '203.0.113.5'
    assert client_key(scope(forwarded=['1.1.1.1', '203.0.113.5'])) == '203.0.113.5'
    assert client_key(scope(peer='203.0.113.5', forwarded='1.1.1.1')) == '203.0.113.5'
    assert client_key(scope(forwarded='not-an-address')) == '172.18.0.9'


def test_ipv6_subscriber_shares_one_limit_and_local_health_check_is_exempt():
    assert client_key(scope(forwarded='2001:db8:1:2::1')) == client_key(scope(forwarded='2001:db8:1:2:ffff::9'))
    assert client_key(scope(forwarded='2001:db8:1:2::1')) != client_key(scope(forwarded='2001:db8:1:3::1'))
    assert client_key(scope(forwarded='::ffff:203.0.113.5')) == '203.0.113.5'
    assert client_key(scope(path='/health', peer='127.0.0.1')) is None


def test_request_groups_and_bounded_memory():
    assert request_group('GET', '/v1/feed') == 'feed'
    assert request_group('PUT', '/v1/events/x/engagement') == 'write'
    assert request_group('GET', '/v1/alerts') == 'read'
    assert request_group('GET', '/assets/app.js') == 'static'
    limiter, _, call = harness(max_tracked=10)
    for number in range(50):
        call(forwarded=f'203.0.113.{number}')
    assert len(limiter.buckets) == 10


def test_app_returns_429_before_reading_the_request():
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app, client=('198.51.100.7', 1)) as client:
        codes = [client.put('/v1/bookmarks/x').status_code for _ in range(LIMITS['write'][0] + 5)]
        assert codes[0] == 400 and codes[-1] == 429
        assert client.get('/v1/catalog').status_code == 200
