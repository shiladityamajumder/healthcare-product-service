# Implementation Plan

## Modules

### Products

- Product aggregate schemas, mapper, repository, service, validators, search provider, routes, and dependencies.
- CRUD, code lookup, pagination, filters, search, soft deletion/reactivation, bulk status, and nested detail replacement.

### Catalogue references

- Brands, manufacturers, categories, salts/compositions, dosage forms, and units.
- Shared implementation only for genuinely identical master-record behavior.
- Category-specific tree construction and cycle validation remain explicit.

### Warehouses

- Warehouse create/read/list/update/deactivate.
- Warehouse bin projection.
- Replenishment-rule upsert.

### Inventory

- Lot creation and listing.
- Product/warehouse aggregate availability.
- Adjustments, reservations, holds, relocations, and transfers.
- Ledger persistence and idempotency.

### Pricing

- Price-book management.
- Effective-dated product price creation/listing.
- Effective-dated tax-rule management.

### Platform infrastructure

- Settings, logging, request context, middleware, exception handlers, async PostgreSQL lifecycle, Unit of Work, response envelope, health checks, and future event contracts.

## API plan

- Version every domain API under `/api/v1`.
- Use kebab-case resource paths.
- Use Pydantic alias generation for camelCase request, response, and query fields.
- Return the `auth_service` envelope for successes, validation failures, domain failures, and unexpected errors.
- Keep every collection bounded through page/pageSize limits.

## ORM mapping plan

- Copy only required mappings from `healthcare_db` while preserving exact schema/table/column/enum/constraint definitions.
- Map organization records only for warehouse validation.
- Include broad referenced model metadata where SQLAlchemy relationship resolution requires it.
- Add explicit comments that schema ownership is external.
- Never call `create_all`, `drop_all`, or Alembic.

## Service and repository plan

- Route: parse transport input and build response.
- Service: validate business state and coordinate a use case.
- Repository: issue SQLAlchemy statements and return entities/projections.
- Unit of Work: own session, transaction, commit, rollback, and cleanup.
- Mapper: convert ORM/projection data to public schemas.

## Business-rule plan

- Duplicate SKU, slug, code, identifier, and scoped reference protection.
- Immutable SKU/product type.
- Explicit product status transitions.
- Valid foreign references and ownership relationships.
- Category hierarchy cycle prevention.
- Soft-delete/reactivation collision checks.
- Non-negative stock and sufficient-availability checks.
- Date and price window validation.
- Inventory idempotency and actor requirement.
- Warehouse stock guard before deactivation.

## Search plan

- Define `ProductSearchProvider` as a protocol.
- Implement `PostgreSQLProductSearchProvider` using case-insensitive bound expressions.
- Search product name, display name, SKU, slug, identifiers, brand, manufacturer, category, salts, and content.
- Support warehouse and in-stock filters.
- Keep route/service contracts provider-neutral for later Elasticsearch adoption.

## Concurrency plan

- Lock stock-balance, lot, reservation, hold, and transfer records during state changes.
- Lock multi-balance operations by deterministic identifier order.
- Calculate availability inside the transaction after locks are acquired.
- Use unique ledger idempotency keys.
- Use SQLAlchemy row-version checking for mutable masters.
- Treat database uniqueness constraints as the final concurrent duplicate guard.

## Test plan

- Unit tests for public schema validation, aliases, validators, repository statement construction, and service inventory rules.
- Contract tests for OpenAPI paths, camelCase query parameters, and error envelope.
- PostgreSQL integration test gated by `TEST_DATABASE_URL` and requiring a pre-migrated test database.
- Keep factories and fixtures isolated from production settings.

## Documentation plan

- Explain existing-project decisions before implementation details.
- Map every used table and every intentionally excluded schema feature.
- Document inventory formulas, locks, and state transitions.
- Document search replacement seam, deployment prerequisites, test commands, and index recommendations.
