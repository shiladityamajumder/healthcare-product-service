"""Inventory service dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.dependencies import SettingsDep
from app.db.dependencies import UowDep
from app.modules.inventory.service import InventoryService


def get_inventory_service(uow: UowDep, settings: SettingsDep) -> InventoryService:
    return InventoryService(uow=uow, expiring_soon_days=settings.EXPIRING_SOON_DAYS)


InventoryServiceDep = Annotated[InventoryService, Depends(get_inventory_service)]
