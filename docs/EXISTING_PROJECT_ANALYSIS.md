# Existing Project Analysis

## Scope and method

The three supplied repositories were inspected before implementation:

- `ai_prescription.zip` for a second FastAPI service example and operational packaging.
- `auth_service.zip` for the primary API, error, configuration, logging, middleware, dependency, Unit of Work, testing, and documentation conventions.
- `healthcare_db.zip` for the authoritative PostgreSQL SQLAlchemy models and Alembic migrations.

No database table was invented to satisfy an API requirement. Features were implemented only where an existing table or column supports them.

## Patterns reused from `ai_prescription`

- Python 3.12 target and modern FastAPI/Pydantic/SQLAlchemy baseline.
- Environment-based settings through `pydantic-settings`.
- Application factory and lifespan-oriented resource management.
- Async persistence and explicit infrastructure lifecycle.
- Dockerfile, Docker Compose, `.env.example`, and split runtime/development requirements.
- Ruff, Mypy, Pytest, and coverage configuration in `pyproject.toml`.
- Architecture and deployment documentation as first-class repository artifacts.

The service did not copy AI-specific MongoDB, Redis, or SQL Server concerns because they provide no value to the product domain.

## Patterns reused from `auth_service`

`auth_service` was selected as the stronger convention source where patterns conflicted.

- Canonical response envelope: `success`, `data`, `error`, and `meta`.
- Request ID, correlation ID, API version, timestamp, and pagination metadata.
- Centralized client-safe exception translation.
- Structured logging with contextual fields and request timing middleware.
- Request-scoped dependencies using `Annotated` and FastAPI `Depends`.
- Async PostgreSQL adapter plus Unit of Work as the transaction owner.
- Repositories that flush but never commit.
- Framework-independent services and domain exceptions.
- Strict settings validation and startup/readiness checks.
- Application factory to support isolated tests.
- Marker-based unit, contract, and integration test organization.
- Runtime and development dependency separation.

Authentication-specific JWT, password, Redis, MongoDB, session, and authorization code was deliberately excluded.

## Database entities discovered in `healthcare_db`

### Catalogue schema

- `catalog.brands`
- `catalog.manufacturers`
- `catalog.categories`
- `catalog.salts`
- `catalog.dosage_forms`
- `catalog.units_of_measure`
- `catalog.products`
- `catalog.product_variants`
- `catalog.product_identifiers`
- `catalog.product_salts`
- `catalog.product_attributes`
- `catalog.product_media`
- `catalog.product_relationships`
- `catalog.product_regulatory`
- `catalog.product_content`
- `catalog.substitution_groups`
- `catalog.substitution_group_products`

### Warehouse and inventory schema

- `warehouse.warehouses`
- `warehouse.zones`
- `warehouse.aisles`
- `warehouse.racks`
- `warehouse.bins`
- `warehouse.inventory_lots`
- `warehouse.stock_balances`
- `warehouse.stock_ledger`
- `warehouse.stock_reservations`
- `warehouse.stock_holds`
- `warehouse.inventory_adjustments`
- `warehouse.inventory_adjustment_items`
- `warehouse.stock_transfers`
- `warehouse.stock_transfer_items`
- `warehouse.cycle_counts`
- `warehouse.cycle_count_items`
- `warehouse.replenishment_rules`

### Pricing schema used by this service

- `pricing.price_books`
- `pricing.product_prices`
- `pricing.tax_rules`

Promotion, coupon, evaluation, procurement, order, fulfillment, and payment tables were inspected but excluded because they belong to other bounded contexts.

### Supporting organization schema

- `organization.organizations`
- `organization.locations`

These are mapped only to validate warehouse ownership/location relationships.

## Important relationships

- A product may reference one brand, manufacturer, category, and dosage form.
- A product owns variants, identifiers, salts, attributes, content, media, and regulatory rows.
- A category may reference a parent category; path and level support tree traversal.
- A warehouse belongs to an organization and location.
- A warehouse owns zones/bins and inventory lots.
- A lot references product, optional variant, warehouse, supplier, quality/recall state, batch, dates, and purchase/MRP values.
- Stock balances associate a lot with a bin and carry quantity buckets.
- Reservations and holds reduce sellable availability without necessarily reducing on-hand quantity.
- Ledger rows are append-only movement records and include idempotency keys.
- Stock transfers own transfer items and move quantities between warehouse/bin balances.
- Replenishment rules are scoped by warehouse, product, and optional variant.
- Product prices belong to a price book and product/optional variant with an effective window.
- Tax rules are scoped by code, country, optional state, and an effective date window.

## Constraints and rules discovered

- Active partial unique indexes protect product SKU/slug and reference codes/names.
- Product identifiers and variant SKUs have uniqueness constraints.
- Product and master records include soft-delete and row-version fields.
- Inventory quantities are constrained to be non-negative.
- Allocated/reserved relationships and date windows are constrained at database level.
- Inventory lot expiry must be after manufacture date when both are present.
- Product price selling price cannot exceed MRP.
- Product-price and price-book validity windows must be ordered.
- Tax rate is limited to 0–100 and tax validity dates must be ordered.
- Stock ledger idempotency keys are unique.

## Risks and inconsistencies found

1. The service requirements mentioned `product_locations`, but the schema has no such table. Location APIs are therefore projections and relocation operations over `stock_balances`, `bins`, and `inventory_lots`.
2. There is no generic incoming-quantity column in stock balances. Incoming stock is represented operationally by transfer/procurement state, so no permanent `incomingQuantity` value was invented.
3. There are no dedicated pack-type or strength master tables. Product `strength_display`, `pack_size_display`, variants, and units are used as defined.
4. The schema contains broader pricing and promotion capabilities than a catalogue service should own. Only price books, product prices, and tax rules were included.
5. Product media can reference a variant, but new variant UUIDs are database-assigned. Nested product creation therefore permits product-level media only; variant-specific media must reference an already persisted variant.
6. Some database constraints are more authoritative than application duplicate checks under concurrency. The Unit of Work converts resulting integrity errors into a client-safe conflict.
7. The local Docker Compose database is not automatically migrated because migration ownership must remain with `healthcare_db`.

## Architectural decisions

- Use one FastAPI service with domain modules rather than creating internal microservices.
- Mirror required healthcare ORM mappings locally to avoid runtime coupling to the migration repository.
- Never import or execute Alembic from this service.
- Preserve `auth_service` response and observability conventions.
- Use page-based pagination because it is consistent with the supplied service patterns and API requirement.
- Use typed filter/query models and explicit sort-field whitelists.
- Use `SELECT FOR UPDATE` for inventory mutation rows and deterministic ordering for multi-row locks.
- Use optimistic row versions for mutable catalogue/pricing masters.
- Define a search provider protocol and use PostgreSQL now; keep routes and services independent of Elasticsearch.
- Define event contracts without a broker implementation. Recommend a transactional outbox owned by the database platform when events are enabled.
- Require an audit user header for inventory mutations but do not implement authentication or authorization.
