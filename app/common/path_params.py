"""Reusable camelCase path aliases with snake_case Python variable names."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Path

ProductIdPath = Annotated[uuid.UUID, Path(alias="productId")]
WarehouseIdPath = Annotated[uuid.UUID, Path(alias="warehouseId")]
EntityIdPath = Annotated[uuid.UUID, Path(alias="entityId")]
ReservationIdPath = Annotated[uuid.UUID, Path(alias="reservationId")]
HoldIdPath = Annotated[uuid.UUID, Path(alias="holdId")]
TransferIdPath = Annotated[uuid.UUID, Path(alias="transferId")]
PriceBookIdPath = Annotated[uuid.UUID, Path(alias="priceBookId")]
TaxRuleIdPath = Annotated[uuid.UUID, Path(alias="taxRuleId")]
