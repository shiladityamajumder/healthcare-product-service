"""FastAPI dependencies for product application services."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.dependencies import SettingsDep
from app.db.dependencies import UowDep
from app.modules.products.service import ProductService


def get_product_service(uow: UowDep, settings: SettingsDep) -> ProductService:
    return ProductService(
        uow=uow,
        max_search_length=settings.MAX_SEARCH_LENGTH,
    )


ProductServiceDep = Annotated[ProductService, Depends(get_product_service)]
