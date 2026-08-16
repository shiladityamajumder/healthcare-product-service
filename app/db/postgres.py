"""Asynchronous PostgreSQL lifecycle and bounded health checks."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import AppSettings


@dataclass(frozen=True, slots=True)
class DatabaseHealth:
    healthy: bool
    schema_ready: bool
    duration_ms: float


class PostgreSQLDatabase:
    """Own the process-wide engine and request-scoped session factory."""

    REQUIRED_SCHEMAS = ("catalog", "warehouse", "pricing")

    def __init__(self, settings: AppSettings) -> None:
        self.engine: AsyncEngine = create_async_engine(
            settings.DATABASE_URL,
            pool_pre_ping=True,
            pool_size=settings.DATABASE_POOL_SIZE,
            max_overflow=settings.DATABASE_MAX_OVERFLOW,
            pool_timeout=settings.DATABASE_POOL_TIMEOUT_SECONDS,
            connect_args={"command_timeout": settings.DATABASE_COMMAND_TIMEOUT_SECONDS},
        )
        self.session_factory = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    async def check(self, *, timeout_seconds: float, verify_schema: bool) -> DatabaseHealth:
        started = time.perf_counter()
        try:
            async with asyncio.timeout(timeout_seconds):
                async with self.engine.connect() as connection:
                    await connection.execute(text("SELECT 1"))
                    schema_ready = True
                    if verify_schema:
                        result = await connection.execute(
                            text(
                                "SELECT schema_name FROM information_schema.schemata "
                                "WHERE schema_name = ANY(:schemas)"
                            ),
                            {"schemas": list(self.REQUIRED_SCHEMAS)},
                        )
                        present = {row[0] for row in result}
                        schema_ready = set(self.REQUIRED_SCHEMAS).issubset(present)
            return DatabaseHealth(True, schema_ready, round((time.perf_counter()-started)*1000, 2))
        except Exception:
            return DatabaseHealth(False, False, round((time.perf_counter()-started)*1000, 2))

    async def close(self) -> None:
        await self.engine.dispose()
