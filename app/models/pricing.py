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
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, ImmutableRecordMixin, RecordMixin


class PriceBooks(AuditMixin):
    __tablename__ = "price_books"
    __table_args__ = (
        Index("ix_pricing_price_books_status", "status"),
        Index("ix_pricing_price_books_scope", "channel", "region_code", "seller_id"),
        CheckConstraint("valid_until IS NULL OR valid_until > valid_from", name="valid_window"),
        {"schema": "pricing"},
    )

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    region_code: Mapped[str | None] = mapped_column(String(64))
    seller_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("warehouse.warehouses.id", ondelete="SET NULL")
    )
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="draft")


class ProductPrices(RecordMixin):
    __tablename__ = "product_prices"
    __table_args__ = (
        UniqueConstraint("price_book_id", "product_id", "variant_id", "valid_from", name="price_window", postgresql_nulls_not_distinct=True),
        Index("ix_pricing_product_prices_price_book", "price_book_id"),
        Index("ix_pricing_product_prices_product", "product_id", "variant_id"),
        CheckConstraint("mrp >= 0", name="mrp_nonnegative"),
        CheckConstraint("selling_price >= 0", name="selling_price_nonnegative"),
        CheckConstraint("cost_price IS NULL OR cost_price >= 0", name="cost_price_nonnegative"),
        CheckConstraint("selling_price <= mrp", name="selling_not_above_mrp"),
        CheckConstraint("valid_until IS NULL OR valid_until > valid_from", name="valid_window"),
        {"schema": "pricing"},
    )

    price_book_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pricing.price_books.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.products.id", ondelete="CASCADE"), nullable=False
    )
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("catalog.product_variants.id", ondelete="CASCADE")
    )
    mrp: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(32), nullable=False, server_default="manual")


class TaxRules(AuditMixin):
    __tablename__ = "tax_rules"
    __table_args__ = (
        Index("ix_pricing_tax_rules_code_region", "tax_code", "country_code", "state_code"),
        CheckConstraint("rate >= 0 AND rate <= 100", name="rate_range"),
        CheckConstraint("valid_until IS NULL OR valid_until >= valid_from", name="valid_window"),
        {"schema": "pricing"},
    )

    tax_code: Mapped[str] = mapped_column(String(64), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, server_default="IN")
    state_code: Mapped[str | None] = mapped_column(String(8))
    rate: Mapped[Decimal] = mapped_column(Numeric(7, 4), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date)
    reverse_charge: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    metadata_json: Mapped[dict | list] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))


class Promotions(AuditMixin):
    __tablename__ = "promotions"
    __table_args__ = (
        Index("uq_pricing_promotions_code_active", "code", unique=True, postgresql_where=text("is_deleted = false")),
        Index("ix_pricing_promotions_status_window", "status", "starts_at", "ends_at"),
        CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="valid_window"),
        CheckConstraint("budget_amount IS NULL OR budget_amount >= 0", name="budget_nonnegative"),
        CheckConstraint("usage_limit IS NULL OR usage_limit > 0", name="usage_limit_positive"),
        CheckConstraint("per_user_limit IS NULL OR per_user_limit > 0", name="per_user_limit_positive"),
        {"schema": "pricing"},
    )

    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    promotion_type: Mapped[str] = mapped_column(String(32), nullable=False)
    stackability_group: Mapped[str | None] = mapped_column(String(64))
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    budget_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    usage_limit: Mapped[int | None] = mapped_column(Integer)
    per_user_limit: Mapped[int | None] = mapped_column(Integer)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="draft")
    exclusive: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")


class PromotionVersions(RecordMixin):
    __tablename__ = "promotion_versions"
    __table_args__ = (
        UniqueConstraint("promotion_id", "version_no", name="promotion_version"),
        Index("ix_pricing_promotion_versions_promotion", "promotion_id"),
        CheckConstraint("version_no > 0", name="version_positive"),
        {"schema": "pricing"},
    )

    promotion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pricing.promotions.id", ondelete="CASCADE"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    rules: Mapped[dict | list] = mapped_column(JSONB, nullable=False)
    benefits: Mapped[dict | list] = mapped_column(JSONB, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CouponCodes(AuditMixin):
    __tablename__ = "coupon_codes"
    __table_args__ = (
        Index("uq_pricing_coupon_code_active", "code", unique=True, postgresql_where=text("is_deleted = false")),
        Index("ix_pricing_coupon_codes_promotion", "promotion_id"),
        CheckConstraint("max_redemptions IS NULL OR max_redemptions > 0", name="max_redemptions_positive"),
        {"schema": "pricing"},
    )

    promotion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pricing.promotions.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    max_redemptions: Mapped[int | None] = mapped_column(Integer)
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.users.id", ondelete="CASCADE")
    )
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())


class PromotionRedemptions(ImmutableRecordMixin):
    __tablename__ = "promotion_redemptions"
    __table_args__ = (
        Index("ix_pricing_redemptions_promotion_user", "promotion_id", "user_id"),
        Index("ix_pricing_redemptions_order", "order_id"),
        CheckConstraint("discount_amount >= 0", name="discount_nonnegative"),
        {"schema": "pricing"},
    )

    promotion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pricing.promotions.id", ondelete="RESTRICT"), nullable=False
    )
    promotion_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pricing.promotion_versions.id", ondelete="SET NULL")
    )
    coupon_code_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pricing.coupon_codes.id", ondelete="SET NULL")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.users.id", ondelete="RESTRICT"), nullable=False
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    redeemed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)


class PricingEvaluations(ImmutableRecordMixin):
    __tablename__ = "pricing_evaluations"
    __table_args__ = (
        Index("ix_pricing_evaluations_reference", "reference_type", "reference_id"),
        Index("ix_pricing_evaluations_user_time", "user_id", "created_at"),
        {"schema": "pricing"},
    )

    reference_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reference_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    request_payload: Mapped[dict | list] = mapped_column(JSONB, nullable=False)
    response_snapshot: Mapped[dict | list] = mapped_column(JSONB, nullable=False)
    rule_version: Mapped[str] = mapped_column(String(64), nullable=False)
