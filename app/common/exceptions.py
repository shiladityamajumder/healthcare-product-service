"""Framework-independent domain and application exceptions."""

from __future__ import annotations

from typing import Any, ClassVar


class AppError(Exception):
    """Base expected failure carrying only client-safe information."""

    default_code: ClassVar[str] = "APPLICATION_ERROR"
    default_message: ClassVar[str] = "The operation could not be completed."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: Any | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(message or self.default_message)
        self.code = code or self.default_code
        self.message = message or self.default_message
        self.details = details


class ValidationError(AppError):
    default_code = "BUSINESS_VALIDATION_ERROR"
    default_message = "The request violates a business rule."


class NotFoundError(AppError):
    default_code = "RESOURCE_NOT_FOUND"
    default_message = "The requested resource was not found."


class ConflictError(AppError):
    default_code = "RESOURCE_CONFLICT"
    default_message = "The requested operation conflicts with existing data."


class ProductNotFoundError(NotFoundError):
    default_code = "PRODUCT_NOT_FOUND"
    default_message = "The product was not found."


class ProductAlreadyExistsError(ConflictError):
    default_code = "PRODUCT_ALREADY_EXISTS"
    default_message = "A product with the same SKU, slug, or identifier already exists."


class CategoryNotFoundError(NotFoundError):
    default_code = "CATEGORY_NOT_FOUND"
    default_message = "The category was not found."


class WarehouseNotFoundError(NotFoundError):
    default_code = "WAREHOUSE_NOT_FOUND"
    default_message = "The warehouse was not found."


class InventoryLotNotFoundError(NotFoundError):
    default_code = "INVENTORY_LOT_NOT_FOUND"
    default_message = "The inventory lot was not found."


class InsufficientInventoryError(ConflictError):
    default_code = "INSUFFICIENT_INVENTORY"
    default_message = "The inventory adjustment would make stock unavailable or negative."


class InvalidInventoryAdjustmentError(ValidationError):
    default_code = "INVALID_INVENTORY_ADJUSTMENT"
    default_message = "The inventory adjustment is invalid."


class DuplicateProductLocationError(ConflictError):
    default_code = "DUPLICATE_PRODUCT_LOCATION"
    default_message = "The product already has stock at this warehouse bin and lot."


class InvalidSortFieldError(ValidationError):
    default_code = "INVALID_SORT_FIELD"
    default_message = "The requested sort field is not supported."


class ConcurrentUpdateError(ConflictError):
    default_code = "CONCURRENT_UPDATE"
    default_message = "The record changed during the operation. Retry with fresh data."
