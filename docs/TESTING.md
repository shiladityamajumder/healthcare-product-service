# Testing

## Test layers

### Unit tests

Unit tests cover:

- API camelCase alias behavior
- pagination metadata
- product create/update schemas
- product status transition validation
- nested duplicate validation
- inventory quantity/date request rules, reservation expiry, and transfer duplicate rejection
- negative-inventory service behavior
- pricing effective-window and selling-price rules
- repository sort/statement, row-lock, `SKIP LOCKED`, and parameterization contracts
- ORM schema/table mapping contracts
- text normalization utilities

### API contract tests

Contract tests build an isolated app and validate:

- expected product, reference, inventory, transfer, warehouse, and pricing paths
- query parameter aliases
- auth-service-compatible validation error envelope
- liveness/root response structure

### PostgreSQL integration tests

The integration suite is gated by `TEST_DATABASE_URL`. It intentionally does not create tables. The configured database must have migrations applied from `healthcare_db`.

This protects migration ownership and catches drift between runtime mappings and deployed schemas.

## Commands

```bash
pytest
pytest -m unit
pytest -m contract
TEST_DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/healthcare_test pytest -m integration
```

Coverage:

```bash
coverage run -m pytest
coverage report
coverage html
```

The initial line/branch coverage gate is **50%**. The generated baseline is approximately **56%** in the available environment. This is intentionally lower than the mature `auth_service` target because this service mirrors a large existing schema and meaningful persistence/concurrency coverage requires a migrated PostgreSQL database. The gate must be raised as PostgreSQL integration fixtures and concurrent transaction tests are added; lowering it further is not an accepted workaround.

## Test database safety

- Use a dedicated test database.
- Never point integration tests at production.
- Apply and roll back migrations through `healthcare_db` tooling.
- Prefer transaction rollback or isolated fixtures for test data cleanup.
- Do not use `Base.metadata.create_all()`.

## Inventory concurrency testing

For a fully provisioned CI PostgreSQL job, add/retain tests that launch concurrent transactions against the same balance and assert:

- only sufficient reservations succeed
- total stock never becomes negative
- idempotency keys produce one movement, including reordered transfer-receipt retries
- transfer lock ordering avoids inconsistent balances
- optimistic row versions reject stale catalogue/pricing updates

These require real PostgreSQL because SQLite cannot reproduce PostgreSQL schemas, enum behavior, row locks, partial indexes, or `FOR UPDATE` semantics.

## Assertions

API tests should verify response fields, error codes, pagination, and database state. A successful HTTP status alone is not sufficient evidence of correct behavior.

## Current validation record

During artifact generation, the available environment completed application compilation, import/OpenAPI generation, and the full available Pytest suite. The PostgreSQL integration test skips unless `TEST_DATABASE_URL` is supplied.
