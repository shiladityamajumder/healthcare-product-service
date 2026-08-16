from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.common.exceptions import ValidationError
from app.modules.products.schemas import ProductContentInput
from app.modules.products.service import ProductService


def test_product_service_enforces_configured_search_limit() -> None:
    service = ProductService(uow=AsyncMock(), max_search_length=5)

    with pytest.raises(ValidationError, match="maximum length"):
        service._validate_search_length("abcdef")


@pytest.mark.asyncio
async def test_content_replacement_reuses_soft_deleted_unique_key() -> None:
    existing = SimpleNamespace(
        locale="en-IN",
        content_type="description",
        title="Old",
        body="Old body",
        structured_content={},
        is_deleted=True,
        deleted_at=object(),
        deleted_by=object(),
        updated_by=None,
    )
    repository = SimpleNamespace(
        content_rows=AsyncMock(return_value=[existing]),
        add=AsyncMock(),
    )
    service = ProductService(uow=AsyncMock())
    item = ProductContentInput(
        locale="en-IN",
        content_type="description",
        title="New",
        body="New body",
    )

    await service._replace_content(
        repository,
        __import__("uuid").uuid4(),
        [item],
        __import__("uuid").uuid4(),
    )

    assert existing.body == "New body"
    assert existing.is_deleted is False
    repository.add.assert_not_called()
