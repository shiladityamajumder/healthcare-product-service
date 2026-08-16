from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models.enums import ProductType
from app.modules.products.schemas import (
    CreateProductRequest,
    ProductMediaInput,
    ProductVariantInput,
    UpdateProductRequest,
)


def base_payload() -> dict[str, object]:
    return {
        "sku": " med-001 ",
        "name": "Medicine",
        "productType": ProductType.MEDICINE,
    }


def test_create_product_normalizes_sku_and_defaults() -> None:
    payload = CreateProductRequest.model_validate(base_payload())
    assert payload.sku == "MED-001"
    assert payload.is_returnable is True
    assert payload.model_dump(by_alias=True)["productType"] == "medicine"


def test_nonreturnable_product_rejects_return_window() -> None:
    data = base_payload() | {"isReturnable": False, "returnWindowDays": 5}
    with pytest.raises(ValidationError, match="returnWindowDays"):
        CreateProductRequest.model_validate(data)


def test_only_one_default_variant_is_allowed() -> None:
    variants = [
        ProductVariantInput(
            variant_sku=f"V-{index}",
            name="Variant",
            pack_quantity=Decimal("1"),
            is_default=True,
        ).model_dump(by_alias=True)
        for index in range(2)
    ]
    with pytest.raises(ValidationError, match="Only one"):
        CreateProductRequest.model_validate(base_payload() | {"variants": variants})


def test_only_one_primary_product_media_is_allowed() -> None:
    media = [
        ProductMediaInput(
            media_type="image",
            file_object_id="a05f8dd9-b347-4dad-97b4-d87abec62a01",
            is_primary=True,
        ).model_dump(by_alias=True)
        for _ in range(2)
    ]
    with pytest.raises(ValidationError, match="primary"):
        CreateProductRequest.model_validate(base_payload() | {"media": media})


def test_update_product_rejects_empty_patch() -> None:
    with pytest.raises(ValidationError, match="At least one"):
        UpdateProductRequest()


def test_update_product_rejects_null_nonnullable_fields() -> None:
    with pytest.raises(ValidationError, match="cannot be null"):
        UpdateProductRequest.model_validate({"name": None})


def test_replace_product_details_rejects_empty_payload() -> None:
    from app.modules.products.schemas import ReplaceProductDetailsRequest

    with pytest.raises(ValidationError, match="At least one"):
        ReplaceProductDetailsRequest.model_validate({})
