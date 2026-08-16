# Architecture

## Bounded context

The service owns runtime operations for product catalogue, catalogue reference data, warehouse inventory, product availability, and narrowly related effective-dated price/tax records. It does not own identity, checkout, orders, procurement, promotions, binary storage, or database migrations.

## Request flow

```text
API gateway
  -> request context middleware
  -> FastAPI route
  -> application service
  -> repository/search provider
  -> Unit of Work / AsyncSession
  -> migrated PostgreSQL schema
```

1. Middleware normalizes or creates request and correlation IDs and records method, route, status, and elapsed time.
2. When `TRUSTED_PROXY_HEADERS=true`, sanitized gateway identity headers are parsed into a framework-independent `RequestIdentity` object; the safe default ignores all client-supplied context headers.
3. A route validates transport input through Pydantic and calls one service method.
4. The service opens one Unit of Work and applies business rules.
5. Repositories execute parameterized SQLAlchemy statements but never commit.
6. The Unit of Work commits atomically or rolls back and closes the session.
7. Centralized handlers translate failures into the standard envelope.

## Layer responsibilities

### API layer

- URL and method design
- FastAPI dependencies
- HTTP status selection
- Query/body parsing
- Response envelope construction

No ORM query or domain rule belongs here.

### Service layer

- Use-case orchestration
- Foreign-reference checks
- Duplicate and transition checks
- Transaction boundaries
- Lock ordering and concurrency decisions
- Domain logging

### Repository layer

- ORM retrieval and persistence
- Pagination, sorting, filtering, and aggregation SQL
- Row-locking statements
- Projection construction

Repositories do not return HTTP responses and do not commit.

### ORM layer

The mappings mirror `healthcare_db`. They are runtime metadata only. The service intentionally has no migration package.

## Dependency injection

FastAPI constructs request-scoped service dependencies. Each service receives a Unit of Work factory dependency. This keeps routes simple and permits unit tests to substitute fakes without importing global sessions.

## Transactions

Every service operation enters a Unit of Work. Read operations also use a short transaction to provide consistent lifecycle and cleanup. Write operations flush when generated identifiers or constraint feedback are required and commit only when the outer context exits successfully.

Expected integrity conflicts become client-safe `409` responses. SQLAlchemy optimistic-lock failures become `CONCURRENT_UPDATE` conflicts. Unexpected database connectivity errors are logged and returned as a generic server error.

## Concurrency

- Product and pricing master updates accept a row version and use SQLAlchemy versioned mappings.
- Stock mutations lock the exact balance rows with `FOR UPDATE`.
- Transfers/relocations acquire all affected locks in deterministic UUID order.
- Availability is recalculated after locks are held.
- Ledger keys make repeated movement requests detectable.

See [Inventory Rules](INVENTORY_RULES.md).

## Search abstraction

`ProductSearchProvider` defines the service-facing search contract. The current implementation is PostgreSQL/SQLAlchemy. Elasticsearch can be introduced by binding a different provider while retaining routes, response schemas, pagination metadata, and high-level service behavior.

## Error architecture

Expected conditions derive from `AppError` and carry a stable code, safe message, and optional details. Exception handlers map:

- request/Pydantic validation -> 422
- domain validation -> 400
- missing entity -> 404
- duplicate/state/concurrency conflict -> 409
- unexpected failure -> 500 with no internal details

## Observability

Logs can be human-readable or JSON. Context includes request ID, correlation ID, route, method, status, duration, product ID, warehouse ID, and domain event name where applicable. Passwords, connection URLs, secrets, full sensitive payloads, and raw SQL errors are not intentionally logged.

## Security boundary

Authentication and authorization are API-gateway responsibilities. The service must be deployed on a private network or protected by service-to-service policy. Headers are accepted for audit context, not authorization. They are ignored by default and may be enabled only behind a gateway that strips client-provided identity headers. Inventory mutations then require a syntactically valid actor UUID because stock records must remain attributable.

## Future domain events

Event contracts exist for product and inventory lifecycle events, but no in-process fake broker is installed. A broker call must not determine transaction success. The recommended implementation is:

1. Add an outbox table through `healthcare_db`.
2. Write the domain change and outbox row in the same transaction.
3. Publish asynchronously from an outbox relay.
4. Mark delivery state idempotently.

This avoids a database-commit/broker-publish dual-write gap.
