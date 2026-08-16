"""Shared FastAPI dependency aliases."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Query

from app.common.pagination import PageSpec
from app.core.config import AppSettings, get_settings
from app.core.request_context import RequestIdentity, get_request_identity

SettingsDep = Annotated[AppSettings, Depends(get_settings)]
IdentityDep = Annotated[RequestIdentity, Depends(get_request_identity)]


def page_spec(
    settings: SettingsDep,
    page: Annotated[int, Query(alias="page", ge=1)] = 1,
    page_size: Annotated[int | None, Query(alias="pageSize", ge=1)] = None,
) -> PageSpec:
    resolved_size = page_size or settings.DEFAULT_PAGE_SIZE
    if resolved_size > settings.MAX_PAGE_SIZE:
        resolved_size = settings.MAX_PAGE_SIZE
    return PageSpec(page=page, page_size=resolved_size)


PageDep = Annotated[PageSpec, Depends(page_spec)]
