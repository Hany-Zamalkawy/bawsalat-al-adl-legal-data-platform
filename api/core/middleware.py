"""Request-ID correlation, structured logging, security headers, and sliding-window rate limiter."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from collections import defaultdict, deque

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

logger = logging.getLogger("mizan.http")


class SlidingWindowRateLimiter:
    """Thread-safe per-client sliding-window request rate limiter."""

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, client_key: str, max_requests: int) -> tuple[bool, int]:
        if max_requests <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[client_key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            return True, max(0, max_requests - len(bucket))


_rate_limiter = SlidingWindowRateLimiter(window_seconds=60)


class ObservabilityAndSecurityMiddleware(BaseHTTPMiddleware):
    """Attach X-Request-ID, enforce rate limits, set security headers, and emit JSON access logs."""

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        client_ip = request.client.host if request.client else "local"
        limit = int(os.getenv("API_RATE_LIMIT_PER_MINUTE", "120"))

        if request.url.path != "/api/health":
            allowed, remaining = _rate_limiter.allow(client_ip, limit)
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "تم تجاوز الحد المسموح للطلبات في الدقيقة. حاول بعد قليل."},
                    headers={
                        "X-Request-ID": request_id,
                        "Retry-After": str(remaining),
                    },
                )
        else:
            remaining = limit

        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": elapsed_ms,
                },
                ensure_ascii=False,
            )
        )
        return response
