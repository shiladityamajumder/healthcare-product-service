"""REST routes for product catalogue operations."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from app.common.path_params import ProductIdPath
from app.common.response import APIResponse, APIResponseModel
from app.core.dependencies import IdentityDep, PageDep
from app.modules.products.dependencies import ProductServiceDep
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

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("", response_model=APIResponseModel[ProductListResponse], summary="List products")
async def list_products(
    service: ProductServiceDep,
    page: PageDep,
    filters: Annotated[ProductListFilters, Depends()],
) -> JSONResponse:
    result, total = await service.list(filters=filters, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


@router.get("/search", response_model=APIResponseModel[ProductListResponse], summary="Search products")
async def search_products(
    service: ProductServiceDep,
    page: PageDep,
    request: Annotated[ProductSearchRequest, Depends()],
) -> JSONResponse:
    result, total = await service.search(request=request, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


@router.get("/by-code/{value}", response_model=APIResponseModel[ProductResponse], summary="Get product by SKU or slug")
async def get_product_by_code(value: str, service: ProductServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.get_by_code(value=value))


@router.post(
    "",
    response_model=APIResponseModel[ProductResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create product",
)
async def create_product(
    payload: CreateProductRequest,
    identity: IdentityDep,
    service: ProductServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.create(payload=payload, actor_user_id=identity.user_id),
        status_code=status.HTTP_201_CREATED,
    )


@router.patch("/bulk-status", response_model=APIResponseModel[BulkStatusResponse], summary="Bulk update product status")
async def bulk_product_status(
    payload: BulkProductStatusRequest,
    identity: IdentityDep,
    service: ProductServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.bulk_status(payload=payload, actor_user_id=identity.user_id)
    )


@router.get("/{productId}", response_model=APIResponseModel[ProductResponse], summary="Get product")
async def get_product(
    product_id: ProductIdPath,
    service: ProductServiceDep,
    include_deleted: Annotated[bool, Query(alias="includeDeleted")] = False,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.get(product_id=product_id, include_deleted=include_deleted)
    )


@router.patch("/{productId}", response_model=APIResponseModel[ProductResponse], summary="Update product")
async def update_product(
    product_id: ProductIdPath,
    payload: UpdateProductRequest,
    identity: IdentityDep,
    service: ProductServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.update(
            product_id=product_id,
            payload=payload,
            actor_user_id=identity.user_id,
        )
    )


@router.put("/{productId}/details", response_model=APIResponseModel[ProductResponse], summary="Replace product detail collections")
async def replace_product_details(
    product_id: ProductIdPath,
    payload: ReplaceProductDetailsRequest,
    identity: IdentityDep,
    service: ProductServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.replace_details(
            product_id=product_id,
            payload=payload,
            actor_user_id=identity.user_id,
        )
    )


@router.delete("/{productId}", response_model=APIResponseModel[MessageResponse], summary="Deactivate product")
async def deactivate_product(
    product_id: ProductIdPath,
    identity: IdentityDep,
    service: ProductServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.deactivate(product_id=product_id, actor_user_id=identity.user_id)
    )


@router.post("/{productId}/reactivate", response_model=APIResponseModel[ProductResponse], summary="Reactivate product")
async def reactivate_product(
    product_id: ProductIdPath,
    identity: IdentityDep,
    service: ProductServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.reactivate(product_id=product_id, actor_user_id=identity.user_id)
    )
