# Healthcare Product Service API Reference

> **Service:** `healthcare-product-service`  
> **API version:** `v1`  
> **Document status:** implementation-aligned reference  
> **Last reviewed:** 2026-08-18  
> **Audience:** API Gateway teams, catalogue and commerce teams, warehouse/inventory teams, SRE, QA, security reviewers, and backend consumers

This document is the consumer contract for the Healthcare Product Service. It describes every implemented HTTP operation, request and response shape, authentication and trusted-header behavior, pagination and filter rules, catalogue and pricing invariants, inventory state transitions, error contracts, retry guidance, and operational boundaries.

The service owns runtime operations for product catalogue data, reference masters, price books, product prices, tax rules, warehouse masters, replenishment rules, lot-aware inventory, reservations, holds, bin relocations, and stock transfers. PostgreSQL schemas and migrations remain owned by `healthcare_db`; binary product assets remain owned by the file service.

---

## 1. Integration overview

### 1.1 Environments and base URL

The deployment owner supplies the host name. Examples use:

```text
https://products.internal.example.com
```

| Surface            | Default path              | Purpose                                                          |
| ------------------ | ------------------------- | ---------------------------------------------------------------- |
| Versioned API      | `/api/v1`                 | Product, reference, pricing, warehouse, and inventory operations |
| Service descriptor | `/`                       | Runtime discovery                                                |
| Liveness           | `/health`, `/health/live` | Process probe                                                    |
| Readiness          | `/health/ready`           | PostgreSQL and migrated-schema probe                             |
| Swagger UI         | `/docs`                   | Interactive API documentation when enabled                       |
| ReDoc              | `/redoc`                  | Alternative API reference when enabled                           |
| OpenAPI JSON       | `/openapi.json`           | Machine-readable contract when enabled                           |

`API_V1_STR`, project name, version, documentation availability, pagination limits, search limits, and trusted-header behavior are deployment-configurable. Consumers should obtain the deployed base URL from platform configuration and must not hard-code an environment host name.

### 1.2 Media type, field naming, and scalar representation

- Requests and responses use `application/json`.
- JSON fields, query parameters, and path parameter names use `lowerCamelCase`.
- UUID fields use canonical UUID strings.
- Timestamps use ISO 8601 date-time strings; date-only fields use `YYYY-MM-DD`.
- Decimal quantities, prices, and rates are serialized as JSON strings to preserve precision.
- Enum values use lowercase `snake_case` or lowercase status strings.
- Unknown JSON properties are rejected with `422 REQUEST_VALIDATION_ERROR`.
- PATCH requests are partial but reject empty bodies and explicit `null` for non-nullable fields.

### 1.3 Authentication and authorization model

The service does **not** validate bearer tokens, API keys, sessions, or permissions. No endpoint has an application-layer authentication guard.

| Endpoint group                               | Bearer token checked here |          Trusted identity used | Intended caller                            |
| -------------------------------------------- | ------------------------: | -----------------------------: | ------------------------------------------ |
| System/health/docs                           |                        No |                             No | Orchestrator, operator, or internal caller |
| Catalogue/reference/pricing/warehouse reads  |                        No |         Optional audit context | Gateway or trusted backend                 |
| Catalogue/reference/pricing/warehouse writes |                        No |     Optional audit attribution | Authorized gateway/backend                 |
| Inventory reads                              |                        No |         Optional audit context | Gateway or trusted backend                 |
| Inventory mutations                          |                        No | **Valid `X-User-ID` required** | Authorized trusted backend/job             |

Production rule: deploy the service on a private network behind an authentication and authorization gateway. The gateway must reject unauthorized callers, enforce tenant/resource permissions, strip client-supplied identity headers, and insert authoritative trusted context. Direct public exposure is unsafe.

### 1.4 Trusted request headers

Trusted header processing is active only when `TRUSTED_PROXY_HEADERS=true`.

| Header             | Format                                       | Behavior                                                         |
| ------------------ | -------------------------------------------- | ---------------------------------------------------------------- |
| `X-Request-ID`     | 1–128 characters: letters, digits, `_ . : -` | Preserved when valid; otherwise replaced with a generated UUID   |
| `X-Correlation-ID` | Same safe-token policy                       | Preserved when valid; otherwise defaults to effective request ID |
| `X-User-ID`        | UUID                                         | Audit actor; invalid/missing becomes `null`                      |
| `X-User-Role`      | 1–128 characters: letters, digits, `_ . : -` | Single audit-context role string; invalid/missing becomes `null` |

When `TRUSTED_PROXY_HEADERS=false`, all incoming values are ignored, request/correlation IDs are generated by the service, and identity is anonymous. Inventory writes then fail with `400 AUDIT_IDENTITY_REQUIRED` because they require a valid actor UUID.

These headers are context, not proof of authorization. The current service records/uses the role only as request context; it does not enforce role-based policy.

### 1.5 Response headers

| Header                    | Presence                  | Meaning                                        |
| ------------------------- | ------------------------- | ---------------------------------------------- |
| `X-Request-ID`            | All application responses | Effective request identifier                   |
| `X-Correlation-ID`        | All application responses | Effective cross-service correlation identifier |
| `Cache-Control: no-store` | Error responses           | Prevents caching client-safe failure data      |

The API version is in `meta.apiVersion`: `v1` for `/api/v1/**` and `system` for root/health endpoints.

### 1.6 Pagination

All collection endpoints use page-based pagination:

| Query      | Type    | Default | Rule                                                              |
| ---------- | ------- | ------: | ----------------------------------------------------------------- |
| `page`     | integer |     `1` | Minimum `1`                                                       |
| `pageSize` | integer |    `20` | Minimum `1`; values above configured maximum are silently clamped |

Default maximum page size is `100`. Deployment configuration permits a maximum between 1 and 500.

### 1.7 CORS and browser access

CORS is disabled when `CORS_ALLOWED_ORIGINS` is empty. When enabled:

- only configured origins are allowed;
- credentials are disabled;
- allowed methods are `GET`, `POST`, `PATCH`, `DELETE`, and `OPTIONS`;
- allowed headers are `Content-Type`, `X-User-ID`, `X-User-Role`, `X-Request-ID`, and `X-Correlation-ID`.

Current implementation caveat: `PUT` is not in the CORS method allowlist, so a cross-origin browser cannot call `PUT /api/v1/products/{productId}/details`. Use a same-origin gateway/backend or update the CORS configuration before exposing that workflow to a browser.

### 1.8 Rate limiting and request-size policy

The application has no in-process rate limiter and defines no custom JSON body-size limit. The API Gateway and ingress must enforce request size, request rate, concurrency, search abuse controls, and mutation quotas. A gateway may return `413` or `429` even though these statuses are not emitted by the service implementation.

---

## 2. Canonical response contract

### 2.1 Success envelope

Every application endpoint returns:

```json
{
  "success": true,
  "data": {},
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "order-01J6KWZZP51Q9",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00.000000Z",
    "pagination": null
  }
}
```

`data` is endpoint-specific. `pagination` is non-null only for paginated collections.

### 2.2 Paginated success envelope

```json
{
  "success": true,
  "data": {
    "items": []
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "order-01J6KWZZP51Q9",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00.000000Z",
    "pagination": {
      "page": 1,
      "pageSize": 20,
      "totalItems": 137,
      "totalPages": 7,
      "hasNextPage": true,
      "hasPreviousPage": false
    }
  }
}
```

`totalPages` is `0` for an empty collection. Consumers must use pagination metadata rather than infer the total from `items.length`.

### 2.3 Error envelope

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "PRODUCT_NOT_FOUND",
    "message": "The product was not found.",
    "details": null
  },
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "order-01J6KWZZP51Q9",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00.000000Z",
    "pagination": null
  }
}
```

Clients should branch on HTTP status and `error.code`, never the human-readable message.

### 2.4 Request-validation error

FastAPI/Pydantic validation failures return `422 REQUEST_VALIDATION_ERROR`:

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "REQUEST_VALIDATION_ERROR",
    "message": "The request payload or query parameters are invalid.",
    "details": [
      {
        "field": "body.productType",
        "message": "Field required"
      }
    ]
  },
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "order-01J6KWZZP51Q9",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00.000000Z",
    "pagination": null
  }
}
```

### 2.5 HTTP status and error-class mapping

|  HTTP | Error class/codes                                                                                                           | Meaning                                                                |
| ----: | --------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| `200` | —                                                                                                                           | Read/update/deactivate/reactivate/workflow succeeded                   |
| `201` | —                                                                                                                           | Product, reference, price, lot, reservation, hold, or transfer created |
| `400` | `BUSINESS_VALIDATION_ERROR`, `INVALID_*`, `SEARCH_TERM_TOO_LONG`, `AUDIT_IDENTITY_REQUIRED`                                 | Valid syntax violates a business rule                                  |
| `404` | `PRODUCT_NOT_FOUND`, `WAREHOUSE_NOT_FOUND`, `INVENTORY_LOT_NOT_FOUND`, `RESOURCE_NOT_FOUND`, route-specific not-found codes | Record/route absent                                                    |
| `409` | `RESOURCE_CONFLICT`, duplicate/window/version/state/stock codes                                                             | Request conflicts with current data/state                              |
| `422` | `REQUEST_VALIDATION_ERROR`                                                                                                  | Body/query/path schema validation failed                               |
| `503` | `DATABASE_OPERATION_FAILED`, `SERVICE_NOT_READY`                                                                            | PostgreSQL/migration readiness or operation failed                     |
| `500` | `INTERNAL_SERVER_ERROR`                                                                                                     | Unexpected failure                                                     |

SQL, connection information, stack traces, and internal exception messages are never returned.

---

## 3. Endpoint catalogue and access matrix

All `/api/v1/**` operations are unauthenticated **inside this service** and must be protected by the gateway. `Audit ID` means a trusted `X-User-ID` is mandatory; `Audit optional` means writes proceed with nullable attribution.

### 3.1 System and product catalogue

| Method   | Path                                      | Success | Identity       | Use                                               |
| -------- | ----------------------------------------- | ------: | -------------- | ------------------------------------------------- |
| `GET`    | `/`                                       |   `200` | None           | Service descriptor                                |
| `GET`    | `/health`                                 |   `200` | None           | Liveness alias                                    |
| `GET`    | `/health/live`                            |   `200` | None           | Process liveness                                  |
| `GET`    | `/health/ready`                           |   `200` | None           | PostgreSQL/schema readiness                       |
| `GET`    | `/api/v1/products`                        |   `200` | None           | Filtered, paginated catalogue                     |
| `POST`   | `/api/v1/products`                        |   `201` | Audit optional | Create product aggregate                          |
| `GET`    | `/api/v1/products/search`                 |   `200` | None           | Rich catalogue search                             |
| `GET`    | `/api/v1/products/by-code/{value}`        |   `200` | None           | Lookup by SKU or slug                             |
| `PATCH`  | `/api/v1/products/bulk-status`            |   `200` | Audit optional | Atomically change statuses for up to 500 products |
| `GET`    | `/api/v1/products/{productId}`            |   `200` | None           | Full product aggregate                            |
| `PATCH`  | `/api/v1/products/{productId}`            |   `200` | Audit optional | Update top-level product fields                   |
| `PUT`    | `/api/v1/products/{productId}/details`    |   `200` | Audit optional | Replace selected nested collections               |
| `DELETE` | `/api/v1/products/{productId}`            |   `200` | Audit optional | Soft-delete/deactivate product                    |
| `POST`   | `/api/v1/products/{productId}/reactivate` |   `200` | Audit optional | Restore product as inactive                       |

### 3.2 Reference masters

