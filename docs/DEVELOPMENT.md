# Development

## Prerequisites

- Python 3.12+
- PostgreSQL
- A database migrated by the matching `healthcare_db` revision

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
cp .env.example .env
```

On Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

## Run

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Coding rules

- Keep routes free of business logic and SQLAlchemy queries.
- Keep repositories free of HTTP and transaction commits.
- Open one Unit of Work per service operation.
- Use typed request/filter models rather than expanding route signatures indefinitely.
- Add sort fields only through repository whitelists.
- Preserve camelCase externally and snake_case internally.
- Do not add schema columns or migrations here.
- Add comments only for non-obvious business, concurrency, and architecture decisions.

## Adding a schema field

1. Confirm it exists in the currently deployed `healthcare_db` schema.
2. Update the mirrored ORM model exactly.
3. Add it to explicit create/update schemas; avoid mass assignment.
4. Update mapper/service validation.
5. Add model-contract, unit, API, and integration tests as appropriate.
6. Update database/API documentation.

## Adding an endpoint

1. Define public schemas.
2. Add repository operations.
3. Add one service use case with a clear transaction boundary.
4. Add domain errors rather than raising HTTP exceptions in the service.
5. Add route/dependency wiring.
6. Verify OpenAPI aliases and status codes.
7. Add tests that assert data and side effects, not only status codes.

## Formatting and analysis

```bash
ruff format app tests
ruff check app tests --fix
mypy app
python -m compileall -q app tests
```

Mypy is configured in strict mode. Test modules allow untyped test functions where useful, while production application code remains strict.

## Database query development

- Prefer SQLAlchemy expressions.
- Avoid lazy-loading relationships in async code.
- Use joined projections/select-in batches for related data.
- Verify high-cardinality list endpoints remain paginated.
- Inspect PostgreSQL `EXPLAIN (ANALYZE, BUFFERS)` in a representative non-production environment before proposing indexes.
- Put schema/index changes in `healthcare_db`, not this project.

## Trusted headers

For local mutation testing, set `TRUSTED_PROXY_HEADERS=true` in the local `.env`, then supply a UUID actor:

```bash
curl -H 'X-User-ID: 11111111-1111-1111-1111-111111111111' ...
```

This is audit context, not proof of identity. Reset the value to `false` when it is not needed, and never expose the service directly to an untrusted network with header trust enabled.
