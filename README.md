<div align="center">

# Healthcare Product Service

**Catalogue, pricing, warehouse, and inventory operations for the healthcare platform**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-persistence-4169E1?logo=postgresql&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.x-D71F00?logo=sqlalchemy&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)

</div>

## Overview

Healthcare Product Service is a standalone FastAPI service for product catalogue data, healthcare reference masters, warehouse inventory, stock movement, pricing, and tax rules. It exposes an asynchronous HTTP API while PostgreSQL remains the transactional source of truth.

The service is intentionally focused: it does not authenticate users, store binary files, run background workers, manage a message broker, or apply database migrations.

## Documentation

| Resource | Purpose |
|---|---|
| [API reference](docs/API.md) | Reserved API reference file |
| [Deployment runbook](docs/DEPLOYMENT.md) | Local, container, production, verification, and rollback guidance |
| [Architecture](Architecture.md) | Boundaries, components, data model, transactions, and design decisions |
| [Environment template](.env.example) | Complete, commented runtime configuration template |

## Capabilities

- Product aggregates, variants, identifiers, content, media references, compositions, and regulatory data
- Brands, manufacturers, hierarchical categories, dosage forms, salts, and units of measure
- Warehouses, physical bins, product locations, and replenishment rules
- Lot-aware stock balances, availability, adjustments, reservations, holds, relocations, and transfers
- Effective-dated price books, product prices, and tax rules
- PostgreSQL-backed product search behind a replaceable provider contract
- Consistent response envelopes, request correlation, structured logging, and health probes

## Technology

| Area | Choice |
|---|---|
| API | Python 3.12, FastAPI, Uvicorn, Pydantic 2 |
| Persistence | PostgreSQL, SQLAlchemy 2 async, asyncpg |
| Reliability | Unit of Work, row locks, optimistic versions, idempotency keys |
| Delivery | Multi-stage Docker image and single-service Docker Compose |
| Quality | pytest, Ruff, mypy, Coverage, pip-audit |

## Service boundary

`healthcare_db` exclusively owns PostgreSQL schemas and migrations. This repository contains runtime ORM mappings only and never runs Alembic or creates tables. Authentication belongs to `auth_service`, and binary product assets belong to `healthcard-file-service`; this service keeps only schema-supported identifiers and trusted gateway context.

## Quick start

```bash
cp .env.example .env
docker compose up --build
curl http://localhost:8000/health/ready
```

PostgreSQL must be reachable through `DATABASE_URL` and already migrated by `healthcare_db`. See the [deployment runbook](docs/DEPLOYMENT.md) for complete setup and production guidance.

## Runtime endpoints

- `/` — service descriptor
- `/health/live` — process liveness
- `/health/ready` — PostgreSQL and required-schema readiness
- `/docs` and `/redoc` — interactive documentation when enabled
- `/api/v1` — versioned product-service API

## Repository layout

```text
app/
├── api/          # Health, error handling, and versioned router composition
├── common/       # Response, pagination, and shared exception contracts
├── core/         # Configuration, logging, middleware, and request context
├── db/           # Async PostgreSQL lifecycle and Unit of Work
├── events/       # Broker-neutral future event contracts
├── models/       # Runtime ORM mappings of healthcare_db tables
└── modules/      # Products, references, pricing, warehouses, and inventory
```

## Security note

Identity headers are context supplied by a trusted gateway, not authentication performed by this service. Keep trusted-header processing disabled unless direct client access is blocked and the edge replaces client-provided identity headers.