| Resource     | Method   | Path                                          | Success | Use                             |
| ------------ | -------- | --------------------------------------------- | ------: | ------------------------------- |
| Brand        | `GET`    | `/api/v1/brands`                              |   `200` | List/filter brands              |
| Brand        | `POST`   | `/api/v1/brands`                              |   `201` | Create brand                    |
| Brand        | `GET`    | `/api/v1/brands/{entityId}`                   |   `200` | Read brand                      |
| Brand        | `PATCH`  | `/api/v1/brands/{entityId}`                   |   `200` | Update brand                    |
| Brand        | `DELETE` | `/api/v1/brands/{entityId}`                   |   `200` | Deactivate brand                |
| Brand        | `POST`   | `/api/v1/brands/{entityId}/reactivate`        |   `200` | Restore brand                   |
| Manufacturer | `GET`    | `/api/v1/manufacturers`                       |   `200` | List/filter manufacturers       |
| Manufacturer | `POST`   | `/api/v1/manufacturers`                       |   `201` | Create manufacturer             |
| Manufacturer | `GET`    | `/api/v1/manufacturers/{entityId}`            |   `200` | Read manufacturer               |
| Manufacturer | `PATCH`  | `/api/v1/manufacturers/{entityId}`            |   `200` | Update manufacturer             |
| Manufacturer | `DELETE` | `/api/v1/manufacturers/{entityId}`            |   `200` | Deactivate manufacturer         |
| Manufacturer | `POST`   | `/api/v1/manufacturers/{entityId}/reactivate` |   `200` | Restore manufacturer            |
| Category     | `GET`    | `/api/v1/categories`                          |   `200` | List/filter categories          |
| Category     | `POST`   | `/api/v1/categories`                          |   `201` | Create hierarchical category    |
| Category     | `GET`    | `/api/v1/categories/tree`                     |   `200` | Read category hierarchy         |
| Category     | `GET`    | `/api/v1/categories/{entityId}`               |   `200` | Read category                   |
| Category     | `PATCH`  | `/api/v1/categories/{entityId}`               |   `200` | Rename/reparent/update category |
| Category     | `DELETE` | `/api/v1/categories/{entityId}`               |   `200` | Deactivate leaf category        |
| Category     | `POST`   | `/api/v1/categories/{entityId}/reactivate`    |   `200` | Restore category                |
| Salt         | `GET`    | `/api/v1/salts`                               |   `200` | List/filter composition salts   |
| Salt         | `POST`   | `/api/v1/salts`                               |   `201` | Create salt                     |
| Salt         | `GET`    | `/api/v1/salts/{entityId}`                    |   `200` | Read salt                       |
| Salt         | `PATCH`  | `/api/v1/salts/{entityId}`                    |   `200` | Update salt                     |
| Salt         | `DELETE` | `/api/v1/salts/{entityId}`                    |   `200` | Deactivate salt                 |
| Salt         | `POST`   | `/api/v1/salts/{entityId}/reactivate`         |   `200` | Restore salt                    |
| Dosage form  | `GET`    | `/api/v1/dosage-forms`                        |   `200` | List/filter dosage forms        |
| Dosage form  | `POST`   | `/api/v1/dosage-forms`                        |   `201` | Create dosage form              |
| Dosage form  | `GET`    | `/api/v1/dosage-forms/{entityId}`             |   `200` | Read dosage form                |
| Dosage form  | `PATCH`  | `/api/v1/dosage-forms/{entityId}`             |   `200` | Update dosage form              |
| Dosage form  | `DELETE` | `/api/v1/dosage-forms/{entityId}`             |   `200` | Deactivate dosage form          |
| Dosage form  | `POST`   | `/api/v1/dosage-forms/{entityId}/reactivate`  |   `200` | Restore dosage form             |
| Unit         | `GET`    | `/api/v1/units`                               |   `200` | List/filter units of measure    |
| Unit         | `POST`   | `/api/v1/units`                               |   `201` | Create unit                     |
| Unit         | `GET`    | `/api/v1/units/{entityId}`                    |   `200` | Read unit                       |
| Unit         | `PATCH`  | `/api/v1/units/{entityId}`                    |   `200` | Update unit                     |
| Unit         | `DELETE` | `/api/v1/units/{entityId}`                    |   `200` | Deactivate unit                 |
| Unit         | `POST`   | `/api/v1/units/{entityId}/reactivate`         |   `200` | Restore unit                    |

All reference mutations use optional audit identity. No request body is required for delete/reactivate operations.

### 3.3 Warehouses and replenishment

| Method   | Path                                          | Success | Identity       | Use                                      |
| -------- | --------------------------------------------- | ------: | -------------- | ---------------------------------------- |
| `GET`    | `/api/v1/warehouses`                          |   `200` | None           | List/filter warehouse masters            |
| `POST`   | `/api/v1/warehouses`                          |   `201` | Audit optional | Create warehouse                         |
| `GET`    | `/api/v1/warehouses/{warehouseId}`            |   `200` | None           | Read warehouse                           |
| `PATCH`  | `/api/v1/warehouses/{warehouseId}`            |   `200` | Audit optional | Update warehouse                         |
| `DELETE` | `/api/v1/warehouses/{warehouseId}`            |   `200` | Audit optional | Deactivate stock-free warehouse          |
| `POST`   | `/api/v1/warehouses/{warehouseId}/reactivate` |   `200` | Audit optional | Restore warehouse                        |
| `GET`    | `/api/v1/warehouses/{warehouseId}/bins`       |   `200` | None           | List physical bins                       |
| `POST`   | `/api/v1/replenishment-rules/upsert`          |   `200` | Audit optional | Create/update one warehouse/product rule |

### 3.4 Pricing and tax

| Method   | Path                                           | Success | Identity       | Use                                     |
| -------- | ---------------------------------------------- | ------: | -------------- | --------------------------------------- |
| `GET`    | `/api/v1/price-books`                          |   `200` | None           | List price books                        |
| `POST`   | `/api/v1/price-books`                          |   `201` | Audit optional | Create effective-dated price book       |
| `GET`    | `/api/v1/price-books/{priceBookId}`            |   `200` | None           | Read price book                         |
| `PATCH`  | `/api/v1/price-books/{priceBookId}`            |   `200` | Audit optional | Version-checked update                  |
| `DELETE` | `/api/v1/price-books/{priceBookId}`            |   `200` | Audit optional | Deactivate price book                   |
| `POST`   | `/api/v1/price-books/{priceBookId}/reactivate` |   `200` | Audit optional | Restore price book as inactive          |
| `GET`    | `/api/v1/product-prices`                       |   `200` | None           | List/filter effective product prices    |
| `POST`   | `/api/v1/product-prices`                       |   `201` | Audit optional | Add non-overlapping product price       |
| `GET`    | `/api/v1/tax-rules`                            |   `200` | None           | List/filter tax rules                   |
| `POST`   | `/api/v1/tax-rules`                            |   `201` | Audit optional | Create effective tax rule               |
| `GET`    | `/api/v1/tax-rules/{taxRuleId}`                |   `200` | None           | Read tax rule                           |
| `PATCH`  | `/api/v1/tax-rules/{taxRuleId}`                |   `200` | Audit optional | Version-checked update                  |
| `DELETE` | `/api/v1/tax-rules/{taxRuleId}`                |   `200` | Audit optional | Deactivate tax rule                     |
| `POST`   | `/api/v1/tax-rules/{taxRuleId}/reactivate`     |   `200` | Audit optional | Restore tax rule if window remains free |

### 3.5 Inventory, locations, reservations, and transfers

| Method | Path                                                             | Success | Identity     | Use                                           |
| ------ | ---------------------------------------------------------------- | ------: | ------------ | --------------------------------------------- |
| `GET`  | `/api/v1/product-inventory`                                      |   `200` | None         | Paginated product/warehouse stock summaries   |
| `GET`  | `/api/v1/product-inventory/lots`                                 |   `200` | None         | Paginated batch/bin-level inventory           |
| `POST` | `/api/v1/product-inventory/lots`                                 |   `201` | **Audit ID** | Create lot and initial balance                |
| `POST` | `/api/v1/product-inventory/adjustments`                          |   `200` | **Audit ID** | Increase/decrease on-hand stock               |
| `POST` | `/api/v1/product-inventory/reservations`                         |   `201` | **Audit ID** | Reserve sellable stock                        |
| `POST` | `/api/v1/product-inventory/reservations/expire`                  |   `200` | **Audit ID** | Scheduled expiration/release batch            |
| `POST` | `/api/v1/product-inventory/reservations/{reservationId}/release` |   `200` | **Audit ID** | Release active reservation                    |
| `POST` | `/api/v1/product-inventory/reservations/{reservationId}/commit`  |   `200` | **Audit ID** | Consume active reservation                    |
| `POST` | `/api/v1/product-inventory/holds`                                |   `201` | **Audit ID** | Hold available stock                          |
| `POST` | `/api/v1/product-inventory/holds/{holdId}/release`               |   `200` | **Audit ID** | Release active hold                           |
| `GET`  | `/api/v1/product-locations`                                      |   `200` | None         | List lot/bin locations                        |
| `POST` | `/api/v1/product-locations/relocate`                             |   `200` | **Audit ID** | Move stock between bins                       |
| `POST` | `/api/v1/stock-transfers`                                        |   `201` | **Audit ID** | Request inter-warehouse transfer              |
| `GET`  | `/api/v1/stock-transfers/{transferId}`                           |   `200` | None         | Read transfer state/items                     |
| `POST` | `/api/v1/stock-transfers/{transferId}/dispatch`                  |   `200` | **Audit ID** | Deduct and dispatch requested transfer        |
| `POST` | `/api/v1/stock-transfers/{transferId}/receive`                   |   `200` | **Audit ID** | Partially/fully receive into destination bins |
| `GET`  | `/api/v1/products/{productId}/inventory`                         |   `200` | None         | Aggregate one product across warehouses       |
| `GET`  | `/api/v1/products/{productId}/warehouses`                        |   `200` | None         | Alias/view of warehouses carrying product     |
| `GET`  | `/api/v1/warehouses/{warehouseId}/inventory`                     |   `200` | None         | Paginated warehouse inventory                 |
| `GET`  | `/api/v1/warehouses/{warehouseId}/products`                      |   `200` | None         | Alias/view of warehouse products              |

### 3.6 Optional documentation surfaces

| Method | Path            | Availability        | Response               |
| ------ | --------------- | ------------------- | ---------------------- |
| `GET`  | `/docs`         | `DOCS_ENABLED=true` | Swagger UI HTML/assets |
| `GET`  | `/redoc`        | `DOCS_ENABLED=true` | ReDoc HTML/assets      |
| `GET`  | `/openapi.json` | `DOCS_ENABLED=true` | Raw OpenAPI JSON       |

These are not wrapped in the canonical envelope and have no application authentication. Restrict them at ingress or disable them in production.

## 4. Shared response data models

### 4.1 Product summary

Returned by product list/search endpoints:

```json
{
  "id": "24b2b57a-c895-45dc-8c8a-8b78b24bed8c",
  "sku": "MED-PAR-500-10",
  "name": "Paracetamol 500 mg",
  "displayName": "Paracetamol 500 mg Tablets",
  "slug": "paracetamol-500-mg",
  "productType": "medicine",
  "status": "active",
  "brandId": "ef36139f-1ccf-40fd-972c-baf9f26657b8",
  "brandName": "HealthCare Generic",
  "manufacturerId": "3330b716-c588-419c-9b4e-951ed1116fd1",
  "manufacturerName": "Example Pharma Ltd",
  "categoryId": "b8b75f04-40d8-4fd4-ac79-c9d7ac507b55",
  "categoryName": "Analgesics",
  "prescriptionRequired": false,
  "availableQuantity": "145.0000",
  "createdAt": "2026-08-01T10:00:00Z",
  "updatedAt": "2026-08-18T11:00:00Z",
  "rowVersion": 4
}
```

### 4.2 Full product aggregate

A full product adds top-level medical/commercial fields and these nested collections:

