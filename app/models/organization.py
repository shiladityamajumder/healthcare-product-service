"""Supporting organization/location mappings mirrored from healthcare_db.

Schema ownership remains in healthcare_db.
"""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    false,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, RecordMixin
from app.models.common import enum_column
from app.models.enums import ActiveStatus, VerificationStatus


class Organizations(AuditMixin):
    __tablename__ = "organizations"
    __table_args__ = (
        Index("ix_organization_organizations_tax_id", "tax_id"),
        Index("ix_organization_organizations_status", "status"),
        Index(
            "uq_organization_registration_active",
            "registration_number",
            unique=True,
            postgresql_where=text("registration_number IS NOT NULL AND is_deleted = false"),
        ),
        {"schema": "organization"},
    )

    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    trade_name: Mapped[str | None] = mapped_column(String(255))
    organization_type: Mapped[str] = mapped_column(String(32), nullable=False)
    tax_id: Mapped[str | None] = mapped_column(String(64))
    registration_number: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[ActiveStatus] = mapped_column(
        enum_column(ActiveStatus), nullable=False, server_default=ActiveStatus.ACTIVE.value
    )
    metadata_json: Mapped[dict | list] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class Locations(AuditMixin):
    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="organization_location_code"),
        Index("ix_organization_locations_organization_id", "organization_id"),
        Index("ix_organization_locations_postal_code", "postal_code"),
        {"schema": "organization"},
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organization.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    location_type: Mapped[str] = mapped_column(String(32), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    address_json: Mapped[dict | list] = mapped_column(JSONB, nullable=False)
    postal_code: Mapped[str | None] = mapped_column(String(16))
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default="Asia/Kolkata"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    hfr_id: Mapped[str | None] = mapped_column(String(128))
    geo_metadata: Mapped[dict | list] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class Departments(AuditMixin):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="organization_department_code"),
        Index("ix_organization_departments_organization_id", "organization_id"),
        {"schema": "organization"},
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organization.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization.departments.id", ondelete="SET NULL")
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())


class Memberships(RecordMixin):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="organization_user_membership"),
        Index("ix_organization_memberships_organization_id", "organization_id"),
        Index("ix_organization_memberships_user_id", "user_id"),
        Index("ix_organization_memberships_manager_user_id", "manager_user_id"),
        CheckConstraint("left_at IS NULL OR joined_at IS NULL OR left_at >= joined_at", name="employment_dates"),
        {"schema": "organization"},
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organization.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.users.id", ondelete="CASCADE"), nullable=False
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization.locations.id", ondelete="SET NULL")
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization.departments.id", ondelete="SET NULL")
    )
    employee_code: Mapped[str | None] = mapped_column(String(64))
    designation: Mapped[str | None] = mapped_column(String(128))
    manager_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.users.id", ondelete="SET NULL")
    )
    joined_at: Mapped[date | None] = mapped_column(Date)
    left_at: Mapped[date | None] = mapped_column(Date)
    status: Mapped[ActiveStatus] = mapped_column(
        enum_column(ActiveStatus), nullable=False, server_default=ActiveStatus.ACTIVE.value
    )


class Licenses(AuditMixin):
    __tablename__ = "licenses"
    __table_args__ = (
        UniqueConstraint("license_type", "license_number", name="license_type_number"),
        Index("ix_organization_licenses_organization_id", "organization_id"),
        Index("ix_organization_licenses_location_id", "location_id"),
        Index("ix_organization_licenses_expires_at", "expires_at"),
        CheckConstraint("expires_at IS NULL OR issued_at IS NULL OR expires_at >= issued_at", name="license_dates"),
        {"schema": "organization"},
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organization.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization.locations.id", ondelete="SET NULL")
    )
    license_type: Mapped[str] = mapped_column(String(64), nullable=False)
    license_number: Mapped[str] = mapped_column(String(128), nullable=False)
    issued_by: Mapped[str | None] = mapped_column(String(255))
    issued_at: Mapped[date | None] = mapped_column(Date)
    expires_at: Mapped[date | None] = mapped_column(Date)
    document_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("platform.file_objects.id", ondelete="SET NULL")
    )
    verification_status: Mapped[VerificationStatus] = mapped_column(
        enum_column(VerificationStatus),
        nullable=False,
        server_default=VerificationStatus.PENDING.value,
    )


class OrganizationBankAccounts(AuditMixin):
    __tablename__ = "bank_accounts"
    __table_args__ = (
        Index("ix_organization_bank_accounts_organization_id", "organization_id"),
        Index(
            "uq_organization_primary_bank_active",
            "organization_id",
            unique=True,
            postgresql_where=text("is_primary = true AND is_deleted = false"),
        ),
        {"schema": "organization"},
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organization.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    account_holder_name: Mapped[str] = mapped_column(String(255), nullable=False)
    account_number_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    account_number_last4: Mapped[str] = mapped_column(String(4), nullable=False)
    ifsc_code: Mapped[str] = mapped_column(String(16), nullable=False)
    bank_name: Mapped[str | None] = mapped_column(String(128))
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    verification_status: Mapped[VerificationStatus] = mapped_column(
        enum_column(VerificationStatus),
        nullable=False,
        server_default=VerificationStatus.PENDING.value,
    )
