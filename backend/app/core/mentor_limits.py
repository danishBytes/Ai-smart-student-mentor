"""Bound request bodies before JSON parsing, including chunked requests.

Mentor routes keep their original 650 kB limit and message. The academic import allows 5 MB
(500 subjects + 5000 rows of each kind). Every other API route is limited to 1 MB.
"""
from starlette.responses import JSONResponse

from app.schemas.academic import MAX_IMPORT_BYTES

LIMITS = (
    ('/api/v1/mentor/', 650000, 'Mentor request body too large'),
    ('/api/v1/admin/academic/import', MAX_IMPORT_BYTES, 'Academic import body too large (maximum 5 MB)'),
    ('/api/', 1024 * 1024, 'Request body too large'),
)


def limit_for(path):
    for prefix, limit, message in LIMITS:
        if path.startswith(prefix):
            return limit, message
    return None


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        bound = limit_for(scope['path']) if scope['type'] == 'http' else None
        if bound is None or scope.get('method') in ('GET', 'HEAD', 'OPTIONS'):
            return await self.app(scope, receive, send)
        limit, detail = bound
        declared = dict(scope.get('headers') or []).get(b'content-length')
        if declared is not None and declared.isdigit() and int(declared) > limit:
            return await JSONResponse({'detail': detail}, status_code=413)(scope, receive, send)
        chunks = []
        total = 0
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            total += len(message.get('body', b''))
            if total > limit:
                return await JSONResponse({'detail': detail}, status_code=413)(scope, receive, send)
            chunks.append(message.get('body', b''))
            if not message.get('more_body', False):
                break
        delivered = False

        async def bounded_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {'type': 'http.request', 'body': b''.join(chunks), 'more_body': False}
            return await receive()
        await self.app(scope, bounded_receive, send)


# Backwards-compatible name used by earlier code and tests.
MentorBodyLimit = BodyLimit
