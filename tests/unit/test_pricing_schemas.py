"""Pricing request validation contracts."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.pricing.schemas import (
    PriceBookCreateRequest,
    ProductPriceCreateRequest,
    TaxRuleCreateRequest,
)


def test_product_price_rejects_selling_above_mrp() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        ProductPriceCreateRequest(
            priceBookId=uuid4(),
            productId=uuid4(),
            mrp=Decimal("100.00"),
            sellingPrice=Decimal("101.00"),
            validFrom=now,
        )


def test_product_price_rejects_invalid_effective_window() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        ProductPriceCreateRequest(
            priceBookId=uuid4(),
            productId=uuid4(),
            mrp=Decimal("100.00"),
            sellingPrice=Decimal("90.00"),
            validFrom=now,
            validUntil=now,
        )


def test_price_book_serializes_camel_case() -> None:
    now = datetime.now(UTC)
    model = PriceBookCreateRequest(
        name="Retail India",
        channel="web",
        validFrom=now,
        validUntil=now + timedelta(days=30),
    )
    payload = model.model_dump(by_alias=True)
    assert payload["validFrom"] == now
    assert "valid_from" not in payload


def test_tax_rule_rejects_reverse_date_window() -> None:
    with pytest.raises(ValidationError):
        TaxRuleCreateRequest(
            taxCode="GST12",
            rate=Decimal("12"),
            validFrom=date(2026, 8, 2),
            validUntil=date(2026, 8, 1),
        )
