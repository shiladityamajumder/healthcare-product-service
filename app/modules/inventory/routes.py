"""REST APIs for product inventory and warehouse stock workflows."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from app.common.path_params import (
    HoldIdPath,
    ProductIdPath,
    ReservationIdPath,
    TransferIdPath,
    WarehouseIdPath,
)
from app.common.response import APIResponse, APIResponseModel
from app.core.dependencies import IdentityDep, PageDep
from app.modules.inventory.dependencies import InventoryServiceDep
from app.modules.inventory.schemas import (
    ExpireReservationsRequest,
    ExpireReservationsResponse,
    InventoryAdjustmentRequest,
    InventoryAdjustmentResponse,
    InventoryHoldRequest,
    InventoryHoldResponse,
    InventoryListFilters,
    InventoryListResponse,
    InventoryLotCreateRequest,
    InventoryLotListResponse,
    InventoryLotResponse,
    InventoryMessageResponse,
    InventoryRelocationRequest,
    InventoryReservationRequest,
    InventoryReservationResponse,
    ProductInventoryResponse,
    ProductLocationListResponse,
    StockTransferCreateRequest,
    StockTransferReceiveRequest,
    StockTransferResponse,
)

router = APIRouter()
inventory_router = APIRouter(prefix="/product-inventory", tags=["Product Inventory"])
location_router = APIRouter(prefix="/product-locations", tags=["Product Locations"])
transfer_router = APIRouter(prefix="/stock-transfers", tags=["Stock Transfers"])
product_inventory_router = APIRouter(tags=["Product Inventory"])


@inventory_router.get("", response_model=APIResponseModel[InventoryListResponse], summary="List inventory summaries")
async def list_inventory(
    service: InventoryServiceDep,
    page: PageDep,
    filters: Annotated[InventoryListFilters, Depends()],
) -> JSONResponse:
    result, total = await service.list_inventory(filters=filters, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


@inventory_router.get("/lots", response_model=APIResponseModel[InventoryLotListResponse], summary="List batch-level inventory")
async def list_inventory_lots(
    service: InventoryServiceDep,
    page: PageDep,
    filters: Annotated[InventoryListFilters, Depends()],
) -> JSONResponse:
    result, total = await service.list_lots(filters=filters, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


@inventory_router.post(
    "/lots",
    response_model=APIResponseModel[InventoryLotResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create inventory lot",
)
async def create_inventory_lot(
    payload: InventoryLotCreateRequest,
    identity: IdentityDep,
    service: InventoryServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.create_lot(payload=payload, actor_user_id=identity.user_id),
        status_code=status.HTTP_201_CREATED,
    )


@inventory_router.post("/adjustments", response_model=APIResponseModel[InventoryAdjustmentResponse], summary="Post inventory adjustment")
async def adjust_inventory(
    payload: InventoryAdjustmentRequest,
    identity: IdentityDep,
    service: InventoryServiceDep,
) -> JSONResponse:
    return APIResponse.success(data=await service.adjust(payload=payload, actor_user_id=identity.user_id))


@inventory_router.post("/reservations", response_model=APIResponseModel[InventoryReservationResponse], status_code=201, summary="Reserve inventory")
async def reserve_inventory(
    payload: InventoryReservationRequest,
    identity: IdentityDep,
    service: InventoryServiceDep,
) -> JSONResponse:
    return APIResponse.success(data=await service.reserve(payload=payload, actor_user_id=identity.user_id), status_code=201)


@inventory_router.post(
    "/reservations/expire",
    response_model=APIResponseModel[ExpireReservationsResponse],
    summary="Expire elapsed stock reservations",
)
async def expire_reservations(
    payload: ExpireReservationsRequest,
    identity: IdentityDep,
    service: InventoryServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.expire_reservations(
            payload=payload,
            actor_user_id=identity.user_id,
        )
    )


@inventory_router.post("/reservations/{reservationId}/release", response_model=APIResponseModel[InventoryReservationResponse], summary="Release reservation")
async def release_reservation(reservation_id: ReservationIdPath, identity: IdentityDep, service: InventoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.release_reservation(reservation_id=reservation_id, actor_user_id=identity.user_id))


@inventory_router.post("/reservations/{reservationId}/commit", response_model=APIResponseModel[InventoryReservationResponse], summary="Commit reservation")
async def commit_reservation(reservation_id: ReservationIdPath, identity: IdentityDep, service: InventoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.commit_reservation(reservation_id=reservation_id, actor_user_id=identity.user_id))


@inventory_router.post("/holds", response_model=APIResponseModel[InventoryHoldResponse], status_code=201, summary="Create stock hold")
async def create_hold(payload: InventoryHoldRequest, identity: IdentityDep, service: InventoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.create_hold(payload=payload, actor_user_id=identity.user_id), status_code=201)


@inventory_router.post("/holds/{holdId}/release", response_model=APIResponseModel[InventoryHoldResponse], summary="Release stock hold")
async def release_hold(hold_id: HoldIdPath, identity: IdentityDep, service: InventoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.release_hold(hold_id=hold_id, actor_user_id=identity.user_id))


@location_router.get("", response_model=APIResponseModel[ProductLocationListResponse], summary="List product warehouse locations")
async def list_product_locations(
    service: InventoryServiceDep,
    page: PageDep,
    filters: Annotated[InventoryListFilters, Depends()],
) -> JSONResponse:
    result, total = await service.list_locations(filters=filters, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


@location_router.post("/relocate", response_model=APIResponseModel[InventoryMessageResponse], summary="Relocate stock between bins")
async def relocate_product_inventory(payload: InventoryRelocationRequest, identity: IdentityDep, service: InventoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.relocate(payload=payload, actor_user_id=identity.user_id))


@transfer_router.post("", response_model=APIResponseModel[StockTransferResponse], status_code=201, summary="Create stock transfer")
async def create_stock_transfer(payload: StockTransferCreateRequest, identity: IdentityDep, service: InventoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.create_transfer(payload=payload, actor_user_id=identity.user_id), status_code=201)


@transfer_router.get("/{transferId}", response_model=APIResponseModel[StockTransferResponse], summary="Get stock transfer")
async def get_stock_transfer(transfer_id: TransferIdPath, service: InventoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.get_transfer(transfer_id=transfer_id))


@transfer_router.post("/{transferId}/dispatch", response_model=APIResponseModel[StockTransferResponse], summary="Dispatch stock transfer")
async def dispatch_stock_transfer(transfer_id: TransferIdPath, identity: IdentityDep, service: InventoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.dispatch_transfer(transfer_id=transfer_id, actor_user_id=identity.user_id))


@transfer_router.post("/{transferId}/receive", response_model=APIResponseModel[StockTransferResponse], summary="Receive stock transfer")
async def receive_stock_transfer(transfer_id: TransferIdPath, payload: StockTransferReceiveRequest, identity: IdentityDep, service: InventoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.receive_transfer(transfer_id=transfer_id, payload=payload, actor_user_id=identity.user_id))


@product_inventory_router.get("/products/{productId}/inventory", response_model=APIResponseModel[ProductInventoryResponse], summary="Get product inventory across warehouses")
async def get_product_inventory(
    product_id: ProductIdPath,
    service: InventoryServiceDep,
    warehouse_id: Annotated[uuid.UUID | None, Query(alias="warehouseId")] = None,
) -> JSONResponse:
    return APIResponse.success(data=await service.product_inventory(product_id=product_id, warehouse_id=warehouse_id))


@product_inventory_router.get("/products/{productId}/warehouses", response_model=APIResponseModel[ProductInventoryResponse], summary="Get warehouses carrying a product")
async def get_product_warehouses(product_id: ProductIdPath, service: InventoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.product_inventory(product_id=product_id))


@product_inventory_router.get("/warehouses/{warehouseId}/inventory", response_model=APIResponseModel[InventoryListResponse], summary="Get warehouse inventory")
async def get_warehouse_inventory(
    warehouse_id: WarehouseIdPath,
    service: InventoryServiceDep,
    page: PageDep,
    filters: Annotated[InventoryListFilters, Depends()],
) -> JSONResponse:
    effective = filters.model_copy(update={"warehouse_id": warehouse_id})
    result, total = await service.list_inventory(filters=effective, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


@product_inventory_router.get("/warehouses/{warehouseId}/products", response_model=APIResponseModel[InventoryListResponse], summary="List warehouse products")
async def get_warehouse_products(
    warehouse_id: WarehouseIdPath,
    service: InventoryServiceDep,
    page: PageDep,
    filters: Annotated[InventoryListFilters, Depends()],
) -> JSONResponse:
    effective = filters.model_copy(update={"warehouse_id": warehouse_id})
    result, total = await service.list_inventory(filters=effective, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


for child in (inventory_router, location_router, transfer_router, product_inventory_router):
    router.include_router(child)
