"""Price-book, product-price, and tax-rule REST APIs."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from app.common.path_params import PriceBookIdPath, TaxRuleIdPath
from app.common.response import APIResponse, APIResponseModel
from app.core.dependencies import IdentityDep, PageDep
from app.modules.pricing.dependencies import PricingServiceDep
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

router = APIRouter()
price_books = APIRouter(prefix="/price-books", tags=["Price Books"])
product_prices = APIRouter(prefix="/product-prices", tags=["Product Prices"])
tax_rules = APIRouter(prefix="/tax-rules", tags=["Tax Rules"])


@price_books.get("", response_model=APIResponseModel[PriceBookListResponse])
async def list_price_books(
    service: PricingServiceDep,
    page: PageDep,
    query: Annotated[PriceBookListQuery, Depends()],
) -> JSONResponse:
    result, total = await service.list_price_books(query=query, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


@price_books.post("", response_model=APIResponseModel[PriceBookResponse], status_code=status.HTTP_201_CREATED)
async def create_price_book(
    payload: PriceBookCreateRequest,
    identity: IdentityDep,
    service: PricingServiceDep,
) -> JSONResponse:
    result = await service.create_price_book(payload=payload, actor_user_id=identity.user_id)
    return APIResponse.success(data=result, status_code=status.HTTP_201_CREATED)


@price_books.get("/{priceBookId}", response_model=APIResponseModel[PriceBookResponse])
async def get_price_book(
    price_book_id: PriceBookIdPath,
    service: PricingServiceDep,
    include_deleted: Annotated[bool, Query(alias="includeDeleted")] = False,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.get_price_book(
            price_book_id=price_book_id,
            include_deleted=include_deleted,
        )
    )


@price_books.patch("/{priceBookId}", response_model=APIResponseModel[PriceBookResponse])
async def update_price_book(
    price_book_id: PriceBookIdPath,
    payload: PriceBookUpdateRequest,
    identity: IdentityDep,
    service: PricingServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.update_price_book(
            price_book_id=price_book_id,
            payload=payload,
            actor_user_id=identity.user_id,
        )
    )


@price_books.delete("/{priceBookId}", response_model=APIResponseModel[PricingMessageResponse])
async def deactivate_price_book(
    price_book_id: PriceBookIdPath,
    identity: IdentityDep,
    service: PricingServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.deactivate_price_book(
            price_book_id=price_book_id,
            actor_user_id=identity.user_id,
        )
    )


@price_books.post(
    "/{priceBookId}/reactivate",
    response_model=APIResponseModel[PriceBookResponse],
)
async def reactivate_price_book(
    price_book_id: PriceBookIdPath,
    identity: IdentityDep,
    service: PricingServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.reactivate_price_book(
            price_book_id=price_book_id,
            actor_user_id=identity.user_id,
        )
    )


@product_prices.get("", response_model=APIResponseModel[ProductPriceListResponse])
async def list_product_prices(
    service: PricingServiceDep,
    page: PageDep,
    query: Annotated[ProductPriceListQuery, Depends()],
) -> JSONResponse:
    result, total = await service.list_product_prices(query=query, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


@product_prices.post("", response_model=APIResponseModel[ProductPriceResponse], status_code=status.HTTP_201_CREATED)
async def create_product_price(
    payload: ProductPriceCreateRequest,
    identity: IdentityDep,
    service: PricingServiceDep,
) -> JSONResponse:
    result = await service.create_product_price(payload=payload, actor_user_id=identity.user_id)
    return APIResponse.success(data=result, status_code=status.HTTP_201_CREATED)


@tax_rules.get("", response_model=APIResponseModel[TaxRuleListResponse])
async def list_tax_rules(
    service: PricingServiceDep,
    page: PageDep,
    query: Annotated[TaxRuleListQuery, Depends()],
) -> JSONResponse:
    result, total = await service.list_tax_rules(query=query, page=page)
    return APIResponse.success(data=result, pagination=page.metadata(total))


@tax_rules.post("", response_model=APIResponseModel[TaxRuleResponse], status_code=status.HTTP_201_CREATED)
async def create_tax_rule(
    payload: TaxRuleCreateRequest,
    identity: IdentityDep,
    service: PricingServiceDep,
) -> JSONResponse:
    result = await service.create_tax_rule(payload=payload, actor_user_id=identity.user_id)
    return APIResponse.success(data=result, status_code=status.HTTP_201_CREATED)


@tax_rules.get("/{taxRuleId}", response_model=APIResponseModel[TaxRuleResponse])
async def get_tax_rule(
    tax_rule_id: TaxRuleIdPath,
    service: PricingServiceDep,
    include_deleted: Annotated[bool, Query(alias="includeDeleted")] = False,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.get_tax_rule(
            tax_rule_id=tax_rule_id,
            include_deleted=include_deleted,
        )
    )


@tax_rules.patch("/{taxRuleId}", response_model=APIResponseModel[TaxRuleResponse])
async def update_tax_rule(
    tax_rule_id: TaxRuleIdPath,
    payload: TaxRuleUpdateRequest,
    identity: IdentityDep,
    service: PricingServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.update_tax_rule(
            tax_rule_id=tax_rule_id,
            payload=payload,
            actor_user_id=identity.user_id,
        )
    )


@tax_rules.delete("/{taxRuleId}", response_model=APIResponseModel[PricingMessageResponse])
async def deactivate_tax_rule(
    tax_rule_id: TaxRuleIdPath,
    identity: IdentityDep,
    service: PricingServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.deactivate_tax_rule(
            tax_rule_id=tax_rule_id,
            actor_user_id=identity.user_id,
        )
    )


@tax_rules.post(
    "/{taxRuleId}/reactivate",
    response_model=APIResponseModel[TaxRuleResponse],
)
async def reactivate_tax_rule(
    tax_rule_id: TaxRuleIdPath,
    identity: IdentityDep,
    service: PricingServiceDep,
) -> JSONResponse:
    return APIResponse.success(
        data=await service.reactivate_tax_rule(
            tax_rule_id=tax_rule_id,
            actor_user_id=identity.user_id,
        )
    )


router.include_router(price_books)
router.include_router(product_prices)
router.include_router(tax_rules)
