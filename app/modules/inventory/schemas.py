"""Inventory, lots, reservations, holds, locations and transfer contracts."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import Field, model_validator

from app.common.schemas import APIModel
from app.models.enums import InventoryQualityStatus, ReservationStatus


class InventorySortOrder(StrEnum):
    ASC = "asc"
    DESC = "desc"


class InventoryListFilters(APIModel):
    product_id: uuid.UUID | None = None
    variant_id: uuid.UUID | None = None
    warehouse_id: uuid.UUID | None = None
    quality_status: InventoryQualityStatus | None = None
    in_stock: bool | None = None
    low_stock: bool | None = None
    expiring_soon: bool | None = None
    expired: bool | None = None
    expiry_days: int = Field(default=90, ge=1, le=730)
    search: str | None = Field(default=None, max_length=200)
    sort_by: str = "productName"
    sort_order: InventorySortOrder = InventorySortOrder.ASC


class InventoryLotCreateRequest(APIModel):
    warehouse_id: uuid.UUID
    product_id: uuid.UUID
    variant_id: uuid.UUID | None = None
    bin_id: uuid.UUID
    supplier_id: uuid.UUID | None = None
    goods_receipt_item_id: uuid.UUID | None = None
    batch_number: str = Field(min_length=1, max_length=128)
    manufactured_at: date | None = None
    expires_at: date
    purchase_cost: Decimal | None = Field(default=None, ge=0)
    mrp: Decimal = Field(ge=0)
    quality_status: InventoryQualityStatus = InventoryQualityStatus.PENDING
    recall_status: str = Field(default="clear", min_length=1, max_length=32)
    received_at: datetime | None = None
    initial_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    idempotency_key: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def validate_dates(self) -> "InventoryLotCreateRequest":
        if self.manufactured_at and self.expires_at <= self.manufactured_at:
            raise ValueError("expiresAt must be after manufacturedAt")
        return self


class InventoryAdjustmentRequest(APIModel):
    warehouse_id: uuid.UUID
    bin_id: uuid.UUID
    lot_id: uuid.UUID
    quantity_delta: Decimal
    reason_code: str = Field(min_length=1, max_length=64)
    notes: str | None = None
    reference_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    idempotency_key: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def nonzero(self) -> "InventoryAdjustmentRequest":
        if self.quantity_delta == 0:
            raise ValueError("quantityDelta must not be zero")
        return self


class InventoryReservationRequest(APIModel):
    reservation_number: str = Field(min_length=1, max_length=64)
    order_id: uuid.UUID
    order_item_id: uuid.UUID
    warehouse_id: uuid.UUID
    bin_id: uuid.UUID
    lot_id: uuid.UUID
    quantity: Decimal = Field(gt=0)
    expires_at: datetime

    @model_validator(mode="after")
    def future_expiry(self) -> "InventoryReservationRequest":
        comparison = self.expires_at
        if comparison.tzinfo is None:
            comparison = comparison.replace(tzinfo=UTC)
        if comparison <= datetime.now(UTC):
            raise ValueError("expiresAt must be in the future")
        return self


class ExpireReservationsRequest(APIModel):
    limit: int = Field(default=100, ge=1, le=1000)


class InventoryHoldRequest(APIModel):
    warehouse_id: uuid.UUID
    bin_id: uuid.UUID
    lot_id: uuid.UUID
    quantity: Decimal = Field(gt=0)
    reason_code: str = Field(min_length=1, max_length=64)


class InventoryRelocationRequest(APIModel):
    warehouse_id: uuid.UUID
    lot_id: uuid.UUID
    source_bin_id: uuid.UUID
    destination_bin_id: uuid.UUID
    quantity: Decimal = Field(gt=0)
    reference_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    idempotency_key: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def different_bins(self) -> "InventoryRelocationRequest":
        if self.source_bin_id == self.destination_bin_id:
            raise ValueError("sourceBinId and destinationBinId must differ")
        return self


class StockTransferItemRequest(APIModel):
    lot_id: uuid.UUID
    requested_quantity: Decimal = Field(gt=0)


class StockTransferCreateRequest(APIModel):
    transfer_number: str = Field(min_length=1, max_length=64)
    source_warehouse_id: uuid.UUID
    destination_warehouse_id: uuid.UUID
    items: list[StockTransferItemRequest] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_transfer(self) -> "StockTransferCreateRequest":
        if self.source_warehouse_id == self.destination_warehouse_id:
            raise ValueError("Source and destination warehouses must differ")
        if len({item.lot_id for item in self.items}) != len(self.items):
            raise ValueError("A lot can appear only once in a transfer")
        return self


class StockTransferReceiveItemRequest(APIModel):
    transfer_item_id: uuid.UUID
    destination_bin_id: uuid.UUID
    received_quantity: Decimal = Field(gt=0)


class StockTransferReceiveRequest(APIModel):
    items: list[StockTransferReceiveItemRequest] = Field(min_length=1, max_length=500)
    idempotency_key: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def unique_transfer_items(self) -> "StockTransferReceiveRequest":
        ids = [item.transfer_item_id for item in self.items]
        if len(set(ids)) != len(ids):
            raise ValueError("A transfer item can appear only once in a receive request")
        return self


class InventoryLotResponse(APIModel):
    id: uuid.UUID
    warehouse_id: uuid.UUID
    warehouse_name: str
    product_id: uuid.UUID
    product_name: str
    sku: str
    variant_id: uuid.UUID | None
    bin_id: uuid.UUID
    bin_code: str
    batch_number: str
    manufactured_at: date | None
    expires_at: date
    purchase_cost: Decimal | None
    mrp: Decimal
    quality_status: InventoryQualityStatus
    recall_status: str
    on_hand_quantity: Decimal
    reserved_quantity: Decimal
    damaged_quantity: Decimal
    quarantined_quantity: Decimal
    held_quantity: Decimal
    available_quantity: Decimal
    is_expired: bool
    is_expiring_soon: bool
    row_version: int


class InventorySummaryResponse(APIModel):
    product_id: uuid.UUID
    product_name: str
    sku: str
    warehouse_id: uuid.UUID
    warehouse_name: str
    on_hand_quantity: Decimal
    reserved_quantity: Decimal
    damaged_quantity: Decimal
    quarantined_quantity: Decimal
    held_quantity: Decimal
    available_quantity: Decimal
    minimum_quantity: Decimal | None
    maximum_quantity: Decimal | None
    reorder_quantity: Decimal | None
    low_stock: bool
    out_of_stock: bool
    lot_count: int
    next_expiry_date: date | None


class InventoryListResponse(APIModel):
    items: list[InventorySummaryResponse]


class InventoryLotListResponse(APIModel):
    items: list[InventoryLotResponse]


class InventoryAdjustmentResponse(APIModel):
    adjustment_id: uuid.UUID
    adjustment_number: str
    stock_balance_id: uuid.UUID
    previous_on_hand_quantity: Decimal
    current_on_hand_quantity: Decimal
    quantity_delta: Decimal
    row_version: int


class InventoryReservationResponse(APIModel):
    id: uuid.UUID
    reservation_number: str
    status: ReservationStatus
    quantity: Decimal
    expires_at: datetime


class ExpireReservationsResponse(APIModel):
    expired_count: int
    reservation_ids: list[uuid.UUID]


class InventoryHoldResponse(APIModel):
    id: uuid.UUID
    status: str
    quantity: Decimal
    reason_code: str


class ProductLocationResponse(APIModel):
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
    on_hand_quantity: Decimal
    available_quantity: Decimal


class ProductLocationListResponse(APIModel):
    items: list[ProductLocationResponse]


class StockTransferItemResponse(APIModel):
    id: uuid.UUID
    lot_id: uuid.UUID
    requested_quantity: Decimal
    dispatched_quantity: Decimal
    received_quantity: Decimal


class StockTransferResponse(APIModel):
    id: uuid.UUID
    transfer_number: str
    source_warehouse_id: uuid.UUID
    destination_warehouse_id: uuid.UUID
    status: str
    dispatched_at: datetime | None
    received_at: datetime | None
    items: list[StockTransferItemResponse]


class InventoryMessageResponse(APIModel):
    message: str

class ProductInventoryResponse(APIModel):
    product_id: uuid.UUID
    total_on_hand_quantity: Decimal
    total_reserved_quantity: Decimal
    total_damaged_quantity: Decimal
    total_quarantined_quantity: Decimal
    total_held_quantity: Decimal
    total_available_quantity: Decimal
    warehouses: list[InventorySummaryResponse]
