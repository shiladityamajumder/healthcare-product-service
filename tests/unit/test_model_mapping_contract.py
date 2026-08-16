from app.models.catalog import Products
from app.models.warehouse import InventoryLots, StockBalances, StockLedger


def test_product_mapping_matches_catalog_schema() -> None:
    assert Products.__table__.schema == "catalog"
    assert Products.__tablename__ == "products"
    required = {"sku", "slug", "product_type", "prescription_required", "row_version"}
    assert required.issubset(Products.__table__.columns.keys())


def test_inventory_mapping_matches_warehouse_schema() -> None:
    assert InventoryLots.__table__.schema == "warehouse"
    assert {"batch_number", "expires_at", "quality_status"}.issubset(
        InventoryLots.__table__.columns.keys()
    )
    assert {"on_hand_qty", "reserved_qty", "damaged_qty", "quarantined_qty"}.issubset(
        StockBalances.__table__.columns.keys()
    )
    assert StockLedger.__table__.columns["idempotency_key"].nullable is False
