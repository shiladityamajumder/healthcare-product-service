"""Versioned API router composition."""

from fastapi import APIRouter

from app.modules.inventory.routes import router as inventory_router
from app.modules.products.routes import router as product_router
from app.modules.pricing.routes import router as pricing_router
from app.modules.references.routes import router as reference_router
from app.modules.warehouses.routes import router as warehouse_router

router = APIRouter()
router.include_router(product_router)
router.include_router(pricing_router)
router.include_router(reference_router)
router.include_router(warehouse_router)
router.include_router(inventory_router)
