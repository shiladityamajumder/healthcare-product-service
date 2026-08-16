from unittest.mock import AsyncMock

import pytest
from sqlalchemy.dialects import postgresql

from app.common.exceptions import InvalidSortFieldError
from app.common.pagination import PageSpec
from app.models.catalog import Products
from app.modules.products.repositories import ProductRepository
from app.modules.products.schemas import ProductListFilters


@pytest.mark.asyncio
async def test_product_get_for_update_compiles_row_lock() -> None:
    session = AsyncMock()
    session.scalar.return_value = None
    repository = ProductRepository(session)
    await repository.get_product(__import__("uuid").uuid4(), for_update=True)
    statement = session.scalar.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in sql
    assert "catalog.products" in sql


@pytest.mark.asyncio
async def test_product_list_rejects_unwhitelisted_sort_before_query() -> None:
    repository = ProductRepository(AsyncMock())
    with pytest.raises(InvalidSortFieldError):
        await repository.list_products(
            filters=ProductListFilters(sort_by="drop table products"),
            page=PageSpec(page=1, page_size=10),
        )


def test_product_sort_fields_are_explicit_columns() -> None:
    assert ProductRepository.SORT_FIELDS["name"] is Products.name
    assert "availableQuantity" not in ProductRepository.SORT_FIELDS


def test_in_stock_filter_uses_sellable_lot_and_active_holds() -> None:
    filters = ProductListFilters(in_stock=True)
    statement = ProductRepository(AsyncMock())._apply_filters(
        __import__("sqlalchemy").select(Products), filters
    )
    sql = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "stock_holds" in sql
    assert "quality_status = 'approved'" in sql
    assert "recall_status = 'clear'" in sql
    assert "CURRENT_DATE" in sql.upper()


@pytest.mark.asyncio
async def test_inventory_lot_list_rejects_unwhitelisted_sort() -> None:
    from app.modules.inventory.repositories import InventoryRepository
    from app.modules.inventory.schemas import InventoryListFilters

    repository = InventoryRepository(AsyncMock())
    with pytest.raises(InvalidSortFieldError):
        await repository.list_lots(
            filters=InventoryListFilters(sort_by="drop table stock_balances"),
            page=PageSpec(page=1, page_size=10),
        )


@pytest.mark.asyncio
async def test_inventory_location_list_rejects_unwhitelisted_sort() -> None:
    from app.modules.inventory.repositories import InventoryRepository
    from app.modules.inventory.schemas import InventoryListFilters

    repository = InventoryRepository(AsyncMock())
    with pytest.raises(InvalidSortFieldError):
        await repository.list_locations(
            filters=InventoryListFilters(sort_by="unsafe"),
            page=PageSpec(page=1, page_size=10),
        )


@pytest.mark.asyncio
async def test_expired_reservation_claim_uses_skip_locked() -> None:
    from unittest.mock import MagicMock

    from app.modules.inventory.repositories import InventoryRepository

    session = AsyncMock()
    scalar_result = MagicMock()
    scalar_result.all.return_value = []
    session.scalars.return_value = scalar_result
    await InventoryRepository(session).expired_active_reservations(limit=100)
    statement = session.scalars.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE SKIP LOCKED" in sql
    assert "stock_reservations.status" in sql


@pytest.mark.asyncio
async def test_ledger_prefix_lookup_is_parameterized() -> None:
    from app.modules.inventory.repositories import InventoryRepository

    session = AsyncMock()
    session.scalar.return_value = None
    await InventoryRepository(session).ledger_prefix_exists("receive-key:")
    statement = session.scalar.await_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "LIKE" in sql
    assert "receive-key" not in sql
