"""Warehouse and replenishment persistence."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.exceptions import InvalidSortFieldError
from app.common.pagination import PageSpec
from app.models.catalog import Products, ProductVariants
from app.models.organization import Locations, Organizations
from app.models.warehouse import (
    Bins,
    InventoryLots,
    Racks,
    ReplenishmentRules,
    StockBalances,
    Warehouses,
    Zones,
)
from app.modules.warehouses.schemas import WarehouseListQuery


class WarehouseRepository:
    SORT_FIELDS = {
        "name": Warehouses.name,
        "code": Warehouses.code,
        "status": Warehouses.status,
        "createdAt": Warehouses.created_at,
        "updatedAt": Warehouses.updated_at,
    }

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, entity: Any) -> None:
        self._session.add(entity)

    async def organization_exists(self, organization_id: uuid.UUID) -> bool:
        return await self._session.scalar(
            select(Organizations.id).where(
                Organizations.id == organization_id,
                Organizations.is_deleted.is_(False),
            ).limit(1)
        ) is not None

    async def location_matches(self, location_id: uuid.UUID, organization_id: uuid.UUID) -> bool:
        return await self._session.scalar(
            select(Locations.id).where(
                Locations.id == location_id,
                Locations.organization_id == organization_id,
                Locations.is_deleted.is_(False),
                Locations.is_active.is_(True),
            ).limit(1)
        ) is not None

    async def code_exists(self, code: str, *, exclude_id: uuid.UUID | None = None) -> bool:
        query = select(Warehouses.id).where(
            Warehouses.code == code,
            Warehouses.is_deleted.is_(False),
        )
        if exclude_id:
            query = query.where(Warehouses.id != exclude_id)
        return await self._session.scalar(query.limit(1)) is not None

    async def get(
        self,
        warehouse_id: uuid.UUID,
        *,
        include_deleted: bool = False,
        for_update: bool = False,
    ) -> Warehouses | None:
        query = select(Warehouses).where(Warehouses.id == warehouse_id)
        if not include_deleted:
            query = query.where(Warehouses.is_deleted.is_(False))
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def list(
        self, *, query_model: WarehouseListQuery, page: PageSpec
    ) -> tuple[list[Warehouses], int]:
        query = select(Warehouses)
        count = select(func.count(Warehouses.id))
        if not query_model.include_deleted:
            query = query.where(Warehouses.is_deleted.is_(False))
            count = count.where(Warehouses.is_deleted.is_(False))
        for field in (
            "status",
            "warehouse_type",
            "supports_cold_chain",
            "supports_controlled_drugs",
        ):
            value = getattr(query_model, field)
            if value is not None:
                query = query.where(getattr(Warehouses, field) == value)
                count = count.where(getattr(Warehouses, field) == value)
        if query_model.search:
            term = f"%{query_model.search.casefold()}%"
            clause = or_(
                func.lower(Warehouses.name).like(term),
                func.lower(Warehouses.code).like(term),
            )
            query = query.where(clause)
            count = count.where(clause)
        column = self.SORT_FIELDS.get(query_model.sort_by)
        if column is None:
            raise InvalidSortFieldError(details={"allowed": sorted(self.SORT_FIELDS)})
        direction = column.asc() if query_model.sort_order == "asc" else column.desc()
        query = query.order_by(direction, Warehouses.id).offset(page.offset).limit(page.page_size)
        return list((await self._session.scalars(query)).all()), int(await self._session.scalar(count) or 0)

    async def has_stock(self, warehouse_id: uuid.UUID) -> bool:
        """Prevent warehouse deactivation while any tracked stock remains."""
        return await self._session.scalar(
            select(StockBalances.id)
            .join(InventoryLots, InventoryLots.id == StockBalances.lot_id)
            .where(
                StockBalances.warehouse_id == warehouse_id,
                or_(
                    StockBalances.on_hand_qty > 0,
                    StockBalances.reserved_qty > 0,
                    StockBalances.damaged_qty > 0,
                    StockBalances.quarantined_qty > 0,
                ),
            )
            .limit(1)
        ) is not None

    async def list_bins(self, warehouse_id: uuid.UUID) -> list[tuple[Bins, str, str | None]]:
        return list(
            (await self._session.execute(
                select(Bins, Zones.code, Racks.code)
                .join(Zones, Zones.id == Bins.zone_id)
                .outerjoin(Racks, Racks.id == Bins.rack_id)
                .where(
                    Bins.warehouse_id == warehouse_id,
                    Bins.is_deleted.is_(False),
                )
                .order_by(Bins.pick_sequence.nulls_last(), Zones.code, Bins.code, Bins.id)
            )).all()
        )

    async def product_exists(self, product_id: uuid.UUID) -> bool:
        return await self._session.scalar(
            select(Products.id).where(Products.id == product_id, Products.is_deleted.is_(False)).limit(1)
        ) is not None

    async def variant_matches(self, variant_id: uuid.UUID, product_id: uuid.UUID) -> bool:
        return await self._session.scalar(
            select(ProductVariants.id).where(
                ProductVariants.id == variant_id,
                ProductVariants.product_id == product_id,
                ProductVariants.is_deleted.is_(False),
            ).limit(1)
        ) is not None

    async def get_replenishment_rule(
        self,
        *,
        warehouse_id: uuid.UUID,
        product_id: uuid.UUID,
        variant_id: uuid.UUID | None,
        include_deleted: bool = False,
        for_update: bool = False,
    ) -> ReplenishmentRules | None:
        query = select(ReplenishmentRules).where(
            ReplenishmentRules.warehouse_id == warehouse_id,
            ReplenishmentRules.product_id == product_id,
            ReplenishmentRules.variant_id.is_(None)
            if variant_id is None
            else ReplenishmentRules.variant_id == variant_id,
        )
        if not include_deleted:
            query = query.where(ReplenishmentRules.is_deleted.is_(False))
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)
