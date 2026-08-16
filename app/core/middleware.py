"""HTTP request context, timing, and safe trusted-header middleware."""

from __future__ import annotations

import re
import time
import uuid

from fastapi import FastAPI, Request
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import Response

from app.core.config import AppSettings
from app.core.logging import get_logger
from app.core.request_context import RequestIdentity, reset_request_context, set_request_context

logger = get_logger(__name__)
_SAFE_ROLE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")


def _safe_header(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized if _SAFE_ID.fullmatch(normalized) else None


def _user_id(value: str | None) -> uuid.UUID | None:
    try:
        return uuid.UUID(value) if value else None
    except ValueError:
        return None


def register_middleware(app: FastAPI, settings: AppSettings) -> None:
    if settings.CORS_ALLOWED_ORIGINS:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.CORS_ALLOWED_ORIGINS,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=[
                "Content-Type",
                "X-User-ID",
                "X-User-Role",
                "X-Request-ID",
                "X-Correlation-ID",
            ],
        )

    @app.middleware("http")
    async def request_context_middleware(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if settings.TRUSTED_PROXY_HEADERS:
            request_id = (
                _safe_header(request.headers.get("X-Request-ID")) or str(uuid.uuid4())
            )
            correlation_id = (
                _safe_header(request.headers.get("X-Correlation-ID")) or request_id
            )
            raw_role = request.headers.get("X-User-Role")
            role = (
                raw_role.strip()
                if raw_role and _SAFE_ROLE.fullmatch(raw_role.strip())
                else None
            )
            identity = RequestIdentity(
                user_id=_user_id(request.headers.get("X-User-ID")),
                role=role,
            )
        else:
            request_id = str(uuid.uuid4())
            correlation_id = request_id
            identity = RequestIdentity(user_id=None, role=None)
        api_version = "v1" if request.url.path.startswith(settings.API_V1_STR) else "system"
        tokens = set_request_context(
            request_id=request_id,
            correlation_id=correlation_id,
            api_version=api_version,
            identity=identity,
        )
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Correlation-ID"] = correlation_id
            return response
        finally:
            logger.info(
                "HTTP request completed",
                extra={
                    "method": request.method,
                    "route": request.url.path,
                    "status_code": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            reset_request_context(tokens)
