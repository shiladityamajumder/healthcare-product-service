"""Reference-data service dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.db.dependencies import UowDep
from app.modules.references.service import CategoryService, ReferenceService


def get_brand_service(uow: UowDep) -> ReferenceService:
    return ReferenceService(uow=uow, resource="brands")


def get_manufacturer_service(uow: UowDep) -> ReferenceService:
    return ReferenceService(uow=uow, resource="manufacturers")


def get_salt_service(uow: UowDep) -> ReferenceService:
    return ReferenceService(uow=uow, resource="salts")


def get_dosage_form_service(uow: UowDep) -> ReferenceService:
    return ReferenceService(uow=uow, resource="dosage-forms")


def get_unit_service(uow: UowDep) -> ReferenceService:
    return ReferenceService(uow=uow, resource="units")


def get_category_service(uow: UowDep) -> CategoryService:
    return CategoryService(uow=uow)


BrandServiceDep = Annotated[ReferenceService, Depends(get_brand_service)]
ManufacturerServiceDep = Annotated[ReferenceService, Depends(get_manufacturer_service)]
SaltServiceDep = Annotated[ReferenceService, Depends(get_salt_service)]
DosageFormServiceDep = Annotated[ReferenceService, Depends(get_dosage_form_service)]
UnitServiceDep = Annotated[ReferenceService, Depends(get_unit_service)]
CategoryServiceDep = Annotated[CategoryService, Depends(get_category_service)]
