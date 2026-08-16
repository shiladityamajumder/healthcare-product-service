"""Validated environment-backed application configuration."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Runtime settings with safe defaults for local development."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    PROJECT_NAME: str = "Healthcare Product Service"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_STR: str = "/api/v1"
    DOCS_ENABLED: bool = True

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/healthcare"
    DATABASE_POOL_SIZE: int = Field(default=10, ge=1, le=100)
    DATABASE_MAX_OVERFLOW: int = Field(default=20, ge=0, le=100)
    DATABASE_POOL_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0, le=120)
    DATABASE_COMMAND_TIMEOUT_SECONDS: float = Field(default=30.0, gt=0, le=300)
    DATABASE_STARTUP_CHECK: bool = True
    DATABASE_FAIL_FAST: bool = False
    DATABASE_SCHEMA_CHECK: bool = True
    HEALTHCHECK_TIMEOUT_SECONDS: float = Field(default=3.0, gt=0, le=30)

    DEFAULT_PAGE_SIZE: int = Field(default=20, ge=1, le=200)
    MAX_PAGE_SIZE: int = Field(default=100, ge=1, le=500)
    MAX_SEARCH_LENGTH: int = Field(default=200, ge=10, le=1000)
    EXPIRING_SOON_DAYS: int = Field(default=90, ge=1, le=730)

    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False
    TRUSTED_PROXY_HEADERS: bool = False
    CORS_ALLOWED_ORIGINS: list[str] = Field(default_factory=list)

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_async_postgres_url(cls, value: str) -> str:
        if not value.startswith(("postgresql+asyncpg://", "postgresql://")):
            raise ValueError("DATABASE_URL must be a PostgreSQL URL")
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        normalized = value.upper()
        if normalized not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("Unsupported LOG_LEVEL")
        return normalized


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    return AppSettings()
