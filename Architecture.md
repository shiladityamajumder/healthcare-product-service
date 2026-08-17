# Healthcare Product Service Architecture

## 1. Purpose

Healthcare Product Service is the platform bounded context for product catalogue data, reference masters, pricing, warehouses, and transactional inventory. It provides one versioned HTTP interface over PostgreSQL while protecting domain invariants through application services and database transactions.

This document describes the service structure and design decisions. Runtime configuration belongs in [`.env.example`](.env.example), API contracts belong in [`docs/API.md`](docs/API.md), and operating procedures belong in [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

## 2. System context

```mermaid
flowchart LR
    Client[Web, mobile, and internal clients]
    Gateway[Trusted API gateway]
    Product[Healthcare Product Service]
    Auth[Auth Service]
    Files[Healthcard File Service]
    DB[(PostgreSQL)]
    DBRepo[healthcare_db migrations]

    Client --> Gateway
    Gateway --> Auth
    Gateway --> Product
    Product --> DB
    Product -. file object identifiers .-> Files
    DBRepo -. applies versioned schema .-> DB
```

The gateway authenticates requests and establishes trusted request and identity context. Product Service consumes that context for correlation and audit attribution; it does not validate passwords, issue tokens, or make role values an authorization mechanism.

PostgreSQL is the system of record. The separate `healthcare_db` repository owns every schema, table, enum, constraint, index, and migration. Product Service mirrors only the ORM models required at runtime.

## 3. Responsibilities and boundaries

### In scope

- Product lifecycle and nested product details
- Brands, manufacturers, categories, salts, dosage forms, and units
- Warehouse and bin projections plus replenishment rules
- Inventory lots, balances, availability, adjustments, reservations, holds, movements, and transfers
- Price books, effective product prices, and tax rules
- Product discovery through a search-provider abstraction
- Transaction integrity, validation, pagination, error translation, logging, and health checks

### Out of scope

- User authentication and token issuance
- Binary file upload, scanning, storage, and download
- PostgreSQL migration execution or schema creation
- Redis, Celery, scheduled workers, and message-broker infrastructure
- Payment, ordering, prescribing, and fulfilment workflows outside inventory transfer state
- General administration APIs for every table mirrored from the shared schema

Some ORM modules contain shared-schema mappings that are not exposed as product-service capabilities. A mapped table does not imply ownership or a public endpoint.

## 4. Internal structure

```text
app/
├── main.py                 # Application factory and top-level route
├── api/
│   ├── health.py           # Liveness and database-backed readiness
│   ├── exception_handlers.py
│   └── v1/router.py        # Versioned module composition
├── common/                 # Envelopes, schemas, pagination, exceptions
├── core/                   # Settings, lifespan, logging, middleware, context
├── db/                     # Async engine, dependencies, Unit of Work
├── events/                 # Future broker-neutral event contracts
├── models/                 # Runtime mappings grouped by database schema
└── modules/
    ├── products/           # Aggregate operations, validation, and search
    ├── references/         # Catalogue reference masters
    ├── pricing/            # Price books, prices, and tax rules
    ├── warehouses/         # Warehouses, bins, and replenishment
    └── inventory/          # Stock workflows and availability
```

Each feature module follows the same dependency direction:

```mermaid
flowchart LR
    Route[Route and request schema] --> Service[Application service]
    Service --> Repository[Repository]
    Service --> UoW[Unit of Work]
    Repository --> Session[Async SQLAlchemy session]
    UoW --> Session
    Session --> PostgreSQL[(PostgreSQL)]
```

- Routes translate HTTP inputs and outputs. They do not contain business workflows or persistence queries.
- Schemas validate the public boundary and expose camelCase JSON aliases.
- Services coordinate domain rules and define transaction scope.
- Repositories own SQLAlchemy statements, locking, filtering, and projections.
- The Unit of Work owns one `AsyncSession`, commits successful operations, and rolls back failures.
- ORM mappings represent the deployed database but do not create it.

Dependencies are assembled per request. A repository and service participating in one operation share the Unit of Work session, so related writes either commit together or fail together.

## 5. Request lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant G as Gateway
    participant M as Middleware
    participant R as FastAPI route
    participant S as Service
    participant P as Repository
    participant D as PostgreSQL

    C->>G: HTTP request
    G->>M: Sanitized request + identity context
    M->>M: Establish request and correlation IDs
    M->>R: Validated request
    R->>S: Typed command or query
    S->>P: Domain operation
    P->>D: Async SQL / row locks as required
    D-->>P: Rows or constraint result
    P-->>S: Domain projection
    S-->>R: Result
    R-->>C: Standard response envelope
```

Middleware generates safe request identifiers by default. When trusted proxy headers are enabled, it accepts strictly validated `X-Request-ID`, `X-Correlation-ID`, `X-User-ID`, and `X-User-Role` values. The response echoes the request and correlation identifiers and the logger records route, status, and duration.

## 6. Domain model

### Product catalogue

`catalog.products` is the aggregate root. Product workflows coordinate variants, identifiers, salts or compositions, attributes, localized content, media references, relationships, and regulatory information.

Key invariants include:

- SKU and product type are immutable after creation.
- Product lifecycle changes follow explicit status transitions.
- Publication and discontinuation timestamps follow the resulting state.
- Duplicate identifiers and aggregate child values are rejected before persistence; database constraints remain the final guard.
- Nested detail replacement is a deliberate aggregate operation, not unrestricted child-table CRUD.
- Deactivation is soft and reactivation is explicit.
- Media records retain identifiers only; binary lifecycle remains with the file service.

Categories are hierarchical. Parent changes must preserve a valid path and level and cannot introduce a cycle. Reference masters such as brands, manufacturers, dosage forms, salts, and units use scoped duplicate rules and soft deletion where the shared schema supports it.

### Warehouses and inventory

Inventory is tracked by warehouse, lot, and physical bin. A stock balance separates on-hand, reserved, damaged, and quarantined quantities. Active holds further reduce sellable stock:

```text
available = on_hand - reserved - damaged - quarantined - active_holds
```

Availability also excludes unusable lots, including expired, unapproved-quality, or recalled stock where the workflow requires sellable inventory.

Inventory rules include:

- Quantities cannot be driven below zero.
- Manufacture dates precede expiry dates.
- Reservations expire in the future and move through controlled active, released, committed, or expired states.
- Adjustment and movement operations require an auditable actor where ledger records demand it.
- Ledger rows are immutable; corrections use compensating operations.
- Idempotency keys prevent replay of stock-affecting commands.
- Warehouse deactivation is blocked while tracked quantities remain.
- Relocations and transfers update all affected balances atomically.

### Pricing

Pricing exposes price books, effective-dated product prices, and tax rules represented by the deployed `pricing` schema. Application validation prevents invalid date windows, illogical amounts, and overlapping effective periods within the same business scope. Database constraints remain authoritative under races.

## 7. Consistency and concurrency

Inventory correctness cannot depend on process-local locks because production may run multiple replicas. Repository write paths use PostgreSQL row locks (`SELECT FOR UPDATE`) for the affected balance, reservation, transfer, pricing, or master rows.

Multi-balance operations acquire locks in deterministic order to reduce deadlock probability. The bounded reservation-expiry query uses `SKIP LOCKED`, allowing multiple workers or callers to process separate batches without claiming the same active reservations.

Versioned mappings provide optimistic concurrency protection for applicable mutable records. SQLAlchemy stale-data failures are translated into stable concurrent-update errors, and integrity failures become client-safe conflict errors. Raw database errors, SQL, and stack traces do not cross the HTTP boundary.

Database uniqueness and check constraints are the final authority. Preflight application validation improves error clarity but is not treated as a substitute for transactional enforcement.

## 8. Search design

`ProductSearchProvider` isolates catalogue discovery from its storage implementation. The current `PostgreSQLProductSearchProvider` searches names, display names, SKUs, slugs, identifiers, salts, content, brands, manufacturers, and categories. Exact code matches rank first, followed by stable name and ID ordering to avoid pagination drift.

Stock-aware filters remain transactional PostgreSQL queries and use the same availability rules as inventory projections.

An external search engine can later implement the provider contract. PostgreSQL must remain the source of truth, exact availability must remain database-backed, and index synchronization should use a transactional outbox owned by `healthcare_db`. No broker, index, or outbox is part of the current runtime.

## 9. Persistence ownership

Runtime mappings cover the `catalog`, `warehouse`, and `pricing` schemas needed by active features, plus selected shared references. Schema evolution follows this sequence:

1. Design the compatible database change in `healthcare_db`.
2. Add and review the migration, constraints, and indexes there.
3. Apply the migration before deploying code that needs it.
4. Update this service's explicit ORM mapping and contract tests.
5. Remove old schema only after all consumers no longer depend on it.

The application never invokes `metadata.create_all()`, executes Alembic, or grants its runtime role DDL responsibility. Index proposals must be validated with representative PostgreSQL execution plans and delivered through `healthcare_db`.

## 10. API and error contracts

Public JSON uses camelCase while Python code remains snake_case. URLs use kebab-case. Successful and failed responses share a stable envelope containing request metadata and, where applicable, pagination.

Central exception handlers translate validation, not-found, conflict, concurrency, and infrastructure failures. Error messages are safe for clients and do not reveal credentials, SQL statements, internal types, or stack traces.

The interactive OpenAPI surfaces are runtime conveniences controlled by configuration. The maintained human API reference is reserved at [`docs/API.md`](docs/API.md).

## 11. Health and observability

- `/health/live` proves that the API process can answer HTTP.
- `/health/ready` performs a bounded PostgreSQL check and can verify the required `catalog`, `warehouse`, and `pricing` schemas.
- Startup can perform the same dependency validation and either warn or fail fast according to configuration.
- Structured request logs include method, route, status, duration, request ID, and correlation context.

A live process may be temporarily unready during a database outage. Orchestrators should remove it from traffic based on readiness without treating every dependency interruption as a process failure.

Recommended platform metrics include request rate, error rate, latency, pool saturation, readiness failures, transaction conflicts, lock waits, stock validation failures, and product-search latency.

## 12. Security model

The service should be reachable only through a trusted gateway or private service boundary. The edge owns authentication, transport policy, and replacement of identity headers. Trusted-header mode is safe only when clients cannot bypass that edge.

The PostgreSQL runtime identity should have least-privilege DML access to the required objects and no migration ownership. Secrets arrive through the deployment platform rather than source-controlled files. CORS should remain empty for gateway-only traffic or be restricted to explicit origins.

## 13. Extension points

- `ProductSearchProvider` supports a future external search adapter.
- `FileMetadataValidator` supports validation against the file service without transferring binary ownership.
- `DomainEventPublisher` and typed event contracts reserve an integration seam for a future transactional outbox and relay.

These contracts intentionally introduce no external infrastructure today. Any implementation must preserve transaction boundaries, data ownership, idempotency, and the PostgreSQL source-of-truth model.
