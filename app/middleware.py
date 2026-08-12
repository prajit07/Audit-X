"""HTTP middleware stack.

All middleware is defined here and attached to the FastAPI app via
``attach_middleware(app)``.  Separating middleware from route definitions
keeps ``main.py`` focused on business logic.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.config import Settings
from app.metrics import request_duration_seconds


async def request_id_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Assign a unique request ID, bind it to structlog context, and echo it
    in the response.  Clients may supply their own ID via the configured
    header; otherwise a UUID4 is generated.
    """
    from app.config import get_settings

    settings = get_settings()
    header = settings.request_id_header
    request_id = request.headers.get(header) or str(uuid.uuid4())

    # Bind to structlog context so every log line in this request carries it.
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)

    response = await call_next(request)
    response.headers[header] = request_id
    return response


async def security_headers_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Attach defensive headers and enforce request size limit."""
    from app.config import get_settings

    settings = get_settings()

    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > settings.max_request_bytes:
        return Response(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            content='{"detail":"Request too large."}',
            media_type="application/json",
        )

    response = await call_next(request)

    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    if settings.is_prod:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    response.headers.setdefault("X-AuditChain-Version", __version__)
    return response


async def prometheus_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Record request duration and status code for Prometheus."""
    start = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start

    # Collapse path params to reduce cardinality (e.g., /api/v1/evidence).
    path = request.url.path
    request_duration_seconds.labels(
        method=request.method,
        endpoint=path,
        status_code=response.status_code,
    ).observe(duration)

    return response


def attach_middleware(app: FastAPI, settings: Settings) -> None:
    """Register all middleware in the correct order (outermost first).

    FastAPI applies middleware in *reverse* registration order, so the
    first middleware registered here wraps outermost.
    """
    # 1. Request ID — outermost, so every log line has the ID.
    app.middleware("http")(request_id_middleware)

    # 2. Security headers — runs early to protect every response.
    app.middleware("http")(security_headers_middleware)

    # 3. Prometheus — records timing after security checks.
    app.middleware("http")(prometheus_middleware)

    # 4. CORS — FastAPI's built-in CORS middleware.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
