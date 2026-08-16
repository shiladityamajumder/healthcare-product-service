"""Warehouse master, bin and replenishment-rule contracts."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import Field, model_validator

from app.common.schemas import APIModel


class WarehouseListQuery(APIModel):
    search: str | None = Field(default=None, max_length=200)
    status: str | None = Field(default=None, max_length=32)
    warehouse_type: str | None = Field(default=None, max_length=32)
    supports_cold_chain: bool | None = None
    supports_controlled_drugs: bool | None = None
    include_deleted: bool = False
    sort_by: str = "name"
    sort_order: str = Field(default="asc", pattern="^(asc|desc)$")


class WarehouseCreateRequest(APIModel):
    organization_id: uuid.UUID
    location_id: uuid.UUID
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=150)
    warehouse_type: str = Field(min_length=1, max_length=32)
    status: str = Field(default="active", min_length=1, max_length=32)
    supports_cold_chain: bool = False
    supports_controlled_drugs: bool = False
    operating_hours: dict[str, Any] | list[Any] = Field(default_factory=dict)


class WarehouseUpdateRequest(APIModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    warehouse_type: str | None = Field(default=None, min_length=1, max_length=32)
    status: str | None = Field(default=None, min_length=1, max_length=32)
    supports_cold_chain: bool | None = None
    supports_controlled_drugs: bool | None = None
    operating_hours: dict[str, Any] | list[Any] | None = None

    @model_validator(mode="after")
    def reject_empty_or_null_required_fields(self) -> "WarehouseUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        non_nullable = {
            "name",
            "warehouse_type",
            "status",
            "supports_cold_chain",
            "supports_controlled_drugs",
            "operating_hours",
        }
        invalid = [
            field
            for field in non_nullable.intersection(self.model_fields_set)
            if getattr(self, field) is None
        ]
        if invalid:
            raise ValueError(
                f"These fields cannot be null: {', '.join(sorted(invalid))}"
            )
        return self


class WarehouseResponse(APIModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    location_id: uuid.UUID
    code: str
    name: str
    warehouse_type: str
    status: str
    supports_cold_chain: bool
    supports_controlled_drugs: bool
    operating_hours: dict[str, Any] | list[Any]
    created_at: datetime
    updated_at: datetime
    row_version: int


class WarehouseListResponse(APIModel):
    items: list[WarehouseResponse]


class WarehouseBinResponse(APIModel):
    id: uuid.UUID
    warehouse_id: uuid.UUID
    zone_id: uuid.UUID
    zone_code: str
    rack_id: uuid.UUID | None
    rack_code: str | None
    code: str
    bin_type: str
    status: str
    capacity: dict[str, Any] | list[Any]
    pick_sequence: int | None


class WarehouseBinListResponse(APIModel):
    items: list[WarehouseBinResponse]


class ReplenishmentRuleUpsertRequest(APIModel):
    warehouse_id: uuid.UUID
    product_id: uuid.UUID
    variant_id: uuid.UUID | None = None
    minimum_quantity: Decimal = Field(ge=0)
    maximum_quantity: Decimal = Field(ge=0)
    reorder_quantity: Decimal = Field(gt=0)
    preferred_supplier_id: uuid.UUID | None = None
    is_active: bool = True

    @model_validator(mode="after")
    def validate_range(self) -> "ReplenishmentRuleUpsertRequest":
        if self.maximum_quantity < self.minimum_quantity:
            raise ValueError("maximumQuantity cannot be below minimumQuantity")
        return self


class ReplenishmentRuleResponse(APIModel):
    id: uuid.UUID
    warehouse_id: uuid.UUID
    product_id: uuid.UUID
    variant_id: uuid.UUID | None
    minimum_quantity: Decimal
    maximum_quantity: Decimal
    reorder_quantity: Decimal
    preferred_supplier_id: uuid.UUID | None
    is_active: bool
    row_version: int


class WarehouseMessageResponse(APIModel):
    message: str
