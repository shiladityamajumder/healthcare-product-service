# Deployment runbook

The shared schema is migrated only by `heathcare_db`. This service connects to existing tables and must not run Alembic, create/drop tables, or synchronize schemas.

```bash
cp .env.example .env
docker compose up --build
curl http://localhost:8000/health/ready
```

Release sequence: apply compatible database migrations, build/scan the immutable image, inject `DATABASE_URL` and settings from secrets, deploy with readiness probes, then verify catalog reads and error/latency dashboards. Use bounded pool sizes, JSON production logs, restricted CORS, gateway-only access, and private database networking. Roll back the image only when migrations remain backward compatible.
