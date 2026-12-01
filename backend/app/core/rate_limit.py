"""Small in-process sliding-window rate limiter.

Limits apply per process. With several workers or servers each process counts separately, so a
shared store (e.g. Redis) or a reverse-proxy limit is required for strict global limits in
production (documented in DEPLOYMENT_GUIDE.md). Keys never contain passwords or tokens; emails are
hashed before use.
"""
import hashlib
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_lock = threading.Lock()
_hits: dict[str, deque] = defaultdict(deque)


def _key(*parts):
    return hashlib.sha256('|'.join(str(p) for p in parts).encode()).hexdigest()


def client_ip(request: Request):
    # The connection's address. Behind a reverse proxy, run uvicorn with --proxy-headers (trusted proxy
    # only) so this is the real client rather than the proxy.
    return request.client.host if request.client else 'unknown'


def hit(bucket, identity, *, limit, window, record=True):
    """Return seconds to wait (0 when allowed). Records the hit only when allowed and `record` is true."""
    key = _key(bucket, identity)
    now = time.monotonic()
    with _lock:
        hits = _hits[key]
        while hits and hits[0] <= now - window:
            hits.popleft()
        if len(hits) >= limit:
            return max(1, int(hits[0] + window - now) + 1)
        if record:
            hits.append(now)
        return 0


def check(bucket, identity, *, limit, window):
    """Raise 429 when the bucket is full; never records."""
    wait = hit(bucket, identity, limit=limit, window=window, record=False)
    if wait:
        raise HTTPException(429, 'Too many attempts. Please wait and try again.', headers={'Retry-After': str(wait)})


def enforce(bucket, identity, *, limit, window):
    """Record a hit and raise 429 once the limit is reached."""
    wait = hit(bucket, identity, limit=limit, window=window)
    if wait:
        raise HTTPException(429, 'Too many requests. Please wait and try again.', headers={'Retry-After': str(wait)})


def clear(bucket, identity):
    with _lock:
        _hits.pop(_key(bucket, identity), None)


def reset():
    with _lock:
        _hits.clear()
