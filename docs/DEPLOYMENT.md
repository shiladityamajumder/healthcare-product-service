# Healthcare Product Service Deployment Runbook

## 1. Scope

This runbook covers local startup, container delivery, production rollout, health verification, scaling, and rollback for Healthcare Product Service.

The supplied Dockerfile and Compose file start only this FastAPI service. They do not provision PostgreSQL, run migrations, start Celery, or create a broker. Database migrations are always applied from `healthcare_db` before a dependent service release.

## 2. Prerequisites

- Python 3.12 or a Docker-compatible runtime
- A reachable PostgreSQL instance
- The compatible `healthcare_db` migration revision already applied
- Runtime credentials with least-privilege DML access
- A copied and reviewed [`.env.example`](../.env.example)
- For production, a trusted gateway or private service-mesh boundary

The target database must contain the `catalog`, `warehouse`, and `pricing` schemas. Readiness can verify their presence, but it does not prove that every table is at the expected revision; release management must track the exact database version.

## 3. Configuration preparation

Create a local environment file:

```bash
cp .env.example .env
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Review every setting in the template. At minimum, replace `DATABASE_URL` with an async PostgreSQL connection string that is reachable from the chosen runtime.

Do not commit `.env`. In managed environments, inject settings from the platform's secret and configuration stores instead of packaging an environment file in the image.

Recommended production posture:

- production environment with debug mode disabled
- interactive API documentation disabled unless access is protected
- JSON logs enabled
- startup checks and migrated-schema checks enabled
- fail-fast startup enabled for controlled orchestrated rollouts
- trusted proxy headers enabled only behind a sanitizing gateway
- CORS empty for gateway-only traffic or restricted to explicit origins
- explicit pool limits based on replica count and database capacity

The environment template is the authoritative variable catalogue; this runbook does not duplicate all variables or sample values.

## 4. Database release order

Use expand-and-contract changes so application and database releases remain independently reversible:

1. Back up or otherwise satisfy the platform's database recovery policy.
2. Apply an additive, backward-compatible migration from `healthcare_db`.
3. Verify the migration revision and required database objects.
4. Deploy a product-service image compatible with both old and new shapes.
5. Run data backfills separately when required.
6. Observe the release before removing superseded schema in a later migration.

Never run migration commands from this repository or couple migration execution to API startup. The application database user should not own DDL privileges.

## 5. Local Python run

Create an isolated environment and install the declared runtime dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

For local testing of inventory mutations that require an audit actor, trusted-header mode may be enabled temporarily and a valid UUID supplied in `X-User-ID`. This is local request context, not authentication; never expose that configuration directly to untrusted clients.

## 6. Docker Compose run

Start the API:

```bash
docker compose up --build
```

Run in the background:

```bash
docker compose up --build --detach
docker compose ps
docker compose logs --follow api
```

Stop the service without deleting external data:

```bash
docker compose down
```

Compose loads `.env` when present and publishes container port `8000` through `APP_PORT`. PostgreSQL is external; `localhost` inside the container refers to the container itself, so use a resolvable database hostname appropriate to the Docker or platform network.

The service container is configured with an init process, bounded shutdown grace period, dropped Linux capabilities, no-new-privileges, bounded temporary storage, log rotation, and baseline resource limits. Tune CPU and memory only after observing representative catalogue and inventory traffic.

## 7. Image build and execution

Build an immutable versioned image:

```bash
docker build --tag healthcare-product-service:1.0.0 .
```

Run it directly:

```bash
docker run --rm \
  --env-file .env \
  --publish 8000:8000 \
  healthcare-product-service:1.0.0
