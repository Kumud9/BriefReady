from collections import deque
import math
from threading import Lock
import time

from fastapi import Request

from app.config import get_rate_limit_settings
from app.errors import AppError


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding window rate limiter keyed by scope and client identity."""

    def __init__(self, window_seconds: float = 60.0) -> None:
        self._window = window_seconds
        self._lock = Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str, limit: int) -> None:
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(self._window - (now - bucket[0])))
                raise AppError(
                    status_code=429,
                    code="RATE_LIMIT_EXCEEDED",
                    message="Too many requests. Please slow down and try again shortly.",
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()


default_rate_limiter = SlidingWindowRateLimiter(window_seconds=60.0)


def extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_hop = forwarded.split(",")[0].strip()
        if first_hop:
            return first_hop
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def enforce_rate_limit(
    request: Request,
    scope: str,
    user_id: str | None = None,
) -> None:
    enabled, ai_rpm, clarify_rpm = get_rate_limit_settings()
    if not enabled:
        return
    limit = ai_rpm if scope == "ai" else clarify_rpm
    identity = f"user:{user_id}" if user_id else f"ip:{extract_client_ip(request)}"
    default_rate_limiter.check(f"{scope}:{identity}", limit)
