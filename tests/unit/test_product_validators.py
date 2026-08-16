import pytest

from app.common.exceptions import ValidationError
from app.models.enums import ProductStatus
from app.modules.products.validators import validate_status_transition


def test_valid_product_status_transition() -> None:
    validate_status_transition(ProductStatus.DRAFT, ProductStatus.REVIEW)
    validate_status_transition(ProductStatus.ACTIVE, ProductStatus.RECALLED)


def test_invalid_product_status_transition() -> None:
    with pytest.raises(ValidationError) as error:
        validate_status_transition(ProductStatus.DRAFT, ProductStatus.DISCONTINUED)
    assert error.value.code == "INVALID_PRODUCT_STATUS_TRANSITION"
