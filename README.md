# Healthcare Product Service

## Documentation map

- [API reference](docs/API.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Deployment runbook](docs/DEPLOYMENT_RUNBOOK.md)
- [Environment template](.env.example)

## Technology and operational log

Python 3.12+, FastAPI, Pydantic 2, SQLAlchemy 2 async, asyncpg, PostgreSQL, Docker, and structured logging are used here.

```text
INFO service_started service=healthcare-product-service environment=production
INFO request_completed method=GET path=/api/v1/products status_code=200 request_id=<uuid>
```

A standalone FastAPI service for healthcare product catalogue, reference data, warehouse inventory, availability, locations, effective-dated prices, and product-related operations. It is designed to run behind an API gateway and to use the PostgreSQL schema owned and migrated by the separate `healthcare_db` repository.

## Main features

- Product aggregate management with variants, identifiers, salts/compositions, attributes, localized content, media references, and regulatory data.
- Brands, manufacturers, hierarchical categories, dosage forms, salts, and units of measure.
- Warehouse master data, warehouse bins, and replenishment rules.
- Lot- and bin-level inventory, availability aggregation, adjustments, reservations, bounded reservation expiry, holds, relocations, and stock transfers.
- Price books, effective-dated product prices, and tax rules where these entities are defined in the existing `pricing` schema.
- PostgreSQL-backed product search behind a replaceable `ProductSearchProvider` protocol.
- Auth-service-compatible response envelope, request/correlation context, centralized errors, structured logging, and health checks.
- Async SQLAlchemy 2.x, repository/service layers, and explicit Unit of Work transaction boundaries.

## Database ownership

**This service does not own database migrations.**

The `healthcare_db` project is the sole source of truth for tables, columns, constraints, indexes, foreign keys, enums, and Alembic migrations. This project mirrors only the ORM mappings required at runtime and never calls `metadata.create_all()` or runs Alembic.

Before starting this service, apply the current `healthcare_db` migrations to the target PostgreSQL database.

## Architecture

```text
app/
├── api/                    # Health, exception handlers, API v1 composition
├── common/                 # Response envelope, pagination, shared exceptions
├── core/                   # Config, logging, middleware, request identity
├── db/                     # Async PostgreSQL lifecycle and Unit of Work
├── events/                 # Future domain-event contracts only
├── models/                 # Schema-accurate runtime ORM mappings
├── modules/
│   ├── products/           # Catalogue aggregate and search
│   ├── references/         # Brand/category/manufacturer/reference masters
│   ├── inventory/          # Lots, balances, reservations, holds, transfers
│   ├── warehouses/         # Warehouses, bins, replenishment rules
│   └── pricing/            # Price books, product prices, tax rules
└── main.py                 # Application factory
```

Routes contain HTTP concerns only. Services own business rules and orchestration. Repositories own SQLAlchemy queries. A Unit of Work creates one transaction for each service operation and is the only layer that commits or rolls back.

## Response format

The public envelope follows `auth_service`:

```json
{
  "success": true,
  "data": {},
  "error": null,
  "meta": {
    "requestId": "request-id",
    "correlationId": "correlation-id",
    "apiVersion": "v1",
    "timestamp": "2026-08-04T10:00:00Z",
    "pagination": null
  }
}
```

Errors use the same envelope with `success: false`, `data: null`, and a client-safe `error` object. SQL text, stack traces, internal class names, and raw database errors are never returned.

## Naming conventions

- API bodies, query parameters, response bodies, and event payloads: `camelCase`
- URL paths: `kebab-case`
- Python variables/functions: `snake_case`
- Classes/schemas/types: `PascalCase`
- Database identifiers: existing `snake_case`
- Environment variables/constants: `UPPER_SNAKE_CASE`
- Event names: lowercase dot-separated names

Pydantic aliases preserve idiomatic Python while exposing camelCase JSON.

## Requirements

- Python 3.12+
- PostgreSQL with all required `healthcare_db` migrations applied
- An API gateway or trusted private network boundary

## Environment

Copy the example file:

```bash
cp .env.example .env
```

