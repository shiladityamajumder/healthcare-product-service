"""Canonical API response envelope, aligned with auth_service."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from fastapi import status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import Field

from app.common.schemas import APIModel
from app.core.request_context import get_api_version, get_correlation_id, get_request_id
from app.utils.datetime_utils import utc_now

DataT = TypeVar("DataT")


class PaginationMeta(APIModel):
    """Page-based metadata for all collection endpoints."""

    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_items: int = Field(ge=0)
    total_pages: int = Field(ge=0)
    has_next_page: bool
    has_previous_page: bool


class ErrorBody(APIModel):
    """Client-safe machine-readable error body."""

    code: str
    message: str
    details: Any | None = None


class ResponseMeta(APIModel):
    """Operational metadata attached to every response."""

    request_id: str | None
    correlation_id: str | None
    api_version: str
    timestamp: object = Field(default_factory=utc_now)
    pagination: PaginationMeta | None = None


class APIResponseModel(APIModel, Generic[DataT]):
    """Stable public envelope used by auth_service and this service."""

    success: bool
    data: DataT | None
    error: ErrorBody | None
    meta: ResponseMeta


class APIResponse:
    """Construct JSON responses without leaking transport concerns into services."""

    @staticmethod
    def success(
        *,
        data: Any = None,
        status_code: int = status.HTTP_200_OK,
        pagination: PaginationMeta | None = None,
        headers: dict[str, str] | None = None,
    ) -> JSONResponse:
        if status_code == status.HTTP_204_NO_CONTENT:
            raise ValueError("Use an empty Response for HTTP 204")
        if not 200 <= status_code < 400:
            raise ValueError("Success status_code must be between 200 and 399")
        body = APIResponseModel[Any](
            success=True,
            data=data,
            error=None,
            meta=APIResponse._meta(pagination=pagination),
        )
        response = JSONResponse(
            status_code=status_code,
            content=jsonable_encoder(body, by_alias=True, exclude_none=False),
            headers=headers,
        )
        APIResponse._attach_context_headers(response)
        return response

    @staticmethod
    def error(
        *,
        error_code: str,
        message: str,
        status_code: int,
        details: Any | None = None,
        headers: dict[str, str] | None = None,
    ) -> JSONResponse:
        if not 400 <= status_code <= 599:
            raise ValueError("Error status_code must be between 400 and 599")
        body = APIResponseModel[Any](
            success=False,
            data=None,
            error=ErrorBody(code=error_code, message=message, details=details),
            meta=APIResponse._meta(),
        )
        response = JSONResponse(
            status_code=status_code,
            content=jsonable_encoder(body, by_alias=True, exclude_none=False),
            headers=headers,
        )
        response.headers.setdefault("Cache-Control", "no-store")
        APIResponse._attach_context_headers(response)
        return response

    @staticmethod
    def _meta(*, pagination: PaginationMeta | None = None) -> ResponseMeta:
        return ResponseMeta(
            request_id=get_request_id(),
            correlation_id=get_correlation_id(),
            api_version=get_api_version(),
            pagination=pagination,
        )

    @staticmethod
    def _attach_context_headers(response: JSONResponse) -> None:
        if request_id := get_request_id():
            response.headers["X-Request-ID"] = request_id
        if correlation_id := get_correlation_id():
            response.headers["X-Correlation-ID"] = correlation_id
