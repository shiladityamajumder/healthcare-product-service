"""Warehouse master and replenishment-rule services."""

from __future__ import annotations

import uuid

from app.common.exceptions import ConflictError, NotFoundError, ProductNotFoundError, ValidationError, WarehouseNotFoundError
from app.common.pagination import PageSpec
from app.db.uow import SQLAlchemyUnitOfWork
from app.models.warehouse import ReplenishmentRules, Warehouses
from app.modules.warehouses.repositories import WarehouseRepository
from app.modules.warehouses.schemas import (
    ReplenishmentRuleResponse,
    ReplenishmentRuleUpsertRequest,
    WarehouseBinListResponse,
    WarehouseBinResponse,
    WarehouseCreateRequest,
    WarehouseListQuery,
    WarehouseListResponse,
    WarehouseMessageResponse,
    WarehouseResponse,
    WarehouseUpdateRequest,
)
from app.utils.datetime_utils import utc_now


class WarehouseService:
    """Manage warehouse masters and stock-level policy records."""

    def __init__(self, *, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    async def create(
        self, *, payload: WarehouseCreateRequest, actor_user_id: uuid.UUID | None
    ) -> WarehouseResponse:
        code = payload.code.upper()
        async with self._uow:
            repository = WarehouseRepository(self._uow.session)
            if not await repository.organization_exists(payload.organization_id):
                raise NotFoundError("The organization was not found.")
            if not await repository.location_matches(payload.location_id, payload.organization_id):
                raise ValidationError("The location does not belong to the organization.")
            if await repository.code_exists(code):
                raise ConflictError("An active warehouse with this code already exists.", code="WAREHOUSE_ALREADY_EXISTS")
            entity = Warehouses(
                organization_id=payload.organization_id,
                location_id=payload.location_id,
                code=code,
                name=payload.name,
                warehouse_type=payload.warehouse_type,
                status=payload.status,
                supports_cold_chain=payload.supports_cold_chain,
                supports_controlled_drugs=payload.supports_controlled_drugs,
                operating_hours=payload.operating_hours,
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            repository.add(entity)
            await self._uow.flush()
            return self._response(entity)

    async def get(self, *, warehouse_id: uuid.UUID, include_deleted: bool = False) -> WarehouseResponse:
        async with self._uow:
            entity = await WarehouseRepository(self._uow.session).get(
                warehouse_id, include_deleted=include_deleted
            )
            if entity is None:
                raise WarehouseNotFoundError()
            return self._response(entity)

    async def list(
        self, *, query: WarehouseListQuery, page: PageSpec
    ) -> tuple[WarehouseListResponse, int]:
        async with self._uow:
            items, total = await WarehouseRepository(self._uow.session).list(
                query_model=query, page=page
            )
            return WarehouseListResponse(items=[self._response(item) for item in items]), total

    async def update(
        self,
        *,
        warehouse_id: uuid.UUID,
        payload: WarehouseUpdateRequest,
        actor_user_id: uuid.UUID | None,
    ) -> WarehouseResponse:
        async with self._uow:
            repository = WarehouseRepository(self._uow.session)
            entity = await repository.get(warehouse_id, for_update=True)
            if entity is None:
                raise WarehouseNotFoundError()
            updates = payload.model_dump(exclude_unset=True)
            target_status = updates.get("status")
            if (
                target_status is not None
                and target_status != "active"
                and target_status != entity.status
                and await repository.has_stock(warehouse_id)
            ):
                raise ConflictError(
                    "The warehouse cannot become unavailable while tracked stock remains.",
                    code="WAREHOUSE_HAS_STOCK",
                )
            for field, value in updates.items():
                setattr(entity, field, value)
            entity.updated_by = actor_user_id
            await self._uow.flush()
            return self._response(entity)

    async def deactivate(
        self, *, warehouse_id: uuid.UUID, actor_user_id: uuid.UUID | None
    ) -> WarehouseMessageResponse:
        async with self._uow:
            repository = WarehouseRepository(self._uow.session)
            entity = await repository.get(warehouse_id, for_update=True)
            if entity is None:
                raise WarehouseNotFoundError()
            if await repository.has_stock(warehouse_id):
                raise ConflictError(
                    "The warehouse cannot be deactivated while tracked stock remains.",
                    code="WAREHOUSE_HAS_STOCK",
                )
            entity.status = "inactive"
            entity.is_deleted = True
            entity.deleted_at = utc_now()
            entity.deleted_by = actor_user_id
            entity.updated_by = actor_user_id
        return WarehouseMessageResponse(message="The warehouse has been deactivated.")

    async def reactivate(
        self, *, warehouse_id: uuid.UUID, actor_user_id: uuid.UUID | None
    ) -> WarehouseResponse:
        async with self._uow:
            repository = WarehouseRepository(self._uow.session)
            entity = await repository.get(
                warehouse_id, include_deleted=True, for_update=True
            )
            if entity is None:
                raise WarehouseNotFoundError()
            if not entity.is_deleted:
                raise ConflictError("The warehouse is already active.")
            if await repository.code_exists(entity.code, exclude_id=entity.id):
                raise ConflictError(
                    "The warehouse code is now in use.",
                    code="WAREHOUSE_ALREADY_EXISTS",
                )
            entity.is_deleted = False
            entity.deleted_at = None
            entity.deleted_by = None
            entity.status = "active"
            entity.updated_by = actor_user_id
            await self._uow.flush()
            return self._response(entity)

    async def list_bins(self, *, warehouse_id: uuid.UUID) -> WarehouseBinListResponse:
        async with self._uow:
            repository = WarehouseRepository(self._uow.session)
            if await repository.get(warehouse_id) is None:
                raise WarehouseNotFoundError()
            rows = await repository.list_bins(warehouse_id)
            return WarehouseBinListResponse(
                items=[
                    WarehouseBinResponse(
                        id=bin_record.id,
                        warehouse_id=bin_record.warehouse_id,
                        zone_id=bin_record.zone_id,
                        zone_code=zone_code,
                        rack_id=bin_record.rack_id,
                        rack_code=rack_code,
                        code=bin_record.code,
                        bin_type=bin_record.bin_type,
                        status=bin_record.status,
                        capacity=bin_record.capacity_json,
                        pick_sequence=bin_record.pick_sequence,
                    )
                    for bin_record, zone_code, rack_code in rows
                ]
            )

    async def upsert_replenishment_rule(
        self,
        *,
        payload: ReplenishmentRuleUpsertRequest,
        actor_user_id: uuid.UUID | None,
    ) -> ReplenishmentRuleResponse:
        async with self._uow:
            repository = WarehouseRepository(self._uow.session)
            if await repository.get(payload.warehouse_id) is None:
                raise WarehouseNotFoundError()
            if not await repository.product_exists(payload.product_id):
                raise ProductNotFoundError()
            if payload.variant_id and not await repository.variant_matches(payload.variant_id, payload.product_id):
                raise ValidationError("The variant does not belong to the product.")
            entity = await repository.get_replenishment_rule(
                warehouse_id=payload.warehouse_id,
                product_id=payload.product_id,
                variant_id=payload.variant_id,
                include_deleted=True,
                for_update=True,
            )
            if entity is None:
                entity = ReplenishmentRules(
                    warehouse_id=payload.warehouse_id,
                    product_id=payload.product_id,
                    variant_id=payload.variant_id,
                    minimum_qty=payload.minimum_quantity,
                    maximum_qty=payload.maximum_quantity,
                    reorder_qty=payload.reorder_quantity,
                    preferred_supplier_id=payload.preferred_supplier_id,
                    is_active=payload.is_active,
                    created_by=actor_user_id,
                    updated_by=actor_user_id,
                )
                repository.add(entity)
            else:
                entity.minimum_qty = payload.minimum_quantity
                entity.maximum_qty = payload.maximum_quantity
                entity.reorder_qty = payload.reorder_quantity
                entity.preferred_supplier_id = payload.preferred_supplier_id
                entity.is_active = payload.is_active
                entity.is_deleted = False
                entity.deleted_at = None
                entity.deleted_by = None
                entity.updated_by = actor_user_id
            await self._uow.flush()
            return self._rule_response(entity)

    @staticmethod
    def _response(entity: Warehouses) -> WarehouseResponse:
        return WarehouseResponse(
            id=entity.id,
            organization_id=entity.organization_id,
            location_id=entity.location_id,
            code=entity.code,
            name=entity.name,
            warehouse_type=entity.warehouse_type,
            status=entity.status,
            supports_cold_chain=entity.supports_cold_chain,
            supports_controlled_drugs=entity.supports_controlled_drugs,
            operating_hours=entity.operating_hours,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            row_version=entity.row_version,
        )

    @staticmethod
    def _rule_response(entity: ReplenishmentRules) -> ReplenishmentRuleResponse:
        return ReplenishmentRuleResponse(
            id=entity.id,
            warehouse_id=entity.warehouse_id,
            product_id=entity.product_id,
            variant_id=entity.variant_id,
            minimum_quantity=entity.minimum_qty,
            maximum_quantity=entity.maximum_qty,
            reorder_quantity=entity.reorder_qty,
            preferred_supplier_id=entity.preferred_supplier_id,
            is_active=entity.is_active,
            row_version=entity.row_version,
        )
