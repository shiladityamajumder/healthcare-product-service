"""Future domain-event contracts; no broker dependency is installed."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Protocol

from app.common.schemas import APIModel


class EventName(StrEnum):
    """Stable lowercase event names reserved by the product service."""

    PRODUCT_CREATED = "product.created"
    PRODUCT_UPDATED = "product.updated"
    PRODUCT_DEACTIVATED = "product.deactivated"
    INVENTORY_CREATED = "inventory.created"
    INVENTORY_ADJUSTED = "inventory.adjusted"
    INVENTORY_LOW = "inventory.low"
    INVENTORY_OUT_OF_STOCK = "inventory.out-of-stock"


class DomainEvent(APIModel):
    """Broker-neutral event envelope for a future transactional outbox."""

    event_id: uuid.UUID
    event_name: EventName
    event_version: int = 1
    occurred_at: datetime
    aggregate_id: uuid.UUID
    payload: dict[str, Any]


class ProductLifecyclePayload(APIModel):
    """Common product lifecycle data for create/update/deactivate events."""

    product_id: uuid.UUID
    sku: str
    status: str
    row_version: int
    actor_user_id: uuid.UUID | None = None


class InventoryCreatedPayload(APIModel):
    """Initial lot/balance receipt data."""

    product_id: uuid.UUID
    warehouse_id: uuid.UUID
    bin_id: uuid.UUID
    lot_id: uuid.UUID
    quantity: Decimal
    actor_user_id: uuid.UUID | None = None


class InventoryAdjustedPayload(APIModel):
    """Signed stock adjustment data."""

    product_id: uuid.UUID
    warehouse_id: uuid.UUID
    bin_id: uuid.UUID
    lot_id: uuid.UUID
    quantity_delta: Decimal
    current_on_hand_quantity: Decimal
    actor_user_id: uuid.UUID | None = None


class InventoryThresholdPayload(APIModel):
    """Low/out-of-stock threshold event data."""

    product_id: uuid.UUID
    warehouse_id: uuid.UUID
    available_quantity: Decimal
    minimum_quantity: Decimal | None = None


class DomainEventPublisher(Protocol):
    """Extension point for an outbox relay or broker adapter."""

    async def publish(self, events: list[DomainEvent]) -> None: ...
