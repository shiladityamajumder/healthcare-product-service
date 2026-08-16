"""Pricing persistence using the healthcare_db pricing mappings."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.pagination import PageSpec
from app.models.catalog import Products, ProductVariants
from app.models.pricing import PriceBooks, ProductPrices, TaxRules
from app.models.warehouse import Warehouses


class PricingRepository:
    """Own effective-dated price and tax persistence queries."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, entity: Any) -> None:
        self._session.add(entity)

    async def product_exists(self, product_id: uuid.UUID) -> bool:
        return await self._session.scalar(
            select(Products.id).where(
                Products.id == product_id,
                Products.is_deleted.is_(False),
            ).limit(1)
        ) is not None

    async def variant_matches(self, variant_id: uuid.UUID, product_id: uuid.UUID) -> bool:
        return await self._session.scalar(
            select(ProductVariants.id).where(
                ProductVariants.id == variant_id,
                ProductVariants.product_id == product_id,
                ProductVariants.is_deleted.is_(False),
            ).limit(1)
        ) is not None

    async def warehouse_exists(self, warehouse_id: uuid.UUID) -> bool:
        return await self._session.scalar(
            select(Warehouses.id).where(
                Warehouses.id == warehouse_id,
                Warehouses.is_deleted.is_(False),
            ).limit(1)
        ) is not None

    async def price_book_name_exists(
        self,
        *,
        name: str,
        channel: str,
        warehouse_id: uuid.UUID | None,
        exclude_id: uuid.UUID | None = None,
    ) -> bool:
        query = select(PriceBooks.id).where(
            func.lower(PriceBooks.name) == name.casefold(),
            func.lower(PriceBooks.channel) == channel.casefold(),
            PriceBooks.warehouse_id.is_(None)
            if warehouse_id is None
            else PriceBooks.warehouse_id == warehouse_id,
            PriceBooks.is_deleted.is_(False),
        )
        if exclude_id:
            query = query.where(PriceBooks.id != exclude_id)
        return await self._session.scalar(query.limit(1)) is not None

    async def get_price_book(
        self,
        entity_id: uuid.UUID,
        *,
        include_deleted: bool = False,
        for_update: bool = False,
    ) -> PriceBooks | None:
        query = select(PriceBooks).where(PriceBooks.id == entity_id)
        if not include_deleted:
            query = query.where(PriceBooks.is_deleted.is_(False))
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def list_price_books(
        self,
        *,
        search: str | None,
        status: str | None,
        page: PageSpec,
    ) -> tuple[list[PriceBooks], int]:
        query = select(PriceBooks).where(PriceBooks.is_deleted.is_(False))
        count = select(func.count(PriceBooks.id)).where(PriceBooks.is_deleted.is_(False))
        if search:
            clause = func.lower(PriceBooks.name).like(f"%{search.casefold()}%")
            query = query.where(clause)
            count = count.where(clause)
        if status:
            query = query.where(PriceBooks.status == status)
            count = count.where(PriceBooks.status == status)
        query = (
            query.order_by(PriceBooks.priority.desc(), PriceBooks.name, PriceBooks.id)
            .offset(page.offset)
            .limit(page.page_size)
        )
        return (
            list((await self._session.scalars(query)).all()),
            int(await self._session.scalar(count) or 0),
        )

    async def overlapping_price_exists(
        self,
        *,
        price_book_id: uuid.UUID,
        product_id: uuid.UUID,
        variant_id: uuid.UUID | None,
        valid_from: datetime,
        valid_until: datetime | None,
    ) -> bool:
        clauses = [
            ProductPrices.price_book_id == price_book_id,
            ProductPrices.product_id == product_id,
            ProductPrices.variant_id.is_(None)
            if variant_id is None
            else ProductPrices.variant_id == variant_id,
            or_(ProductPrices.valid_until.is_(None), ProductPrices.valid_until > valid_from),
        ]
        if valid_until is not None:
            clauses.append(ProductPrices.valid_from < valid_until)
        return await self._session.scalar(
            select(ProductPrices.id).where(*clauses).limit(1)
        ) is not None

    async def list_prices(
        self,
        *,
        product_id: uuid.UUID | None,
        price_book_id: uuid.UUID | None,
        active_at: datetime | None,
        page: PageSpec,
    ) -> tuple[list[tuple[ProductPrices, str, str]], int]:
        query = (
            select(ProductPrices, PriceBooks.name, PriceBooks.currency)
            .join(PriceBooks, PriceBooks.id == ProductPrices.price_book_id)
            .where(PriceBooks.is_deleted.is_(False))
        )
        if product_id:
            query = query.where(ProductPrices.product_id == product_id)
        if price_book_id:
            query = query.where(ProductPrices.price_book_id == price_book_id)
        if active_at:
            query = query.where(
                ProductPrices.valid_from <= active_at,
                or_(ProductPrices.valid_until.is_(None), ProductPrices.valid_until > active_at),
                PriceBooks.valid_from <= active_at,
                or_(PriceBooks.valid_until.is_(None), PriceBooks.valid_until > active_at),
                PriceBooks.status == "active",
            )
        count = select(func.count()).select_from(query.order_by(None).subquery())
        query = (
            query.order_by(ProductPrices.valid_from.desc(), ProductPrices.id)
            .offset(page.offset)
            .limit(page.page_size)
        )
        return (
            list((await self._session.execute(query)).all()),
            int(await self._session.scalar(count) or 0),
        )

    async def get_tax_rule(
        self,
        entity_id: uuid.UUID,
        *,
        include_deleted: bool = False,
        for_update: bool = False,
    ) -> TaxRules | None:
        query = select(TaxRules).where(TaxRules.id == entity_id)
        if not include_deleted:
            query = query.where(TaxRules.is_deleted.is_(False))
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def overlapping_tax_rule_exists(
        self,
        *,
        tax_code: str,
        country_code: str,
        state_code: str | None,
        valid_from: date,
        valid_until: date | None,
        exclude_id: uuid.UUID | None = None,
    ) -> bool:
        clauses = [
            TaxRules.tax_code == tax_code,
            TaxRules.country_code == country_code,
            TaxRules.state_code.is_(None)
            if state_code is None
            else TaxRules.state_code == state_code,
            TaxRules.is_deleted.is_(False),
            or_(TaxRules.valid_until.is_(None), TaxRules.valid_until >= valid_from),
        ]
        if valid_until is not None:
            clauses.append(TaxRules.valid_from <= valid_until)
        if exclude_id:
            clauses.append(TaxRules.id != exclude_id)
        return await self._session.scalar(
            select(TaxRules.id).where(*clauses).limit(1)
        ) is not None

    async def list_tax_rules(
        self,
        *,
        tax_code: str | None,
        country_code: str | None,
        page: PageSpec,
    ) -> tuple[list[TaxRules], int]:
        query = select(TaxRules).where(TaxRules.is_deleted.is_(False))
        count = select(func.count(TaxRules.id)).where(TaxRules.is_deleted.is_(False))
        if tax_code:
            query = query.where(TaxRules.tax_code == tax_code.upper())
            count = count.where(TaxRules.tax_code == tax_code.upper())
        if country_code:
            query = query.where(TaxRules.country_code == country_code.upper())
            count = count.where(TaxRules.country_code == country_code.upper())
        query = (
            query.order_by(TaxRules.tax_code, TaxRules.valid_from.desc(), TaxRules.id)
            .offset(page.offset)
            .limit(page.page_size)
        )
        return (
            list((await self._session.scalars(query)).all()),
            int(await self._session.scalar(count) or 0),
        )
