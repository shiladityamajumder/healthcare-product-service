# Product service architecture

The service is a layered FastAPI application: HTTP routers compose product, pricing, reference, warehouse, and inventory modules; application services coordinate workflows; repositories query existing PostgreSQL tables; and the unit of work owns transactions.

The shared database and migrations belong exclusively to `heathcare_db`. The gateway owns external authentication and routing. See the full [architecture document](docs/ARCHITECTURE.md), [API reference](docs/API.md), and [deployment runbook](docs/DEPLOYMENT_RUNBOOK.md).
