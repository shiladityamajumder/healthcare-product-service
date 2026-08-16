# API Guide

## Base URLs

- API: `/api/v1`
- Swagger UI: `/docs`
- ReDoc: `/redoc`
- OpenAPI: `/openapi.json`

## Standard headers

| Header | Direction | Use |
|---|---|---|
| `X-Request-ID` | Request/response | Per-request trace ID when trusted proxy headers are enabled |
| `X-Correlation-ID` | Request/response | Cross-service workflow ID when trusted proxy headers are enabled |
| `X-User-ID` | Request | Trusted gateway actor UUID for audit when enabled |
| `X-User-Role` | Request | Observability context only; not authorization |

## Standard envelope

Collections place page metadata in `meta.pagination`:

```json
{
  "success": true,
  "data": {"items": []},
  "error": null,
  "meta": {
    "requestId": "01...",
    "correlationId": "01...",
    "apiVersion": "v1",
    "timestamp": "2026-08-04T10:00:00Z",
    "pagination": {
      "page": 1,
      "pageSize": 20,
      "totalItems": 0,
      "totalPages": 0,
      "hasNextPage": false,
      "hasPreviousPage": false
    }
  }
}
```

## Product endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/products` | List/filter/sort products |
| POST | `/products` | Create product aggregate |
| GET | `/products/search` | Database-backed catalogue search |
| PATCH | `/products/bulk-status` | Atomic bulk product status change |
| GET | `/products/by-code/{value}` | Lookup by SKU or slug |
| GET | `/products/{productId}` | Full product detail |
| PATCH | `/products/{productId}` | Partial master update |
| DELETE | `/products/{productId}` | Soft-delete/deactivate |
| POST | `/products/{productId}/reactivate` | Restore as inactive |
| PUT | `/products/{productId}/details` | Replace selected nested collections |
| GET | `/products/{productId}/inventory` | Product inventory aggregation |
| GET | `/products/{productId}/warehouses` | Warehouse availability for product |

Product list/search supports `page`, `pageSize`, `sortBy`, `sortOrder`, text search, active/status/reference filters, prescription flag, date filters, warehouse filtering, and availability filtering as represented in the OpenAPI query model. Sort fields are whitelisted.

## Reference endpoints

Each master supports create, list, get, patch, soft-delete, and reactivate:

- `/brands`
- `/manufacturers`
- `/categories`
- `/salts`
- `/dosage-forms`
- `/units`

Additional category endpoint:

- `GET /categories/tree?includeInactive=false`

## Warehouse endpoints

| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/warehouses` | List/create warehouses |
| GET/PATCH/DELETE | `/warehouses/{warehouseId}` | Read/update/deactivate |
| POST | `/warehouses/{warehouseId}/reactivate` | Restore inactive warehouse |
| GET | `/warehouses/{warehouseId}/bins` | List physical bin projection |
| GET | `/warehouses/{warehouseId}/inventory` | Warehouse inventory summary |
| GET | `/warehouses/{warehouseId}/products` | Warehouse product availability |
| POST | `/replenishment-rules/upsert` | Create/update product stock policy |

Warehouse deactivation returns `WAREHOUSE_HAS_STOCK` while any quantity bucket remains positive.

## Inventory endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/product-inventory` | Aggregated product/warehouse inventory |
| GET/POST | `/product-inventory/lots` | List/create lot and initial balance |
| POST | `/product-inventory/adjustments` | Atomic stock increase/decrease |
| POST | `/product-inventory/reservations` | Reserve available stock |
| POST | `/product-inventory/reservations/expire` | Atomically release elapsed reservations in a bounded worker batch |
| POST | `/product-inventory/reservations/{reservationId}/release` | Release reservation |
| POST | `/product-inventory/reservations/{reservationId}/commit` | Consume reserved stock |
| POST | `/product-inventory/holds` | Hold sellable stock |
| POST | `/product-inventory/holds/{holdId}/release` | Release hold |
| GET | `/product-locations` | Bin/lot location projection |
| POST | `/product-locations/relocate` | Move balance quantity between bins |
| POST | `/stock-transfers` | Create transfer |
| GET | `/stock-transfers/{transferId}` | Read transfer |
| POST | `/stock-transfers/{transferId}/dispatch` | Remove source stock |
| POST | `/stock-transfers/{transferId}/receive` | Add destination stock |

Inventory mutation calls require `X-User-ID` after `TRUSTED_PROXY_HEADERS=true` is enabled behind a header-sanitizing gateway. The default is disabled.

## Pricing endpoints

| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/price-books` | List/create price books |
| GET/PATCH/DELETE | `/price-books/{priceBookId}` | Read/update/deactivate |
| POST | `/price-books/{priceBookId}/reactivate` | Restore price book |
| GET/POST | `/product-prices` | List/create effective product prices |
| GET/POST | `/tax-rules` | List/create tax rules |
| GET/PATCH/DELETE | `/tax-rules/{taxRuleId}` | Read/update/deactivate |
| POST | `/tax-rules/{taxRuleId}/reactivate` | Restore tax rule |

Product prices are append-oriented effective records. An overlapping price for the same price book/product/variant is rejected. Tax-rule date windows are similarly non-overlapping per tax code and region.

## Common status codes

- `200` read/update/business operation success
- `201` creation success
- `400` domain validation failure
- `404` missing resource
- `409` duplicate, invalid state transition, insufficient inventory, or concurrency conflict
- `422` malformed request/path/query payload
- `503` readiness dependency unavailable

## Example error

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "INSUFFICIENT_INVENTORY",
    "message": "The inventory adjustment would make stock unavailable or negative.",
    "details": {"availableQuantity": "3.000"}
  },
  "meta": {
    "requestId": "...",
    "correlationId": "...",
    "apiVersion": "v1",
    "timestamp": "2026-08-04T10:00:00Z",
    "pagination": null
  }
}
```

The generated OpenAPI document is the authoritative field-level API reference.
