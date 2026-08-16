# Product API

Routes are below the configured version prefix, normally `/api/v1`. Public catalog reads may be exposed by gateway policy; writes, pricing, inventory, warehouse, and reference administration require authenticated service permissions.

| Method | Path | Authorization | Use |
|---|---|---|---|
| GET | `/products` | Catalog-read | Paginated listing. |
| GET | `/products/search` | Catalog-read | Search/filter products. |
| GET | `/products/by-code/{value}` | Catalog-read | Resolve SKU or slug. |
| GET | `/products/{productId}` | Catalog-read | Read one product. |
| POST | `/products` | Product-write | Create product. |
| PATCH | `/products/{productId}` | Product-write | Update mutable fields. |
| PUT | `/products/{productId}/details` | Product-write | Replace detail collections. |
| PATCH | `/products/bulk-status` | Product-admin | Bulk status change. |
| DELETE/POST | `/products/{productId}` and `/products/{productId}/reactivate` | Product-admin | Deactivate/reactivate. |
| GET/POST/PATCH/DELETE | `/price-books...`, `/product-prices...`, `/tax-rules...` | Pricing permission | Manage pricing/tax. |
| GET/POST/PATCH/DELETE | `/warehouses...`, `/replenishment-rules...` | Warehouse permission | Manage warehouse rules. |
| GET/POST/PATCH/DELETE | `/product-inventory...`, `/product-locations...`, `/stock-transfers...` | Inventory permission | Operate stock. |
| GET/POST/PATCH/DELETE | Reference paths (`/brands`, `/categories`, `/units`, etc.) | Reference permission | Read/curate reference data. |

Example create request:

```json
{"sku":"PARA-500","name":"Paracetamol 500 mg","productType":"medicine","categoryId":"<uuid>","variants":[],"identifiers":[]}
```

400/422 invalid input, 401/403 policy failure, 404 missing resource, 409 duplicate/state conflict, 429 throttling, and 503 database failure. Health endpoints are unauthenticated probes. Runtime OpenAPI is authoritative.
