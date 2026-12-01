"""Conservative response headers for a JSON/PDF API (pure ASGI, no buffering).

The API never serves HTML to browsers except FastAPI's interactive docs, so every other response
gets `Content-Security-Policy: default-src 'none'`. HSTS is sent only when ENABLE_HSTS=true, i.e.
when the API is served exclusively over HTTPS (normally set at the TLS-terminating proxy).
"""
import os

HEADERS = [
    (b'x-content-type-options', b'nosniff'),
    (b'x-frame-options', b'DENY'),
    (b'referrer-policy', b'no-referrer'),
    (b'permissions-policy', b'camera=(), microphone=(), geolocation=()'),
    (b'cross-origin-opener-policy', b'same-origin'),
]
API_CSP = (b'content-security-policy', b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'")
HSTS = (b'strict-transport-security', b'max-age=31536000; includeSubDomains')
DOC_PATHS = ('/docs', '/redoc', '/openapi.json')


class SecurityHeaders:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        extra = list(HEADERS)
        if not scope['path'].startswith(DOC_PATHS):
            extra.append(API_CSP)
        if os.getenv('ENABLE_HSTS', '').lower() == 'true':
            extra.append(HSTS)

        async def wrapped(message):
            if message['type'] == 'http.response.start':
                existing = {name.lower() for name, _ in message.get('headers', [])}
                message['headers'] = [*message.get('headers', []),
                                      *[(k, v) for k, v in extra if k not in existing]]
                if scope['path'].startswith('/api/') and b'cache-control' not in existing:
                    message['headers'].append((b'cache-control', b'no-store'))
            await send(message)
        await self.app(scope, receive, wrapped)
