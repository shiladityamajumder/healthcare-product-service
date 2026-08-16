"""Product business invariants independent of persistence."""

from __future__ import annotations

from app.common.exceptions import ValidationError
from app.models.enums import ProductStatus

_ALLOWED_STATUS_TRANSITIONS: dict[ProductStatus, set[ProductStatus]] = {
    ProductStatus.DRAFT: {ProductStatus.REVIEW, ProductStatus.ACTIVE, ProductStatus.INACTIVE},
    ProductStatus.REVIEW: {ProductStatus.DRAFT, ProductStatus.ACTIVE, ProductStatus.INACTIVE},
    ProductStatus.ACTIVE: {
        ProductStatus.INACTIVE,
        ProductStatus.DISCONTINUED,
        ProductStatus.RECALLED,
    },
    ProductStatus.INACTIVE: {ProductStatus.DRAFT, ProductStatus.REVIEW, ProductStatus.ACTIVE},
    ProductStatus.DISCONTINUED: {ProductStatus.INACTIVE},
    ProductStatus.RECALLED: {ProductStatus.INACTIVE},
}


def validate_status_transition(current: ProductStatus, target: ProductStatus) -> None:
    """Reject state jumps that bypass review, recall, or discontinuation policy."""
    if target == current:
        return
    if target not in _ALLOWED_STATUS_TRANSITIONS[current]:
        raise ValidationError(
            "The requested product status transition is not allowed.",
            code="INVALID_PRODUCT_STATUS_TRANSITION",
            details={"currentStatus": current.value, "targetStatus": target.value},
        )