| Field                           | Type                | Meaning                                                          |
| ------------------------------- | ------------------- | ---------------------------------------------------------------- |
| `dosageFormId`                  | UUID or `null`      | Dosage-form reference                                            |
| `strengthDisplay`               | string or `null`    | Human-readable strength                                          |
| `packSizeDisplay`               | string or `null`    | Human-readable pack size                                         |
| `scheduleClass`                 | string or `null`    | Regulatory schedule label                                        |
| `isReturnable`                  | boolean             | Return-policy flag                                               |
| `returnWindowDays`              | integer or `null`   | Return period                                                    |
| `taxCode`, `hsnCode`            | string or `null`    | Tax classification                                               |
| `publishedAt`, `discontinuedAt` | date-time or `null` | Lifecycle timestamps                                             |
| `searchKeywords`                | JSON array/object   | Search metadata                                                  |
| `isDeleted`                     | boolean             | Soft-delete state                                                |
| `variants`                      | array               | Variant SKU, strength, pack, status, default flag, row version   |
| `identifiers`                   | array               | Barcode/identifier type and value                                |
| `salts`                         | array               | Salt reference, name, strength, sequence                         |
| `attributes`                    | array               | Structured product attributes                                    |
| `content`                       | array               | Locale/content-type copy and structured content                  |
| `media`                         | array               | File-service IDs and presentation metadata                       |
| `regulatory`                    | object or `null`    | Controlled-substance, cold-chain, age, storage, and order limits |

Product type values:

```text
medicine, otc, device, wellness, lab_test, service
```

Product status values:

```text
draft, review, active, inactive, discontinued, recalled
```

### 4.3 Reference master

All brands, manufacturers, categories, salts, dosage forms, and units use one normalized response:

```json
{
  "id": "ef36139f-1ccf-40fd-972c-baf9f26657b8",
  "resourceType": "brand",
  "name": "HealthCare Generic",
  "code": null,
  "slug": "healthcare-generic",
  "description": "Platform generic medicines",
  "parentId": null,
  "path": null,
  "level": null,
  "displayOrder": null,
  "isActive": true,
  "metadata": {
    "logoFileId": "b6928fc2-07d4-4ba0-8ecf-4dca8806a352"
  },
  "createdAt": "2026-08-01T10:00:00Z",
  "updatedAt": "2026-08-18T11:00:00Z",
  "rowVersion": 2
}
```

Fields irrelevant to a reference type are `null`; type-specific properties are placed in `metadata`.

### 4.4 Warehouse, bin, and replenishment rule

| Model              | Key fields                                                                                                                                                    |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Warehouse          | `id`, `organizationId`, `locationId`, `code`, `name`, `warehouseType`, `status`, cold-chain/controlled-drug flags, `operatingHours`, timestamps, `rowVersion` |
| Bin                | `id`, `warehouseId`, `zoneId`, `zoneCode`, `rackId`, `rackCode`, `code`, `binType`, `status`, `capacity`, `pickSequence`                                      |
| Replenishment rule | `id`, `warehouseId`, `productId`, `variantId`, min/max/reorder quantities, preferred supplier, active flag, `rowVersion`                                      |

### 4.5 Pricing models

| Model         | Key fields                                                                                                             |
| ------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Price book    | Scope (`channel`, `regionCode`, `sellerId`, `warehouseId`), currency, effective window, priority, status, `rowVersion` |
| Product price | Price-book/product/variant IDs, MRP, selling/cost prices, currency, effective window, source, `rowVersion`             |
| Tax rule      | Tax/country/state codes, percentage rate, effective dates, reverse-charge flag, metadata, `rowVersion`                 |

### 4.6 Inventory summary

```json
{
  "productId": "24b2b57a-c895-45dc-8c8a-8b78b24bed8c",
  "productName": "Paracetamol 500 mg",
  "sku": "MED-PAR-500-10",
  "warehouseId": "bc1e9727-f36a-4934-bdf7-d93875b642dc",
  "warehouseName": "Kolkata Central Warehouse",
  "onHandQuantity": "200.0000",
  "reservedQuantity": "30.0000",
  "damagedQuantity": "5.0000",
  "quarantinedQuantity": "10.0000",
  "heldQuantity": "10.0000",
  "availableQuantity": "145.0000",
  "minimumQuantity": "50.0000",
  "maximumQuantity": "500.0000",
  "reorderQuantity": "200.0000",
  "lowStock": false,
  "outOfStock": false,
  "lotCount": 3,
  "nextExpiryDate": "2027-03-31"
}
```

Availability is calculated only from approved, non-recalled, non-expired lots:

```text
max(onHand - reserved - damaged - quarantined - activeHolds, 0)
```

### 4.7 Inventory lot and location

An inventory lot contains warehouse/product/variant/bin identity, batch and expiry data, purchase cost/MRP, quality and recall states, every quantity bucket, computed availability/expiry flags, and balance `rowVersion`.

A product location contains warehouse, zone, rack, bin, lot, product/variant, batch, on-hand quantity, and computed available quantity.

Inventory quality values:

```text
pending, approved, quarantined, rejected
```

### 4.8 Reservation, hold, and transfer

Reservation status values:

```text
active, committed, released, expired, cancelled
```

```json
{
  "id": "e3e9d74d-a73a-42da-92eb-124d44f5ca5f",
  "reservationNumber": "RES-ORDER-10482-1",
  "status": "active",
  "quantity": "2.0000",
  "expiresAt": "2026-08-18T13:30:00Z"
}
```

Stock holds return `id`, `status`, `quantity`, and `reasonCode`. Stock transfers return source/destination warehouses, lifecycle status, dispatch/receive timestamps, and items with requested, dispatched, and received quantities.

---

## 5. System and discovery endpoints

### 5.1 Service descriptor

```http
GET /
```

**Token:** not checked.  
**Use when:** internal tooling needs service/version/discovery metadata.

Success — `200`:

