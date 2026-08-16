# Validation Record

Validation was performed on 2026-08-04 against the generated service source.

## Completed checks

| Check | Result |
|---|---|
| Python bytecode compilation for `app` and `tests` | Passed |
| Application import and FastAPI OpenAPI generation | Passed |
| SQLAlchemy mapper configuration | Passed |
| OpenAPI path and operation audit | Passed: 61 paths, 93 operations |
| Public path/query naming audit | Passed: camelCase parameters, kebab-case resource paths |
| Pytest suite | Passed: 55 tests; 1 PostgreSQL test skipped |
| Coverage gate | Passed: 56% line/branch aggregate, configured minimum 50% |
| Placeholder/dead-stub scan | Passed: no TODO/FIXME stubs, `NotImplementedError`, or empty `pass` bodies |
| Transaction ownership scan | Passed: application commits occur only in Unit of Work |
| Migration ownership scan | Passed: no `create_all`, `drop_all`, or Alembic execution |
| Raw SQL scan | Passed: only `SELECT 1` is used for connectivity health checking |
| SQLAlchemy table/mapper load | Passed: 48 supporting/runtime tables loaded without mapper errors |

## Test result

```text
55 passed, 1 skipped
```

The skipped test is `tests/integration/test_postgresql_contract.py`. It requires `TEST_DATABASE_URL` pointing to a dedicated PostgreSQL database already migrated by `healthcare_db`. The service deliberately does not create tables for tests.

## Environment-limited checks

The artifact-generation runner did not provide these packages or services:

- `asyncpg`
- Ruff
- Mypy
- `pip-audit`
- Docker / Docker Compose
- a migrated PostgreSQL test database

They are declared in the project requirements and CI/development commands, but could not be executed in this runner. Consequently:

- a real ASGI startup including database engine creation was not executed;
- PostgreSQL row-locking and concurrent transaction tests were not executed;
- Ruff and Mypy were not executed;
- Docker image build and Compose startup were not executed;
- dependency vulnerability scanning was not executed.

The available runner used Python 3.13.5. The project is configured and typed for Python 3.12+.

## Required CI validation

Run the following in the normal project environment before deployment:

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
ruff check app tests
mypy app
pytest
coverage run -m pytest
coverage report
pip-audit -r requirements.txt
```

With a migrated PostgreSQL test database:

```bash
TEST_DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/healthcare_test \
  pytest -m integration
```

Container validation:

```bash
docker compose build
docker compose up
```

Apply database migrations only from `healthcare_db` before the readiness check is expected to pass.
