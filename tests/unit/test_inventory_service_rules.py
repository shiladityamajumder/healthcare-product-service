from decimal import Decimal
from types import SimpleNamespace

from app.modules.inventory.service import InventoryService


def test_available_quantity_subtracts_all_allocations_and_holds() -> None:
    balance = SimpleNamespace(
        on_hand_qty=Decimal("20"),
        reserved_qty=Decimal("3"),
        damaged_qty=Decimal("2"),
        quarantined_qty=Decimal("1"),
    )
    assert InventoryService._available(balance, Decimal("4")) == Decimal("10")


def test_inventory_actor_is_required_for_mutations() -> None:
    from app.common.exceptions import ValidationError

    try:
        InventoryService._require_actor(None)
    except ValidationError as exc:
        assert exc.code == "AUDIT_IDENTITY_REQUIRED"
    else:
        raise AssertionError("Expected ValidationError")


def test_expired_lot_is_not_sellable() -> None:
    from datetime import date, timedelta

    from app.common.exceptions import ConflictError

    lot = SimpleNamespace(
        quality_status="approved",
        recall_status="clear",
        expires_at=date.today() - timedelta(days=1),
    )
    try:
        InventoryService._assert_sellable_lot(lot)
    except ConflictError as exc:
        assert exc.code == "INVENTORY_EXPIRED"
    else:
        raise AssertionError("Expected expired inventory to be rejected")


def test_recalled_lot_is_not_sellable() -> None:
    from datetime import date, timedelta

    from app.common.exceptions import ConflictError

    lot = SimpleNamespace(
        quality_status="approved",
        recall_status="recalled",
        expires_at=date.today() + timedelta(days=30),
    )
    try:
        InventoryService._assert_sellable_lot(lot)
    except ConflictError as exc:
        assert exc.code == "INVENTORY_RECALLED"
    else:
        raise AssertionError("Expected recalled inventory to be rejected")
