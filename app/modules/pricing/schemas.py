"""Price-book, product-price and tax-rule API contracts."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field, model_validator

from app.common.schemas import APIModel


class PricingMessageResponse(APIModel):
    message: str


class PriceBookCreateRequest(APIModel):
    name: str = Field(min_length=1, max_length=128)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    channel: str = Field(min_length=1, max_length=32)
    region_code: str | None = Field(default=None, max_length=64)
    seller_id: uuid.UUID | None = None
    warehouse_id: uuid.UUID | None = None
    valid_from: datetime
    valid_until: datetime | None = None
    priority: int = 0
    status: Literal["draft", "active", "inactive", "archived"] = "draft"

    @model_validator(mode="after")
    def validate_window(self) -> "PriceBookCreateRequest":
        if self.valid_until and self.valid_until <= self.valid_from:
            raise ValueError("validUntil must be after validFrom")
        return self


class PriceBookUpdateRequest(APIModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    priority: int | None = None
    status: Literal["draft", "active", "inactive", "archived"] | None = None
    row_version: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_patch(self) -> "PriceBookUpdateRequest":
        mutable_fields = self.model_fields_set - {"row_version"}
        if not mutable_fields:
            raise ValueError("At least one mutable field must be provided")
        non_nullable = {"name", "valid_from", "priority", "status"}
        invalid = [
            field
            for field in non_nullable.intersection(mutable_fields)
            if getattr(self, field) is None
        ]
        if invalid:
            raise ValueError(
                f"These fields cannot be null: {', '.join(sorted(invalid))}"
            )
        return self


class PriceBookResponse(APIModel):
    id: uuid.UUID
    name: str
    currency: str
    channel: str
    region_code: str | None
    seller_id: uuid.UUID | None
    warehouse_id: uuid.UUID | None
    valid_from: datetime
    valid_until: datetime | None
    priority: int
    status: str
    created_at: datetime
    updated_at: datetime
    row_version: int


class PriceBookListResponse(APIModel):
    items: list[PriceBookResponse]


class PriceBookListQuery(APIModel):
    search: str | None = Field(default=None, min_length=1, max_length=100)
    status: str | None = Field(default=None, max_length=32)


class ProductPriceCreateRequest(APIModel):
    price_book_id: uuid.UUID
    product_id: uuid.UUID
    variant_id: uuid.UUID | None = None
    mrp: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    selling_price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    cost_price: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    valid_from: datetime
    valid_until: datetime | None = None
    source: str = Field(default="manual", min_length=1, max_length=32)

    @model_validator(mode="after")
    def validate_price(self) -> "ProductPriceCreateRequest":
        if self.selling_price > self.mrp:
            raise ValueError("sellingPrice cannot exceed mrp")
        if self.valid_until and self.valid_until <= self.valid_from:
            raise ValueError("validUntil must be after validFrom")
        return self


class ProductPriceResponse(APIModel):
    id: uuid.UUID
    price_book_id: uuid.UUID
    price_book_name: str
    product_id: uuid.UUID
    variant_id: uuid.UUID | None
    mrp: Decimal
    selling_price: Decimal
    cost_price: Decimal | None
    currency: str
    valid_from: datetime
    valid_until: datetime | None
    source: str
    created_at: datetime
    updated_at: datetime
    row_version: int


class ProductPriceListResponse(APIModel):
    items: list[ProductPriceResponse]


class ProductPriceListQuery(APIModel):
    product_id: uuid.UUID | None = None
    price_book_id: uuid.UUID | None = None
    active_at: datetime | None = None


class TaxRuleCreateRequest(APIModel):
    tax_code: str = Field(min_length=1, max_length=64)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    state_code: str | None = Field(default=None, max_length=8)
    rate: Decimal = Field(ge=0, le=100, max_digits=7, decimal_places=4)
    valid_from: date
    valid_until: date | None = None
    reverse_charge: bool = False
    metadata_json: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_window(self) -> "TaxRuleCreateRequest":
        if self.valid_until and self.valid_until < self.valid_from:
            raise ValueError("validUntil cannot be before validFrom")
        return self


class TaxRuleUpdateRequest(APIModel):
    rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=7, decimal_places=4)
    valid_from: date | None = None
    valid_until: date | None = None
    reverse_charge: bool | None = None
    metadata_json: dict[str, object] | None = None
    row_version: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_patch(self) -> "TaxRuleUpdateRequest":
        mutable_fields = self.model_fields_set - {"row_version"}
        if not mutable_fields:
            raise ValueError("At least one mutable field must be provided")
        non_nullable = {"rate", "valid_from", "reverse_charge", "metadata_json"}
        invalid = [
            field
            for field in non_nullable.intersection(mutable_fields)
            if getattr(self, field) is None
        ]
        if invalid:
            raise ValueError(
                f"These fields cannot be null: {', '.join(sorted(invalid))}"
            )
        return self


class TaxRuleResponse(APIModel):
    id: uuid.UUID
    tax_code: str
    country_code: str
    state_code: str | None
    rate: Decimal
    valid_from: date
    valid_until: date | None
    reverse_charge: bool
    metadata_json: dict[str, object] | list[object]
    created_at: datetime
    updated_at: datetime
    row_version: int


class TaxRuleListResponse(APIModel):
    items: list[TaxRuleResponse]


class TaxRuleListQuery(APIModel):
    tax_code: str | None = Field(default=None, min_length=1, max_length=64)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
