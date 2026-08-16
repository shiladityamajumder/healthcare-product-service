"""Catalogue reference-data contracts."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, ClassVar

from pydantic import Field, model_validator

from app.common.schemas import APIModel


class PatchRequest(APIModel):
    """Reject empty patches and explicit nulls for non-null database fields."""

    non_nullable_fields: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def validate_patch(self) -> "PatchRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        invalid = [
            field
            for field in self.non_nullable_fields.intersection(self.model_fields_set)
            if getattr(self, field) is None
        ]
        if invalid:
            raise ValueError(
                f"These fields cannot be null: {', '.join(sorted(invalid))}"
            )
        return self


class ReferenceListQuery(APIModel):
    search: str | None = Field(default=None, max_length=200)
    is_active: bool | None = None
    include_deleted: bool = False
    sort_by: str = "name"
    sort_order: str = Field(default="asc", pattern="^(asc|desc)$")


class BrandCreateRequest(APIModel):
    name: str = Field(min_length=1, max_length=255)
    slug: str | None = Field(default=None, max_length=255)
    description: str | None = None
    logo_file_id: uuid.UUID | None = None
    owner_organization_id: uuid.UUID | None = None
    is_active: bool = True


class BrandUpdateRequest(PatchRequest):
    non_nullable_fields = frozenset({"name", "slug", "is_active"})

    name: str | None = Field(default=None, min_length=1, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    logo_file_id: uuid.UUID | None = None
    owner_organization_id: uuid.UUID | None = None
    is_active: bool | None = None


class ManufacturerCreateRequest(APIModel):
    organization_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=255)
    legal_name: str | None = Field(default=None, max_length=255)
    license_number: str | None = Field(default=None, max_length=128)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    is_active: bool = True


class ManufacturerUpdateRequest(PatchRequest):
    non_nullable_fields = frozenset({"name", "country_code", "is_active"})
    organization_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    legal_name: str | None = Field(default=None, max_length=255)
    license_number: str | None = Field(default=None, max_length=128)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    is_active: bool | None = None


class CategoryCreateRequest(APIModel):
    parent_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=255)
    slug: str | None = Field(default=None, max_length=255)
    display_order: int = Field(default=0, ge=0)
    is_active: bool = True
    metadata_json: dict[str, Any] | list[Any] = Field(default_factory=dict)


class CategoryUpdateRequest(PatchRequest):
    non_nullable_fields = frozenset(
        {"name", "slug", "display_order", "is_active", "metadata_json"}
    )
    parent_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=255)
    display_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    metadata_json: dict[str, Any] | list[Any] | None = None


class SaltCreateRequest(APIModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    standard_code: str | None = Field(default=None, max_length=64)


class SaltUpdateRequest(PatchRequest):
    non_nullable_fields = frozenset({"name"})
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    standard_code: str | None = Field(default=None, max_length=64)


class DosageFormCreateRequest(APIModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    route_of_administration: str | None = Field(default=None, max_length=64)
    is_active: bool = True


class DosageFormUpdateRequest(PatchRequest):
    non_nullable_fields = frozenset({"code", "name", "is_active"})
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=128)
    route_of_administration: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None


class UnitCreateRequest(APIModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=64)
    dimension: str = Field(min_length=1, max_length=32)
    conversion_to_base: Decimal = Field(default=Decimal("1"), gt=0)


class UnitUpdateRequest(PatchRequest):
    non_nullable_fields = frozenset(
        {"code", "name", "dimension", "conversion_to_base"}
    )
    code: str | None = Field(default=None, min_length=1, max_length=32)
    name: str | None = Field(default=None, min_length=1, max_length=64)
    dimension: str | None = Field(default=None, min_length=1, max_length=32)
    conversion_to_base: Decimal | None = Field(default=None, gt=0)


class ReferenceResponse(APIModel):
    id: uuid.UUID
    resource_type: str
    name: str
    code: str | None = None
    slug: str | None = None
    description: str | None = None
    parent_id: uuid.UUID | None = None
    path: str | None = None
    level: int | None = None
    display_order: int | None = None
    is_active: bool | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    row_version: int


class ReferenceListResponse(APIModel):
    items: list[ReferenceResponse]


class CategoryTreeNode(APIModel):
    id: uuid.UUID
    name: str
    slug: str
    path: str
    level: int
    display_order: int
    is_active: bool
    children: list["CategoryTreeNode"] = Field(default_factory=list)


class CategoryTreeResponse(APIModel):
    items: list[CategoryTreeNode]


class ReferenceMessageResponse(APIModel):
    message: str
