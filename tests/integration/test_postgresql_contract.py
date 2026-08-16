"""Optional integration checks against a healthcare_db-migrated PostgreSQL."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.integration


@pytest.mark.asyncio
@pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL is not configured")
async def test_required_schemas_and_tables_exist() -> None:
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text(
                    "SELECT table_schema, table_name FROM information_schema.tables "
                    "WHERE (table_schema, table_name) IN "
                    "(('catalog','products'),('warehouse','inventory_lots'),"
                    "('warehouse','stock_balances'),('warehouse','stock_ledger'))"
                )
            )
            assert set(result.all()) == {
                ("catalog", "products"),
                ("warehouse", "inventory_lots"),
                ("warehouse", "stock_balances"),
                ("warehouse", "stock_ledger"),
            }
    finally:
        await engine.dispose()
