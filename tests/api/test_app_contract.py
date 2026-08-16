from __future__ import annotations

import uuid

import pytest

from app.common.exceptions import ProductAlreadyExistsError
from app.modules.products.dependencies import get_product_service
from app.modules.products.schemas import ProductListResponse
from tests.factories import product_response_factory


class FakeProductService:
    async def get(self, *, product_id: uuid.UUID, include_deleted: bool = False):
        return product_response_factory(id=product_id, is_deleted=include_deleted)

    async def create(self, *, payload, actor_user_id):
        return product_response_factory(sku=payload.sku, name=payload.name)

    async def list(self, *, filters, page):
        return ProductListResponse(items=[]), 0

    async def search(self, *, request, page):
        return ProductListResponse(items=[]), 0


class DuplicateProductService(FakeProductService):
    async def create(self, *, payload, actor_user_id):
        raise ProductAlreadyExistsError()


@pytest.mark.asyncio
async def test_root_uses_canonical_response_envelope(client) -> None:
    http, _ = client
    response = await http.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["error"] is None
    assert body["meta"]["apiVersion"] == "system"
    assert response.headers["X-Request-ID"]


@pytest.mark.asyncio
async def test_product_get_serializes_camel_case(client) -> None:
    http, app = client
    fake = FakeProductService()
    app.dependency_overrides[get_product_service] = lambda: fake
    product_id = uuid.uuid4()
    response = await http.get(f"/api/v1/products/{product_id}")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["id"] == str(product_id)
    assert "productType" in data
    assert "availableQuantity" in data
    assert "row_version" not in data


@pytest.mark.asyncio
async def test_product_list_returns_page_metadata(client) -> None:
    http, app = client
    app.dependency_overrides[get_product_service] = lambda: FakeProductService()
    response = await http.get("/api/v1/products?page=2&pageSize=10&includeInactive=true")
    assert response.status_code == 200
    pagination = response.json()["meta"]["pagination"]
    assert pagination == {
        "page": 2,
        "pageSize": 10,
        "totalItems": 0,
        "totalPages": 0,
        "hasNextPage": False,
        "hasPreviousPage": False,
    }


@pytest.mark.asyncio
async def test_invalid_product_payload_uses_validation_envelope(client) -> None:
    http, app = client
    app.dependency_overrides[get_product_service] = lambda: FakeProductService()
    response = await http.post("/api/v1/products", json={"name": "Missing SKU"})
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "REQUEST_VALIDATION_ERROR"
    assert body["data"] is None


@pytest.mark.asyncio
async def test_duplicate_product_maps_to_conflict(client) -> None:
    http, app = client
    app.dependency_overrides[get_product_service] = lambda: DuplicateProductService()
    response = await http.post(
        "/api/v1/products",
        json={"sku": "MED-1", "name": "Medicine", "productType": "medicine"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PRODUCT_ALREADY_EXISTS"


@pytest.mark.asyncio
async def test_unknown_route_is_client_safe(client) -> None:
    http, _ = client
    response = await http.get("/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ROUTE_NOT_FOUND"


@pytest.mark.asyncio
async def test_untrusted_proxy_headers_are_ignored() -> None:
    from httpx import ASGITransport, AsyncClient

    from app.core.config import AppSettings
    from app.main import create_app

    supplied_request_id = "gateway-request-id"
    app = create_app(
        AppSettings(
            DATABASE_STARTUP_CHECK=False,
            DATABASE_SCHEMA_CHECK=False,
            LOG_LEVEL="CRITICAL",
            TRUSTED_PROXY_HEADERS=False,
        )
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http:
        response = await http.get(
            "/",
            headers={
                "X-Request-ID": supplied_request_id,
                "X-Correlation-ID": "gateway-correlation-id",
            },
        )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != supplied_request_id
    assert response.headers["X-Correlation-ID"] == response.headers["X-Request-ID"]
