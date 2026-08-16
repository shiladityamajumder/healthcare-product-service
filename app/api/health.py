"""Liveness and database-backed readiness endpoints."""

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.common.response import APIResponse

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("")
@router.get("/live")
async def liveness() -> JSONResponse:
    return APIResponse.success(data={"status": "alive"})


@router.get("/ready")
async def readiness(request: Request) -> JSONResponse:
    if not getattr(request.app.state, "ready", False):
        return APIResponse.error(
            error_code="SERVICE_NOT_READY",
            message="The service is not ready to receive traffic.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    settings = request.app.state.settings
    check = await request.app.state.database.check(
        timeout_seconds=settings.HEALTHCHECK_TIMEOUT_SECONDS,
        verify_schema=settings.DATABASE_SCHEMA_CHECK,
    )
    if not check.healthy or not check.schema_ready:
        return APIResponse.error(
            error_code="SERVICE_NOT_READY",
            message="PostgreSQL or a required migrated schema is unavailable.",
            details={"postgresql": {"healthy": check.healthy, "schemaReady": check.schema_ready}},
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return APIResponse.success(data={"ready": True, "postgresql": {"healthy": True, "schemaReady": True}})
