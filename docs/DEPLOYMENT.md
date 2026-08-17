# Deployment

## Deployment prerequisites

1. PostgreSQL is reachable from the service network.
2. The required `healthcare_db` revision is already applied.
3. The service runs behind a trusted API gateway or service mesh.
4. Secrets are supplied by the platform secret manager, not committed files.
5. Readiness probes use `/health/ready`; liveness probes use `/health/live`.

## Container build

```bash
docker build -t healthcare-product-service:1.0.0 .
docker run --rm -p 8000:8000 --env-file .env healthcare-product-service:1.0.0
```

Local stack:

```bash
docker compose up --build
```

The Compose file starts only the product API. Provision PostgreSQL separately and apply `healthcare_db` migrations before starting the service.

## Recommended runtime settings

- `ENVIRONMENT=production`
- `DEBUG=false`
- `DOCS_ENABLED=false` unless API documentation is protected
- `LOG_JSON=true`
- `DATABASE_FAIL_FAST=true` for controlled orchestrated rollout
- `DATABASE_SCHEMA_CHECK=true`
- `TRUSTED_PROXY_HEADERS=true` only when direct client access is blocked and the gateway sanitizes all trusted headers
- Explicit connection-pool values sized to instance count and database limits
- Empty CORS origins when only the gateway calls the service

## Startup and probes

Startup initializes the async engine and optionally checks PostgreSQL. Readiness verifies connectivity and required schema presence. A process may be live while not ready; orchestration should remove it from traffic rather than restart it solely for a temporary database outage.

## Database release order

For backward-compatible changes:

1. Deploy additive `healthcare_db` migration.
2. Verify schema readiness.
3. Deploy compatible product service.
4. Backfill asynchronously if needed.
5. Remove old schema only in a later release after all consumers migrate.

Never couple service startup to executing migrations.

## Network and security

- Place the service on a private subnet/network.
- Allow inbound traffic only from the API gateway/service mesh and probes.
- Enforce TLS/mTLS according to platform policy.
- Strip client-supplied identity headers at the edge and replace them with gateway-authenticated values.
- Use least-privilege PostgreSQL credentials limited to required schemas/tables.
- Do not grant DDL/Alembic ownership to the runtime database role.

## Scaling

The service is stateless. Horizontal replicas share PostgreSQL. Inventory correctness relies on database transactions and row locks, not process-local locks. Pool size must be multiplied by replica count when calculating database connection demand.

## Observability

Collect:

- request count, error count, and latency by route/status
- readiness failures
- database pool saturation/timeouts
- inventory conflict/insufficient-stock rates
- deadlocks and lock-wait duration
- product search latency and result count
- low/out-of-stock operational signals

Do not log database URLs, secrets, or complete sensitive payloads.

## Rollback

Roll back the service image independently when the schema change is backward compatible. For breaking schema rollback, use the migration/runbook from `healthcare_db`; do not improvise DDL from this repository.
