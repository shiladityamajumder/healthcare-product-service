"""Business orchestration for catalogue-owned pricing records."""

from __future__ import annotations

import uuid

from app.common.exceptions import ConcurrentUpdateError, ConflictError, NotFoundError, ProductNotFoundError, ValidationError
from app.common.pagination import PageSpec
from app.db.uow import SQLAlchemyUnitOfWork
from app.models.pricing import PriceBooks, ProductPrices, TaxRules
from app.modules.pricing.repositories import PricingRepository
from app.modules.pricing.schemas import (
    PriceBookCreateRequest,
    PriceBookListQuery,
    PriceBookListResponse,
    PriceBookResponse,
    PriceBookUpdateRequest,
    PricingMessageResponse,
    ProductPriceCreateRequest,
    ProductPriceListQuery,
    ProductPriceListResponse,
    ProductPriceResponse,
    TaxRuleCreateRequest,
    TaxRuleListQuery,
    TaxRuleListResponse,
    TaxRuleResponse,
    TaxRuleUpdateRequest,
)
from app.utils.datetime_utils import utc_now


class PricingService:
    """Manage effective-dated price books, product prices, and tax references."""

    def __init__(self, *, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    async def create_price_book(
        self,
        *,
        payload: PriceBookCreateRequest,
        actor_user_id: uuid.UUID | None,
    ) -> PriceBookResponse:
        async with self._uow:
            repository = PricingRepository(self._uow.session)
            if payload.warehouse_id and not await repository.warehouse_exists(payload.warehouse_id):
                raise NotFoundError("The warehouse was not found.", code="WAREHOUSE_NOT_FOUND")
            if await repository.price_book_name_exists(
                name=payload.name,
                channel=payload.channel,
                warehouse_id=payload.warehouse_id,
            ):
                raise ConflictError(
                    "An active price book with the same name and scope already exists.",
                    code="PRICE_BOOK_ALREADY_EXISTS",
                )
            entity = PriceBooks(
                name=payload.name.strip(),
                currency=payload.currency.upper(),
                channel=payload.channel.lower(),
                region_code=payload.region_code.upper() if payload.region_code else None,
                seller_id=payload.seller_id,
                warehouse_id=payload.warehouse_id,
                valid_from=payload.valid_from,
                valid_until=payload.valid_until,
                priority=payload.priority,
                status=payload.status,
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            repository.add(entity)
            await self._uow.flush()
            return self._price_book_response(entity)

    async def get_price_book(
        self,
        *,
        price_book_id: uuid.UUID,
        include_deleted: bool = False,
    ) -> PriceBookResponse:
        async with self._uow:
            entity = await PricingRepository(self._uow.session).get_price_book(
                price_book_id,
                include_deleted=include_deleted,
            )
            if entity is None:
                raise NotFoundError("The price book was not found.", code="PRICE_BOOK_NOT_FOUND")
            return self._price_book_response(entity)

    async def list_price_books(
        self,
        *,
        query: PriceBookListQuery,
        page: PageSpec,
    ) -> tuple[PriceBookListResponse, int]:
        async with self._uow:
            rows, total = await PricingRepository(self._uow.session).list_price_books(
                search=query.search,
                status=query.status,
                page=page,
            )
            return PriceBookListResponse(items=[self._price_book_response(row) for row in rows]), total

    async def update_price_book(
        self,
        *,
        price_book_id: uuid.UUID,
        payload: PriceBookUpdateRequest,
        actor_user_id: uuid.UUID | None,
    ) -> PriceBookResponse:
        async with self._uow:
            repository = PricingRepository(self._uow.session)
            entity = await repository.get_price_book(price_book_id, for_update=True)
            if entity is None:
                raise NotFoundError("The price book was not found.", code="PRICE_BOOK_NOT_FOUND")
            if entity.row_version != payload.row_version:
                raise ConcurrentUpdateError(details={"currentRowVersion": entity.row_version})
            values = payload.model_dump(exclude_unset=True, exclude={"row_version"})
            next_from = values.get("valid_from", entity.valid_from)
            next_until = values.get("valid_until", entity.valid_until)
            if next_until is not None and next_until <= next_from:
                raise ValidationError("validUntil must be after validFrom.")
            if "name" in values and await repository.price_book_name_exists(
                name=values["name"],
                channel=entity.channel,
                warehouse_id=entity.warehouse_id,
                exclude_id=entity.id,
            ):
                raise ConflictError(
                    "An active price book with the same name and scope already exists.",
                    code="PRICE_BOOK_ALREADY_EXISTS",
                )
            for field, value in values.items():
                setattr(entity, field, value.strip() if field == "name" else value)
            entity.updated_by = actor_user_id
            await self._uow.flush()
            return self._price_book_response(entity)

    async def deactivate_price_book(
        self,
        *,
        price_book_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
    ) -> PricingMessageResponse:
        async with self._uow:
            entity = await PricingRepository(self._uow.session).get_price_book(
                price_book_id,
                for_update=True,
            )
            if entity is None:
                raise NotFoundError("The price book was not found.", code="PRICE_BOOK_NOT_FOUND")
            entity.status = "inactive"
            entity.is_deleted = True
            entity.deleted_at = utc_now()
            entity.deleted_by = actor_user_id
            entity.updated_by = actor_user_id
        return PricingMessageResponse(message="The price book has been deactivated.")

    async def reactivate_price_book(
        self,
        *,
        price_book_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
    ) -> PriceBookResponse:
        async with self._uow:
            repository = PricingRepository(self._uow.session)
            entity = await repository.get_price_book(
                price_book_id, include_deleted=True, for_update=True
            )
            if entity is None:
                raise NotFoundError(
                    "The price book was not found.", code="PRICE_BOOK_NOT_FOUND"
                )
            if not entity.is_deleted:
                raise ConflictError("The price book is already active.")
            if await repository.price_book_name_exists(
                name=entity.name,
                channel=entity.channel,
                warehouse_id=entity.warehouse_id,
                exclude_id=entity.id,
            ):
                raise ConflictError(
                    "The price-book name and scope are now in use.",
                    code="PRICE_BOOK_ALREADY_EXISTS",
                )
            entity.is_deleted = False
            entity.deleted_at = None
            entity.deleted_by = None
            entity.status = "inactive"
            entity.updated_by = actor_user_id
            await self._uow.flush()
            return self._price_book_response(entity)

    async def create_product_price(
        self,
        *,
        payload: ProductPriceCreateRequest,
        actor_user_id: uuid.UUID | None,
    ) -> ProductPriceResponse:
        async with self._uow:
            repository = PricingRepository(self._uow.session)
            price_book = await repository.get_price_book(payload.price_book_id)
            if price_book is None:
                raise NotFoundError("The price book was not found.", code="PRICE_BOOK_NOT_FOUND")
            if not await repository.product_exists(payload.product_id):
                raise ProductNotFoundError()
            if payload.variant_id and not await repository.variant_matches(payload.variant_id, payload.product_id):
                raise ValidationError("The variant does not belong to the product.")
            if await repository.overlapping_price_exists(
                price_book_id=payload.price_book_id,
                product_id=payload.product_id,
                variant_id=payload.variant_id,
                valid_from=payload.valid_from,
                valid_until=payload.valid_until,
            ):
                raise ConflictError(
                    "A product price already overlaps this effective date window.",
                    code="PRODUCT_PRICE_WINDOW_OVERLAP",
                )
            entity = ProductPrices(
                price_book_id=payload.price_book_id,
                product_id=payload.product_id,
                variant_id=payload.variant_id,
                mrp=payload.mrp,
                selling_price=payload.selling_price,
                cost_price=payload.cost_price,
                valid_from=payload.valid_from,
                valid_until=payload.valid_until,
                source=payload.source.lower(),
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            repository.add(entity)
            await self._uow.flush()
            return self._product_price_response(entity, price_book.name, price_book.currency)

    async def list_product_prices(
        self,
        *,
        query: ProductPriceListQuery,
        page: PageSpec,
    ) -> tuple[ProductPriceListResponse, int]:
        async with self._uow:
            rows, total = await PricingRepository(self._uow.session).list_prices(
                product_id=query.product_id,
                price_book_id=query.price_book_id,
                active_at=query.active_at,
                page=page,
            )
            return ProductPriceListResponse(
                items=[self._product_price_response(price, name, currency) for price, name, currency in rows]
            ), total

    async def create_tax_rule(
        self,
        *,
        payload: TaxRuleCreateRequest,
        actor_user_id: uuid.UUID | None,
    ) -> TaxRuleResponse:
        tax_code = payload.tax_code.upper()
        country_code = payload.country_code.upper()
        state_code = payload.state_code.upper() if payload.state_code else None
        async with self._uow:
            repository = PricingRepository(self._uow.session)
            if await repository.overlapping_tax_rule_exists(
                tax_code=tax_code,
                country_code=country_code,
                state_code=state_code,
                valid_from=payload.valid_from,
                valid_until=payload.valid_until,
            ):
                raise ConflictError(
                    "A tax rule already overlaps this code, region, and effective date window.",
                    code="TAX_RULE_WINDOW_OVERLAP",
                )
            entity = TaxRules(
                tax_code=tax_code,
                country_code=country_code,
                state_code=state_code,
                rate=payload.rate,
                valid_from=payload.valid_from,
                valid_until=payload.valid_until,
                reverse_charge=payload.reverse_charge,
                metadata_json=payload.metadata_json,
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            repository.add(entity)
            await self._uow.flush()
            return self._tax_rule_response(entity)

    async def get_tax_rule(
        self,
        *,
        tax_rule_id: uuid.UUID,
        include_deleted: bool = False,
    ) -> TaxRuleResponse:
        async with self._uow:
            entity = await PricingRepository(self._uow.session).get_tax_rule(
                tax_rule_id,
                include_deleted=include_deleted,
            )
            if entity is None:
                raise NotFoundError("The tax rule was not found.", code="TAX_RULE_NOT_FOUND")
            return self._tax_rule_response(entity)

    async def list_tax_rules(
        self,
        *,
        query: TaxRuleListQuery,
        page: PageSpec,
    ) -> tuple[TaxRuleListResponse, int]:
        async with self._uow:
            rows, total = await PricingRepository(self._uow.session).list_tax_rules(
                tax_code=query.tax_code,
                country_code=query.country_code,
                page=page,
            )
            return TaxRuleListResponse(items=[self._tax_rule_response(row) for row in rows]), total

    async def update_tax_rule(
        self,
        *,
        tax_rule_id: uuid.UUID,
        payload: TaxRuleUpdateRequest,
        actor_user_id: uuid.UUID | None,
    ) -> TaxRuleResponse:
        async with self._uow:
            repository = PricingRepository(self._uow.session)
            entity = await repository.get_tax_rule(tax_rule_id, for_update=True)
            if entity is None:
                raise NotFoundError("The tax rule was not found.", code="TAX_RULE_NOT_FOUND")
            if entity.row_version != payload.row_version:
                raise ConcurrentUpdateError(details={"currentRowVersion": entity.row_version})
            values = payload.model_dump(exclude_unset=True, exclude={"row_version"})
            next_from = values.get("valid_from", entity.valid_from)
            next_until = values.get("valid_until", entity.valid_until)
            if next_until is not None and next_until < next_from:
                raise ValidationError("validUntil cannot be before validFrom.")
            if await repository.overlapping_tax_rule_exists(
                tax_code=entity.tax_code,
                country_code=entity.country_code,
                state_code=entity.state_code,
                valid_from=next_from,
                valid_until=next_until,
                exclude_id=entity.id,
            ):
                raise ConflictError(
                    "A tax rule already overlaps this code, region, and effective date window.",
                    code="TAX_RULE_WINDOW_OVERLAP",
                )
            for field, value in values.items():
                setattr(entity, field, value)
            entity.updated_by = actor_user_id
            await self._uow.flush()
            return self._tax_rule_response(entity)

    async def deactivate_tax_rule(
        self,
        *,
        tax_rule_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
    ) -> PricingMessageResponse:
        async with self._uow:
            entity = await PricingRepository(self._uow.session).get_tax_rule(tax_rule_id, for_update=True)
            if entity is None:
                raise NotFoundError("The tax rule was not found.", code="TAX_RULE_NOT_FOUND")
            entity.is_deleted = True
            entity.deleted_at = utc_now()
            entity.deleted_by = actor_user_id
            entity.updated_by = actor_user_id
        return PricingMessageResponse(message="The tax rule has been deactivated.")

    async def reactivate_tax_rule(
        self,
        *,
        tax_rule_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
    ) -> TaxRuleResponse:
        async with self._uow:
            repository = PricingRepository(self._uow.session)
            entity = await repository.get_tax_rule(
                tax_rule_id, include_deleted=True, for_update=True
            )
            if entity is None:
                raise NotFoundError(
                    "The tax rule was not found.", code="TAX_RULE_NOT_FOUND"
                )
            if not entity.is_deleted:
                raise ConflictError("The tax rule is already active.")
            if await repository.overlapping_tax_rule_exists(
                tax_code=entity.tax_code,
                country_code=entity.country_code,
                state_code=entity.state_code,
                valid_from=entity.valid_from,
                valid_until=entity.valid_until,
                exclude_id=entity.id,
            ):
                raise ConflictError(
                    "The tax-rule effective window is now in use.",
                    code="TAX_RULE_WINDOW_OVERLAP",
                )
            entity.is_deleted = False
            entity.deleted_at = None
            entity.deleted_by = None
            entity.updated_by = actor_user_id
            await self._uow.flush()
            return self._tax_rule_response(entity)

    @staticmethod
    def _price_book_response(entity: PriceBooks) -> PriceBookResponse:
        return PriceBookResponse(
            id=entity.id,
            name=entity.name,
            currency=entity.currency,
            channel=entity.channel,
            region_code=entity.region_code,
            seller_id=entity.seller_id,
            warehouse_id=entity.warehouse_id,
            valid_from=entity.valid_from,
            valid_until=entity.valid_until,
            priority=entity.priority,
            status=entity.status,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            row_version=entity.row_version,
        )

    @staticmethod
    def _product_price_response(
        entity: ProductPrices,
        price_book_name: str,
        currency: str,
    ) -> ProductPriceResponse:
        return ProductPriceResponse(
            id=entity.id,
            price_book_id=entity.price_book_id,
            price_book_name=price_book_name,
            product_id=entity.product_id,
            variant_id=entity.variant_id,
            mrp=entity.mrp,
            selling_price=entity.selling_price,
            cost_price=entity.cost_price,
            currency=currency,
            valid_from=entity.valid_from,
            valid_until=entity.valid_until,
            source=entity.source,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            row_version=entity.row_version,
        )

    @staticmethod
    def _tax_rule_response(entity: TaxRules) -> TaxRuleResponse:
        return TaxRuleResponse(
            id=entity.id,
            tax_code=entity.tax_code,
            country_code=entity.country_code,
            state_code=entity.state_code,
            rate=entity.rate,
            valid_from=entity.valid_from,
            valid_until=entity.valid_until,
            reverse_charge=entity.reverse_charge,
            metadata_json=entity.metadata_json,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            row_version=entity.row_version,
        )
