"""Replaceable product-search abstraction with PostgreSQL implementation."""

from __future__ import annotations

from typing import Protocol

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.pagination import PageSpec
from app.models.catalog import (
    Brands,
    Categories,
    Manufacturers,
    ProductContent,
    ProductIdentifiers,
    ProductSalts,
    Products,
    Salts,
)
from app.models.warehouse import InventoryLots, StockBalances, StockHolds
from app.modules.products.repositories import ProductRepository, ProductSummaryRow
from app.modules.products.schemas import ProductSearchRequest


class ProductSearchProvider(Protocol):
    """Search contract preserved when Elasticsearch is introduced later."""

    async def search_products(
        self, *, request: ProductSearchRequest, page: PageSpec
    ) -> tuple[list[ProductSummaryRow], int]: ...


class PostgreSQLProductSearchProvider:
    """Database-backed search using indexed exact fields and ILIKE fallbacks."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repository = ProductRepository(session)

    async def search_products(
        self, *, request: ProductSearchRequest, page: PageSpec
    ) -> tuple[list[ProductSummaryRow], int]:
        term = request.search.strip()
        lowered = term.casefold()
        pattern = f"%{lowered}%"

        identifier_match = select(ProductIdentifiers.id).where(
            ProductIdentifiers.product_id == Products.id,
            func.lower(ProductIdentifiers.identifier_value).like(pattern),
        )
        salt_match = (
            select(ProductSalts.id)
            .join(Salts, Salts.id == ProductSalts.salt_id)
            .where(ProductSalts.product_id == Products.id, func.lower(Salts.name).like(pattern))
        )
        content_match = select(ProductContent.id).where(
            ProductContent.product_id == Products.id,
            ProductContent.is_deleted.is_(False),
            or_(
                func.lower(func.coalesce(ProductContent.title, "")).like(pattern),
                func.lower(ProductContent.body).like(pattern),
            ),
        )
        brand_match = select(Brands.id).where(
            Brands.id == Products.brand_id,
            Brands.is_deleted.is_(False),
            func.lower(Brands.name).like(pattern),
        )
        manufacturer_match = select(Manufacturers.id).where(
            Manufacturers.id == Products.manufacturer_id,
            Manufacturers.is_deleted.is_(False),
            func.lower(Manufacturers.name).like(pattern),
        )
        category_match = select(Categories.id).where(
            Categories.id == Products.category_id,
            Categories.is_deleted.is_(False),
            func.lower(Categories.name).like(pattern),
        )

        if request.exact_code_match:
            search_clause = or_(
                func.lower(Products.sku) == lowered,
                func.lower(Products.slug) == lowered,
                select(ProductIdentifiers.id)
                .where(
                    ProductIdentifiers.product_id == Products.id,
                    func.lower(ProductIdentifiers.identifier_value) == lowered,
                )
                .exists(),
            )
        else:
            search_clause = or_(
                func.lower(Products.name).like(pattern),
                func.lower(func.coalesce(Products.display_name, "")).like(pattern),
                func.lower(Products.sku).like(pattern),
                func.lower(Products.slug).like(pattern),
                identifier_match.exists(),
                salt_match.exists(),
                content_match.exists(),
                brand_match.exists(),
                manufacturer_match.exists(),
                category_match.exists(),
            )

        query = self._repository._summary_select(request.warehouse_id).where(search_clause)
        count_query = select(func.count(Products.id)).where(search_clause)
        query = self._repository._apply_filters(query, request, include_search=False)
        count_query = self._repository._apply_filters(
            count_query, request, include_search=False
        )

        if request.available_only or not request.include_out_of_stock:
            held = (
                select(func.coalesce(func.sum(StockHolds.quantity), 0))
                .where(
                    StockHolds.lot_id == InventoryLots.id,
                    StockHolds.bin_id == StockBalances.bin_id,
                    StockHolds.status == "active",
                )
                .scalar_subquery()
            )
            available = (
                StockBalances.on_hand_qty
                - StockBalances.reserved_qty
                - StockBalances.damaged_qty
                - StockBalances.quarantined_qty
                - held
            )
            stock = (
                select(StockBalances.id)
                .join(InventoryLots, InventoryLots.id == StockBalances.lot_id)
                .where(
                    InventoryLots.product_id == Products.id,
                    InventoryLots.quality_status == "approved",
                    InventoryLots.recall_status == "clear",
                    InventoryLots.expires_at >= func.current_date(),
                    available > 0,
                )
            )
            if request.warehouse_id:
                stock = stock.where(InventoryLots.warehouse_id == request.warehouse_id)
            query = query.where(stock.exists())
            count_query = count_query.where(stock.exists())

        # Exact code hits rank before name/content matches; stable ID ordering
        # prevents pagination drift while PostgreSQL remains the search backend.
        exact_rank = (
            (func.lower(Products.sku) == lowered)
            | (func.lower(Products.slug) == lowered)
        ).desc()
        query = query.order_by(exact_rank, Products.name.asc(), Products.id.asc())
        query = query.offset(page.offset).limit(page.page_size)
        rows = (await self._session.execute(query)).all()
        total = int(await self._session.scalar(count_query) or 0)
        return [self._repository._row(row) for row in rows], total
