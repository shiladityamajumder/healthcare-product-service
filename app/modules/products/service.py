"""Product catalogue application service and aggregate business rules."""

from __future__ import annotations

import uuid
from collections import Counter
from typing import Any

from sqlalchemy import select

from app.common.exceptions import (
    ConflictError,
    ProductAlreadyExistsError,
    ProductNotFoundError,
    ValidationError,
)
from app.common.pagination import PageSpec
from app.core.logging import get_logger
from app.db.uow import SQLAlchemyUnitOfWork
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
from app.modules.products.file_validation import DeferredFileMetadataValidator, FileMetadataValidator
from app.modules.products.mappers import product_response, product_summary_response
from app.modules.products.repositories import ProductRepository
from app.modules.products.schemas import (
    BulkProductStatusRequest,
    BulkStatusResponse,
    CreateProductRequest,
    MessageResponse,
    ProductListFilters,
    ProductListResponse,
    ProductResponse,
    ProductSearchRequest,
    ReplaceProductDetailsRequest,
    UpdateProductRequest,
)
from app.modules.products.search import PostgreSQLProductSearchProvider
from app.modules.products.validators import validate_status_transition
from app.utils.datetime_utils import utc_now
from app.utils.text import slugify

logger = get_logger(__name__)


class ProductService:
    """Orchestrate atomic product aggregate operations.

    SKU and product type are immutable after creation. Nested detail replacement
    uses one transaction and never commits from a repository or route.
    """

    def __init__(
        self,
        *,
        uow: SQLAlchemyUnitOfWork,
        file_validator: FileMetadataValidator | None = None,
        max_search_length: int = 200,
    ) -> None:
        self._uow = uow
        self._file_validator = file_validator or DeferredFileMetadataValidator()
        self._max_search_length = max_search_length

    async def create(
        self, *, payload: CreateProductRequest, actor_user_id: uuid.UUID | None
    ) -> ProductResponse:
        slug = slugify(payload.slug or payload.name) or slugify(payload.sku)
        if not slug:
            raise ValidationError("A URL-safe slug could not be derived from the product.")
        self._validate_nested_uniqueness(payload)
        if any(item.variant_id is not None for item in payload.media):
            raise ValidationError(
                "Variant-specific media must reference a persisted product variant."
            )
        await self._file_validator.validate_available({item.file_object_id for item in payload.media})
        async with self._uow:
            repository = ProductRepository(self._uow.session)
            if await repository.duplicate_exists(sku=payload.sku, slug=slug):
                raise ProductAlreadyExistsError()
            await self._validate_references(repository, payload)
            await self._validate_identifiers(repository, payload.identifiers)
            await self._validate_variant_skus(repository, payload.variants)
            product = Products(
                sku=payload.sku,
                name=payload.name,
                display_name=payload.display_name,
                slug=slug,
                brand_id=payload.brand_id,
                manufacturer_id=payload.manufacturer_id,
                category_id=payload.category_id,
                product_type=payload.product_type,
                dosage_form_id=payload.dosage_form_id,
                strength_display=payload.strength_display,
                pack_size_display=payload.pack_size_display,
                prescription_required=payload.prescription_required,
                schedule_class=payload.schedule_class,
                is_returnable=payload.is_returnable,
                return_window_days=payload.return_window_days,
                tax_code=payload.tax_code,
                hsn_code=payload.hsn_code,
                status=payload.status,
                published_at=utc_now() if payload.status == ProductStatus.ACTIVE else None,
                search_keywords=payload.search_keywords,
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            repository.add(product)
            await self._uow.flush()
            self._add_nested(repository, product.id, payload, actor_user_id)
            await self._uow.flush()
            details = await repository.get_details(product.id)
            if details is None:
                raise RuntimeError("Created product could not be reloaded")
            response = product_response(details)
        logger.info(
            "Product created",
            extra={"event": "product.created", "product_id": str(response.id), "sku": response.sku},
        )
        return response

    async def get(self, *, product_id: uuid.UUID, include_deleted: bool = False) -> ProductResponse:
        async with self._uow:
            details = await ProductRepository(self._uow.session).get_details(
                product_id, include_deleted=include_deleted
            )
            if details is None:
                raise ProductNotFoundError()
            return product_response(details)

    async def get_by_code(self, *, value: str) -> ProductResponse:
        async with self._uow:
            repository = ProductRepository(self._uow.session)
            product = await repository.get_by_sku_or_slug(value)
            if product is None:
                raise ProductNotFoundError()
            details = await repository.get_details(product.id)
            if details is None:
                raise ProductNotFoundError()
            return product_response(details)

    async def list(
        self, *, filters: ProductListFilters, page: PageSpec
    ) -> tuple[ProductListResponse, int]:
        self._validate_search_length(filters.search)
        async with self._uow:
            rows, total = await ProductRepository(self._uow.session).list_products(
                filters=filters, page=page
            )
            return ProductListResponse(items=[product_summary_response(row) for row in rows]), total

    async def search(
        self, *, request: ProductSearchRequest, page: PageSpec
    ) -> tuple[ProductListResponse, int]:
        self._validate_search_length(request.search)
        async with self._uow:
            rows, total = await PostgreSQLProductSearchProvider(self._uow.session).search_products(
                request=request, page=page
            )
            return ProductListResponse(items=[product_summary_response(row) for row in rows]), total

    async def update(
        self,
        *,
        product_id: uuid.UUID,
        payload: UpdateProductRequest,
        actor_user_id: uuid.UUID | None,
    ) -> ProductResponse:
        async with self._uow:
            repository = ProductRepository(self._uow.session)
            product = await repository.get_product(product_id, for_update=True)
            if product is None:
                raise ProductNotFoundError()
            if payload.expected_row_version and payload.expected_row_version != product.row_version:
                raise ConflictError(
                    "The product changed after it was loaded.",
                    code="PRODUCT_VERSION_CONFLICT",
                    details={"currentRowVersion": product.row_version},
                )
            updates = payload.model_dump(exclude_unset=True, exclude={"expected_row_version"})
            new_slug = updates.get("slug")
            if new_slug:
                normalized_slug = slugify(str(new_slug))
                if not normalized_slug:
                    raise ValidationError("slug must contain URL-safe characters.")
                updates["slug"] = normalized_slug
            if await repository.duplicate_exists(
                slug=updates.get("slug"), exclude_product_id=product.id
            ):
                raise ProductAlreadyExistsError("A product with this slug already exists.")
            await self._validate_update_references(repository, updates)
            if "status" in updates and updates["status"] is not None:
                validate_status_transition(product.status, updates["status"])
                self._apply_status_timestamps(product, updates["status"])
            effective_returnable = updates.get("is_returnable", product.is_returnable)
            effective_return_window = updates.get(
                "return_window_days", product.return_window_days
            )
            if not effective_returnable and effective_return_window not in (None, 0):
                raise ValidationError(
                    "returnWindowDays must be empty or zero when isReturnable is false"
                )
            for field, value in updates.items():
                setattr(product, field, value)
            product.updated_by = actor_user_id
            await self._uow.flush()
            details = await repository.get_details(product.id)
            if details is None:
                raise ProductNotFoundError()
            response = product_response(details)
        logger.info("Product updated", extra={"event": "product.updated", "product_id": str(product_id)})
        return response

    async def replace_details(
        self,
        *,
        product_id: uuid.UUID,
        payload: ReplaceProductDetailsRequest,
        actor_user_id: uuid.UUID | None,
    ) -> ProductResponse:
        await self._file_validator.validate_available(
            {item.file_object_id for item in (payload.media or [])}
        )
        self._validate_replacement_uniqueness(payload)
        async with self._uow:
            repository = ProductRepository(self._uow.session)
            product = await repository.get_product(product_id, for_update=True)
            if product is None:
                raise ProductNotFoundError()
            media_variant_ids = {
                item.variant_id for item in (payload.media or []) if item.variant_id is not None
            }
            if payload.variants is not None and media_variant_ids:
                raise ValidationError(
                    "Variant-specific media cannot be supplied while replacing variants because new variant IDs are assigned during the transaction."
                )
            for variant_id in media_variant_ids:
                if not await repository.variant_matches(variant_id, product_id):
                    raise ValidationError(
                        "A media variant does not belong to the product.",
                        details={"variantId": str(variant_id)},
                    )
            if payload.identifiers is not None:
                await self._validate_identifiers(repository, payload.identifiers, product_id)
                await repository.hard_delete_children(product_id, [ProductIdentifiers])
                repository.add_all([
                    ProductIdentifiers(product_id=product_id, **item.model_dump(), created_by=actor_user_id, updated_by=actor_user_id)
                    for item in payload.identifiers
                ])
            if payload.salts is not None:
                for item in payload.salts:
                    if not await repository.reference_exists(Salts, item.salt_id):
                        raise ValidationError(
                            "A referenced salt does not exist.",
                            details={"saltId": str(item.salt_id)},
                        )
                await repository.hard_delete_children(product_id, [ProductSalts])
                repository.add_all([
                    ProductSalts(product_id=product_id, **item.model_dump(), created_by=actor_user_id, updated_by=actor_user_id)
                    for item in payload.salts
                ])
            if payload.attributes is not None:
                await repository.hard_delete_children(product_id, [ProductAttributes])
                repository.add_all([
                    ProductAttributes(product_id=product_id, **item.model_dump(), created_by=actor_user_id, updated_by=actor_user_id)
                    for item in payload.attributes
                ])
            if payload.variants is not None:
                for item in payload.variants:
                    if item.pack_uom_id and not await repository.reference_exists(
                        UnitsOfMeasure, item.pack_uom_id
                    ):
                        raise ValidationError(
                            "A referenced unit does not exist.",
                            details={"packUomId": str(item.pack_uom_id)},
                        )
                await self._validate_variant_skus(
                    repository, payload.variants, exclude_product_id=product_id
                )
                await self._soft_delete_active(
                    repository, ProductVariants, product_id, actor_user_id
                )
                # Flush deactivations before inserting replacement rows because
                # active variant SKUs are protected by a partial unique index.
                await self._uow.flush()
                repository.add_all([
                    ProductVariants(
                        product_id=product_id,
                        **item.model_dump(),
                        created_by=actor_user_id,
                        updated_by=actor_user_id,
                    )
                    for item in payload.variants
                ])
            if payload.content is not None:
                await self._replace_content(
                    repository, product_id, payload.content, actor_user_id
                )
            if payload.media is not None:
                await self._soft_delete_active(
                    repository, ProductMedia, product_id, actor_user_id
                )
                # Product-level primary media uses a partial unique index.
                await self._uow.flush()
                repository.add_all([
                    ProductMedia(
                        product_id=product_id,
                        **item.model_dump(),
                        created_by=actor_user_id,
                        updated_by=actor_user_id,
                    )
                    for item in payload.media
                ])
            if "regulatory" in payload.model_fields_set:
                await self._soft_delete_active(
                    repository, ProductRegulatory, product_id, actor_user_id
                )
                await self._uow.flush()
                if payload.regulatory:
                    repository.add(ProductRegulatory(
                        product_id=product_id,
                        **payload.regulatory.model_dump(),
                        created_by=actor_user_id,
                        updated_by=actor_user_id,
                    ))
            product.updated_by = actor_user_id
            await self._uow.flush()
            details = await repository.get_details(product_id)
            if details is None:
                raise ProductNotFoundError()
            return product_response(details)

    async def deactivate(
        self, *, product_id: uuid.UUID, actor_user_id: uuid.UUID | None
    ) -> MessageResponse:
        async with self._uow:
            product = await ProductRepository(self._uow.session).get_product(product_id, for_update=True)
            if product is None:
                raise ProductNotFoundError()
            now = utc_now()
            product.status = ProductStatus.INACTIVE
            product.is_deleted = True
            product.deleted_at = now
            product.deleted_by = actor_user_id
            product.updated_by = actor_user_id
        logger.info("Product deactivated", extra={"event": "product.deactivated", "product_id": str(product_id)})
        return MessageResponse(message="The product has been deactivated.")

    async def reactivate(
        self, *, product_id: uuid.UUID, actor_user_id: uuid.UUID | None
    ) -> ProductResponse:
        async with self._uow:
            repository = ProductRepository(self._uow.session)
            product = await repository.get_product(product_id, include_deleted=True, for_update=True)
            if product is None:
                raise ProductNotFoundError()
            if not product.is_deleted:
                raise ConflictError("The product is already active in the catalogue.")
            if await repository.duplicate_exists(
                sku=product.sku, slug=product.slug, exclude_product_id=product.id
            ):
                raise ProductAlreadyExistsError(
                    "The product cannot be restored because its SKU or slug is now in use."
                )
            product.is_deleted = False
            product.deleted_at = None
            product.deleted_by = None
            product.status = ProductStatus.INACTIVE
            product.updated_by = actor_user_id
            await self._uow.flush()
            details = await repository.get_details(product_id)
            if details is None:
                raise ProductNotFoundError()
            return product_response(details)

    async def bulk_status(
        self,
        *,
        payload: BulkProductStatusRequest,
        actor_user_id: uuid.UUID | None,
    ) -> BulkStatusResponse:
        ids = list(dict.fromkeys(payload.product_ids))
        async with self._uow:
            products = await ProductRepository(self._uow.session).bulk_lock(ids)
            if len(products) != len(ids):
                found = {item.id for item in products}
                raise ProductNotFoundError(details={"missingProductIds": [str(item) for item in ids if item not in found]})
            for product in products:
                validate_status_transition(product.status, payload.status)
                self._apply_status_timestamps(product, payload.status)
                product.status = payload.status
                product.updated_by = actor_user_id
            await self._uow.flush()
        return BulkStatusResponse(updated_count=len(ids), product_ids=ids)

    async def _validate_references(self, repository: ProductRepository, payload: CreateProductRequest) -> None:
        references = [
            (Brands, payload.brand_id, "brandId"),
            (Manufacturers, payload.manufacturer_id, "manufacturerId"),
            (Categories, payload.category_id, "categoryId"),
            (DosageForms, payload.dosage_form_id, "dosageFormId"),
        ]
        for model, entity_id, field in references:
            if entity_id and not await repository.reference_exists(model, entity_id):
                raise ValidationError("A referenced catalogue record does not exist.", details={field: str(entity_id)})
        for item in payload.salts:
            if not await repository.reference_exists(Salts, item.salt_id):
                raise ValidationError("A referenced salt does not exist.", details={"saltId": str(item.salt_id)})
        for item in payload.variants:
            if item.pack_uom_id and not await repository.reference_exists(UnitsOfMeasure, item.pack_uom_id):
                raise ValidationError("A referenced unit does not exist.", details={"packUomId": str(item.pack_uom_id)})

    async def _validate_update_references(self, repository: ProductRepository, updates: dict[str, Any]) -> None:
        mapping = {
            "brand_id": (Brands, "brandId"),
            "manufacturer_id": (Manufacturers, "manufacturerId"),
            "category_id": (Categories, "categoryId"),
            "dosage_form_id": (DosageForms, "dosageFormId"),
        }
        for field, (model, external) in mapping.items():
            entity_id = updates.get(field)
            if entity_id and not await repository.reference_exists(model, entity_id):
                raise ValidationError("A referenced catalogue record does not exist.", details={external: str(entity_id)})

    async def _validate_variant_skus(
        self,
        repository: ProductRepository,
        variants: list[Any],
        exclude_product_id: uuid.UUID | None = None,
    ) -> None:
        for item in variants:
            if await repository.variant_sku_exists(
                item.variant_sku, exclude_product_id=exclude_product_id
            ):
                raise ProductAlreadyExistsError(
                    "A product variant SKU is already in use.",
                    details={"variantSku": item.variant_sku},
                )

    async def _replace_content(
        self,
        repository: ProductRepository,
        product_id: uuid.UUID,
        content_items: list[Any],
        actor_user_id: uuid.UUID | None,
    ) -> None:
        # The database uniqueness constraint includes soft-deleted rows. Reuse
        # existing keys instead of inserting duplicates after soft deletion.
        existing_rows = await repository.content_rows(product_id, for_update=True)
        existing = {(row.locale, row.content_type): row for row in existing_rows}
        incoming_keys = {(item.locale, item.content_type) for item in content_items}
        now = utc_now()
        for key, row in existing.items():
            if key not in incoming_keys and not row.is_deleted:
                row.is_deleted = True
                row.deleted_at = now
                row.deleted_by = actor_user_id
                row.updated_by = actor_user_id
        for item in content_items:
            key = (item.locale, item.content_type)
            values = item.model_dump()
            row = existing.get(key)
            if row is None:
                repository.add(
                    ProductContent(
                        product_id=product_id,
                        **values,
                        created_by=actor_user_id,
                        updated_by=actor_user_id,
                    )
                )
                continue
            for field, value in values.items():
                setattr(row, field, value)
            row.is_deleted = False
            row.deleted_at = None
            row.deleted_by = None
            row.updated_by = actor_user_id

    def _validate_search_length(self, search: str | None) -> None:
        if search is not None and len(search.strip()) > self._max_search_length:
            raise ValidationError(
                "The search term exceeds the configured maximum length.",
                code="SEARCH_TERM_TOO_LONG",
                details={"maxLength": self._max_search_length},
            )

    async def _validate_identifiers(self, repository: ProductRepository, identifiers: list[Any], exclude_product_id: uuid.UUID | None = None) -> None:
        for item in identifiers:
            if await repository.identifier_exists(
                identifier_type=item.identifier_type,
                identifier_value=item.identifier_value,
                exclude_product_id=exclude_product_id,
            ):
                raise ProductAlreadyExistsError(
                    "A product identifier is already in use.",
                    details={"identifierType": item.identifier_type, "identifierValue": item.identifier_value},
                )

    @staticmethod
    def _validate_nested_uniqueness(payload: CreateProductRequest) -> None:
        ProductService._assert_unique([item.variant_sku for item in payload.variants], "variantSku")
        ProductService._assert_unique(
            [(item.identifier_type, item.identifier_value) for item in payload.identifiers],
            "identifier",
        )
        ProductService._assert_unique(
            [(item.salt_id, item.sequence) for item in payload.salts],
            "salt/sequence",
        )
        ProductService._assert_unique([item.attribute_key for item in payload.attributes], "attributeKey")
        ProductService._assert_unique(
            [(item.locale, item.content_type) for item in payload.content], "content locale/type"
        )

    @staticmethod
    def _validate_replacement_uniqueness(payload: ReplaceProductDetailsRequest) -> None:
        for values, field in (
            ([item.variant_sku for item in (payload.variants or [])], "variantSku"),
            ([(item.identifier_type, item.identifier_value) for item in (payload.identifiers or [])], "identifier"),
            (
                [(item.salt_id, item.sequence) for item in (payload.salts or [])],
                "salt/sequence",
            ),
            ([item.attribute_key for item in (payload.attributes or [])], "attributeKey"),
            ([(item.locale, item.content_type) for item in (payload.content or [])], "content locale/type"),
        ):
            ProductService._assert_unique(values, field)
        if sum(item.is_default for item in (payload.variants or [])) > 1:
            raise ValidationError("Only one product variant can be the default")
        if sum(
            item.is_primary and item.variant_id is None
            for item in (payload.media or [])
        ) > 1:
            raise ValidationError("Only one product-level media item can be primary")

    @staticmethod
    def _assert_unique(values: list[Any], field: str) -> None:
        duplicates = [value for value, count in Counter(values).items() if count > 1]
        if duplicates:
            raise ValidationError(f"Duplicate {field} values are not allowed.", details={"duplicates": [str(item) for item in duplicates]})

    @staticmethod
    def _add_nested(repository: ProductRepository, product_id: uuid.UUID, payload: CreateProductRequest, actor_user_id: uuid.UUID | None) -> None:
        audit = {"created_by": actor_user_id, "updated_by": actor_user_id}
        repository.add_all([ProductVariants(product_id=product_id, **item.model_dump(), **audit) for item in payload.variants])
        repository.add_all([ProductIdentifiers(product_id=product_id, **item.model_dump(), **audit) for item in payload.identifiers])
        repository.add_all([ProductSalts(product_id=product_id, **item.model_dump(), **audit) for item in payload.salts])
        repository.add_all([ProductAttributes(product_id=product_id, **item.model_dump(), **audit) for item in payload.attributes])
        repository.add_all([ProductContent(product_id=product_id, **item.model_dump(), **audit) for item in payload.content])
        repository.add_all([ProductMedia(product_id=product_id, **item.model_dump(), **audit) for item in payload.media])
        if payload.regulatory:
            repository.add(ProductRegulatory(product_id=product_id, **payload.regulatory.model_dump(), **audit))

    async def _soft_delete_active(
        self, repository: ProductRepository, model: type[Any], product_id: uuid.UUID, actor_user_id: uuid.UUID | None
    ) -> None:
        rows = list((await self._uow.session.scalars(
            select(model).where(model.product_id == product_id, model.is_deleted.is_(False)).with_for_update()
        )).all())
        now = utc_now()
        for row in rows:
            row.is_deleted = True
            row.deleted_at = now
            row.deleted_by = actor_user_id
            row.updated_by = actor_user_id

    @staticmethod
    def _apply_status_timestamps(product: Products, status: ProductStatus) -> None:
        now = utc_now()
        if status == ProductStatus.ACTIVE and product.published_at is None:
            product.published_at = now
        if status == ProductStatus.DISCONTINUED:
            product.discontinued_at = now
        elif product.status == ProductStatus.DISCONTINUED:
            product.discontinued_at = None
