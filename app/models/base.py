"""Schema-accurate ORM base mappings.

Database schema ownership and migrations remain exclusively in healthcare_db.
This service never calls metadata.create_all().
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, MetaData, false, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column


def _schema_token(_constraint: Any, table: Any) -> str:
    """Return a deterministic schema token for constraint names."""
    return str(table.schema or "public")


NAMING_CONVENTION: dict[str, Any] = {
    "schema_token": _schema_token,
    "ix": "ix_%(schema_token)s_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(schema_token)s_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(schema_token)s_%(table_name)s_%(constraint_name)s",
    "fk": (
        "fk_%(schema_token)s_%(table_name)s_%(column_0_N_name)s_"
        "%(referred_table_name)s"
    ),
    "pk": "pk_%(schema_token)s_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class TimestampMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ActorAuditMixin:
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )


class SoftDeleteMixin:
    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=false(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )


class VersionedMixin:
    row_version: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=1,
        server_default=text("1"),
    )

    @declared_attr.directive
    def __mapper_args__(cls) -> dict[str, Any]:
        return {
            "version_id_col": cls.row_version,
            "version_id_generator": lambda current: (current or 0) + 1,
        }


class AuditMixin(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    ActorAuditMixin,
    SoftDeleteMixin,
    VersionedMixin,
    Base,
):
    """Mutable master/entity record with soft-delete and optimistic locking."""

    __abstract__ = True


class RecordMixin(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    ActorAuditMixin,
    VersionedMixin,
    Base,
):
    """Mutable transactional record that must not be soft-deleted."""

    __abstract__ = True


class ImmutableRecordMixin(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only record. Updates and deletes should be prohibited by policy."""

    __abstract__ = True
