"""Concurrency-safe SQLAlchemy persistence for inventory operations."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import Subquery

from app.common.exceptions import InvalidSortFieldError
from app.common.pagination import PageSpec
from app.models.catalog import Products, ProductVariants
from app.models.warehouse import (
    Bins,
    InventoryLots,
    Racks,
    ReplenishmentRules,
    StockBalances,
    StockHolds,
    StockLedger,
    StockReservations,
    StockTransferItems,
    StockTransfers,
    Warehouses,
    Zones,
)
from app.modules.inventory.schemas import InventoryListFilters, InventorySortOrder


@dataclass(frozen=True, slots=True)
class InventorySummaryRow:
    product_id: uuid.UUID
    product_name: str
    sku: str
    warehouse_id: uuid.UUID
    warehouse_name: str
    on_hand: Decimal
    reserved: Decimal
    damaged: Decimal
    quarantined: Decimal
    held: Decimal
    available: Decimal
    minimum: Decimal | None
    maximum: Decimal | None
    reorder: Decimal | None
    lot_count: int
    next_expiry: date | None


@dataclass(frozen=True, slots=True)
class InventoryLotRow:
    lot: InventoryLots
    balance: StockBalances
    product_name: str
    sku: str
    warehouse_name: str
    bin_code: str
    held: Decimal


@dataclass(frozen=True, slots=True)
class LocationRow:
    warehouse_id: uuid.UUID
    warehouse_name: str
    bin_id: uuid.UUID
    bin_code: str
    zone_code: str
    rack_code: str | None
    lot_id: uuid.UUID
    product_id: uuid.UUID
    variant_id: uuid.UUID | None
    batch_number: str
    on_hand: Decimal
    available: Decimal


class InventoryRepository:
    """Own inventory SQL, including deterministic row locking order."""

    SUMMARY_SORT_FIELDS = {
        "productName": Products.name,
        "sku": Products.sku,
        "warehouseName": Warehouses.name,
        "availableQuantity": "available_quantity",
        "nextExpiryDate": "next_expiry",
    }
    LOT_SORT_FIELDS = {
        "expiresAt": InventoryLots.expires_at,
        "batchNumber": InventoryLots.batch_number,
        "createdAt": InventoryLots.created_at,
        "productName": Products.name,
    }
    LOCATION_SORT_FIELDS = {
        "warehouseName": Warehouses.name,
        "binCode": Bins.code,
        "batchNumber": InventoryLots.batch_number,
        "expiresAt": InventoryLots.expires_at,
        "productName": Products.name,
        "sku": Products.sku,
    }

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, entity: Any) -> None:
        self._session.add(entity)

    def add_all(self, entities: list[Any]) -> None:
        self._session.add_all(entities)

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

    async def get_warehouse(self, warehouse_id: uuid.UUID, *, for_update: bool = False) -> Warehouses | None:
        query = select(Warehouses).where(Warehouses.id == warehouse_id, Warehouses.is_deleted.is_(False))
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def get_bin(self, bin_id: uuid.UUID, *, for_update: bool = False) -> Bins | None:
        query = select(Bins).where(Bins.id == bin_id, Bins.is_deleted.is_(False))
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def get_lot(self, lot_id: uuid.UUID, *, for_update: bool = False) -> InventoryLots | None:
        query = select(InventoryLots).where(InventoryLots.id == lot_id)
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def find_lot(
        self,
        *,
        warehouse_id: uuid.UUID,
        product_id: uuid.UUID,
        variant_id: uuid.UUID | None,
        batch_number: str,
        expires_at: date,
        for_update: bool = False,
    ) -> InventoryLots | None:
        query = select(InventoryLots).where(
            InventoryLots.warehouse_id == warehouse_id,
            InventoryLots.product_id == product_id,
            InventoryLots.variant_id.is_(None) if variant_id is None else InventoryLots.variant_id == variant_id,
            InventoryLots.batch_number == batch_number,
            InventoryLots.expires_at == expires_at,
        )
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def get_balance(
        self,
        *,
        warehouse_id: uuid.UUID,
        bin_id: uuid.UUID,
        lot_id: uuid.UUID,
        for_update: bool = False,
    ) -> StockBalances | None:
        query = select(StockBalances).where(
            StockBalances.warehouse_id == warehouse_id,
            StockBalances.bin_id == bin_id,
            StockBalances.lot_id == lot_id,
        )
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def balances_for_lot(self, lot_id: uuid.UUID, *, for_update: bool = False) -> list[StockBalances]:
        query = select(StockBalances).where(StockBalances.lot_id == lot_id).order_by(StockBalances.bin_id)
        if for_update:
            query = query.with_for_update()
        return list((await self._session.scalars(query)).all())

    async def active_hold_quantity(self, *, lot_id: uuid.UUID, bin_id: uuid.UUID | None = None) -> Decimal:
        query = select(func.coalesce(func.sum(StockHolds.quantity), 0)).where(
            StockHolds.lot_id == lot_id,
            StockHolds.status == "active",
        )
        if bin_id:
            query = query.where(StockHolds.bin_id == bin_id)
        return Decimal(await self._session.scalar(query) or 0)

    async def ledger_exists(self, idempotency_key: str) -> bool:
        return await self._session.scalar(
            select(StockLedger.id).where(StockLedger.idempotency_key == idempotency_key).limit(1)
        ) is not None

    async def ledger_prefix_exists(self, idempotency_key_prefix: str) -> bool:
        """Detect any movement already written for a composite request key."""
        return await self._session.scalar(
            select(StockLedger.id)
            .where(StockLedger.idempotency_key.startswith(idempotency_key_prefix))
            .limit(1)
        ) is not None

    async def reservation_number_exists(self, reservation_number: str) -> bool:
        return await self._session.scalar(
            select(StockReservations.id).where(StockReservations.reservation_number == reservation_number).limit(1)
        ) is not None

    async def get_reservation(self, reservation_id: uuid.UUID, *, for_update: bool = False) -> StockReservations | None:
        query = select(StockReservations).where(StockReservations.id == reservation_id)
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def expired_active_reservations(self, *, limit: int) -> list[StockReservations]:
        """Claim expired reservations for one worker without blocking peers."""
        query = (
            select(StockReservations)
            .where(
                StockReservations.status == "active",
                StockReservations.expires_at <= func.now(),
            )
            .order_by(StockReservations.expires_at, StockReservations.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list((await self._session.scalars(query)).all())

    async def get_hold(self, hold_id: uuid.UUID, *, for_update: bool = False) -> StockHolds | None:
        query = select(StockHolds).where(StockHolds.id == hold_id)
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    def _hold_subquery(self) -> Subquery:
        return (
            select(
                StockHolds.lot_id.label("lot_id"),
                StockHolds.bin_id.label("bin_id"),
                func.sum(StockHolds.quantity).label("held_qty"),
            )
            .where(StockHolds.status == "active")
            .group_by(StockHolds.lot_id, StockHolds.bin_id)
            .subquery()
        )

    def _summary_base(self, filters: InventoryListFilters) -> Select[Any]:
        holds = self._hold_subquery()
        held = func.coalesce(holds.c.held_qty, 0)
        on_hand = func.sum(StockBalances.on_hand_qty)
        reserved = func.sum(StockBalances.reserved_qty)
        damaged = func.sum(StockBalances.damaged_qty)
        quarantined = func.sum(StockBalances.quarantined_qty)
        held_total = func.sum(held)
        sellable_balance = func.greatest(
            StockBalances.on_hand_qty
            - StockBalances.reserved_qty
            - StockBalances.damaged_qty
            - StockBalances.quarantined_qty
            - held,
            0,
        )
        available = func.sum(
            case(
                (
                    and_(
                        InventoryLots.quality_status == "approved",
                        InventoryLots.recall_status == "clear",
                        InventoryLots.expires_at >= func.current_date(),
                    ),
                    sellable_balance,
                ),
                else_=0,
            )
        )
        query = (
            select(
                Products.id,
                Products.name,
                Products.sku,
                Warehouses.id,
                Warehouses.name,
                on_hand.label("on_hand"),
                reserved.label("reserved"),
                damaged.label("damaged"),
                quarantined.label("quarantined"),
                held_total.label("held"),
                available.label("available_quantity"),
                func.max(ReplenishmentRules.minimum_qty).label("minimum_qty"),
                func.max(ReplenishmentRules.maximum_qty).label("maximum_qty"),
                func.max(ReplenishmentRules.reorder_qty).label("reorder_qty"),
                func.count(func.distinct(InventoryLots.id)).label("lot_count"),
                func.min(case((InventoryLots.expires_at >= func.current_date(), InventoryLots.expires_at))).label("next_expiry"),
            )
            .join(InventoryLots, InventoryLots.product_id == Products.id)
            .join(StockBalances, StockBalances.lot_id == InventoryLots.id)
            .join(Warehouses, Warehouses.id == InventoryLots.warehouse_id)
            .outerjoin(holds, and_(holds.c.lot_id == StockBalances.lot_id, holds.c.bin_id == StockBalances.bin_id))
            .outerjoin(
                ReplenishmentRules,
                and_(
                    ReplenishmentRules.product_id == Products.id,
                    ReplenishmentRules.warehouse_id == Warehouses.id,
                    or_(
                        ReplenishmentRules.variant_id == InventoryLots.variant_id,
                        and_(
                            ReplenishmentRules.variant_id.is_(None),
                            InventoryLots.variant_id.is_(None),
                        ),
                    ),
                    ReplenishmentRules.is_deleted.is_(False),
                    ReplenishmentRules.is_active.is_(True),
                ),
            )
            .where(Products.is_deleted.is_(False), Warehouses.is_deleted.is_(False))
            .group_by(Products.id, Products.name, Products.sku, Warehouses.id, Warehouses.name)
        )
        if filters.product_id:
            query = query.where(Products.id == filters.product_id)
        if filters.variant_id:
            query = query.where(InventoryLots.variant_id == filters.variant_id)
        if filters.warehouse_id:
            query = query.where(Warehouses.id == filters.warehouse_id)
        if filters.quality_status:
            query = query.where(InventoryLots.quality_status == filters.quality_status)
        if filters.search:
            term = f"%{filters.search.casefold()}%"
            query = query.where(
                or_(
                    func.lower(Products.name).like(term),
                    func.lower(Products.sku).like(term),
                    func.lower(Warehouses.name).like(term),
                    func.lower(InventoryLots.batch_number).like(term),
                )
            )
        if filters.in_stock is True:
            query = query.having(available > 0)
        elif filters.in_stock is False:
            query = query.having(available <= 0)
        if filters.low_stock is True:
            query = query.having(
                and_(func.max(ReplenishmentRules.minimum_qty).is_not(None), available <= func.max(ReplenishmentRules.minimum_qty))
            )
        if filters.expired is True:
            query = query.where(InventoryLots.expires_at < func.current_date())
        elif filters.expired is False:
            query = query.where(InventoryLots.expires_at >= func.current_date())
        if filters.expiring_soon is True:
            query = query.where(
                InventoryLots.expires_at >= func.current_date(),
                InventoryLots.expires_at <= func.current_date() + filters.expiry_days,
            )
        return query

    @staticmethod
    def _summary_rows(rows: list[Any]) -> list[InventorySummaryRow]:
        return [
            InventorySummaryRow(
                product_id=row[0],
                product_name=row[1],
                sku=row[2],
                warehouse_id=row[3],
                warehouse_name=row[4],
                on_hand=Decimal(row[5]),
                reserved=Decimal(row[6]),
                damaged=Decimal(row[7]),
                quarantined=Decimal(row[8]),
                held=Decimal(row[9]),
                available=Decimal(row[10]),
                minimum=Decimal(row[11]) if row[11] is not None else None,
                maximum=Decimal(row[12]) if row[12] is not None else None,
                reorder=Decimal(row[13]) if row[13] is not None else None,
                lot_count=int(row[14]),
                next_expiry=row[15],
            )
            for row in rows
        ]

    async def product_summaries(
        self, *, product_id: uuid.UUID, warehouse_id: uuid.UUID | None
    ) -> list[InventorySummaryRow]:
        """Return all warehouse summaries needed for an exact product total."""
        filters = InventoryListFilters(
            product_id=product_id,
            warehouse_id=warehouse_id,
        )
        query = self._summary_base(filters).order_by(Warehouses.name, Warehouses.id)
        rows = list((await self._session.execute(query)).all())
        return self._summary_rows(rows)

    async def list_summaries(
        self, *, filters: InventoryListFilters, page: PageSpec
    ) -> tuple[list[InventorySummaryRow], int]:
        base = self._summary_base(filters)
        count_query = select(func.count()).select_from(base.order_by(None).subquery())
        sort = self.SUMMARY_SORT_FIELDS.get(filters.sort_by)
        if sort is None:
            raise InvalidSortFieldError(details={"allowed": sorted(self.SUMMARY_SORT_FIELDS)})
        if isinstance(sort, str):
            column = base.selected_columns[sort]
        else:
            column = sort
        direction = column.asc() if filters.sort_order == InventorySortOrder.ASC else column.desc()
        query = base.order_by(direction, Products.id, Warehouses.id).offset(page.offset).limit(page.page_size)
        rows = (await self._session.execute(query)).all()
        total = int(await self._session.scalar(count_query) or 0)
        return self._summary_rows(list(rows)), total

    async def list_lots(
        self, *, filters: InventoryListFilters, page: PageSpec
    ) -> tuple[list[InventoryLotRow], int]:
        holds = self._hold_subquery()
        query = (
            select(
                InventoryLots,
                StockBalances,
                Products.name,
                Products.sku,
                Warehouses.name,
                Bins.code,
                func.coalesce(holds.c.held_qty, 0),
            )
            .join(StockBalances, StockBalances.lot_id == InventoryLots.id)
            .join(Products, Products.id == InventoryLots.product_id)
            .join(Warehouses, Warehouses.id == InventoryLots.warehouse_id)
            .join(Bins, Bins.id == StockBalances.bin_id)
            .outerjoin(holds, and_(holds.c.lot_id == StockBalances.lot_id, holds.c.bin_id == StockBalances.bin_id))
            .where(Products.is_deleted.is_(False), Warehouses.is_deleted.is_(False))
        )
        if filters.product_id:
            query = query.where(InventoryLots.product_id == filters.product_id)
        if filters.variant_id:
            query = query.where(InventoryLots.variant_id == filters.variant_id)
        if filters.warehouse_id:
            query = query.where(InventoryLots.warehouse_id == filters.warehouse_id)
        if filters.quality_status:
            query = query.where(InventoryLots.quality_status == filters.quality_status)
        if filters.expired is True:
            query = query.where(InventoryLots.expires_at < func.current_date())
        elif filters.expired is False:
            query = query.where(InventoryLots.expires_at >= func.current_date())
        if filters.expiring_soon is True:
            query = query.where(
                InventoryLots.expires_at >= func.current_date(),
                InventoryLots.expires_at <= func.current_date() + filters.expiry_days,
            )
        raw_available = (
            StockBalances.on_hand_qty
            - StockBalances.reserved_qty
            - StockBalances.damaged_qty
            - StockBalances.quarantined_qty
            - func.coalesce(holds.c.held_qty, 0)
        )
        available = case(
            (
                and_(
                    InventoryLots.quality_status == "approved",
                    InventoryLots.recall_status == "clear",
                    InventoryLots.expires_at >= func.current_date(),
                ),
                func.greatest(raw_available, 0),
            ),
            else_=0,
        )
        if filters.in_stock is True:
            query = query.where(available > 0)
        elif filters.in_stock is False:
            query = query.where(available <= 0)
        if filters.search:
            term = f"%{filters.search.casefold()}%"
            query = query.where(or_(func.lower(Products.name).like(term), func.lower(Products.sku).like(term), func.lower(InventoryLots.batch_number).like(term)))
        count = select(func.count()).select_from(query.order_by(None).subquery())
        sort = self.LOT_SORT_FIELDS.get(filters.sort_by)
        if sort is None:
            raise InvalidSortFieldError(details={"allowed": sorted(self.LOT_SORT_FIELDS)})
        direction = sort.asc() if filters.sort_order == InventorySortOrder.ASC else sort.desc()
        query = query.order_by(direction, InventoryLots.id, StockBalances.id).offset(page.offset).limit(page.page_size)
        rows = (await self._session.execute(query)).all()
        total = int(await self._session.scalar(count) or 0)
        return [
            InventoryLotRow(
                lot=row[0], balance=row[1], product_name=row[2], sku=row[3],
                warehouse_name=row[4], bin_code=row[5], held=Decimal(row[6]),
            )
            for row in rows
        ], total

    async def get_lot_row(
        self, *, lot_id: uuid.UUID, balance_id: uuid.UUID
    ) -> InventoryLotRow | None:
        """Reload one lot/balance projection without an arbitrary page limit."""
        holds = self._hold_subquery()
        row = (
            await self._session.execute(
                select(
                    InventoryLots,
                    StockBalances,
                    Products.name,
                    Products.sku,
                    Warehouses.name,
                    Bins.code,
                    func.coalesce(holds.c.held_qty, 0),
                )
                .join(StockBalances, StockBalances.lot_id == InventoryLots.id)
                .join(Products, Products.id == InventoryLots.product_id)
                .join(Warehouses, Warehouses.id == InventoryLots.warehouse_id)
                .join(Bins, Bins.id == StockBalances.bin_id)
                .outerjoin(
                    holds,
                    and_(
                        holds.c.lot_id == StockBalances.lot_id,
                        holds.c.bin_id == StockBalances.bin_id,
                    ),
                )
                .where(
                    InventoryLots.id == lot_id,
                    StockBalances.id == balance_id,
                    Products.is_deleted.is_(False),
                    Warehouses.is_deleted.is_(False),
                )
            )
        ).one_or_none()
        if row is None:
            return None
        return InventoryLotRow(
            lot=row[0],
            balance=row[1],
            product_name=row[2],
            sku=row[3],
            warehouse_name=row[4],
            bin_code=row[5],
            held=Decimal(row[6]),
        )

    async def list_locations(
        self, *, filters: InventoryListFilters, page: PageSpec
    ) -> tuple[list[LocationRow], int]:
        holds = self._hold_subquery()
        raw_available = (
            StockBalances.on_hand_qty
            - StockBalances.reserved_qty
            - StockBalances.damaged_qty
            - StockBalances.quarantined_qty
            - func.coalesce(holds.c.held_qty, 0)
        )
        available = case(
            (
                and_(
                    InventoryLots.quality_status == "approved",
                    InventoryLots.recall_status == "clear",
                    InventoryLots.expires_at >= func.current_date(),
                ),
                func.greatest(raw_available, 0),
            ),
            else_=0,
        )
        query = (
            select(
                Warehouses.id, Warehouses.name, Bins.id, Bins.code, Zones.code,
                Racks.code, InventoryLots.id, InventoryLots.product_id,
                InventoryLots.variant_id, InventoryLots.batch_number,
                StockBalances.on_hand_qty, available,
            )
            .join(InventoryLots, InventoryLots.id == StockBalances.lot_id)
            .join(Products, Products.id == InventoryLots.product_id)
            .join(Warehouses, Warehouses.id == StockBalances.warehouse_id)
            .join(Bins, Bins.id == StockBalances.bin_id)
            .join(Zones, Zones.id == Bins.zone_id)
            .outerjoin(Racks, Racks.id == Bins.rack_id)
            .outerjoin(
                holds,
                and_(
                    holds.c.lot_id == StockBalances.lot_id,
                    holds.c.bin_id == StockBalances.bin_id,
                ),
            )
            .where(
                Products.is_deleted.is_(False),
                Warehouses.is_deleted.is_(False),
                Bins.is_deleted.is_(False),
            )
        )
        if filters.product_id:
            query = query.where(InventoryLots.product_id == filters.product_id)
        if filters.variant_id:
            query = query.where(InventoryLots.variant_id == filters.variant_id)
        if filters.warehouse_id:
            query = query.where(StockBalances.warehouse_id == filters.warehouse_id)
        if filters.quality_status:
            query = query.where(InventoryLots.quality_status == filters.quality_status)
        if filters.in_stock is True:
            query = query.where(available > 0)
        elif filters.in_stock is False:
            query = query.where(available <= 0)
        if filters.expired is True:
            query = query.where(InventoryLots.expires_at < func.current_date())
        elif filters.expired is False:
            query = query.where(InventoryLots.expires_at >= func.current_date())
        if filters.expiring_soon is True:
            query = query.where(
                InventoryLots.expires_at >= func.current_date(),
                InventoryLots.expires_at <= func.current_date() + filters.expiry_days,
            )
        if filters.search:
            term = f"%{filters.search.casefold()}%"
            query = query.where(
                or_(
                    func.lower(Products.name).like(term),
                    func.lower(Products.sku).like(term),
                    func.lower(Warehouses.name).like(term),
                    func.lower(Bins.code).like(term),
                    func.lower(InventoryLots.batch_number).like(term),
                )
            )
        count = select(func.count()).select_from(query.order_by(None).subquery())
        sort = self.LOCATION_SORT_FIELDS.get(filters.sort_by)
        if sort is None:
            raise InvalidSortFieldError(details={"allowed": sorted(self.LOCATION_SORT_FIELDS)})
        direction = sort.asc() if filters.sort_order == InventorySortOrder.ASC else sort.desc()
        query = (
            query.order_by(direction, Warehouses.id, Bins.id, InventoryLots.id)
            .offset(page.offset)
            .limit(page.page_size)
        )
        rows = (await self._session.execute(query)).all()
        total = int(await self._session.scalar(count) or 0)
        return [LocationRow(*row) for row in rows], total

    async def transfer_number_exists(self, transfer_number: str) -> bool:
        return await self._session.scalar(select(StockTransfers.id).where(StockTransfers.transfer_number == transfer_number).limit(1)) is not None

    async def get_transfer(self, transfer_id: uuid.UUID, *, for_update: bool = False) -> StockTransfers | None:
        query = select(StockTransfers).where(StockTransfers.id == transfer_id)
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def transfer_items(self, transfer_id: uuid.UUID, *, for_update: bool = False) -> list[StockTransferItems]:
        query = select(StockTransferItems).where(StockTransferItems.transfer_id == transfer_id).order_by(StockTransferItems.id)
        if for_update:
            query = query.with_for_update()
        return list((await self._session.scalars(query)).all())
