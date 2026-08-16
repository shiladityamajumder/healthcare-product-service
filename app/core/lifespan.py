"""Application infrastructure lifecycle."""

from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from app.core.logging import get_logger
from app.db.postgres import PostgreSQLDatabase

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = app.state.settings
    database = PostgreSQLDatabase(settings)
    app.state.database = database
    app.state.ready = False
    try:
        if settings.DATABASE_STARTUP_CHECK:
            check = await database.check(
                timeout_seconds=settings.HEALTHCHECK_TIMEOUT_SECONDS,
                verify_schema=settings.DATABASE_SCHEMA_CHECK,
            )
            if not check.healthy or not check.schema_ready:
                logger.warning(
                    "PostgreSQL startup validation failed",
                    extra={"healthy": check.healthy, "schema_ready": check.schema_ready},
                )
                if settings.DATABASE_FAIL_FAST:
                    raise RuntimeError("PostgreSQL or required schemas are unavailable")
        app.state.ready = True
        yield
    finally:
        app.state.ready = False
        await database.close()
        app.state.database = None
