"""Pricing service dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.db.dependencies import UowDep
from app.modules.pricing.service import PricingService


def get_pricing_service(uow: UowDep) -> PricingService:
    return PricingService(uow=uow)


PricingServiceDep = Annotated[PricingService, Depends(get_pricing_service)]
