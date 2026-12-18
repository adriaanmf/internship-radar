import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings

_MAX_TRACKED_BUCKETS = 10_000


class SlidingWindowRateLimiter:
    """In-memory per-IP sliding window rate limiter."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def is_allowed(self, key: str, *, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds

        if len(self._buckets) > _MAX_TRACKED_BUCKETS:
            self._prune(now, window_seconds)

        bucket = self._buckets[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= limit:
            retry_after = max(1, int(bucket[0] + window_seconds - now) + 1)
            return False, retry_after

        bucket.append(now)
        return True, 0

    def _prune(self, now: float, window_seconds: int) -> None:
        cutoff = now - window_seconds
        stale = [key for key, bucket in self._buckets.items() if not bucket or bucket[-1] <= cutoff]
        for key in stale:
            del self._buckets[key]

    def reset(self) -> None:
        self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def _resolve_rule(path: str, method: str) -> tuple[str, int, int] | None:
    if path.startswith("/api/v1/auth/") and method == "POST":
        return ("auth", 20, 60)
    if (
        path == "/api/v1/profile/cv"
        or path == "/api/v1/jobs/import"
        or path == "/api/v1/matches/recompute"
        or path.endswith("/analyze")
    ) and method == "POST":
        return ("ai_ops", 30, 60)
    if path == "/api/v1/ingest/run" and method == "POST":
        return ("ingest", 10, 60)
    return None


def _get_client_ip(request: Request) -> str:
    # Prefer request.client.host populated by Uvicorn --proxy-headers in production
    if request.client and request.client.host:
        return request.client.host
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return "unknown"


class RateLimitAndSecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Apply endpoint rate limits and standard HTTP security headers."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        settings = get_settings()
        if settings.rate_limit_enabled:
            rule = _resolve_rule(request.url.path, request.method)
            if rule is not None:
                bucket_name, limit, window = rule
                client_ip = _get_client_ip(request)
                allowed, retry_after = rate_limiter.is_allowed(
                    f"{bucket_name}:{client_ip}",
                    limit=limit,
                    window_seconds=window,
                )
                if not allowed:
                    return JSONResponse(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        headers={"Retry-After": str(retry_after)},
                        content={
                            "error": {
                                "code": "rate_limit_exceeded",
                                "message": "Too many requests. Please wait a moment and try again.",
                                "details": {"retry_after_seconds": retry_after},
                            }
                        },
                    )

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response
