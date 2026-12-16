"""Small in-memory sliding-window rate limiter (per client IP + bucket name).

Limitations (documented on purpose): state lives in one process and is lost on restart, so with several
workers the effective limit is multiplied by the worker count; behind a reverse proxy `request.client.host` is the
proxy address unless the proxy is configured to pass the real client address. It is a brake against trivial
brute-forcing / flooding, not a substitute for a gateway-level limiter.
"""
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from fastapi import HTTPException, Request, status

from app.core.config import settings

_hits: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)


def reset() -> None:
    """Clear all counters (used by tests)."""
    _hits.clear()


def rate_limit(bucket: str, limit: int, window_seconds: int):
    async def _dep(request: Request) -> None:
        if not settings.RATE_LIMIT_ENABLED:
            return
        ip = request.client.host if request.client else "unknown"
        key = (ip, bucket)
        now = time.monotonic()
        q = _hits[key]
        while q and now - q[0] > window_seconds:
            q.popleft()
        if len(q) >= limit:
            retry = max(1, int(window_seconds - (now - q[0])))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please slow down and try again shortly.",
                headers={"Retry-After": str(retry)},
            )
        q.append(now)

    return _dep
