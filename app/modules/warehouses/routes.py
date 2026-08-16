"""Warehouse master and replenishment-rule routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from app.common.path_params import WarehouseIdPath
from app.common.response import APIResponse, APIResponseModel
from app.core.dependencies import IdentityDep, PageDep
from app.modules.warehouses.dependencies import WarehouseServiceDep
from app.modules.warehouses.schemas import (
    ReplenishmentRuleResponse,
    ReplenishmentRuleUpsertRequest,
    WarehouseBinListResponse,
    WarehouseCreateRequest,
    WarehouseListQuery,
    WarehouseListResponse,
    WarehouseMessageResponse,
    WarehouseResponse,
    WarehouseUpdateRequest,
)

router = APIRouter()
warehouse_router = APIRouter(prefix="/warehouses", tags=["Warehouses"])
replenishment_router = APIRouter(prefix="/replenishment-rules", tags=["Replenishment Rules"])


@warehouse_router.get("", response_model=APIResponseModel[WarehouseListResponse])
async def list_warehouses(
    service: WarehouseServiceDep,
    page: PageDep,
    query: Annotated[WarehouseListQuery, Depends()],
) -> JSONResponse:
    result, total = await service.list(query=query, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


@warehouse_router.post("", response_model=APIResponseModel[WarehouseResponse], status_code=status.HTTP_201_CREATED)
async def create_warehouse(payload: WarehouseCreateRequest, identity: IdentityDep, service: WarehouseServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.create(payload=payload, actor_user_id=identity.user_id), status_code=201)


@warehouse_router.get("/{warehouseId}", response_model=APIResponseModel[WarehouseResponse])
async def get_warehouse(
    warehouse_id: WarehouseIdPath,
    service: WarehouseServiceDep,
    include_deleted: Annotated[bool, Query(alias="includeDeleted")] = False,
) -> JSONResponse:
    return APIResponse.success(data=await service.get(warehouse_id=warehouse_id, include_deleted=include_deleted))


@warehouse_router.patch("/{warehouseId}", response_model=APIResponseModel[WarehouseResponse])
async def update_warehouse(
    warehouse_id: WarehouseIdPath,
    payload: WarehouseUpdateRequest,
    identity: IdentityDep,
    service: WarehouseServiceDep,
) -> JSONResponse:
    return APIResponse.success(data=await service.update(warehouse_id=warehouse_id, payload=payload, actor_user_id=identity.user_id))


@warehouse_router.delete("/{warehouseId}", response_model=APIResponseModel[WarehouseMessageResponse])
async def deactivate_warehouse(warehouse_id: WarehouseIdPath, identity: IdentityDep, service: WarehouseServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.deactivate(warehouse_id=warehouse_id, actor_user_id=identity.user_id))


@warehouse_router.post(
    "/{warehouseId}/reactivate",
    response_model=APIResponseModel[WarehouseResponse],
)
async def reactivate_warehouse(
    warehouse_id: WarehouseIdPath,
    identity: IdentityDep,
    service: WarehouseServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.reactivate(
            warehouse_id=warehouse_id, actor_user_id=identity.user_id
        )
    )


@warehouse_router.get("/{warehouseId}/bins", response_model=APIResponseModel[WarehouseBinListResponse])
async def list_warehouse_bins(warehouse_id: WarehouseIdPath, service: WarehouseServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.list_bins(warehouse_id=warehouse_id))


@replenishment_router.post("/upsert", response_model=APIResponseModel[ReplenishmentRuleResponse])
async def upsert_replenishment_rule(
    payload: ReplenishmentRuleUpsertRequest,
    identity: IdentityDep,
    service: WarehouseServiceDep,
) -> JSONResponse:
    return APIResponse.success(data=await service.upsert_replenishment_rule(payload=payload, actor_user_id=identity.user_id))


router.include_router(warehouse_router)
router.include_router(replenishment_router)
