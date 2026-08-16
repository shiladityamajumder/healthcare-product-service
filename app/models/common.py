from __future__ import annotations

from enum import StrEnum
from typing import TypeVar

from sqlalchemy import Enum as SAEnum

E = TypeVar("E", bound=StrEnum)


def enum_column(enum_class: type[E], *, name: str | None = None) -> SAEnum:
    """Portable VARCHAR-backed enum with a database CHECK constraint."""
    max_length = max(len(member.value) for member in enum_class)
    return SAEnum(
        enum_class,
        name=name or enum_class.__name__.lower(),
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        values_callable=lambda cls: [member.value for member in cls],
        length=max(16, max_length),
    )
