"""Warehouse service dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.db.dependencies import UowDep
from app.modules.warehouses.service import WarehouseService


def get_warehouse_service(uow: UowDep) -> WarehouseService:
    return WarehouseService(uow=uow)


WarehouseServiceDep = Annotated[WarehouseService, Depends(get_warehouse_service)]
