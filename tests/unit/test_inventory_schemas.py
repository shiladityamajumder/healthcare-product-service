from datetime import date, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.modules.inventory.schemas import (
    InventoryAdjustmentRequest,
    InventoryLotCreateRequest,
    InventoryRelocationRequest,
    StockTransferCreateRequest,
)

UUID = "a05f8dd9-b347-4dad-97b4-d87abec62a01"
UUID2 = "b05f8dd9-b347-4dad-97b4-d87abec62a02"


def test_inventory_adjustment_rejects_zero_delta() -> None:
    with pytest.raises(ValidationError):
        InventoryAdjustmentRequest(
            warehouse_id=UUID,
            bin_id=UUID,
            lot_id=UUID,
            quantity_delta=Decimal("0"),
            reason_code="count",
            idempotency_key="12345678",
        )


def test_inventory_lot_rejects_expiry_before_manufacture() -> None:
    today = date.today()
    with pytest.raises(ValidationError, match="expiresAt"):
        InventoryLotCreateRequest(
            warehouse_id=UUID,
            product_id=UUID,
            bin_id=UUID,
            batch_number="B-1",
            manufactured_at=today,
            expires_at=today - timedelta(days=1),
            mrp=Decimal("10"),
            idempotency_key="12345678",
        )


def test_relocation_requires_different_bins() -> None:
    with pytest.raises(ValidationError):
        InventoryRelocationRequest(
            warehouse_id=UUID,
            lot_id=UUID,
            source_bin_id=UUID,
            destination_bin_id=UUID,
            quantity=Decimal("1"),
            idempotency_key="12345678",
        )


def test_transfer_requires_different_warehouses() -> None:
    with pytest.raises(ValidationError):
        StockTransferCreateRequest(
            transfer_number="T-1",
            source_warehouse_id=UUID,
            destination_warehouse_id=UUID,
            items=[{"lotId": UUID2, "requestedQuantity": "1"}],
        )


def test_reservation_requires_future_expiry() -> None:
    from datetime import UTC, datetime, timedelta

    from app.modules.inventory.schemas import InventoryReservationRequest

    with pytest.raises(ValidationError, match="expiresAt"):
        InventoryReservationRequest(
            reservation_number="R-1",
            order_id=UUID,
            order_item_id=UUID2,
            warehouse_id=UUID,
            bin_id=UUID2,
            lot_id=UUID,
            quantity=Decimal("1"),
            expires_at=datetime.now(UTC) - timedelta(seconds=1),
        )


def test_transfer_rejects_duplicate_lots() -> None:
    with pytest.raises(ValidationError, match="only once"):
        StockTransferCreateRequest(
            transfer_number="T-2",
            source_warehouse_id=UUID,
            destination_warehouse_id=UUID2,
            items=[
                {"lotId": UUID, "requestedQuantity": "1"},
                {"lotId": UUID, "requestedQuantity": "2"},
            ],
        )


def test_transfer_receive_rejects_duplicate_items() -> None:
    from app.modules.inventory.schemas import StockTransferReceiveRequest

    with pytest.raises(ValidationError, match="only once"):
        StockTransferReceiveRequest(
            idempotency_key="receive-123",
            items=[
                {
                    "transferItemId": UUID,
                    "destinationBinId": UUID2,
                    "receivedQuantity": "1",
                },
                {
                    "transferItemId": UUID,
                    "destinationBinId": UUID2,
                    "receivedQuantity": "1",
                },
            ],
        )
