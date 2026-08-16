"""Product request, response, filtering, and event-ready contracts."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import Field, field_validator, model_validator

from app.common.schemas import APIModel
from app.models.enums import ProductStatus, ProductType


class SortOrder(StrEnum):
    ASC = "asc"
    DESC = "desc"


class ProductIdentifierInput(APIModel):
    identifier_type: str = Field(min_length=1, max_length=32)
    identifier_value: str = Field(min_length=1, max_length=128)
    is_primary: bool = False


class ProductSaltInput(APIModel):
    salt_id: uuid.UUID
    strength: str | None = Field(default=None, max_length=128)
    sequence: int = Field(default=1, ge=1, le=32767)


class ProductAttributeInput(APIModel):
    attribute_key: str = Field(min_length=1, max_length=128)
    attribute_value: dict[str, Any] | list[Any]
    is_filterable: bool = False


class ProductContentInput(APIModel):
    locale: str = Field(default="en-IN", min_length=2, max_length=16)
    content_type: str = Field(min_length=1, max_length=64)
    title: str | None = Field(default=None, max_length=255)
    body: str = Field(min_length=1)
    structured_content: dict[str, Any] | list[Any] = Field(default_factory=dict)


class ProductMediaInput(APIModel):
    variant_id: uuid.UUID | None = None
    media_type: str = Field(min_length=1, max_length=32)
    file_object_id: uuid.UUID
    alt_text: str | None = Field(default=None, max_length=255)
    display_order: int = Field(default=0, ge=0)
    is_primary: bool = False


class ProductRegulatoryInput(APIModel):
    drug_license_category: str | None = Field(default=None, max_length=64)
    storage_conditions: str | None = None
    controlled_substance: bool = False
    max_order_quantity: Decimal | None = Field(default=None, gt=0)
    requires_cold_chain: bool = False
    requires_age_verification: bool = False
    narcotic_register_required: bool = False
    regulatory_metadata: dict[str, Any] | list[Any] = Field(default_factory=dict)


class ProductVariantInput(APIModel):
    variant_sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    strength_display: str | None = Field(default=None, max_length=128)
    pack_quantity: Decimal = Field(gt=0)
    pack_uom_id: uuid.UUID | None = None
    status: ProductStatus = ProductStatus.DRAFT
    is_default: bool = False


class CreateProductRequest(APIModel):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    display_name: str | None = Field(default=None, max_length=255)
    slug: str | None = Field(default=None, max_length=255)
    brand_id: uuid.UUID | None = None
    manufacturer_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    product_type: ProductType
    dosage_form_id: uuid.UUID | None = None
    strength_display: str | None = Field(default=None, max_length=128)
    pack_size_display: str | None = Field(default=None, max_length=128)
    prescription_required: bool = False
    schedule_class: str | None = Field(default=None, max_length=32)
    is_returnable: bool = True
    return_window_days: int | None = Field(default=None, ge=0)
    tax_code: str | None = Field(default=None, max_length=64)
    hsn_code: str | None = Field(default=None, max_length=32)
    status: ProductStatus = ProductStatus.DRAFT
    search_keywords: list[str] = Field(default_factory=list, max_length=100)
    variants: list[ProductVariantInput] = Field(default_factory=list, max_length=100)
    identifiers: list[ProductIdentifierInput] = Field(default_factory=list, max_length=50)
    salts: list[ProductSaltInput] = Field(default_factory=list, max_length=30)
    attributes: list[ProductAttributeInput] = Field(default_factory=list, max_length=100)
    content: list[ProductContentInput] = Field(default_factory=list, max_length=50)
    media: list[ProductMediaInput] = Field(default_factory=list, max_length=50)
    regulatory: ProductRegulatoryInput | None = None

    @field_validator("sku")
    @classmethod
    def normalize_sku(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("search_keywords")
    @classmethod
    def normalize_keywords(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(item.strip() for item in values if item.strip()))

    @model_validator(mode="after")
    def validate_return_policy(self) -> "CreateProductRequest":
        if not self.is_returnable and self.return_window_days not in (None, 0):
            raise ValueError("returnWindowDays must be empty or zero when isReturnable is false")
        if sum(item.is_default for item in self.variants) > 1:
            raise ValueError("Only one product variant can be the default")
        if sum(item.is_primary and item.variant_id is None for item in self.media) > 1:
            raise ValueError("Only one product-level media item can be primary")
        return self


class UpdateProductRequest(APIModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    display_name: str | None = Field(default=None, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=255)
    brand_id: uuid.UUID | None = None
    manufacturer_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    dosage_form_id: uuid.UUID | None = None
    strength_display: str | None = Field(default=None, max_length=128)
    pack_size_display: str | None = Field(default=None, max_length=128)
    prescription_required: bool | None = None
    schedule_class: str | None = Field(default=None, max_length=32)
    is_returnable: bool | None = None
    return_window_days: int | None = Field(default=None, ge=0)
    tax_code: str | None = Field(default=None, max_length=64)
    hsn_code: str | None = Field(default=None, max_length=32)
    status: ProductStatus | None = None
    search_keywords: list[str] | None = Field(default=None, max_length=100)
    expected_row_version: int | None = Field(default=None, ge=1)

    @field_validator("search_keywords")
    @classmethod
    def normalize_updated_keywords(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        return list(dict.fromkeys(item.strip() for item in values if item.strip()))

    @model_validator(mode="after")
    def reject_empty_or_null_required_patch(self) -> "UpdateProductRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        non_nullable = {
            "name",
            "slug",
            "prescription_required",
            "is_returnable",
            "status",
            "search_keywords",
        }
        null_fields = [
            field
            for field in non_nullable.intersection(self.model_fields_set)
            if getattr(self, field) is None
        ]
        if null_fields:
            raise ValueError(
                f"These fields cannot be null: {', '.join(sorted(null_fields))}"
            )
        return self


class BulkProductStatusRequest(APIModel):
    product_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    status: ProductStatus


class ReplaceProductDetailsRequest(APIModel):
    variants: list[ProductVariantInput] | None = Field(default=None, max_length=100)
    identifiers: list[ProductIdentifierInput] | None = Field(default=None, max_length=50)
    salts: list[ProductSaltInput] | None = Field(default=None, max_length=30)
    attributes: list[ProductAttributeInput] | None = Field(default=None, max_length=100)
    content: list[ProductContentInput] | None = Field(default=None, max_length=50)
    media: list[ProductMediaInput] | None = Field(default=None, max_length=50)
    regulatory: ProductRegulatoryInput | None = None

    @model_validator(mode="after")
    def reject_empty_replacement(self) -> "ReplaceProductDetailsRequest":
        if not self.model_fields_set:
            raise ValueError("At least one detail collection must be provided")
        return self


class ProductListFilters(APIModel):
    search: str | None = Field(default=None, max_length=1000)
    status: ProductStatus | None = None
    product_type: ProductType | None = None
    category_id: uuid.UUID | None = None
    brand_id: uuid.UUID | None = None
    manufacturer_id: uuid.UUID | None = None
    warehouse_id: uuid.UUID | None = None
    prescription_required: bool | None = None
    in_stock: bool | None = None
    include_inactive: bool = False
    include_deleted: bool = False
    created_from: datetime | None = None
    created_to: datetime | None = None
    updated_from: datetime | None = None
    updated_to: datetime | None = None
    sort_by: str = "createdAt"
    sort_order: SortOrder = SortOrder.DESC

    @model_validator(mode="after")
    def validate_ranges(self) -> "ProductListFilters":
        if self.created_from and self.created_to and self.created_from > self.created_to:
            raise ValueError("createdFrom cannot be after createdTo")
        if self.updated_from and self.updated_to and self.updated_from > self.updated_to:
            raise ValueError("updatedFrom cannot be after updatedTo")
        return self


class ProductSearchRequest(ProductListFilters):
    search: str = Field(min_length=2, max_length=1000)
    available_only: bool = False
    include_out_of_stock: bool = True
    exact_code_match: bool = False


class ProductVariantResponse(APIModel):
    id: uuid.UUID
    variant_sku: str
    name: str
    strength_display: str | None
    pack_quantity: Decimal
    pack_uom_id: uuid.UUID | None
    status: ProductStatus
    is_default: bool
    row_version: int


class ProductIdentifierResponse(APIModel):
    id: uuid.UUID
    identifier_type: str
    identifier_value: str
    is_primary: bool


class ProductSaltResponse(APIModel):
    id: uuid.UUID
    salt_id: uuid.UUID
    salt_name: str | None = None
    strength: str | None
    sequence: int


class ProductAttributeResponse(APIModel):
    id: uuid.UUID
    attribute_key: str
    attribute_value: dict[str, Any] | list[Any]
    is_filterable: bool


class ProductContentResponse(APIModel):
    id: uuid.UUID
    locale: str
    content_type: str
    title: str | None
    body: str
    structured_content: dict[str, Any] | list[Any]


class ProductMediaResponse(APIModel):
    id: uuid.UUID
    variant_id: uuid.UUID | None
    media_type: str
    file_object_id: uuid.UUID
    alt_text: str | None
    display_order: int
    is_primary: bool


class ProductRegulatoryResponse(ProductRegulatoryInput):
    id: uuid.UUID


class ProductSummaryResponse(APIModel):
    id: uuid.UUID
    sku: str
    name: str
    display_name: str | None
    slug: str
    product_type: ProductType
    status: ProductStatus
    brand_id: uuid.UUID | None
    brand_name: str | None = None
    manufacturer_id: uuid.UUID | None
    manufacturer_name: str | None = None
    category_id: uuid.UUID | None
    category_name: str | None = None
    prescription_required: bool
    available_quantity: Decimal = Decimal("0")
    created_at: datetime
    updated_at: datetime
    row_version: int


class ProductResponse(ProductSummaryResponse):
    dosage_form_id: uuid.UUID | None
    strength_display: str | None
    pack_size_display: str | None
    schedule_class: str | None
    is_returnable: bool
    return_window_days: int | None
    tax_code: str | None
    hsn_code: str | None
    published_at: datetime | None
    discontinued_at: datetime | None
    search_keywords: list[Any] | dict[str, Any]
    is_deleted: bool
    variants: list[ProductVariantResponse] = Field(default_factory=list)
    identifiers: list[ProductIdentifierResponse] = Field(default_factory=list)
    salts: list[ProductSaltResponse] = Field(default_factory=list)
    attributes: list[ProductAttributeResponse] = Field(default_factory=list)
    content: list[ProductContentResponse] = Field(default_factory=list)
    media: list[ProductMediaResponse] = Field(default_factory=list)
    regulatory: ProductRegulatoryResponse | None = None


class ProductListResponse(APIModel):
    items: list[ProductSummaryResponse]


class BulkStatusResponse(APIModel):
    updated_count: int
    product_ids: list[uuid.UUID]


class MessageResponse(APIModel):
    message: str
