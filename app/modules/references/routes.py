"""REST APIs for catalogue reference data."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from app.common.path_params import EntityIdPath
from app.common.response import APIResponse, APIResponseModel
from app.core.dependencies import IdentityDep, PageDep
from app.modules.references.dependencies import (
    BrandServiceDep,
    CategoryServiceDep,
    DosageFormServiceDep,
    ManufacturerServiceDep,
    SaltServiceDep,
    UnitServiceDep,
)
from app.modules.references.schemas import (
    BrandCreateRequest,
    BrandUpdateRequest,
    CategoryCreateRequest,
    CategoryTreeResponse,
    CategoryUpdateRequest,
    DosageFormCreateRequest,
    DosageFormUpdateRequest,
    ManufacturerCreateRequest,
    ManufacturerUpdateRequest,
    ReferenceListQuery,
    ReferenceListResponse,
    ReferenceMessageResponse,
    ReferenceResponse,
    SaltCreateRequest,
    SaltUpdateRequest,
    UnitCreateRequest,
    UnitUpdateRequest,
)

router = APIRouter()


def _list_response(result: ReferenceListResponse, page: Any, total: int) -> JSONResponse:
    return APIResponse.success(data=result, pagination=page.metadata(total))


# Brands
brands = APIRouter(prefix="/brands", tags=["Brands"])


@brands.get("", response_model=APIResponseModel[ReferenceListResponse])
async def list_brands(service: BrandServiceDep, page: PageDep, query: Annotated[ReferenceListQuery, Depends()]) -> JSONResponse:
    result, total = await service.list(query=query, page=page)
    return _list_response(result, page, total)


@brands.post("", response_model=APIResponseModel[ReferenceResponse], status_code=status.HTTP_201_CREATED)
async def create_brand(payload: BrandCreateRequest, identity: IdentityDep, service: BrandServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.create(payload=payload, actor_user_id=identity.user_id), status_code=201)


@brands.get("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def get_brand(entity_id: EntityIdPath, service: BrandServiceDep, include_deleted: Annotated[bool, Query(alias="includeDeleted")] = False) -> JSONResponse:
    return APIResponse.success(data=await service.get(entity_id=entity_id, include_deleted=include_deleted))


@brands.patch("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def update_brand(entity_id: EntityIdPath, payload: BrandUpdateRequest, identity: IdentityDep, service: BrandServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.update(entity_id=entity_id, payload=payload, actor_user_id=identity.user_id))


@brands.delete("/{entityId}", response_model=APIResponseModel[ReferenceMessageResponse])
async def delete_brand(entity_id: EntityIdPath, identity: IdentityDep, service: BrandServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.deactivate(entity_id=entity_id, actor_user_id=identity.user_id))


@brands.post("/{entityId}/reactivate", response_model=APIResponseModel[ReferenceResponse])
async def reactivate_brand(entity_id: EntityIdPath, identity: IdentityDep, service: BrandServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.reactivate(entity_id=entity_id, actor_user_id=identity.user_id))


# Manufacturers
manufacturers = APIRouter(prefix="/manufacturers", tags=["Manufacturers"])


@manufacturers.get("", response_model=APIResponseModel[ReferenceListResponse])
async def list_manufacturers(service: ManufacturerServiceDep, page: PageDep, query: Annotated[ReferenceListQuery, Depends()]) -> JSONResponse:
    result, total = await service.list(query=query, page=page)
    return _list_response(result, page, total)


@manufacturers.post("", response_model=APIResponseModel[ReferenceResponse], status_code=201)
async def create_manufacturer(payload: ManufacturerCreateRequest, identity: IdentityDep, service: ManufacturerServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.create(payload=payload, actor_user_id=identity.user_id), status_code=201)


@manufacturers.get("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def get_manufacturer(entity_id: EntityIdPath, service: ManufacturerServiceDep, include_deleted: Annotated[bool, Query(alias="includeDeleted")] = False) -> JSONResponse:
    return APIResponse.success(data=await service.get(entity_id=entity_id, include_deleted=include_deleted))


@manufacturers.patch("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def update_manufacturer(entity_id: EntityIdPath, payload: ManufacturerUpdateRequest, identity: IdentityDep, service: ManufacturerServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.update(entity_id=entity_id, payload=payload, actor_user_id=identity.user_id))


@manufacturers.delete("/{entityId}", response_model=APIResponseModel[ReferenceMessageResponse])
async def delete_manufacturer(entity_id: EntityIdPath, identity: IdentityDep, service: ManufacturerServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.deactivate(entity_id=entity_id, actor_user_id=identity.user_id))


@manufacturers.post("/{entityId}/reactivate", response_model=APIResponseModel[ReferenceResponse])
async def reactivate_manufacturer(entity_id: EntityIdPath, identity: IdentityDep, service: ManufacturerServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.reactivate(entity_id=entity_id, actor_user_id=identity.user_id))


# Categories
categories = APIRouter(prefix="/categories", tags=["Categories"])


@categories.get("", response_model=APIResponseModel[ReferenceListResponse])
async def list_categories(service: CategoryServiceDep, page: PageDep, query: Annotated[ReferenceListQuery, Depends()]) -> JSONResponse:
    result, total = await service.list(query=query, page=page)
    return _list_response(result, page, total)


@categories.get("/tree", response_model=APIResponseModel[CategoryTreeResponse])
async def category_tree(service: CategoryServiceDep, include_inactive: Annotated[bool, Query(alias="includeInactive")] = False) -> JSONResponse:
    return APIResponse.success(data=await service.tree(include_inactive=include_inactive))


@categories.post("", response_model=APIResponseModel[ReferenceResponse], status_code=201)
async def create_category(payload: CategoryCreateRequest, identity: IdentityDep, service: CategoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.create(payload=payload, actor_user_id=identity.user_id), status_code=201)


@categories.get("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def get_category(entity_id: EntityIdPath, service: CategoryServiceDep, include_deleted: Annotated[bool, Query(alias="includeDeleted")] = False) -> JSONResponse:
    return APIResponse.success(data=await service.get(entity_id=entity_id, include_deleted=include_deleted))


@categories.patch("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def update_category(entity_id: EntityIdPath, payload: CategoryUpdateRequest, identity: IdentityDep, service: CategoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.update(entity_id=entity_id, payload=payload, actor_user_id=identity.user_id))


@categories.delete("/{entityId}", response_model=APIResponseModel[ReferenceMessageResponse])
async def delete_category(entity_id: EntityIdPath, identity: IdentityDep, service: CategoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.deactivate(entity_id=entity_id, actor_user_id=identity.user_id))


@categories.post("/{entityId}/reactivate", response_model=APIResponseModel[ReferenceResponse])
async def reactivate_category(entity_id: EntityIdPath, identity: IdentityDep, service: CategoryServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.reactivate(entity_id=entity_id, actor_user_id=identity.user_id))


# Salts
salts = APIRouter(prefix="/salts", tags=["Salts and Compositions"])


@salts.get("", response_model=APIResponseModel[ReferenceListResponse])
async def list_salts(service: SaltServiceDep, page: PageDep, query: Annotated[ReferenceListQuery, Depends()]) -> JSONResponse:
    result, total = await service.list(query=query, page=page)
    return _list_response(result, page, total)


@salts.post("", response_model=APIResponseModel[ReferenceResponse], status_code=201)
async def create_salt(payload: SaltCreateRequest, identity: IdentityDep, service: SaltServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.create(payload=payload, actor_user_id=identity.user_id), status_code=201)


@salts.get("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def get_salt(entity_id: EntityIdPath, service: SaltServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.get(entity_id=entity_id))


@salts.patch("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def update_salt(entity_id: EntityIdPath, payload: SaltUpdateRequest, identity: IdentityDep, service: SaltServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.update(entity_id=entity_id, payload=payload, actor_user_id=identity.user_id))


@salts.delete("/{entityId}", response_model=APIResponseModel[ReferenceMessageResponse])
async def delete_salt(entity_id: EntityIdPath, identity: IdentityDep, service: SaltServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.deactivate(entity_id=entity_id, actor_user_id=identity.user_id))


@salts.post("/{entityId}/reactivate", response_model=APIResponseModel[ReferenceResponse])
async def reactivate_salt(entity_id: EntityIdPath, identity: IdentityDep, service: SaltServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.reactivate(entity_id=entity_id, actor_user_id=identity.user_id))


# Dosage forms
dosage_forms = APIRouter(prefix="/dosage-forms", tags=["Dosage Forms"])


@dosage_forms.get("", response_model=APIResponseModel[ReferenceListResponse])
async def list_dosage_forms(service: DosageFormServiceDep, page: PageDep, query: Annotated[ReferenceListQuery, Depends()]) -> JSONResponse:
    result, total = await service.list(query=query, page=page)
    return _list_response(result, page, total)


@dosage_forms.post("", response_model=APIResponseModel[ReferenceResponse], status_code=201)
async def create_dosage_form(payload: DosageFormCreateRequest, identity: IdentityDep, service: DosageFormServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.create(payload=payload, actor_user_id=identity.user_id), status_code=201)


@dosage_forms.get("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def get_dosage_form(entity_id: EntityIdPath, service: DosageFormServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.get(entity_id=entity_id))


@dosage_forms.patch("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def update_dosage_form(entity_id: EntityIdPath, payload: DosageFormUpdateRequest, identity: IdentityDep, service: DosageFormServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.update(entity_id=entity_id, payload=payload, actor_user_id=identity.user_id))


@dosage_forms.delete("/{entityId}", response_model=APIResponseModel[ReferenceMessageResponse])
async def delete_dosage_form(entity_id: EntityIdPath, identity: IdentityDep, service: DosageFormServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.deactivate(entity_id=entity_id, actor_user_id=identity.user_id))


@dosage_forms.post("/{entityId}/reactivate", response_model=APIResponseModel[ReferenceResponse])
async def reactivate_dosage_form(entity_id: EntityIdPath, identity: IdentityDep, service: DosageFormServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.reactivate(entity_id=entity_id, actor_user_id=identity.user_id))


# Units
units = APIRouter(prefix="/units", tags=["Units of Measure"])


@units.get("", response_model=APIResponseModel[ReferenceListResponse])
async def list_units(service: UnitServiceDep, page: PageDep, query: Annotated[ReferenceListQuery, Depends()]) -> JSONResponse:
    result, total = await service.list(query=query, page=page)
    return _list_response(result, page, total)


@units.post("", response_model=APIResponseModel[ReferenceResponse], status_code=201)
async def create_unit(payload: UnitCreateRequest, identity: IdentityDep, service: UnitServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.create(payload=payload, actor_user_id=identity.user_id), status_code=201)


@units.get("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def get_unit(entity_id: EntityIdPath, service: UnitServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.get(entity_id=entity_id))


@units.patch("/{entityId}", response_model=APIResponseModel[ReferenceResponse])
async def update_unit(entity_id: EntityIdPath, payload: UnitUpdateRequest, identity: IdentityDep, service: UnitServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.update(entity_id=entity_id, payload=payload, actor_user_id=identity.user_id))


@units.delete("/{entityId}", response_model=APIResponseModel[ReferenceMessageResponse])
async def delete_unit(entity_id: EntityIdPath, identity: IdentityDep, service: UnitServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.deactivate(entity_id=entity_id, actor_user_id=identity.user_id))


@units.post("/{entityId}/reactivate", response_model=APIResponseModel[ReferenceResponse])
async def reactivate_unit(entity_id: EntityIdPath, identity: IdentityDep, service: UnitServiceDep) -> JSONResponse:
    return APIResponse.success(data=await service.reactivate(entity_id=entity_id, actor_user_id=identity.user_id))


for child in (brands, manufacturers, categories, salts, dosage_forms, units):
    router.include_router(child)
