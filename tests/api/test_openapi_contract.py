def test_openapi_exposes_expected_product_and_inventory_routes(settings) -> None:
    from app.main import create_app

    schema = create_app(settings).openapi()
    paths = schema["paths"]
    assert "/api/v1/products" in paths
    assert "/api/v1/products/search" in paths
    assert "/api/v1/product-inventory/adjustments" in paths
    assert "/api/v1/product-inventory/reservations/expire" in paths
    assert "/api/v1/product-locations/relocate" in paths
    assert "/api/v1/stock-transfers/{transferId}/receive" in paths
    assert "/api/v1/categories/tree" in paths


def test_openapi_query_parameters_use_camel_case(settings) -> None:
    from app.main import create_app

    schema = create_app(settings).openapi()
    parameters = schema["paths"]["/api/v1/products"]["get"]["parameters"]
    names = {item["name"] for item in parameters}
    assert {"page", "pageSize", "sortBy", "sortOrder", "includeInactive"}.issubset(names)


def test_pricing_paths_are_exposed(settings) -> None:
    from app.main import create_app

    schema = create_app(settings).openapi()
    paths = schema["paths"]
    assert set(paths["/api/v1/price-books"]) == {"get", "post"}
    assert set(paths["/api/v1/product-prices"]) == {"get", "post"}
    assert set(paths["/api/v1/tax-rules"]) == {"get", "post"}
    assert "patch" in paths["/api/v1/price-books/{priceBookId}"]
    assert "patch" in paths["/api/v1/tax-rules/{taxRuleId}"]
