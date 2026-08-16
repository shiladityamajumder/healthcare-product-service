"""Request-scoped persistence dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.db.postgres import PostgreSQLDatabase
from app.db.uow import SQLAlchemyUnitOfWork


def get_database(request: Request) -> PostgreSQLDatabase:
    database = request.app.state.database
    if database is None:
        raise RuntimeError("Database infrastructure is not initialized")
    return database


def get_uow(database: Annotated[PostgreSQLDatabase, Depends(get_database)]) -> SQLAlchemyUnitOfWork:
    return SQLAlchemyUnitOfWork(database.session_factory)


UowDep = Annotated[SQLAlchemyUnitOfWork, Depends(get_uow)]
