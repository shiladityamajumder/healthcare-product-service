"""Shared test configuration and application fixture."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import AppSettings
from app.main import create_app


@pytest.fixture
def settings() -> AppSettings:
    return AppSettings(
        DATABASE_STARTUP_CHECK=False,
        DATABASE_SCHEMA_CHECK=False,
        DOCS_ENABLED=True,
        LOG_LEVEL="CRITICAL",
    )


@pytest.fixture
async def client(settings: AppSettings):
    app = create_app(settings)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http_client:
        yield http_client, app
