"""SQLAlchemy persistence for catalogue products and related records."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import Subquery

from app.common.pagination import PageSpec
from app.common.exceptions import InvalidSortFieldError
from app.models.catalog import (
    Brands,
    Categories,
    DosageForms,
    Manufacturers,
    ProductAttributes,
    ProductContent,
    ProductIdentifiers,
    ProductMedia,
    ProductRegulatory,
    Products,
    ProductSalts,
    ProductVariants,
    Salts,
    UnitsOfMeasure,
)
from app.models.enums import ProductStatus
from app.models.warehouse import InventoryLots, StockBalances, StockHolds
from app.modules.products.schemas import ProductListFilters, SortOrder


@dataclass(frozen=True, slots=True)
class ProductSummaryRow:
    product: Products
    brand_name: str | None
    manufacturer_name: str | None
    category_name: str | None
    available_quantity: Decimal


@dataclass(frozen=True, slots=True)
class ProductDetails:
    summary: ProductSummaryRow
    variants: list[ProductVariants]
    identifiers: list[ProductIdentifiers]
    salts: list[tuple[ProductSalts, str | None]]
    attributes: list[ProductAttributes]
    content: list[ProductContent]
    media: list[ProductMedia]
    regulatory: ProductRegulatory | None


class ProductRepository:
    """Persist product aggregates without committing the shared transaction."""

    SORT_FIELDS = {
        "createdAt": Products.created_at,
        "updatedAt": Products.updated_at,
        "name": Products.name,
        "sku": Products.sku,
        "status": Products.status,
        "productType": Products.product_type,
    }

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, entity: Any) -> None:
        self._session.add(entity)

    def add_all(self, entities: list[Any]) -> None:
        self._session.add_all(entities)

    async def get_product(
        self,
        product_id: uuid.UUID,
        *,
        include_deleted: bool = False,
        for_update: bool = False,
    ) -> Products | None:
        query = select(Products).where(Products.id == product_id)
        if not include_deleted:
            query = query.where(Products.is_deleted.is_(False))
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def get_by_sku_or_slug(self, value: str) -> Products | None:
        return await self._session.scalar(
            select(Products).where(
                Products.is_deleted.is_(False),
                or_(Products.sku == value.upper(), Products.slug == value.casefold()),
            )
        )

    async def duplicate_exists(
        self,
        *,
        sku: str | None = None,
        slug: str | None = None,
        exclude_product_id: uuid.UUID | None = None,
    ) -> bool:
        clauses = []
        if sku:
            clauses.append(Products.sku == sku)
        if slug:
            clauses.append(Products.slug == slug)
        if not clauses:
            return False
        query = select(Products.id).where(Products.is_deleted.is_(False), or_(*clauses))
        if exclude_product_id:
            query = query.where(Products.id != exclude_product_id)
        return await self._session.scalar(query.limit(1)) is not None

    async def identifier_exists(
        self,
        *,
        identifier_type: str,
        identifier_value: str,
        exclude_product_id: uuid.UUID | None = None,
    ) -> bool:
        query = select(ProductIdentifiers.id).where(
            ProductIdentifiers.identifier_type == identifier_type,
            ProductIdentifiers.identifier_value == identifier_value,
        )
        if exclude_product_id:
            query = query.where(ProductIdentifiers.product_id != exclude_product_id)
        return await self._session.scalar(query.limit(1)) is not None

    async def reference_exists(self, model: type[Any], entity_id: uuid.UUID) -> bool:
        query = select(model.id).where(model.id == entity_id)
        if hasattr(model, "is_deleted"):
            query = query.where(model.is_deleted.is_(False))
        if hasattr(model, "is_active"):
            query = query.where(model.is_active.is_(True))
        return await self._session.scalar(query.limit(1)) is not None

    async def variant_sku_exists(
        self,
        variant_sku: str,
        *,
        exclude_product_id: uuid.UUID | None = None,
    ) -> bool:
        query = select(ProductVariants.id).where(
            ProductVariants.variant_sku == variant_sku,
            ProductVariants.is_deleted.is_(False),
        )
        if exclude_product_id is not None:
            query = query.where(ProductVariants.product_id != exclude_product_id)
        return await self._session.scalar(query.limit(1)) is not None

    async def variant_matches(self, variant_id: uuid.UUID, product_id: uuid.UUID) -> bool:
        """Return whether an active variant belongs to the product."""
        return await self._session.scalar(
            select(ProductVariants.id).where(
                ProductVariants.id == variant_id,
                ProductVariants.product_id == product_id,
                ProductVariants.is_deleted.is_(False),
            ).limit(1)
        ) is not None

    def _availability_subquery(
        self, warehouse_id: uuid.UUID | None = None
    ) -> Subquery:
        holds = (
            select(
                StockHolds.lot_id.label("lot_id"),
                StockHolds.bin_id.label("bin_id"),
                func.sum(StockHolds.quantity).label("held_qty"),
            )
            .where(StockHolds.status == "active")
            .group_by(StockHolds.lot_id, StockHolds.bin_id)
            .subquery()
        )
        available = func.greatest(
            StockBalances.on_hand_qty
            - StockBalances.reserved_qty
            - StockBalances.damaged_qty
            - StockBalances.quarantined_qty
            - func.coalesce(holds.c.held_qty, 0),
            0,
        )
        query = (
            select(
                InventoryLots.product_id.label("product_id"),
                func.coalesce(func.sum(available), 0).label("available_quantity"),
            )
            .join(StockBalances, StockBalances.lot_id == InventoryLots.id)
            .outerjoin(
                holds,
                and_(
                    holds.c.lot_id == StockBalances.lot_id,
                    holds.c.bin_id == StockBalances.bin_id,
                ),
            )
            .where(
                InventoryLots.quality_status == "approved",
                InventoryLots.recall_status == "clear",
                InventoryLots.expires_at >= func.current_date(),
            )
        )
        if warehouse_id:
            query = query.where(InventoryLots.warehouse_id == warehouse_id)
        return query.group_by(InventoryLots.product_id).subquery()

    def _summary_select(self, warehouse_id: uuid.UUID | None = None) -> Select[Any]:
        availability = self._availability_subquery(warehouse_id)
        return (
            select(
                Products,
                Brands.name.label("brand_name"),
                Manufacturers.name.label("manufacturer_name"),
                Categories.name.label("category_name"),
                func.coalesce(availability.c.available_quantity, 0).label("available_quantity"),
            )
            .outerjoin(Brands, and_(Brands.id == Products.brand_id, Brands.is_deleted.is_(False)))
            .outerjoin(
                Manufacturers,
                and_(Manufacturers.id == Products.manufacturer_id, Manufacturers.is_deleted.is_(False)),
            )
            .outerjoin(Categories, and_(Categories.id == Products.category_id, Categories.is_deleted.is_(False)))
            .outerjoin(availability, availability.c.product_id == Products.id)
        )

    @staticmethod
    def _row(row: Any) -> ProductSummaryRow:
        return ProductSummaryRow(
            product=row[0],
            brand_name=row[1],
            manufacturer_name=row[2],
            category_name=row[3],
            available_quantity=Decimal(row[4]),
        )

    async def get_details(
        self, product_id: uuid.UUID, *, include_deleted: bool = False
    ) -> ProductDetails | None:
        query = self._summary_select().where(Products.id == product_id)
        if not include_deleted:
            query = query.where(Products.is_deleted.is_(False))
        row = (await self._session.execute(query)).first()
        if row is None:
            return None
        variants = list(
            (await self._session.scalars(
                select(ProductVariants)
                .where(ProductVariants.product_id == product_id, ProductVariants.is_deleted.is_(False))
                .order_by(ProductVariants.is_default.desc(), ProductVariants.created_at, ProductVariants.id)
            )).all()
        )
        identifiers = list(
            (await self._session.scalars(
                select(ProductIdentifiers)
                .where(ProductIdentifiers.product_id == product_id)
                .order_by(ProductIdentifiers.is_primary.desc(), ProductIdentifiers.created_at, ProductIdentifiers.id)
            )).all()
        )
        salt_rows = list(
            (await self._session.execute(
                select(ProductSalts, Salts.name)
                .join(Salts, Salts.id == ProductSalts.salt_id)
                .where(ProductSalts.product_id == product_id)
                .order_by(ProductSalts.sequence, ProductSalts.id)
            )).all()
        )
        attributes = list(
            (await self._session.scalars(
                select(ProductAttributes)
                .where(ProductAttributes.product_id == product_id)
                .order_by(ProductAttributes.attribute_key, ProductAttributes.id)
            )).all()
        )
        content = list(
            (await self._session.scalars(
                select(ProductContent)
                .where(ProductContent.product_id == product_id, ProductContent.is_deleted.is_(False))
                .order_by(ProductContent.locale, ProductContent.content_type, ProductContent.id)
            )).all()
        )
        media = list(
            (await self._session.scalars(
                select(ProductMedia)
                .where(ProductMedia.product_id == product_id, ProductMedia.is_deleted.is_(False))
                .order_by(ProductMedia.display_order, ProductMedia.id)
            )).all()
        )
        regulatory = await self._session.scalar(
            select(ProductRegulatory).where(
                ProductRegulatory.product_id == product_id,
                ProductRegulatory.is_deleted.is_(False),
            )
        )
        return ProductDetails(
            summary=self._row(row),
            variants=variants,
            identifiers=identifiers,
            salts=[(item[0], item[1]) for item in salt_rows],
            attributes=attributes,
            content=content,
            media=media,
            regulatory=regulatory,
        )

    async def list_products(
        self, *, filters: ProductListFilters, page: PageSpec
    ) -> tuple[list[ProductSummaryRow], int]:
        query = self._apply_filters(self._summary_select(filters.warehouse_id), filters)
        count_query = self._apply_filters(select(func.count(Products.id)), filters)
        sort_column = self.SORT_FIELDS.get(filters.sort_by)
        if sort_column is None:
            raise InvalidSortFieldError(details={"allowed": sorted(self.SORT_FIELDS)})
        direction = sort_column.asc() if filters.sort_order == SortOrder.ASC else sort_column.desc()
        query = query.order_by(direction, Products.id.asc()).offset(page.offset).limit(page.page_size)
        rows = (await self._session.execute(query)).all()
        total = int(await self._session.scalar(count_query) or 0)
        return [self._row(row) for row in rows], total

    def _apply_filters(
        self,
        query: Select[Any],
        filters: ProductListFilters,
        *,
        include_search: bool = True,
    ) -> Select[Any]:
        if not filters.include_deleted:
            query = query.where(Products.is_deleted.is_(False))
        if not filters.include_inactive and filters.status is None:
            query = query.where(Products.status.not_in([ProductStatus.INACTIVE, ProductStatus.DISCONTINUED]))
        if filters.status:
            query = query.where(Products.status == filters.status)
        if filters.product_type:
            query = query.where(Products.product_type == filters.product_type)
        if filters.category_id:
            query = query.where(Products.category_id == filters.category_id)
        if filters.brand_id:
            query = query.where(Products.brand_id == filters.brand_id)
        if filters.manufacturer_id:
            query = query.where(Products.manufacturer_id == filters.manufacturer_id)
        if filters.prescription_required is not None:
            query = query.where(Products.prescription_required == filters.prescription_required)
        if filters.created_from:
            query = query.where(Products.created_at >= filters.created_from)
        if filters.created_to:
            query = query.where(Products.created_at <= filters.created_to)
        if filters.updated_from:
            query = query.where(Products.updated_at >= filters.updated_from)
        if filters.updated_to:
            query = query.where(Products.updated_at <= filters.updated_to)
        if include_search and filters.search:
            term = f"%{filters.search.casefold()}%"
            query = query.where(
                or_(
                    func.lower(Products.name).like(term),
                    func.lower(func.coalesce(Products.display_name, "")).like(term),
                    func.lower(Products.sku).like(term),
                    func.lower(Products.slug).like(term),
                )
            )
        if filters.warehouse_id or filters.in_stock is not None:
            stock_exists = (
                select(StockBalances.id)
                .join(InventoryLots, InventoryLots.id == StockBalances.lot_id)
                .where(InventoryLots.product_id == Products.id)
            )
            if filters.warehouse_id:
                stock_exists = stock_exists.where(
                    InventoryLots.warehouse_id == filters.warehouse_id
                )
            if filters.in_stock is not None:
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
                stock_exists = stock_exists.where(
                    InventoryLots.quality_status == "approved",
                    InventoryLots.recall_status == "clear",
                    InventoryLots.expires_at >= func.current_date(),
                    available > 0,
                )
                query = query.where(
                    stock_exists.exists()
                    if filters.in_stock
                    else ~stock_exists.exists()
                )
            elif filters.warehouse_id:
                query = query.where(stock_exists.exists())
        return query

    async def content_rows(
        self, product_id: uuid.UUID, *, for_update: bool = False
    ) -> list[ProductContent]:
        query = select(ProductContent).where(ProductContent.product_id == product_id)
        if for_update:
            query = query.with_for_update()
        return list((await self._session.scalars(query)).all())

    async def bulk_lock(self, product_ids: list[uuid.UUID]) -> list[Products]:
        return list(
            (await self._session.scalars(
                select(Products)
                .where(Products.id.in_(product_ids), Products.is_deleted.is_(False))
                .order_by(Products.id)
                .with_for_update()
            )).all()
        )

    async def hard_delete_children(self, product_id: uuid.UUID, models: list[type[Any]]) -> None:
        for model in models:
            await self._session.execute(delete(model).where(model.product_id == product_id))


CATALOG_REFERENCE_MODELS = {
    "brand": Brands,
    "manufacturer": Manufacturers,
    "category": Categories,
    "dosage_form": DosageForms,
    "salt": Salts,
    "unit": UnitsOfMeasure,
}
