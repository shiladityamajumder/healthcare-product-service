"""Centralized client-safe exception translation."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.common.exceptions import AppError, ConflictError, NotFoundError, ValidationError
from app.common.response import APIResponse
from app.core.logging import get_logger

logger = get_logger(__name__)


def _app_status(exc: AppError) -> int:
    if isinstance(exc, NotFoundError):
        return status.HTTP_404_NOT_FOUND
    if isinstance(exc, ConflictError):
        return status.HTTP_409_CONFLICT
    if isinstance(exc, ValidationError):
        return status.HTTP_400_BAD_REQUEST
    return status.HTTP_400_BAD_REQUEST


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        logger.info("Expected application failure", extra={"error_code": exc.code})
        return APIResponse.error(
            error_code=exc.code,
            message=exc.message,
            details=exc.details,
            status_code=_app_status(exc),
        )

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(part) for part in item["loc"]), "message": item["msg"]}
            for item in exc.errors()
        ]
        return APIResponse.error(
            error_code="REQUEST_VALIDATION_ERROR",
            message="The request payload or query parameters are invalid.",
            details=details,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "ROUTE_NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        message = "The requested route was not found." if exc.status_code == 404 else str(exc.detail)
        return APIResponse.error(
            error_code=code,
            message=message,
            status_code=exc.status_code,
        )

    @app.exception_handler(DBAPIError)
    async def database_error_handler(request: Request, exc: DBAPIError) -> JSONResponse:
        logger.exception("Database operation failed")
        return APIResponse.error(
            error_code="DATABASE_OPERATION_FAILED",
            message="The database operation could not be completed.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unexpected service failure")
        return APIResponse.error(
            error_code="INTERNAL_SERVER_ERROR",
            message="An unexpected error occurred.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
