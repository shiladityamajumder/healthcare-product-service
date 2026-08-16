"""Maintainable contract factories for tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from app.models.enums import ProductStatus, ProductType
from app.modules.products.schemas import ProductResponse


def product_response_factory(**overrides: object) -> ProductResponse:
    now = datetime.now(UTC)
    values: dict[str, object] = {
        "id": uuid.uuid4(),
        "sku": "PCM-500",
        "name": "Paracetamol 500 mg",
        "display_name": "Paracetamol 500 mg Tablets",
        "slug": "paracetamol-500-mg",
        "product_type": ProductType.MEDICINE,
        "status": ProductStatus.ACTIVE,
        "brand_id": None,
        "brand_name": None,
        "manufacturer_id": None,
        "manufacturer_name": None,
        "category_id": None,
        "category_name": None,
        "prescription_required": False,
        "available_quantity": Decimal("12.000"),
        "created_at": now,
        "updated_at": now,
        "row_version": 1,
        "dosage_form_id": None,
        "strength_display": "500 mg",
        "pack_size_display": "10 tablets",
        "schedule_class": None,
        "is_returnable": True,
        "return_window_days": 7,
        "tax_code": "GST5",
        "hsn_code": "3004",
        "published_at": now,
        "discontinued_at": None,
        "search_keywords": ["fever", "pain"],
        "is_deleted": False,
        "variants": [],
        "identifiers": [],
        "salts": [],
        "attributes": [],
        "content": [],
        "media": [],
        "regulatory": None,
    }
    values.update(overrides)
    return ProductResponse(**values)