```

The multi-stage image installs runtime requirements into an isolated virtual environment, copies only application code into the runtime stage, runs as a stable unprivileged user, and exposes port `8000`. Its health check targets liveness rather than database readiness.

For release delivery:

1. Build once from a reviewed revision.
2. Run tests and dependency/image scanning in CI.
3. Tag and push by immutable version or digest.
4. Promote the same digest between environments.
5. Inject environment-specific configuration only at runtime.

## 8. Platform deployment

Configure the workload as a stateless HTTP service:

- container port: `8000`
- liveness path: `/health/live`
- readiness path: `/health/ready`
- graceful termination: at least 30 seconds
- rolling rollout: only ready replicas receive traffic
- ingress: trusted gateway or private mesh only
- egress: target PostgreSQL and approved platform dependencies only

Avoid exposing the container directly on a public network. Terminate TLS or mTLS according to platform policy. The gateway must remove client-provided identity and correlation headers before inserting authenticated values when trusted-header processing is enabled.

The runtime PostgreSQL role should receive only the schema and table privileges required by active features. Keep migration ownership and administration credentials separate.

## 9. Capacity and connection pools

The service is stateless and supports horizontal replicas. Transaction correctness is enforced through PostgreSQL locks and constraints rather than in-memory coordination.

Estimate maximum product-service connections as:

```text
replica_count × (DATABASE_POOL_SIZE + DATABASE_MAX_OVERFLOW)
```

Keep that result, plus connections from every other service and operational tool, below the database's safe connection budget. Overflow is burst capacity, not a steady-state target. Monitor pool waits and timeouts before increasing limits.

Inventory and pricing writes can hold row locks. Scale based on observed latency, lock contention, database CPU, and transaction duration—not HTTP CPU alone. Retries for deadlocks or concurrent updates must be bounded and should replay only idempotent commands.

## 10. Health verification

Check process liveness:

```bash
curl --fail http://localhost:8000/health/live
```

Check dependency readiness:

```bash
curl --fail http://localhost:8000/health/ready
```

Check the service descriptor:

```bash
curl --fail http://localhost:8000/
```

Expected behavior:

- Liveness succeeds while the FastAPI process can serve requests.
- Readiness succeeds only after application startup and a bounded PostgreSQL check.
- With schema verification enabled, readiness also requires the `catalog`, `warehouse`, and `pricing` schemas.
- A database outage can leave liveness healthy while readiness returns `503`; remove the replica from traffic instead of restarting it repeatedly.

Interactive `/docs`, `/redoc`, and `/openapi.json` routes exist only when documentation is enabled.

## 11. Pre-release validation

Run the fast quality suite from an activated development environment:

```bash
ruff check app tests
mypy app
pytest
coverage run -m pytest
coverage report
python -m compileall -q app tests
```

Validate the generated OpenAPI document without starting a server:

```bash
python -c "from app.main import app; print(len(app.openapi()['paths']))"
```

Run PostgreSQL integration tests only against a dedicated database already migrated by `healthcare_db`:

```bash
TEST_DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/healthcare_test pytest -m integration
```

Never point destructive or concurrency-oriented integration tests at a shared development or production database.

## 12. Release checklist

Before rollout:

- database migration compatibility is confirmed
- image digest and dependency scan are recorded
- secrets and environment-specific settings are injected
- pool capacity is checked across all planned replicas
- gateway routing and trusted-header sanitation are verified
- liveness, readiness, logging, metrics, and alerts are configured
- rollback image and database recovery path are known

After rollout:

- all replicas become ready within the expected startup window
- the service descriptor reports the intended version
- representative product, reference, pricing, and inventory reads succeed
- an approved non-production or controlled smoke mutation behaves correctly
- error rate, latency, pool pressure, locks, and readiness remain normal
- logs contain request correlation but no credentials or sensitive payloads

## 13. Observability

Collect and alert on:

- request throughput, latency, and error rate by route and status
- liveness and readiness failures
- PostgreSQL pool use, waits, timeouts, and connection errors
- deadlocks, lock wait duration, concurrency conflicts, and transaction latency
- rejected negative-stock, duplicate-idempotency, and insufficient-stock operations
- search latency and slow PostgreSQL statements
- low-stock, out-of-stock, and expiring-stock operational signals where exported

Do not log database URLs, secrets, raw authorization data, full sensitive payloads, SQL parameters, or stack traces in client responses.

## 14. Troubleshooting

### Service starts but is not ready

1. Confirm `DATABASE_URL` is reachable from the service network.
2. Confirm credentials and TLS requirements.
3. Verify the `healthcare_db` migration revision.
4. Confirm the required schemas exist.
5. Inspect bounded startup/readiness logs without printing the connection URL.

### Container cannot reach a local database

Do not use `localhost` for a database running on the host or another container. Use the platform-provided hostname, a shared Docker network, or the supported host gateway for the operating system.

### Inventory writes return conflicts

Check for a reused idempotency key, stale row version, competing transaction, invalid state transition, or insufficient available stock. Do not bypass locks or constraints. Retry only after identifying a transient concurrency failure, and reuse the same business idempotency semantics.

### Pool timeouts increase after scaling

Recalculate total possible connections across replicas. Reduce per-replica pool limits or replica count before raising database limits, then inspect slow queries and transaction duration.

## 15. Rollback

If the database change is backward compatible:

1. Stop the rollout or remove the faulty image from traffic.
2. Redeploy the last known-good immutable image.
3. Verify readiness and representative reads.
4. Monitor errors, latency, inventory conflicts, and pool health.
5. Preserve logs and release metadata for investigation.

Do not automatically reverse a migration that may contain production data. For a breaking or data-changing database rollback, follow the reviewed recovery procedure in `healthcare_db`. Prefer a forward fix when reverting DDL would risk data loss or when newer service versions may already have written the new shape.