Important variables:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Async PostgreSQL URL using `postgresql+asyncpg://` |
| `DATABASE_POOL_SIZE` | Persistent connection pool size |
| `DATABASE_MAX_OVERFLOW` | Temporary connections above pool size |
| `DATABASE_STARTUP_CHECK` | Test connectivity during startup |
| `DATABASE_SCHEMA_CHECK` | Verify required schemas/tables during readiness |
| `DATABASE_FAIL_FAST` | Stop startup if the database check fails |
| `DEFAULT_PAGE_SIZE` | Default page size for collection endpoints |
| `MAX_PAGE_SIZE` | Hard maximum page size |
| `MAX_SEARCH_LENGTH` | Maximum accepted search text length |
| `EXPIRING_SOON_DAYS` | Default expiry horizon |
| `LOG_LEVEL` | Python log level |
| `LOG_JSON` | Emit JSON logs when enabled |
| `TRUSTED_PROXY_HEADERS` | Accept gateway identity/request headers; keep `false` unless direct clients cannot reach the service |
| `CORS_ALLOWED_ORIGINS` | JSON list of allowed origins; normally empty behind gateway |

No real secrets are included in `.env.example`.

## Local development

```bash
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Documentation URLs:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI: `http://localhost:8000/openapi.json`

## Docker

The bundled PostgreSQL container is for local development only. It starts an empty database; the `healthcare_db` migrations must still be applied before readiness succeeds.

```bash
docker compose up --build
```

To use an existing migrated database, set `DATABASE_URL` in `.env` and either remove the local `postgres` dependency or use an override file.

## Quality commands

```bash
ruff check app tests
mypy app
pytest
coverage run -m pytest
coverage report
python -m compileall -q app tests
python -c "from app.main import app; print(len(app.openapi()['paths']))"
```

For PostgreSQL integration tests:

```bash
TEST_DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/healthcare_test pytest -m integration
```

The test database must already be migrated by `healthcare_db`.

## Health checks

- `GET /health` — liveness alias
- `GET /health/live` — process liveness
- `GET /health/ready` — PostgreSQL connectivity and required-schema readiness

## Trusted identity context

The service does not implement login, JWT parsing, or role authorization. It accepts gateway-provided headers for observability and auditing:

- `X-User-ID`
- `X-User-Role`
- `X-Request-ID`
- `X-Correlation-ID`

When `TRUSTED_PROXY_HEADERS=true`, inventory mutations require a valid UUID in `X-User-ID` because the ledger and transactional tables require an auditable actor. The safe default is `false`; enable it only when the service is reachable exclusively through a header-sanitizing gateway or trusted private proxy. Role values are recorded as context only and are not trusted for authorization decisions.

## Important business rules

- SKU and product type are immutable after creation.
- Product, category, brand, manufacturer, dosage form, salt, unit, warehouse, price-book, and tax-rule master records use soft deletion/deactivation.
- Product status transitions are explicitly validated.
- Identifiers, SKUs, slugs, warehouse codes, and scoped reference names are duplicate-checked before persistence; database constraints remain the final guard.
- Available inventory is on-hand minus reserved, damaged, quarantined, and active held quantity.
- Inventory quantities may not become negative.
- Inventory writes lock affected stock-balance rows using `SELECT FOR UPDATE`.
- Multi-row movements lock rows in deterministic order to reduce deadlock risk.
- Ledger writes use idempotency keys; multi-item transfer receipts protect the complete request key.
- Manufacture dates must precede expiry dates, and reservations must expire in the future.
- Effective product-price and tax-rule windows may not overlap within the same scope.
- Warehouse deactivation is rejected while tracked stock remains.
- Product binary files are managed by the separate file service; this service stores only file object identifiers defined by the schema.

## Documentation index

- [Existing project analysis](docs/EXISTING_PROJECT_ANALYSIS.md)
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Architecture](docs/ARCHITECTURE.md)
- [API guide](docs/API_GUIDE.md)
- [Database mapping](docs/DATABASE_MAPPING.md)
- [Product domain](docs/PRODUCT_DOMAIN.md)
- [Inventory rules](docs/INVENTORY_RULES.md)
- [Search design](docs/SEARCH_DESIGN.md)
- [Development](docs/DEVELOPMENT.md)
- [Testing](docs/TESTING.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Database index recommendations](docs/DATABASE_INDEX_RECOMMENDATIONS.md)
- [Validation record](docs/VALIDATION.md)

## Known limitations and extension boundaries

- PostgreSQL migrations and schema/index changes remain exclusively in `healthcare_db`.
- Search is PostgreSQL-backed; Elasticsearch is represented only by the provider seam and documented migration path.
- Event contracts are defined, but no broker or outbox table is introduced. A future outbox must be migrated by `healthcare_db`.
- Binary upload and storage are owned by the separate file service; catalogue records keep schema-supported file object references.
- Physical warehouse topology is mapped and exposed through bin/location projections, but zone/aisle/rack/bin administration and cycle-count approval workflows are intentionally not generic CRUD in this bounded context.
- Full row-lock and concurrent transaction behavior requires the integration suite to run against a dedicated, migrated PostgreSQL database.