```json
{
  "success": true,
  "data": {
    "service": "Healthcare Product Service",
    "version": "1.0.0",
    "apiBase": "/api/v1",
    "documentation": "/docs",
    "health": {
      "liveness": "/health/live",
      "readiness": "/health/ready"
    }
  },
  "error": null,
  "meta": {
    "requestId": "e4b335fd-e90f-48a3-a8ec-9ba6bd2aebdc",
    "correlationId": "e4b335fd-e90f-48a3-a8ec-9ba6bd2aebdc",
    "apiVersion": "system",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

`documentation` is `null` when docs are disabled.

### 5.2 Liveness

```http
GET /health
GET /health/live
```

**Token:** not checked.  
**Use when:** an orchestrator checks whether the process is responsive. This endpoint does not check PostgreSQL.

Success — `200`:

```json
{
  "success": true,
  "data": {
    "status": "alive"
  },
  "error": null,
  "meta": {
    "requestId": "e4b335fd-e90f-48a3-a8ec-9ba6bd2aebdc",
    "correlationId": "e4b335fd-e90f-48a3-a8ec-9ba6bd2aebdc",
    "apiVersion": "system",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

### 5.3 Readiness

```http
GET /health/ready
```

**Token:** not checked.  
**Use when:** an orchestrator/load balancer decides whether the instance should receive traffic.

Success — `200`:

```json
{
  "success": true,
  "data": {
    "ready": true,
    "postgresql": {
      "healthy": true,
      "schemaReady": true
    }
  },
  "error": null,
  "meta": {
    "requestId": "e4b335fd-e90f-48a3-a8ec-9ba6bd2aebdc",
    "correlationId": "e4b335fd-e90f-48a3-a8ec-9ba6bd2aebdc",
    "apiVersion": "system",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

Failure — `503 SERVICE_NOT_READY`:

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "SERVICE_NOT_READY",
    "message": "PostgreSQL or a required migrated schema is unavailable.",
    "details": {
      "postgresql": {
        "healthy": true,
        "schemaReady": false
      }
    }
  },
  "meta": {
    "requestId": "e4b335fd-e90f-48a3-a8ec-9ba6bd2aebdc",
    "correlationId": "e4b335fd-e90f-48a3-a8ec-9ba6bd2aebdc",
    "apiVersion": "system",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

The readiness check has a default three-second timeout and may verify required migrated schemas. It does not run migrations or create tables.

---

## 6. Product read, list, and search endpoints

### 6.1 List products

```http
GET /api/v1/products
```

**Token:** not checked by this service.  
**Use when:** browsing/filtering the product catalogue with stable pagination and sorting.

Query parameters:

| Parameter                                 | Type           | Default     | Notes                                                                                       |
| ----------------------------------------- | -------------- | ----------- | ------------------------------------------------------------------------------------------- |
| `page`, `pageSize`                        | integer        | `1`, `20`   | Shared pagination                                                                           |
| `search`                                  | string         | —           | Name/display name/SKU/slug contains match; effective service max defaults to 200 characters |
| `status`                                  | product status | —           | Exact status                                                                                |
| `productType`                             | product type   | —           | Exact type                                                                                  |
| `categoryId`, `brandId`, `manufacturerId` | UUID           | —           | Reference filters                                                                           |
| `warehouseId`                             | UUID           | —           | Product has stock record in warehouse                                                       |
| `prescriptionRequired`                    | boolean        | —           | Prescription flag                                                                           |
| `inStock`                                 | boolean        | —           | Sellable availability existence                                                             |
| `includeInactive`                         | boolean        | `false`     | When false and no status is supplied, excludes `inactive` and `discontinued`                |
| `includeDeleted`                          | boolean        | `false`     | Include soft-deleted products                                                               |
| `createdFrom`, `createdTo`                | date-time      | —           | Inclusive creation window                                                                   |
| `updatedFrom`, `updatedTo`                | date-time      | —           | Inclusive update window                                                                     |
| `sortBy`                                  | string         | `createdAt` | `createdAt`, `updatedAt`, `name`, `sku`, `status`, `productType`                            |
| `sortOrder`                               | `asc \| desc`  | `desc`      | Direction                                                                                   |

Success — `200`: paginated `data.items` array of product summaries.

Errors:

|  HTTP | Code                        | Cause                                                      |
| ----: | --------------------------- | ---------------------------------------------------------- |
| `400` | `SEARCH_TERM_TOO_LONG`      | Search exceeds configured maximum                          |
| `400` | `INVALID_SORT_FIELD`        | Unsupported `sortBy`; details list allowed fields          |
| `422` | `REQUEST_VALIDATION_ERROR`  | Invalid enum, UUID, date range, pagination, or `from > to` |
| `503` | `DATABASE_OPERATION_FAILED` | PostgreSQL operation failed                                |

### 6.2 Search products

```http
GET /api/v1/products/search?search=paracetamol&availableOnly=true
```

**Use when:** searching across name, display name, SKU, slug, identifiers, salt names, content, brand, manufacturer, and category.

It accepts all list filters plus:

| Parameter           | Type    |  Default | Meaning                                                                  |
| ------------------- | ------- | -------: | ------------------------------------------------------------------------ |
| `search`            | string  | Required | 2–1,000 characters by schema; configured service maximum defaults to 200 |
| `availableOnly`     | boolean |  `false` | Require positive sellable availability                                   |
| `includeOutOfStock` | boolean |   `true` | Set false to require availability                                        |
| `exactCodeMatch`    | boolean |  `false` | Exact SKU/slug/identifier lookup rather than broad contains search       |

Exact SKU/slug hits rank first; results then order by name and stable product ID. Success and errors match list products.

### 6.3 Get product by SKU or slug

```http
GET /api/v1/products/by-code/{value}
```

**Use when:** a consumer has a catalogue SKU or canonical slug. SKU matching is uppercased; slug matching is case-folded.

Success — `200`: full product aggregate.  
Errors: `404 PRODUCT_NOT_FOUND`; `422 REQUEST_VALIDATION_ERROR` for invalid path encoding/shape.

### 6.4 Get product by ID

```http
GET /api/v1/products/{productId}?includeDeleted=false
```

`productId` must be UUID. `includeDeleted=true` is intended for administrative recovery/audit views.

Success — `200`: full product aggregate.  
Errors: `404 PRODUCT_NOT_FOUND`; `422 REQUEST_VALIDATION_ERROR`.

### 6.5 Product read success example

```json
{
  "success": true,
  "data": {
    "id": "24b2b57a-c895-45dc-8c8a-8b78b24bed8c",
    "sku": "MED-PAR-500-10",
    "name": "Paracetamol 500 mg",
    "displayName": "Paracetamol 500 mg Tablets",
    "slug": "paracetamol-500-mg",
    "productType": "medicine",
    "status": "active",
    "brandId": "ef36139f-1ccf-40fd-972c-baf9f26657b8",
    "brandName": "HealthCare Generic",
    "manufacturerId": null,
    "manufacturerName": null,
    "categoryId": "b8b75f04-40d8-4fd4-ac79-c9d7ac507b55",
    "categoryName": "Analgesics",
    "prescriptionRequired": false,
    "availableQuantity": "145.0000",
    "createdAt": "2026-08-01T10:00:00Z",
    "updatedAt": "2026-08-18T11:00:00Z",
    "rowVersion": 4,
    "dosageFormId": "9fded39d-d3bf-426b-be05-77efe9e1a2f8",
    "strengthDisplay": "500 mg",
    "packSizeDisplay": "10 tablets",
    "scheduleClass": null,
    "isReturnable": true,
    "returnWindowDays": 7,
    "taxCode": "MEDICINE_5",
    "hsnCode": "30049099",
    "publishedAt": "2026-08-02T10:00:00Z",
    "discontinuedAt": null,
    "searchKeywords": ["fever", "pain relief"],
    "isDeleted": false,
    "variants": [],
    "identifiers": [],
    "salts": [],
    "attributes": [],
    "content": [],
    "media": [],
    "regulatory": null
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

---

## 7. Product mutation endpoints

### 7.1 Create product aggregate

```http
POST /api/v1/products
Content-Type: application/json
```

**Token:** not checked.  
**Audit identity:** optional; gateway authorization is mandatory operationally.  
**Use when:** creating the product and any initial variants, identifiers, composition, content, media references, attributes, and regulatory policy atomically.

Minimal request:

```json
{
  "sku": "MED-PAR-500-10",
  "name": "Paracetamol 500 mg",
  "productType": "medicine"
}
```

Full request example:

```json
{
  "sku": "MED-PAR-500-10",
  "name": "Paracetamol 500 mg",
  "displayName": "Paracetamol 500 mg Tablets",
  "slug": "paracetamol-500-mg",
  "brandId": "ef36139f-1ccf-40fd-972c-baf9f26657b8",
  "manufacturerId": "3330b716-c588-419c-9b4e-951ed1116fd1",
  "categoryId": "b8b75f04-40d8-4fd4-ac79-c9d7ac507b55",
  "productType": "medicine",
  "dosageFormId": "9fded39d-d3bf-426b-be05-77efe9e1a2f8",
  "strengthDisplay": "500 mg",
  "packSizeDisplay": "10 tablets",
  "prescriptionRequired": false,
  "scheduleClass": null,
  "isReturnable": true,
  "returnWindowDays": 7,
  "taxCode": "MEDICINE_5",
  "hsnCode": "30049099",
  "status": "draft",
  "searchKeywords": ["fever", "pain relief"],
  "variants": [
    {
      "variantSku": "MED-PAR-500-10-STRIP",
      "name": "Strip of 10 tablets",
      "strengthDisplay": "500 mg",
      "packQuantity": "10",
      "packUomId": "9cb29854-455a-486e-b403-88f896b42df4",
      "status": "draft",
      "isDefault": true
    }
  ],
  "identifiers": [
    {
      "identifierType": "gtin",
      "identifierValue": "08901234567890",
      "isPrimary": true
    }
  ],
  "salts": [
    {
      "saltId": "eeb98dce-ad16-4c8e-9c5e-0d48b3de7363",
      "strength": "500 mg",
      "sequence": 1
    }
  ],
  "attributes": [
    {
      "attributeKey": "tabletForm",
      "attributeValue": {
        "value": "uncoated"
      },
      "isFilterable": true
    }
  ],
  "content": [
    {
      "locale": "en-IN",
      "contentType": "description",
      "title": "Product description",
      "body": "Paracetamol tablets for fever and mild-to-moderate pain.",
      "structuredContent": {}
    }
  ],
  "media": [
    {
      "variantId": null,
      "mediaType": "image",
      "fileObjectId": "b6928fc2-07d4-4ba0-8ecf-4dca8806a352",
      "altText": "Front of medicine pack",
      "displayOrder": 0,
      "isPrimary": true
    }
  ],
  "regulatory": {
    "drugLicenseCategory": "OTC",
    "storageConditions": "Store below 25°C in a dry place",
    "controlledSubstance": false,
    "maxOrderQuantity": "20",
    "requiresColdChain": false,
    "requiresAgeVerification": false,
    "narcoticRegisterRequired": false,
    "regulatoryMetadata": {}
  }
}
```

Success — `201`: full product aggregate.

Creation rules:

- SKU is trimmed and uppercased; SKU and product type are immutable after creation.
- Slug is normalized or derived from name/SKU.
- Referenced brand/manufacturer/category/dosage form/salt/unit must exist and be active.
- Nested variant SKUs and identifiers must be globally available.
- Only one default variant and one product-level primary media item are allowed.
- Variant-specific media cannot be created with the initial aggregate because variant IDs do not exist yet.
- Media `fileObjectId` availability is **not currently verified remotely**; the deferred validator trusts database/contract validity until a standardized file-service client is integrated.
- When `isReturnable=false`, `returnWindowDays` must be absent, `null`, or `0`.

Errors: `409 PRODUCT_ALREADY_EXISTS`, `400 BUSINESS_VALIDATION_ERROR`, `422 REQUEST_VALIDATION_ERROR`, `409 RESOURCE_CONFLICT`, `503 DATABASE_OPERATION_FAILED`.

### 7.2 Update product

```http
PATCH /api/v1/products/{productId}
```

Use for top-level fields only. Send at least one field. `sku` and `productType` cannot be changed because they are not in the request schema.

```json
{
  "displayName": "Paracetamol 500 mg – Strip of 10",
  "status": "active",
  "expectedRowVersion": 4
}
```

`expectedRowVersion` is optional. When supplied, stale data returns `409 PRODUCT_VERSION_CONFLICT` with `details.currentRowVersion`. Success — `200`, full product aggregate.

Other errors: `404 PRODUCT_NOT_FOUND`, `400 INVALID_PRODUCT_STATUS_TRANSITION`, `409 PRODUCT_ALREADY_EXISTS`, reference/return-policy validation, `422 REQUEST_VALIDATION_ERROR`.

### 7.3 Replace product details

```http
PUT /api/v1/products/{productId}/details
```

Use to replace one or more nested collections atomically. Omitted collections remain unchanged; supplied arrays replace the complete collection; an empty supplied array clears it. Supplying `regulatory: null` clears regulatory data.

```json
{
  "identifiers": [
    {
      "identifierType": "gtin",
      "identifierValue": "08901234567890",
      "isPrimary": true
    }
  ],
  "content": [],
  "regulatory": null
}
```

Supported fields/maximum items: `variants` 100, `identifiers` 50, `salts` 30, `attributes` 100, `content` 50, `media` 50, and `regulatory` object/null.

Important rules:

- At least one collection must be present.
- Replacements run in one transaction.
- Duplicate nested keys are rejected.
- When replacing variants, variant-specific media cannot be supplied in the same request because new variant IDs are assigned during the transaction.
- Existing variant/media/regulatory rows are soft-deleted; identifier, salt, and attribute replacement uses the repository's schema-specific behavior.

Success — `200`, full product aggregate. Errors match product creation/update plus `404 PRODUCT_NOT_FOUND`.

### 7.4 Bulk status update

```http
PATCH /api/v1/products/bulk-status
```

```json
{
  "productIds": [
    "24b2b57a-c895-45dc-8c8a-8b78b24bed8c",
    "dcf93de1-2594-42e3-8dd3-cac67083d8d0"
  ],
  "status": "inactive"
}
```

Accepts 1–500 IDs and de-duplicates repeated IDs. All products are locked and updated atomically. If any product is missing or any transition is invalid, the entire operation rolls back.

Success — `200`:

```json
{
  "success": true,
  "data": {
    "updatedCount": 2,
    "productIds": [
      "24b2b57a-c895-45dc-8c8a-8b78b24bed8c",
      "dcf93de1-2594-42e3-8dd3-cac67083d8d0"
    ]
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

### 7.5 Product status transitions

| Current        | Allowed target states                  |
| -------------- | -------------------------------------- |
| `draft`        | `review`, `active`, `inactive`         |
| `review`       | `draft`, `active`, `inactive`          |
| `active`       | `inactive`, `discontinued`, `recalled` |
| `inactive`     | `draft`, `review`, `active`            |
| `discontinued` | `inactive`                             |
| `recalled`     | `inactive`                             |

Submitting the current status again is accepted. Moving to `active` sets `publishedAt` when it was previously null. Moving to `discontinued` sets `discontinuedAt`; leaving discontinued clears it.

### 7.6 Deactivate and reactivate product

```http
DELETE /api/v1/products/{productId}
POST /api/v1/products/{productId}/reactivate
```

Both endpoints have no request body.

Deactivate success — `200`:

```json
{
  "success": true,
  "data": {
    "message": "The product has been deactivated."
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

Deactivate marks status inactive and soft-deletes the product. Reactivate clears deletion fields and restores the product as `inactive`; it does not publish it. Reactivation fails with `409 PRODUCT_ALREADY_EXISTS` if the SKU or slug was reused, and with `409 RESOURCE_CONFLICT` if the product is already active.

## 8. Reference master endpoints

Brands, manufacturers, salts, dosage forms, and units use the same lifecycle. Create these records before assigning their IDs to products. All writes accept trusted audit headers but do not require them.

### 8.1 Common CRUD contract

Replace `{resource}` with `brands`, `manufacturers`, `salts`, `dosage-forms`, or `units`.

| Operation                                       | Request                | Success data                                      | Notes                                                                                     |
| ----------------------------------------------- | ---------------------- | ------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `GET /api/v1/{resource}`                        | Query parameters below | Array of reference records plus `meta.pagination` | Administrative lookup/list                                                                |
| `POST /api/v1/{resource}`                       | Resource create body   | Created reference record; `201`                   | Names/codes are uniqueness constrained                                                    |
| `GET /api/v1/{resource}/{entityId}`             | UUID path parameter    | One reference record; `200`                       | Brand/manufacturer/category support `includeDeleted`; other reads exclude deleted records |
| `PATCH /api/v1/{resource}/{entityId}`           | Non-empty partial body | Updated reference record; `200`                   | Explicit `null` is rejected for required fields                                           |
| `DELETE /api/v1/{resource}/{entityId}`          | No body                | `{ "message": "..." }`; `200`                     | Soft deactivation, not physical deletion                                                  |
| `POST /api/v1/{resource}/{entityId}/reactivate` | No body                | Restored reference record; `200`                  | Fails if its unique value has been reused                                                 |

Common list query parameters:

| Parameter          | Type/default           | Behavior                                                                        |
| ------------------ | ---------------------- | ------------------------------------------------------------------------------- |
| `page`, `pageSize` | integer; `1`, `20`     | Pagination; page size is capped at 100                                          |
| `search`           | string, maximum 200    | Name/code/slug search as supported by the resource                              |
| `isActive`         | boolean                | Select active or inactive records                                               |
| `includeDeleted`   | boolean; `false`       | Include soft-deleted records                                                    |
| `sortBy`           | string; `name`         | `name`, `createdAt`, or `updatedAt`; dosage forms and units also support `code` |
| `sortOrder`        | `asc` or `desc`; `asc` | Sort direction                                                                  |

List success — `200`:

```json
{
  "success": true,
  "data": {
    "items": [
      {
        "id": "ef36139f-1ccf-40fd-972c-baf9f26657b8",
        "resourceType": "brand",
        "name": "HealthCare Generic",
        "code": null,
        "slug": "healthcare-generic",
        "description": "Generic medicine brand",
        "parentId": null,
        "path": null,
        "level": null,
        "displayOrder": null,
        "isActive": true,
        "metadata": { "logoFileId": "1bb22f54-9556-47fe-9ce2-20fa7507d906" },
        "createdAt": "2026-08-01T10:00:00Z",
        "updatedAt": "2026-08-01T10:00:00Z",
        "rowVersion": 1
      }
    ]
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": {
      "page": 1,
      "pageSize": 20,
      "totalItems": 1,
      "totalPages": 1
    }
  }
}
```

Create success uses the same record shape with `201` and no pagination. Delete returns a message envelope. Update and reactivate return the resulting record.

### 8.2 Resource-specific payloads

Every request model rejects unlisted properties.

#### Brand

```json
{
  "name": "HealthCare Generic",
  "slug": "healthcare-generic",
  "description": "Generic medicine brand",
  "logoFileId": "1bb22f54-9556-47fe-9ce2-20fa7507d906",
  "ownerOrganizationId": "f534b397-cb1d-4f3d-a0a2-c461f56b6347",
  "isActive": true
}
```

`name` is required and limited to 255 characters. PATCH accepts the same fields optionally. Duplicate active name/slug values return `409 BRAND_ALREADY_EXISTS`.

#### Manufacturer

```json
{
  "organizationId": "f534b397-cb1d-4f3d-a0a2-c461f56b6347",
  "name": "Example Pharma Ltd",
  "legalName": "Example Pharmaceuticals Private Limited",
  "licenseNumber": "MFG-IN-2026-001",
  "countryCode": "IN",
  "isActive": true
}
```

`name` is required; `countryCode` defaults to `IN` and must contain exactly two characters. PATCH makes these fields optional. Duplicate records return `409 MANUFACTURER_ALREADY_EXISTS`.

#### Salt

```json
{
  "name": "Paracetamol",
  "description": "Analgesic and antipyretic",
  "standardCode": "PARA"
}
```

`name` is required. PATCH supports `name`, `description`, and `standardCode`; salt lifecycle is changed with delete/reactivate rather than an `isActive` request field. Duplicate records return `409 SALT_ALREADY_EXISTS`.

#### Dosage form

```json
{
  "code": "TABLET",
  "name": "Tablet",
  "routeOfAdministration": "oral",
  "isActive": true
}
```

`code` and `name` are required. Duplicate records return `409 DOSAGEFORM_ALREADY_EXISTS`.

#### Unit

```json
{
  "code": "MG",
  "name": "Milligram",
  "dimension": "mass",
  "conversionToBase": "0.001"
}
```

`code`, `name`, and `dimension` are required. `conversionToBase` must be greater than zero and defaults to `1`. PATCH supports those four fields; unit lifecycle is changed with delete/reactivate rather than an `isActive` request field. Duplicate records return `409 UNIT_ALREADY_EXISTS`.

### 8.3 Reference errors

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "BRAND_ALREADY_EXISTS",
    "message": "A brand with the supplied identity already exists.",
    "details": null
  },
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

| Status/code                    | When returned                                        | Client action                                        |
| ------------------------------ | ---------------------------------------------------- | ---------------------------------------------------- |
| `404 RESOURCE_NOT_FOUND`       | The requested entity does not exist                  | Remove stale ID or refresh lookup data               |
| `409 *_ALREADY_EXISTS`         | A unique name, code, or slug conflicts               | Reuse the existing master or choose a distinct value |
| `409 RESOURCE_CONFLICT`        | Reactivation/state change is not possible            | Refresh record state and resolve conflict            |
| `422 REQUEST_VALIDATION_ERROR` | UUID, field length, type, or value constraint failed | Correct the request; do not retry unchanged          |

---

## 9. Category endpoints

Categories follow the CRUD contract in section 8 and add tree semantics. Use the flat list for administration/search and the tree endpoint for navigation or catalogue menus.

### 9.1 Create category

```http
POST /api/v1/categories
Content-Type: application/json
```

```json
{
  "parentId": "764194d3-a8ec-42c5-8b4a-7d825008bd63",
  "name": "Analgesics",
  "slug": "analgesics",
  "displayOrder": 20,
  "isActive": true,
  "metadataJson": { "icon": "pain-relief" }
}
```

`name` is required; `displayOrder` must be zero or greater. `metadataJson` may be a JSON object or array. The service calculates `path` and `level`; clients must not supply them. A supplied parent must exist and be active.

Success — `201`: the canonical envelope contains the created category using the shared reference shape.

### 9.2 List and tree

```http
GET /api/v1/categories?page=1&pageSize=50&sortBy=displayOrder&sortOrder=asc
GET /api/v1/categories/tree?includeInactive=false
```

Category list also supports `search`, `isActive`, `includeDeleted`, and sort fields `name`, `displayOrder`, `createdAt`, and `updatedAt`.

Tree success — `200`:

```json
{
  "success": true,
  "data": {
    "items": [
      {
        "id": "764194d3-a8ec-42c5-8b4a-7d825008bd63",
        "name": "Medicines",
        "slug": "medicines",
        "path": "/medicines",
        "level": 0,
        "displayOrder": 10,
        "isActive": true,
        "children": [
          {
            "id": "b8b75f04-40d8-4fd4-ac79-c9d7ac507b55",
            "name": "Analgesics",
            "slug": "analgesics",
            "path": "/medicines/analgesics",
            "level": 1,
            "displayOrder": 20,
            "isActive": true,
            "children": []
          }
        ]
      }
    ]
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

### 9.3 Update, deactivate, and reactivate

```http
GET    /api/v1/categories/{entityId}
PATCH  /api/v1/categories/{entityId}
DELETE /api/v1/categories/{entityId}
POST   /api/v1/categories/{entityId}/reactivate
```

PATCH accepts optional `parentId`, `name`, `slug`, `displayOrder`, `isActive`, and `metadataJson`. Reparenting recalculates the affected subtree. A category cannot be its own parent or move below one of its descendants. Deactivation is rejected while active descendants exist. Reactivation requires an active parent.

| Status/code                    | Cause                                                    |
| ------------------------------ | -------------------------------------------------------- |
| `404 RESOURCE_NOT_FOUND`       | Category or parent does not exist                        |
| `409 CATEGORY_ALREADY_EXISTS`  | Name/slug uniqueness conflict                            |
| `409 CATEGORY_HAS_DESCENDANTS` | Attempt to deactivate a category with active descendants |
| `409 CATEGORY_PARENT_INACTIVE` | Create/reactivate under an inactive parent               |
| `409 RESOURCE_CONFLICT`        | Invalid self/descendant move or incompatible state       |

---

## 10. Warehouse and replenishment endpoints

Warehouses represent stock-owning locations; bins represent physical placement within a warehouse. Create warehouses before receiving inventory, and use replenishment rules to store procurement thresholds.

### 10.1 List warehouses

```http
GET /api/v1/warehouses?page=1&pageSize=20&status=active&supportsColdChain=true&sortBy=name&sortOrder=asc
```

Supported filters are `search`, `status`, `warehouseType`, `supportsColdChain`, `supportsControlledDrugs`, and `includeDeleted`. Sort fields are `name`, `code`, `status`, `createdAt`, and `updatedAt`.

Success — `200`: a paginated envelope containing warehouse records with organization/location IDs, code, name, type, status, capability flags, operating hours, timestamps, deletion state, and `rowVersion`.

### 10.2 Create warehouse

```http
POST /api/v1/warehouses
Content-Type: application/json
```

```json
{
  "organizationId": "f534b397-cb1d-4f3d-a0a2-c461f56b6347",
  "locationId": "6b749e7a-c055-4cd9-a9e2-b825369521a2",
  "code": "BLR-CENTRAL-01",
  "name": "Bengaluru Central Warehouse",
  "warehouseType": "distribution_center",
  "status": "active",
  "supportsColdChain": true,
  "supportsControlledDrugs": false,
  "operatingHours": {
    "timezone": "Asia/Kolkata",
    "open": "08:00",
    "close": "20:00"
  }
}
```

`organizationId`, `locationId`, `code`, and `name` are required. The service uppercases `code`. The organization must exist; the location must be active and belong to it. Success is `201` with the created warehouse.

### 10.3 Get, update, deactivate, and reactivate

```http
GET    /api/v1/warehouses/{warehouseId}
PATCH  /api/v1/warehouses/{warehouseId}
DELETE /api/v1/warehouses/{warehouseId}
POST   /api/v1/warehouses/{warehouseId}/reactivate
```

PATCH is non-empty and supports `name`, `warehouseType`, `status`, `supportsColdChain`, `supportsControlledDrugs`, and `operatingHours`. A warehouse cannot become unavailable or be deactivated while any balance has on-hand, reserved, damaged, quarantined, or held stock. Reactivation restores it as active unless its code has been reused.

### 10.4 List warehouse bins

```http
GET /api/v1/warehouses/{warehouseId}/bins
```

Success — `200`: an unpaginated array of bins, including bin ID, warehouse ID, code, name/type, active state, and storage capabilities. Use returned bin IDs for lot creation, relocation, reservations, holds, and transfer receipt.

### 10.5 Upsert replenishment rule

```http
POST /api/v1/replenishment-rules/upsert
Content-Type: application/json
```

```json
{
  "warehouseId": "2805e8d7-a743-4e82-b1e4-8dbe5c84c127",
  "productId": "24b2b57a-c895-45dc-8c8a-8b78b24bed8c",
  "variantId": null,
  "minimumQuantity": "50",
  "maximumQuantity": "500",
  "reorderQuantity": "250",
  "preferredSupplierId": "8258fcea-aab7-435e-8228-dcc6734cefc2",
  "isActive": true
}
```

`maximumQuantity` must be at least `minimumQuantity`; `reorderQuantity` must be greater than zero. The warehouse/product/variant must exist. The endpoint creates or updates the unique warehouse-product-variant rule, including a previously deleted rule, and returns it with `200`.

Warehouse/replenishment errors:

| Status/code                    | Cause                                                        |
| ------------------------------ | ------------------------------------------------------------ |
| `404 WAREHOUSE_NOT_FOUND`      | Warehouse absent                                             |
| `404 PRODUCT_NOT_FOUND`        | Product absent during rule upsert                            |
| `400 INVALID_PRODUCT_VARIANT`  | Variant does not belong to product                           |
| `409 WAREHOUSE_ALREADY_EXISTS` | Warehouse code conflict                                      |
| `409 WAREHOUSE_HAS_STOCK`      | Destructive status/deactivation attempted while stock exists |
| `409 RESOURCE_CONFLICT`        | Organization/location/state relation conflict                |
| `422 REQUEST_VALIDATION_ERROR` | Invalid quantities or malformed payload                      |

## 11. Price-book endpoints

A price book scopes prices by currency, channel, seller, region, and optionally warehouse. Use price books to model commercial contexts; individual product prices in section 12 reference one.

### 11.1 List price books

```http
GET /api/v1/price-books?page=1&pageSize=20&search=retail&status=active
```

`search` is 1–100 characters. `status` is an optional string filter. Success is a paginated list of price books.

### 11.2 Create price book

```http
POST /api/v1/price-books
Content-Type: application/json
```

```json
{
  "name": "India Retail 2026",
  "currency": "INR",
  "channel": "retail",
  "regionCode": "KA",
  "sellerId": "f534b397-cb1d-4f3d-a0a2-c461f56b6347",
  "warehouseId": "2805e8d7-a743-4e82-b1e4-8dbe5c84c127",
  "validFrom": "2026-01-01T00:00:00Z",
  "validUntil": "2026-12-31T23:59:59Z",
  "priority": 100,
  "status": "active"
}
```

`name` is required. `currency` is exactly three characters and defaults to `INR`; it is normalized to uppercase. `channel` is normalized to lowercase and `regionCode` to uppercase. `validUntil`, when supplied, must be after `validFrom`. Allowed status values are `draft`, `active`, `inactive`, and `archived`. The warehouse, when supplied, must exist.

Success — `201`:

```json
{
  "success": true,
  "data": {
    "id": "4a2586cc-2c96-4a0e-8af2-344551335ddb",
    "name": "India Retail 2026",
    "currency": "INR",
    "channel": "retail",
    "regionCode": "KA",
    "sellerId": "f534b397-cb1d-4f3d-a0a2-c461f56b6347",
    "warehouseId": "2805e8d7-a743-4e82-b1e4-8dbe5c84c127",
    "validFrom": "2026-01-01T00:00:00Z",
    "validUntil": "2026-12-31T23:59:59Z",
    "priority": 100,
    "status": "active",
    "rowVersion": 1,
    "createdAt": "2026-08-18T12:00:00Z",
    "updatedAt": "2026-08-18T12:00:00Z"
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

### 11.3 Get and version-checked update

```http
GET   /api/v1/price-books/{priceBookId}
PATCH /api/v1/price-books/{priceBookId}
```

PATCH requires `rowVersion` and at least one mutable field:

```json
{
  "name": "India Retail FY 2026",
  "priority": 110,
  "status": "active",
  "rowVersion": 1
}
```

Mutable fields are `name`, `validFrom`, `validUntil`, `priority`, and `status`. Currency, channel, region, seller, and warehouse are immutable after creation. A stale version returns `409 CONCURRENT_UPDATE` with `details.currentRowVersion`; reload, merge, and retry deliberately.

### 11.4 Deactivate and reactivate

```http
DELETE /api/v1/price-books/{priceBookId}
POST   /api/v1/price-books/{priceBookId}/reactivate
```

Both take no body. Deactivation soft-deletes and sets `inactive`. Reactivation clears deletion state and restores the record as `inactive`, allowing a controlled later activation.

| Status/code                     | Cause                                                  |
| ------------------------------- | ------------------------------------------------------ |
| `404 PRICE_BOOK_NOT_FOUND`      | Price book does not exist                              |
| `409 PRICE_BOOK_ALREADY_EXISTS` | Conflicting active name/channel/warehouse scope        |
| `409 CONCURRENT_UPDATE`         | `rowVersion` is stale                                  |
| `409 RESOURCE_CONFLICT`         | Reactivation/status is incompatible with current state |
| `422 REQUEST_VALIDATION_ERROR`  | Invalid currency, status, time window, or empty PATCH  |

---

## 12. Product-price and tax-rule endpoints

Prices and taxes are effective-dated. Treat them as financial master data: use explicit UTC timestamps for product prices, calendar dates for tax rules, and resolve conflicts rather than overwriting an existing interval.

### 12.1 List product prices

```http
GET /api/v1/product-prices?page=1&pageSize=20&productId={productId}&priceBookId={priceBookId}&activeAt=2026-08-18T12:00:00Z
```

All filters are optional. `activeAt` returns records effective at the supplied instant. Success is a paginated array with price-book/product/variant IDs, book name and currency, `mrp`, `sellingPrice`, `costPrice`, validity, source, timestamps, and `rowVersion`.

### 12.2 Create product price

```http
POST /api/v1/product-prices
Content-Type: application/json
```

```json
{
  "priceBookId": "4a2586cc-2c96-4a0e-8af2-344551335ddb",
  "productId": "24b2b57a-c895-45dc-8c8a-8b78b24bed8c",
  "variantId": null,
  "mrp": "45.00",
  "sellingPrice": "39.00",
  "costPrice": "24.50",
  "validFrom": "2026-08-01T00:00:00Z",
  "validUntil": "2026-12-31T23:59:59Z",
  "source": "manual"
}
```

The referenced book, product, and optional product-owned variant must exist. Monetary values must be non-negative; `sellingPrice` cannot exceed `mrp`; `validUntil` must follow `validFrom`. The effective interval cannot overlap another record for the same price-book/product/variant scope.

Success — `201`: the envelope contains the created price record. Decimal monetary fields are JSON strings.

`409 PRODUCT_PRICE_WINDOW_OVERLAP` means the interval conflicts with existing price data. Close or move the earlier interval, or use a non-overlapping start date; an unchanged retry will not succeed.

### 12.3 List tax rules

```http
GET /api/v1/tax-rules?page=1&pageSize=20&taxCode=GST12&countryCode=IN
```

`taxCode` is at most 64 characters and `countryCode` exactly two. Both are optional. Success is a paginated array of tax rules.

### 12.4 Create tax rule

```http
POST /api/v1/tax-rules
Content-Type: application/json
```

```json
{
  "taxCode": "GST12",
  "countryCode": "IN",
  "stateCode": "KA",
  "rate": "12.00",
  "validFrom": "2026-04-01",
  "validUntil": "2027-03-31",
  "reverseCharge": false,
  "metadataJson": { "category": "medicine" }
}
```

Codes are normalized to uppercase. `rate` is between 0 and 100. `validUntil`, when present, cannot precede `validFrom`. Rules cannot overlap for the same tax-code/country/state scope.

Success — `201`:

```json
{
  "success": true,
  "data": {
    "id": "017be71e-76a3-460e-8656-d74ebd0bd527",
    "taxCode": "GST12",
    "countryCode": "IN",
    "stateCode": "KA",
    "rate": "12.0000",
    "validFrom": "2026-04-01",
    "validUntil": "2027-03-31",
    "reverseCharge": false,
    "metadataJson": { "category": "medicine" },
    "rowVersion": 1,
    "createdAt": "2026-08-18T12:00:00Z",
    "updatedAt": "2026-08-18T12:00:00Z"
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

### 12.5 Get, update, deactivate, and reactivate tax rule

```http
GET    /api/v1/tax-rules/{taxRuleId}
PATCH  /api/v1/tax-rules/{taxRuleId}
DELETE /api/v1/tax-rules/{taxRuleId}
POST   /api/v1/tax-rules/{taxRuleId}/reactivate
```

PATCH requires `rowVersion` and at least one of `rate`, `validFrom`, `validUntil`, `reverseCharge`, or `metadataJson`:

```json
{
  "rate": "12.50",
  "validUntil": "2027-06-30",
  "rowVersion": 1
}
```

Get/update return a rule; delete returns a message; reactivate returns the restored rule. A stale version returns `409 CONCURRENT_UPDATE`. An overlapping create, update, or reactivation returns `409 TAX_RULE_WINDOW_OVERLAP`. Missing rules return `404 TAX_RULE_NOT_FOUND`.

---

## 13. Inventory read and lot endpoints

Inventory reads are public inside the service. Inventory mutations require a trusted audit actor: send a valid `X-User-ID` only through the trusted gateway configuration described in section 1.

### 13.1 Availability definition

For an approved, recall-clear, unexpired lot:

`availableQuantity = max(onHandQuantity - reservedQuantity - damagedQuantity - quarantinedQuantity - heldQuantity, 0)`

For a pending/rejected/quarantined-quality, recalled, or expired lot, availability is zero regardless of on-hand quantity. This distinction matters: `onHandQuantity` is physical stock; `availableQuantity` is sellable stock.

### 13.2 Inventory list views

The common filters below apply to inventory summaries, lots, and locations as meaningful for each view:

| Parameter                               | Type/default                                     | Meaning                           |
| --------------------------------------- | ------------------------------------------------ | --------------------------------- |
| `page`, `pageSize`                      | integer; `1`, `20`                               | Pagination                        |
| `productId`, `variantId`, `warehouseId` | UUID                                             | Scope                             |
| `qualityStatus`                         | `pending`, `approved`, `quarantined`, `rejected` | Lot quality filter                |
| `inStock`, `lowStock`                   | boolean                                          | Availability/replenishment filter |
| `expiringSoon`, `expired`               | boolean                                          | Expiry filter                     |
| `expiryDays`                            | integer 1–730; `90`                              | “Expiring soon” horizon           |
| `search`                                | string, maximum 200                              | Product/SKU/batch/location search |
| `sortOrder`                             | `asc` or `desc`; `asc`                           | Sort direction                    |

#### Product/warehouse summary

```http
GET /api/v1/product-inventory?warehouseId={warehouseId}&inStock=true&sortBy=productName
```

Allowed sort fields are `productName`, `sku`, `warehouseName`, `availableQuantity`, and `nextExpiryDate`. Each result includes product/warehouse identity; on-hand, reserved, damaged, quarantined, held, and available quantities; lot count; next expiry; min/max/reorder quantities; and low/out-of-stock flags.

#### Lot view

```http
GET /api/v1/product-inventory/lots?productId={productId}&expiringSoon=true&expiryDays=60&sortBy=expiresAt
```

Allowed sort fields are `expiresAt`, `batchNumber`, `createdAt`, and `productName`. Each row contains lot and bin identity, batch and dates, cost/MRP, quality/recall state, quantity buckets, availability, expiry flags, and `rowVersion`.

#### Location view

```http
GET /api/v1/product-locations?productId={productId}&warehouseId={warehouseId}&sortBy=binCode
```

Allowed sort fields are `warehouseName`, `binCode`, `batchNumber`, `expiresAt`, `productName`, and `sku`. Use this view for picking/put-away screens that need bin-level placement.

### 13.3 Scoped aliases

```http
GET /api/v1/products/{productId}/inventory
GET /api/v1/products/{productId}/warehouses
GET /api/v1/warehouses/{warehouseId}/inventory
GET /api/v1/warehouses/{warehouseId}/products
```

The product-scoped endpoints aggregate the selected product by warehouse. The warehouse-scoped endpoints return paginated stock summaries for that warehouse. The `warehouses` and `products` paths are naming aliases for consumer-friendly resource navigation; they do not change the inventory calculation.

### 13.4 Create inventory lot

```http
POST /api/v1/product-inventory/lots
X-User-ID: 9bcdf780-b9c8-4207-a458-fc78434b78e1
Content-Type: application/json
```

```json
{
  "warehouseId": "2805e8d7-a743-4e82-b1e4-8dbe5c84c127",
  "productId": "24b2b57a-c895-45dc-8c8a-8b78b24bed8c",
  "variantId": null,
  "binId": "a39e2174-25a8-4aba-961d-7e425e78800b",
  "supplierId": "8258fcea-aab7-435e-8228-dcc6734cefc2",
  "goodsReceiptItemId": "28f47979-cda8-4767-8a1d-08279fa28aaf",
  "batchNumber": "BATCH-PARA-260801",
  "manufacturedAt": "2026-07-01",
  "expiresAt": "2028-06-30",
  "purchaseCost": "24.50",
  "mrp": "45.00",
  "qualityStatus": "pending",
  "recallStatus": "clear",
  "receivedAt": "2026-08-18T10:30:00Z",
  "initialQuantity": "100",
  "idempotencyKey": "grn-28f47979-line-1"
}
```

`warehouseId`, `productId`, `binId`, `batchNumber`, `expiresAt`, and `idempotencyKey` are required. The key is 8–128 characters. `expiresAt` must follow `manufacturedAt`; monetary and initial quantity values cannot be negative. Warehouse/bin/product/variant references are validated. When `initialQuantity` is positive, creation also appends the initial receipt ledger entry atomically.

Success — `201`: the envelope contains the full lot response. Retrying the exact completed HTTP request must use the same idempotency strategy at the caller/gateway level; the service protects ledger-key reuse, but does not promise a replay cache returning the original representation.

| Status/code                        | Cause                                                  |
| ---------------------------------- | ------------------------------------------------------ |
| `400 AUDIT_IDENTITY_REQUIRED`      | Valid trusted `X-User-ID` was not resolved             |
| `400 INVALID_PRODUCT_VARIANT`      | Variant does not belong to product                     |
| `404 WAREHOUSE_NOT_FOUND`          | Warehouse absent                                       |
| `404 PRODUCT_NOT_FOUND`            | Product absent                                         |
| `409 INVENTORY_LOT_ALREADY_EXISTS` | Same warehouse/product/variant/batch/expiry lot exists |
| `409 IDEMPOTENCY_KEY_REUSED`       | Ledger idempotency key has already been consumed       |
| `422 REQUEST_VALIDATION_ERROR`     | Invalid date/quantity/schema value                     |

## 14. Adjustments, reservations, and holds

These operations serialize competing changes with database row locks and commit each business operation as one transaction. Every call requires trusted audit identity. Quantities are decimal JSON strings in examples and responses.

### 14.1 Adjust on-hand stock

```http
POST /api/v1/product-inventory/adjustments
X-User-ID: 9bcdf780-b9c8-4207-a458-fc78434b78e1
Content-Type: application/json
```

```json
{
  "warehouseId": "2805e8d7-a743-4e82-b1e4-8dbe5c84c127",
  "binId": "a39e2174-25a8-4aba-961d-7e425e78800b",
  "lotId": "b093a4ba-7df4-478d-8416-9d412c17f73b",
  "quantityDelta": "-2",
  "reasonCode": "CYCLE_COUNT_CORRECTION",
  "notes": "Approved physical count variance",
  "referenceId": "4b44aeb2-3f44-470a-9c08-a8e2b1ce7c0d",
  "idempotencyKey": "cycle-20260818-bin-a1-lot-01"
}
```

`quantityDelta` must be non-zero. Positive values add stock; negative values remove it. A decrement cannot make on-hand negative or reduce physical stock below reserved, damaged, quarantined, and held allocations.

Success — `200`:

```json
{
  "success": true,
  "data": {
    "adjustmentId": "8c12fb6b-1199-4b55-a419-14e8fe3abe1e",
    "adjustmentNumber": "ADJ-20260818-00001",
    "stockBalanceId": "69365f27-739f-43ee-a1d9-c017f722d468",
    "previousOnHandQuantity": "100.0000",
    "quantityDelta": "-2.0000",
    "currentOnHandQuantity": "98.0000",
    "rowVersion": 2
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

### 14.2 Create reservation

Use a reservation when checkout/order processing must temporarily remove sellable stock from availability without yet consuming on-hand inventory.

```http
POST /api/v1/product-inventory/reservations
X-User-ID: 9bcdf780-b9c8-4207-a458-fc78434b78e1
Content-Type: application/json
```

```json
{
  "reservationNumber": "RES-ORDER-100045-L1",
  "orderId": "6136d806-e018-4782-a50e-64f19812403b",
  "orderItemId": "00871156-ebac-46ee-8ed5-04df27bc80de",
  "warehouseId": "2805e8d7-a743-4e82-b1e4-8dbe5c84c127",
  "binId": "a39e2174-25a8-4aba-961d-7e425e78800b",
  "lotId": "b093a4ba-7df4-478d-8416-9d412c17f73b",
  "quantity": "2",
  "expiresAt": "2026-08-18T12:20:00Z"
}
```

The expiry must be in the future and quantity greater than zero. The lot must be quality-approved, recall-clear, unexpired, and have enough available quantity. `reservationNumber` is caller-owned and unique.

Success — `201`:

```json
{
  "success": true,
  "data": {
    "id": "2fd0f1d7-c660-43fb-84eb-1a395315af55",
    "reservationNumber": "RES-ORDER-100045-L1",
    "quantity": "2.0000",
    "status": "active",
    "expiresAt": "2026-08-18T12:20:00Z"
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

### 14.3 Commit, release, and expire reservations

```http
POST /api/v1/product-inventory/reservations/{reservationId}/commit
POST /api/v1/product-inventory/reservations/{reservationId}/release
```

Both take no body. Commit changes an active reservation to `committed` and consumes its quantity from on-hand stock. Release changes it to `released` and restores availability without changing on-hand. These are state transitions, not interchangeable retry endpoints: refresh the order/reservation state after an ambiguous timeout.

Scheduled expiration:

```http
POST /api/v1/product-inventory/reservations/expire
Content-Type: application/json
```

```json
{ "limit": 100 }
```

`limit` is 1–1000 and defaults to 100. The operation releases up to that number of expired active reservations using skip-locked processing, making it safe for concurrent workers.

```json
{
  "success": true,
  "data": {
    "expiredCount": 2,
    "reservationIds": [
      "2fd0f1d7-c660-43fb-84eb-1a395315af55",
      "052fcf52-6f05-462f-8b7e-84b57f30c44a"
    ]
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

### 14.4 Create and release hold

A hold is an operational quarantine/allocation not tied to order fulfillment—for example, investigation of damaged packaging.

```http
POST /api/v1/product-inventory/holds
X-User-ID: 9bcdf780-b9c8-4207-a458-fc78434b78e1
Content-Type: application/json
```

```json
{
  "warehouseId": "2805e8d7-a743-4e82-b1e4-8dbe5c84c127",
  "binId": "a39e2174-25a8-4aba-961d-7e425e78800b",
  "lotId": "b093a4ba-7df4-478d-8416-9d412c17f73b",
  "quantity": "5",
  "reasonCode": "PACKAGING_REVIEW"
}
```

Success is `201` with `id`, `quantity`, `reasonCode`, and status `active`. Release takes no body:

```http
POST /api/v1/product-inventory/holds/{holdId}/release
```

Success is `200` with a message envelope. Only active holds can be released.

### 14.5 Inventory mutation errors

| Status/code                        | Meaning and handling                                                             |
| ---------------------------------- | -------------------------------------------------------------------------------- |
| `400 AUDIT_IDENTITY_REQUIRED`      | Gateway did not supply a trusted valid actor UUID; fix request trust propagation |
| `400 INVALID_INVENTORY_ADJUSTMENT` | Adjustment violates allocation/on-hand invariants; refresh balance and reconcile |
| `400 INVENTORY_NOT_APPROVED`       | Lot quality does not allow sale/reservation                                      |
| `400 INVENTORY_RECALLED`           | Lot is under recall                                                              |
| `400 INVENTORY_EXPIRED`            | Lot has expired                                                                  |
| `404 INVENTORY_LOT_NOT_FOUND`      | Lot absent or outside supplied warehouse/bin scope                               |
| `404 RESOURCE_NOT_FOUND`           | Reservation/hold/balance absent                                                  |
| `409 INSUFFICIENT_INVENTORY`       | Available stock is lower than requested; reduce/split/reallocate                 |
| `409 RESERVATION_ALREADY_EXISTS`   | Caller reservation number already exists                                         |
| `409 RESERVATION_EXPIRED`          | Commit attempted after expiry; create a new reservation                          |
| `409 IDEMPOTENCY_KEY_REUSED`       | Adjustment ledger key already consumed; investigate before issuing a new key     |
| `409 RESOURCE_CONFLICT`            | Reservation/hold is no longer active or transition is incompatible               |

---

## 15. Relocation and stock-transfer endpoints

Relocation moves stock between bins in one warehouse. A stock transfer moves stock between warehouses through a request → dispatch → partial/full receipt workflow. All mutations require trusted audit identity.

### 15.1 Relocate stock between bins

```http
POST /api/v1/product-locations/relocate
X-User-ID: 9bcdf780-b9c8-4207-a458-fc78434b78e1
Content-Type: application/json
```

```json
{
  "warehouseId": "2805e8d7-a743-4e82-b1e4-8dbe5c84c127",
  "lotId": "b093a4ba-7df4-478d-8416-9d412c17f73b",
  "sourceBinId": "a39e2174-25a8-4aba-961d-7e425e78800b",
  "destinationBinId": "86622de5-0fa8-452d-a493-b24804f0a22b",
  "quantity": "10",
  "referenceId": "0ac46119-bd5f-4829-b8d1-afc6a9eeeb7f",
  "idempotencyKey": "relocate-20260818-lot-01"
}
```

Source and destination bins must differ, be active, and belong to the warehouse. The source needs sufficient unallocated quantity. The transaction writes paired outbound/inbound ledger entries using deterministic lock ordering. Success is `200` with a message envelope.

### 15.2 Create transfer request

```http
POST /api/v1/stock-transfers
X-User-ID: 9bcdf780-b9c8-4207-a458-fc78434b78e1
Content-Type: application/json
```

```json
{
  "transferNumber": "TRF-BLR-MYS-20260818-001",
  "sourceWarehouseId": "2805e8d7-a743-4e82-b1e4-8dbe5c84c127",
  "destinationWarehouseId": "9b3bfb49-3e7f-4ecf-bf3c-e0692e88243d",
  "items": [
    {
      "lotId": "b093a4ba-7df4-478d-8416-9d412c17f73b",
      "requestedQuantity": "20"
    }
  ]
}
```

Warehouses must differ. Supply 1–500 items, each with a unique source `lotId` and positive quantity. Lots must belong to the source warehouse. Creation records intent with status `requested`; it does not deduct inventory.

Success — `201`:

```json
{
  "success": true,
  "data": {
    "id": "35e2df67-b83d-4fd6-8a87-740426508f53",
    "transferNumber": "TRF-BLR-MYS-20260818-001",
    "sourceWarehouseId": "2805e8d7-a743-4e82-b1e4-8dbe5c84c127",
    "destinationWarehouseId": "9b3bfb49-3e7f-4ecf-bf3c-e0692e88243d",
    "status": "requested",
    "dispatchedAt": null,
    "receivedAt": null,
    "items": [
      {
        "id": "42045e55-243e-46bb-ad67-c59f93ba3b05",
        "lotId": "b093a4ba-7df4-478d-8416-9d412c17f73b",
        "requestedQuantity": "20.0000",
        "dispatchedQuantity": "0.0000",
        "receivedQuantity": "0.0000"
      }
    ]
  },
  "error": null,
  "meta": {
    "requestId": "request-01J6KX0XRH8P2",
    "correlationId": "request-01J6KX0XRH8P2",
    "apiVersion": "v1",
    "timestamp": "2026-08-18T12:00:00Z",
    "pagination": null
  }
}
```

### 15.3 Read and dispatch transfer

```http
GET  /api/v1/stock-transfers/{transferId}
POST /api/v1/stock-transfers/{transferId}/dispatch
```

Dispatch takes no body and only accepts a `requested` transfer. It locks source balances, verifies current availability, deducts dispatched quantities, appends ledger entries, and sets status `dispatched`. The response is the updated transfer.

### 15.4 Receive transfer

```http
POST /api/v1/stock-transfers/{transferId}/receive
X-User-ID: 9bcdf780-b9c8-4207-a458-fc78434b78e1
Content-Type: application/json
```

```json
{
  "items": [
    {
      "transferItemId": "42045e55-243e-46bb-ad67-c59f93ba3b05",
      "destinationBinId": "6292c464-9ebd-409a-9c49-2ed457ea275e",
      "receivedQuantity": "12"
    }
  ],
  "idempotencyKey": "trf-35e2-item-4204-receipt-1"
}
```

Supply 1–500 unique transfer items. Quantity must be positive and cannot exceed the outstanding dispatched quantity. Destination bins must be active and belong to the destination warehouse. Receipt creates or reuses the matching destination lot/balance, writes receipt ledger entries, and returns status `partially_received` until every item is fully received; final completion sets `received` and `receivedAt`.

### 15.5 Transfer state model and errors

```mermaid
stateDiagram-v2
    [*] --> requested: create
    requested --> dispatched: dispatch
    dispatched --> partially_received: partial receipt
    partially_received --> partially_received: further partial receipt
    dispatched --> received: full receipt
    partially_received --> received: final receipt
```

| Status/code                         | Cause                                                                           |
| ----------------------------------- | ------------------------------------------------------------------------------- |
| `404 RESOURCE_NOT_FOUND`            | Transfer, transfer item, balance, or destination resource absent                |
| `400 INVALID_WAREHOUSE_BIN`         | Bin is inactive, in the wrong warehouse, or source/destination is invalid       |
| `409 STOCK_TRANSFER_ALREADY_EXISTS` | Transfer number already exists                                                  |
| `409 INSUFFICIENT_INVENTORY`        | Source availability is insufficient at dispatch/relocation                      |
| `409 IDEMPOTENCY_KEY_REUSED`        | Relocation/receipt ledger key already exists                                    |
| `409 RESOURCE_CONFLICT`             | Wrong transfer state, duplicate item, excess receipt, or incompatible operation |

---

## 16. Availability and business-rule reference

This section is the operational quick reference for rules that span endpoints.

### 16.1 Product lifecycle and immutability

| Rule                                             | Consequence                                                                     |
| ------------------------------------------------ | ------------------------------------------------------------------------------- |
| SKU and `productType` are immutable after create | Create a replacement product if either identity dimension is wrong              |
| Product detail arrays are replacement sets       | Omit to preserve; send `[]` to clear; never send a partial list expecting merge |
| Product writes are aggregate transactions        | Any invalid child rejects the entire request                                    |
| Product PATCH may include `expectedRowVersion`   | Use it to prevent lost updates; stale values produce `PRODUCT_VERSION_CONFLICT` |
| Bulk status accepts 1–500 distinct IDs           | Missing/invalid transition rejects the whole batch                              |
| Deactivation is soft deletion                    | Existing identifiers remain significant and reactivation can conflict if reused |

### 16.2 Inventory invariants

| Rule                                     | Consequence                                                                                            |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Inventory actor is mandatory             | Every mutation needs a trusted valid `X-User-ID`                                                       |
| Ledger entries are append-only           | Correct inventory with compensating operations, never historical edits                                 |
| Available is not the same as on-hand     | Only approved, recall-clear, unexpired, unallocated stock is sellable                                  |
| Allocations cannot exceed physical stock | Adjustments, dispatch, relocation, reservations, and holds fail atomically on shortage                 |
| Row locks protect competing mutations    | A successful response reflects a serialized state transition                                           |
| Idempotency keys protect ledger writes   | Reuse is a conflict; generate stable operation-specific keys and retain them with the business command |
| Reservation commit consumes on-hand      | Release/expiry only reduces reserved quantity                                                          |
| Transfer receipt cannot exceed dispatch  | Partial receipts are cumulative and item-specific                                                      |

### 16.3 External reference validation boundaries

The service validates its own product, variant, warehouse, bin, inventory, price, and tax references. Organization, location, and related master integrations are validated through the repository/domain implementation where configured.

Product media carries `fileObjectId` references, but the configured `DeferredFileMetadataValidator` currently performs no remote file-service availability check. A successful product write therefore means the UUID-shaped reference was accepted—not that the referenced object is downloadable, clean, or authorized. Applications should validate/complete file upload before attaching the ID and tolerate unavailable media at read time.

### 16.4 Error/retry decision table

| Result                              | Retry policy                                                                                                         |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `400` business/identity error       | Do not retry unchanged; correct state or trusted headers                                                             |
| `404`                               | Do not blindly retry; refresh IDs and account for eventual workflow ordering                                         |
| `409` duplicate/state/version/stock | Read current state, reconcile, then issue a deliberate new command                                                   |
| `422`                               | Fix request construction                                                                                             |
| `503 DATABASE_OPERATION_FAILED`     | Retry idempotent reads with bounded exponential backoff; retry writes only with a safe business/idempotency strategy |
| `500 INTERNAL_SERVER_ERROR`         | Treat outcome of writes as unknown; correlate logs and read current state before retrying                            |

## 17. Client workflow guidance

### 17.1 Catalogue onboarding sequence

1. Create/reuse reference masters: manufacturer, brand, category, salt, dosage form, and units.
2. Create the product in `draft` with stable SKU and product type.
3. Upload product files through the file service, then replace product details with file object IDs and other nested data.
4. Create warehouses/bins through the operational master process and configure replenishment rules.
5. Create price book, non-overlapping product prices, and applicable tax rules.
6. Move the product through `review` to `active` after validation/approval.
7. Receive inventory lots; approve quality through the owning operational process before expecting sellable availability.

### 17.2 Product browse and purchase availability

1. Use `GET /products/search` for user-entered queries; use `GET /products/by-code/{value}` for scanned/exact SKU or slug lookups.
2. Read the price list for the correct price book and `activeAt` instant.
3. Read `/product-inventory` or product-scoped inventory; use `availableQuantity`, not `onHandQuantity`.
4. Reserve a specific sellable lot/bin for an order line.
5. Commit the reservation when fulfillment consumes stock; release it on cancellation; run expiration workers for abandoned checkouts.

### 17.3 Safe update pattern

```mermaid
sequenceDiagram
    participant C as Client
    participant P as Product API
    C->>P: GET resource
    P-->>C: representation + rowVersion
    C->>P: PATCH + expected version
    alt version current
        P-->>C: 200 updated representation
    else stale version
        P-->>C: 409 + currentRowVersion
        C->>P: GET, merge, retry deliberately
    end
```

Products use optional `expectedRowVersion`; price books and tax rules require `rowVersion` on PATCH. Never automatically overwrite after a version conflict without reapplying the operator’s intent to current data.

### 17.4 Inventory transfer sequence

1. Create a transfer in `requested` after selecting source lots.
2. Dispatch once; the service verifies and deducts current source availability.
3. Receive one or more batches into explicit destination bins, using a stable unique idempotency key per receipt item command.
4. Read the transfer after each ambiguous network result. Stop when status is `received` and every item’s received quantity equals its dispatched quantity.

### 17.5 Correlation and observability

- Generate one `X-Correlation-ID` per business journey and one `X-Request-ID` per HTTP attempt.
- Log response `meta.requestId`, `meta.correlationId`, method, path, status, latency, and business key—but not patient data, credentials, or unrestricted request bodies.
- Preserve IDs across gateway and downstream calls. If a supplied ID is invalid or untrusted, use the IDs returned by this service.
- Display a safe support reference based on the response request ID for unexpected `500`/`503` failures.

---

## 18. Reliability, security, and compatibility

### 18.1 Authentication and authorization boundary

This service implements **no bearer-token, API-key, session, scope, permission, or role authorization check**. The absence of a token requirement in this document describes the application implementation, not a production security recommendation.

Production ingress should:

- authenticate callers and authorize catalogue, pricing, warehouse, and inventory permissions;
- deny direct network access to the application port;
- strip caller-supplied identity/correlation headers and inject verified values;
- set `TRUSTED_PROXY_HEADERS=true` only when every reachable upstream is trusted;
- apply separate read/write and inventory-mutation rate limits;
- enforce TLS, request-size limits, timeouts, and audit retention;
- restrict or disable `/docs`, `/redoc`, and `/openapi.json`.

`X-User-Role` is context only; the service does not enforce it. A valid UUID in `X-User-ID` satisfies the inventory audit requirement when trusted headers are enabled, so exposing the app directly would allow identity spoofing.

### 18.2 CORS

CORS middleware is enabled only when configured origins exist. It permits `GET`, `POST`, `PATCH`, `DELETE`, and `OPTIONS`; allowed headers are `Content-Type`, `X-User-ID`, `X-User-Role`, `X-Request-ID`, and `X-Correlation-ID`; credentials are disabled.

`PUT` is not in the allowed-method list. Browser clients calling `PUT /api/v1/products/{productId}/details` cross-origin will fail preflight unless deployment configuration/code is changed. Same-origin and non-browser clients are unaffected.

### 18.3 Time, decimals, UUIDs, and nullability

- Send date-times as ISO 8601 with an explicit UTC offset, preferably `Z`. Product-price windows use date-times; inventory manufacture/expiry and tax windows use calendar dates where the schema specifies `date`.
- Treat decimal quantities, prices, rates, and conversions as arbitrary-precision decimal strings in responses. Do not use binary floating-point for financial or inventory reconciliation.
- UUIDs are canonical strings. Invalid UUID path/query/body values return `422`.
- Omitted and explicit `null` are not interchangeable. PATCH models reject `null` for fields that cannot be cleared.
- Unknown request fields return `422` because request models use `extra=forbid`.

### 18.4 Pagination and stable consumption

Default pagination is page 1, page size 20; the service caps page size at 100. A larger requested value may be silently reduced, so consumers must follow `meta.pagination.pageSize` rather than their requested value. `totalPages` can be zero for an empty result.

For large synchronizations, use a deterministic supported sort and continue until `page >= totalPages`. Offset/page pagination is not a snapshot: concurrent inserts/updates can move records. Use update timestamps and application-level reconciliation where completeness is critical.

### 18.5 Timeout and retry policy

Recommended starting point, to be tuned from production latency data:

| Operation                       | Client deadline | Automated retries                                                               |
| ------------------------------- | --------------: | ------------------------------------------------------------------------------- |
| Health/read/list/search         |     2–5 seconds | Up to 2 on connection failure/`503`, with exponential backoff and jitter        |
| Reference/product/pricing write |    5–10 seconds | None after an ambiguous send unless current state is read first                 |
| Inventory mutation              |    5–15 seconds | Never blind-retry; reconcile by business key/idempotency key and resource state |

The application contains no built-in API rate limiter and no explicit request-body size limit. Gateways must provide those controls. Honor gateway `429` and `Retry-After` even though they are not generated by application routes.

### 18.6 Backward compatibility

- `/api/v1` is the compatibility boundary. Additive optional response fields are non-breaking; clients must ignore fields they do not understand.
- Removing/renaming fields, changing meanings, making optional request fields required, or changing enum values requires a new version or coordinated migration.
- Enum consumers must fail safely on unknown future values rather than mapping them silently to an existing state.
- OpenAPI is authoritative for transport shape; this guide is authoritative for integration intent and implementation caveats. Any discrepancy must be treated as a defect and resolved before release.

### 18.7 Data classification

The API is product/inventory oriented and is not designed to receive patient clinical records or payment credentials. Avoid placing sensitive or regulated data in free-text fields, metadata JSON, request IDs, idempotency keys, notes, search terms, or logs. Apply least privilege and audit controls to cost prices, supplier references, inventory adjustments, and controlled-drug warehouse operations.

---

## 19. Documentation maintenance

This document reflects the routes, Pydantic schemas, middleware, services, repositories, and settings present in this source tree on 2026-08-18.

Release owners should update `docs/API.md` in the same change whenever any of the following changes:

- a path, method, status code, request/response field, enum, constraint, or default;
- authentication, trusted-header, audit-identity, CORS, rate-limit, or error behavior;
- product lifecycle, uniqueness, detail replacement, pricing overlap, availability, reservation, transfer, or idempotency rules;
- pagination/filter/sort behavior or external validation boundaries.

Recommended release checks:

1. Generate OpenAPI from the application and compare operation IDs, paths, methods, parameters, schemas, and responses with this guide.
2. Run contract tests and verify representative success, validation, not-found, conflict, database-failure, and unexpected-failure envelopes.
3. Validate every JSON example and exercise critical workflows in staging.
4. Confirm production gateway policy for authentication, authorization, trusted headers, CORS—including the product-details `PUT` method—rate limits, request size, TLS, docs exposure, and timeouts.
5. Record intentional breaking changes in release notes and publish a migration plan before deployment.

Ownership should be explicit: the product-service team owns endpoint semantics and this document; platform/security owners own ingress authentication and identity propagation; consuming teams own safe retry, decimal/time handling, and forward-compatible parsing.
