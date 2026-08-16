"""Runtime ORM mappings mirrored from healthcare_db.

Do not evolve these tables here; update healthcare_db migrations first.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, RecordMixin
from app.models.common import enum_column
from app.models.enums import ProductStatus, ProductType


class Brands(AuditMixin):
    __tablename__ = "brands"
    __table_args__ = (
        Index(
            "uq_catalog_brands_name_active",
            "name",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        Index(
            "uq_catalog_brands_slug_active",
            "slug",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        {"schema": "catalog"},
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    logo_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("platform.file_objects.id", ondelete="SET NULL")
    )
    owner_organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization.organizations.id", ondelete="SET NULL")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())


class Manufacturers(AuditMixin):
    __tablename__ = "manufacturers"
    __table_args__ = (
        Index("ix_catalog_manufacturers_name", "name"),
        Index(
            "uq_catalog_manufacturers_license_active",
            "license_number",
            unique=True,
            postgresql_where=text("license_number IS NOT NULL AND is_deleted = false"),
        ),
        {"schema": "catalog"},
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization.organizations.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(255))
    license_number: Mapped[str | None] = mapped_column(String(128))
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, server_default="IN")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())


class Categories(AuditMixin):
    __tablename__ = "categories"
    __table_args__ = (
        Index("ix_catalog_categories_parent_id", "parent_id"),
        Index(
            "uq_catalog_categories_slug_active",
            "slug",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        Index("ix_catalog_categories_path", "path"),
        CheckConstraint("level >= 0", name="level_nonnegative"),
        CheckConstraint("display_order >= 0", name="display_order_nonnegative"),
        {"schema": "catalog"},
    )

    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.categories.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), nullable=False)
    path: Mapped[str] = mapped_column(String(1024), nullable=False)
    level: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    metadata_json: Mapped[dict | list] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class Salts(AuditMixin):
    __tablename__ = "salts"
    __table_args__ = (
        Index(
            "uq_catalog_salts_normalized_active",
            "normalized_name",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        Index("ix_catalog_salts_name", "name"),
        {"schema": "catalog"},
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    standard_code: Mapped[str | None] = mapped_column(String(64))


class DosageForms(AuditMixin):
    __tablename__ = "dosage_forms"
    __table_args__ = (
        Index(
            "uq_catalog_dosage_forms_code_active",
            "code",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        {"schema": "catalog"},
    )

    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    route_of_administration: Mapped[str | None] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())


class UnitsOfMeasure(AuditMixin):
    __tablename__ = "units_of_measure"
    __table_args__ = (
        Index(
            "uq_catalog_uom_code_active",
            "code",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        {"schema": "catalog"},
    )

    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    dimension: Mapped[str] = mapped_column(String(32), nullable=False)
    conversion_to_base: Mapped[Decimal] = mapped_column(
        Numeric(18, 8), nullable=False, server_default=text("1")
    )


class Products(AuditMixin):
    __tablename__ = "products"
    __table_args__ = (
        Index(
            "uq_catalog_products_sku_active",
            "sku",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        Index(
            "uq_catalog_products_slug_active",
            "slug",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        Index("ix_catalog_products_brand_id", "brand_id"),
        Index("ix_catalog_products_manufacturer_id", "manufacturer_id"),
        Index("ix_catalog_products_category_id", "category_id"),
        Index("ix_catalog_products_status_type", "status", "product_type"),
        CheckConstraint(
            "return_window_days IS NULL OR return_window_days >= 0",
            name="return_window_nonnegative",
        ),
        {"schema": "catalog"},
    )

    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(255))
    slug: Mapped[str] = mapped_column(String(255), nullable=False)
    brand_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.brands.id", ondelete="SET NULL")
    )
    manufacturer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.manufacturers.id", ondelete="SET NULL")
    )
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.categories.id", ondelete="SET NULL")
    )
    product_type: Mapped[ProductType] = mapped_column(enum_column(ProductType), nullable=False)
    dosage_form_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.dosage_forms.id", ondelete="SET NULL")
    )
    strength_display: Mapped[str | None] = mapped_column(String(128))
    pack_size_display: Mapped[str | None] = mapped_column(String(128))
    prescription_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false()
    )
    schedule_class: Mapped[str | None] = mapped_column(String(32))
    is_returnable: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    return_window_days: Mapped[int | None] = mapped_column(Integer)
    tax_code: Mapped[str | None] = mapped_column(String(64))
    hsn_code: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[ProductStatus] = mapped_column(
        enum_column(ProductStatus), nullable=False, server_default=ProductStatus.DRAFT.value
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discontinued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    search_keywords: Mapped[list | dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )


class ProductVariants(AuditMixin):
    __tablename__ = "product_variants"
    __table_args__ = (
        Index("ix_catalog_product_variants_product_id", "product_id"),
        Index(
            "uq_catalog_variant_sku_active",
            "variant_sku",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        CheckConstraint("pack_quantity > 0", name="pack_quantity_positive"),
        {"schema": "catalog"},
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    variant_sku: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    strength_display: Mapped[str | None] = mapped_column(String(128))
    pack_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    pack_uom_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.units_of_measure.id", ondelete="SET NULL")
    )
    status: Mapped[ProductStatus] = mapped_column(
        enum_column(ProductStatus), nullable=False, server_default=ProductStatus.DRAFT.value
    )
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())


class ProductIdentifiers(RecordMixin):
    __tablename__ = "product_identifiers"
    __table_args__ = (
        UniqueConstraint("identifier_type", "identifier_value", name="product_identifier"),
        Index("ix_catalog_product_identifiers_product_id", "product_id"),
        Index("ix_catalog_product_identifiers_variant_id", "variant_id"),
        CheckConstraint(
            "product_id IS NOT NULL OR variant_id IS NOT NULL",
            name="product_or_variant_required",
        ),
        {"schema": "catalog"},
    )

    product_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE")
    )
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.product_variants.id", ondelete="CASCADE")
    )
    identifier_type: Mapped[str] = mapped_column(String(32), nullable=False)
    identifier_value: Mapped[str] = mapped_column(String(128), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())


class ProductSalts(RecordMixin):
    __tablename__ = "product_salts"
    __table_args__ = (
        UniqueConstraint("product_id", "salt_id", "sequence", name="product_salt_sequence"),
        Index("ix_catalog_product_salts_product_id", "product_id"),
        Index("ix_catalog_product_salts_salt_id", "salt_id"),
        CheckConstraint("sequence > 0", name="sequence_positive"),
        {"schema": "catalog"},
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    salt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.salts.id", ondelete="RESTRICT"), nullable=False
    )
    strength: Mapped[str | None] = mapped_column(String(128))
    sequence: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("1"))


class ProductAttributes(RecordMixin):
    __tablename__ = "product_attributes"
    __table_args__ = (
        UniqueConstraint("product_id", "attribute_key", name="product_attribute"),
        Index("ix_catalog_product_attributes_product_id", "product_id"),
        Index("ix_catalog_product_attributes_filterable", "attribute_key", "is_filterable"),
        {"schema": "catalog"},
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    attribute_key: Mapped[str] = mapped_column(String(128), nullable=False)
    attribute_value: Mapped[dict | list] = mapped_column(JSONB, nullable=False)
    is_filterable: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())


class ProductMedia(AuditMixin):
    __tablename__ = "product_media"
    __table_args__ = (
        Index("ix_catalog_product_media_product_id", "product_id"),
        Index("ix_catalog_product_media_variant_id", "variant_id"),
        Index("ix_catalog_product_media_file_object_id", "file_object_id"),
        Index(
            "uq_catalog_primary_product_media_active",
            "product_id",
            unique=True,
            postgresql_where=text(
                "variant_id IS NULL AND is_primary = true AND is_deleted = false"
            ),
        ),
        CheckConstraint("display_order >= 0", name="display_order_nonnegative"),
        {"schema": "catalog"},
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.product_variants.id", ondelete="CASCADE")
    )
    media_type: Mapped[str] = mapped_column(String(32), nullable=False)
    file_object_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("platform.file_objects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    alt_text: Mapped[str | None] = mapped_column(String(255))
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())


class ProductRelationships(RecordMixin):
    __tablename__ = "product_relationships"
    __table_args__ = (
        UniqueConstraint(
            "source_product_id", "target_product_id", "relationship_type", name="product_relationship"
        ),
        Index("ix_catalog_product_relationships_source", "source_product_id"),
        Index("ix_catalog_product_relationships_target", "target_product_id"),
        CheckConstraint("source_product_id <> target_product_id", name="not_self_referential"),
        CheckConstraint("priority >= 0", name="priority_nonnegative"),
        {"schema": "catalog"},
    )

    source_product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    target_product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    relationship_type: Mapped[str] = mapped_column(String(32), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    metadata_json: Mapped[dict | list] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class ProductRegulatory(AuditMixin):
    __tablename__ = "product_regulatory"
    __table_args__ = (
        Index(
            "uq_catalog_product_regulatory_active",
            "product_id",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        CheckConstraint(
            "max_order_quantity IS NULL OR max_order_quantity > 0",
            name="max_order_quantity_positive",
        ),
        {"schema": "catalog"},
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    drug_license_category: Mapped[str | None] = mapped_column(String(64))
    storage_conditions: Mapped[str | None] = mapped_column(Text)
    controlled_substance: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false()
    )
    max_order_quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    requires_cold_chain: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false()
    )
    requires_age_verification: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false()
    )
    narcotic_register_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false()
    )
    regulatory_metadata: Mapped[dict | list] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class ProductContent(AuditMixin):
    __tablename__ = "product_content"
    __table_args__ = (
        UniqueConstraint("product_id", "locale", "content_type", name="product_locale_content"),
        Index("ix_catalog_product_content_product_id", "product_id"),
        {"schema": "catalog"},
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    locale: Mapped[str] = mapped_column(String(16), nullable=False, server_default="en-IN")
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str | None] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    structured_content: Mapped[dict | list] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class SubstitutionGroups(AuditMixin):
    __tablename__ = "substitution_groups"
    __table_args__ = (
        Index("ix_catalog_substitution_groups_salt_signature", "salt_signature"),
        {"schema": "catalog"},
    )

    salt_signature: Mapped[str] = mapped_column(String(512), nullable=False)
    dosage_form_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.dosage_forms.id", ondelete="SET NULL")
    )
    strength_signature: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())


class SubstitutionGroupProducts(RecordMixin):
    __tablename__ = "substitution_group_products"
    __table_args__ = (
        UniqueConstraint("group_id", "product_id", name="substitution_group_product"),
        Index("ix_catalog_substitution_group_products_product", "product_id"),
        {"schema": "catalog"},
    )

    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.substitution_groups.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
