"""Runtime ORM mappings mirrored from healthcare_db.

Do not evolve these tables here; update healthcare_db migrations first.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, ImmutableRecordMixin, RecordMixin
from app.models.common import enum_column
from app.models.enums import InventoryQualityStatus, ReservationStatus


class Warehouses(AuditMixin):
    __tablename__ = "warehouses"
    __table_args__ = (
        Index("uq_warehouse_code_active", "code", unique=True, postgresql_where=text("is_deleted = false")),
        Index("ix_warehouse_warehouses_organization", "organization_id"),
        Index("ix_warehouse_warehouses_location", "location_id"),
        Index("ix_warehouse_warehouses_status", "status"),
        {"schema": "warehouse"},
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization.organizations.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization.locations.id", ondelete="RESTRICT"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    warehouse_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="active")
    supports_cold_chain: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    supports_controlled_drugs: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    operating_hours: Mapped[dict | list] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))


class Zones(AuditMixin):
    __tablename__ = "zones"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "code", name="warehouse_zone"),
        Index("ix_warehouse_zones_warehouse", "warehouse_id"),
        {"schema": "warehouse"},
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(32), nullable=False)
    temperature_min_c: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    temperature_max_c: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    humidity_min: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    humidity_max: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))


class Aisles(AuditMixin):
    __tablename__ = "aisles"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "code", name="warehouse_aisle"),
        Index("ix_warehouse_aisles_zone", "zone_id"),
        {"schema": "warehouse"},
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="CASCADE"), nullable=False
    )
    zone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.zones.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str | None] = mapped_column(String(128))


class Racks(AuditMixin):
    __tablename__ = "racks"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "code", name="warehouse_rack"),
        Index("ix_warehouse_racks_aisle", "aisle_id"),
        {"schema": "warehouse"},
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="CASCADE"), nullable=False
    )
    aisle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.aisles.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    rack_type: Mapped[str | None] = mapped_column(String(32))


class Bins(AuditMixin):
    __tablename__ = "bins"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "code", name="warehouse_bin"),
        Index("ix_warehouse_bins_warehouse", "warehouse_id"),
        Index("ix_warehouse_bins_zone", "zone_id"),
        Index("ix_warehouse_bins_rack", "rack_id"),
        Index("ix_warehouse_bins_status", "status"),
        {"schema": "warehouse"},
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="CASCADE"), nullable=False
    )
    zone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.zones.id", ondelete="CASCADE"), nullable=False
    )
    rack_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.racks.id", ondelete="SET NULL")
    )
    code: Mapped[str] = mapped_column(String(128), nullable=False)
    bin_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="active")
    capacity_json: Mapped[dict | list] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    pick_sequence: Mapped[int | None] = mapped_column()


class InventoryLots(RecordMixin):
    __tablename__ = "inventory_lots"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "product_id", "variant_id", "batch_number", "expires_at", name="inventory_lot", postgresql_nulls_not_distinct=True),
        Index("ix_warehouse_inventory_lots_warehouse_product", "warehouse_id", "product_id", "variant_id"),
        Index("ix_warehouse_inventory_lots_expiry", "expires_at"),
        Index("ix_warehouse_inventory_lots_supplier", "supplier_id"),
        Index("ix_warehouse_inventory_lots_quality", "quality_status"),
        CheckConstraint("manufactured_at IS NULL OR expires_at > manufactured_at", name="expiry_after_manufacture"),
        CheckConstraint("purchase_cost IS NULL OR purchase_cost >= 0", name="purchase_cost_nonnegative"),
        CheckConstraint("mrp >= 0", name="mrp_nonnegative"),
        {"schema": "warehouse"},
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="RESTRICT"), nullable=False
    )
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.product_variants.id", ondelete="RESTRICT")
    )
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("procurement.suppliers.id", ondelete="SET NULL")
    )
    goods_receipt_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("procurement.goods_receipt_items.id", ondelete="SET NULL")
    )
    batch_number: Mapped[str] = mapped_column(String(128), nullable=False)
    manufactured_at: Mapped[date | None] = mapped_column(Date)
    expires_at: Mapped[date] = mapped_column(Date, nullable=False)
    purchase_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    mrp: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    quality_status: Mapped[InventoryQualityStatus] = mapped_column(
        enum_column(InventoryQualityStatus), nullable=False, server_default=InventoryQualityStatus.PENDING.value
    )
    recall_status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="clear")
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StockBalances(RecordMixin):
    __tablename__ = "stock_balances"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "bin_id", "lot_id", name="stock_balance"),
        Index("ix_warehouse_stock_balances_warehouse", "warehouse_id"),
        Index("ix_warehouse_stock_balances_bin", "bin_id"),
        Index("ix_warehouse_stock_balances_lot", "lot_id"),
        CheckConstraint("on_hand_qty >= 0", name="on_hand_nonnegative"),
        CheckConstraint("reserved_qty >= 0", name="reserved_nonnegative"),
        CheckConstraint("damaged_qty >= 0", name="damaged_nonnegative"),
        CheckConstraint("quarantined_qty >= 0", name="quarantined_nonnegative"),
        CheckConstraint("reserved_qty + damaged_qty + quarantined_qty <= on_hand_qty", name="allocated_within_on_hand"),
        {"schema": "warehouse"},
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    bin_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.bins.id", ondelete="RESTRICT"), nullable=False
    )
    lot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.inventory_lots.id", ondelete="RESTRICT"), nullable=False
    )
    on_hand_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False, server_default=text("0"))
    reserved_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False, server_default=text("0"))
    damaged_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False, server_default=text("0"))
    quarantined_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False, server_default=text("0"))


class StockLedger(ImmutableRecordMixin):
    __tablename__ = "stock_ledger"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="stock_ledger_idempotency"),
        Index("ix_warehouse_stock_ledger_warehouse_time", "warehouse_id", "occurred_at"),
        Index("ix_warehouse_stock_ledger_bin", "bin_id"),
        Index("ix_warehouse_stock_ledger_lot", "lot_id"),
        Index("ix_warehouse_stock_ledger_reference", "reference_type", "reference_id"),
        CheckConstraint("quantity <> 0", name="quantity_nonzero"),
        {"schema": "warehouse"},
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    bin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.bins.id", ondelete="RESTRICT")
    )
    lot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.inventory_lots.id", ondelete="RESTRICT"), nullable=False
    )
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    reference_type: Mapped[str] = mapped_column(String(64), nullable=False)
    reference_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    notes: Mapped[str | None] = mapped_column(Text)


class StockReservations(RecordMixin):
    __tablename__ = "stock_reservations"
    __table_args__ = (
        UniqueConstraint("reservation_number", name="reservation_number"),
        Index("ix_warehouse_stock_reservations_order", "order_id", "order_item_id"),
        Index("ix_warehouse_stock_reservations_warehouse", "warehouse_id"),
        Index("ix_warehouse_stock_reservations_lot", "lot_id"),
        Index("ix_warehouse_stock_reservations_status_expiry", "status", "expires_at"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
        {"schema": "warehouse"},
    )

    reservation_number: Mapped[str] = mapped_column(String(64), nullable=False)
    order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    order_item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    bin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.bins.id", ondelete="RESTRICT")
    )
    lot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.inventory_lots.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    status: Mapped[ReservationStatus] = mapped_column(
        enum_column(ReservationStatus), nullable=False, server_default=ReservationStatus.ACTIVE.value
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StockHolds(RecordMixin):
    __tablename__ = "stock_holds"
    __table_args__ = (
        Index("ix_warehouse_stock_holds_lot_status", "lot_id", "status"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        {"schema": "warehouse"},
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    bin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.bins.id", ondelete="RESTRICT")
    )
    lot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.inventory_lots.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="active")
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class InventoryAdjustments(RecordMixin):
    __tablename__ = "inventory_adjustments"
    __table_args__ = (
        UniqueConstraint("adjustment_number", name="adjustment_number"),
        Index("ix_warehouse_adjustments_warehouse_status", "warehouse_id", "status"),
        {"schema": "warehouse"},
    )

    adjustment_number: Mapped[str] = mapped_column(String(64), nullable=False)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="draft")
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InventoryAdjustmentItems(RecordMixin):
    __tablename__ = "inventory_adjustment_items"
    __table_args__ = (
        Index("ix_warehouse_adjustment_items_adjustment", "adjustment_id"),
        CheckConstraint("quantity_delta <> 0", name="quantity_delta_nonzero"),
        {"schema": "warehouse"},
    )

    adjustment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.inventory_adjustments.id", ondelete="CASCADE"), nullable=False
    )
    bin_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.bins.id", ondelete="RESTRICT"), nullable=False
    )
    lot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.inventory_lots.id", ondelete="RESTRICT"), nullable=False
    )
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class StockTransfers(RecordMixin):
    __tablename__ = "stock_transfers"
    __table_args__ = (
        UniqueConstraint("transfer_number", name="transfer_number"),
        Index("ix_warehouse_stock_transfers_source", "source_warehouse_id"),
        Index("ix_warehouse_stock_transfers_destination", "destination_warehouse_id"),
        Index("ix_warehouse_stock_transfers_status", "status"),
        CheckConstraint("source_warehouse_id <> destination_warehouse_id", name="different_warehouses"),
        {"schema": "warehouse"},
    )

    transfer_number: Mapped[str] = mapped_column(String(64), nullable=False)
    source_warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    destination_warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StockTransferItems(RecordMixin):
    __tablename__ = "stock_transfer_items"
    __table_args__ = (
        Index("ix_warehouse_stock_transfer_items_transfer", "transfer_id"),
        Index("ix_warehouse_stock_transfer_items_lot", "lot_id"),
        CheckConstraint("requested_qty > 0", name="requested_qty_positive"),
        CheckConstraint("dispatched_qty >= 0 AND dispatched_qty <= requested_qty", name="dispatched_qty_range"),
        CheckConstraint("received_qty >= 0 AND received_qty <= dispatched_qty", name="received_qty_range"),
        {"schema": "warehouse"},
    )

    transfer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.stock_transfers.id", ondelete="CASCADE"), nullable=False
    )
    lot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.inventory_lots.id", ondelete="RESTRICT"), nullable=False
    )
    requested_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    dispatched_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False, server_default=text("0"))
    received_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False, server_default=text("0"))


class CycleCounts(RecordMixin):
    __tablename__ = "cycle_counts"
    __table_args__ = (
        Index("ix_warehouse_cycle_counts_warehouse", "warehouse_id"),
        Index("ix_warehouse_cycle_counts_bin", "bin_id"),
        Index("ix_warehouse_cycle_counts_status", "status"),
        {"schema": "warehouse"},
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    bin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.bins.id", ondelete="RESTRICT")
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_to_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    count_mode: Mapped[str] = mapped_column(String(32), nullable=False, server_default="blind")


class CycleCountItems(RecordMixin):
    __tablename__ = "cycle_count_items"
    __table_args__ = (
        Index("ix_warehouse_cycle_count_items_count", "cycle_count_id"),
        Index("ix_warehouse_cycle_count_items_lot", "lot_id"),
        CheckConstraint("system_qty >= 0", name="system_qty_nonnegative"),
        {"schema": "warehouse"},
    )

    cycle_count_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.cycle_counts.id", ondelete="CASCADE"), nullable=False
    )
    bin_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.bins.id", ondelete="RESTRICT"), nullable=False
    )
    lot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.inventory_lots.id", ondelete="RESTRICT"), nullable=False
    )
    system_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    counted_qty: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    variance_qty: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    reason_code: Mapped[str | None] = mapped_column(String(64))


class ReplenishmentRules(AuditMixin):
    __tablename__ = "replenishment_rules"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "product_id", "variant_id", name="warehouse_product_replenishment", postgresql_nulls_not_distinct=True),
        CheckConstraint("minimum_qty >= 0", name="minimum_qty_nonnegative"),
        CheckConstraint("maximum_qty >= minimum_qty", name="maximum_not_below_minimum"),
        CheckConstraint("reorder_qty > 0", name="reorder_qty_positive"),
        {"schema": "warehouse"},
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.product_variants.id", ondelete="CASCADE")
    )
    minimum_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    maximum_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    reorder_qty: Mapped[Decimal] = mapped_column(Numeric(16, 3), nullable=False)
    preferred_supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("procurement.suppliers.id", ondelete="SET NULL")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
