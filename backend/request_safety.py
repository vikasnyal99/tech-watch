"""Bound public API request bodies and prevent caching guest-specific data."""
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse


class RequestSafetyMiddleware:
    def __init__(self, app, *, max_public_body: int = 65536):
        self.app = app
        self.max_public_body = max_public_body

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        path = scope.get('path', '')
        if path.startswith('/v1/') and scope.get('method') in ('POST', 'PUT', 'PATCH'):
            headers = dict(scope.get('headers', []))
            content_length = headers.get(b'content-length')
            try:
                length = int(content_length) if content_length is not None else None
                if length is not None and length < 0:
                    raise ValueError
            except ValueError:
                response = JSONResponse({'detail': 'Invalid content length'}, status_code=400)
                await response(scope, receive, send)
                return
            if length is not None and length > self.max_public_body:
                response = JSONResponse({'detail': 'Request body too large'}, status_code=413)
                await response(scope, receive, send)
                return
            messages = []
            total = 0
            while True:
                message = await receive()
                if message['type'] == 'http.disconnect':
                    return
                if message['type'] != 'http.request':
                    continue
                total += len(message.get('body', b''))
                if total > self.max_public_body:
                    response = JSONResponse({'detail': 'Request body too large'}, status_code=413)
                    await response(scope, receive, send)
                    return
                messages.append(message)
                if not message.get('more_body', False):
                    break
            original_receive = receive
            async def replay():
                if messages:
                    return messages.pop(0)
                return await original_receive()
            receive = replay
        async def secure_send(message):
            if message['type'] == 'http.response.start':
                headers = MutableHeaders(scope=message)
                headers.setdefault('X-Content-Type-Options', 'nosniff')
                headers.setdefault('X-Frame-Options', 'DENY')
                headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
                if path.startswith('/v1/'):
                    headers['Cache-Control'] = 'no-store'
                elif path in ('/', '/assets/index.html'):
                    # The HTML selects versioned JS/CSS; revalidate it on every visit
                    # so returning browsers discover a new deployment promptly.
                    headers['Cache-Control'] = 'no-cache'
            await send(message)
        await self.app(scope, receive, secure_send)
