from __future__ import annotations

from typing import cast

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm.exc import StaleDataError

from app.common.exceptions import ConcurrentUpdateError, ConflictError
from app.db.uow import SQLAlchemyUnitOfWork


class FakeSession:
    def __init__(
        self,
        *,
        commit_error: BaseException | None = None,
        flush_error: BaseException | None = None,
    ) -> None:
        self.commit_error = commit_error
        self.flush_error = flush_error
        self.began = False
        self.committed = False
        self.rolled_back = False
        self.closed = False

    async def begin(self) -> None:
        self.began = True

    async def commit(self) -> None:
        if self.commit_error:
            raise self.commit_error
        self.committed = True

    async def rollback(self) -> None:
        self.rolled_back = True

    async def close(self) -> None:
        self.closed = True

    async def flush(self) -> None:
        if self.flush_error:
            raise self.flush_error


def make_uow(session: FakeSession) -> SQLAlchemyUnitOfWork:
    factory = cast(async_sessionmaker[AsyncSession], lambda: cast(AsyncSession, session))
    return SQLAlchemyUnitOfWork(factory)


@pytest.mark.asyncio
async def test_uow_commits_successful_transaction() -> None:
    session = FakeSession()

    async with make_uow(session):
        assert session.began is True

    assert session.committed is True
    assert session.rolled_back is False
    assert session.closed is True


@pytest.mark.asyncio
async def test_uow_rolls_back_and_translates_body_stale_error() -> None:
    session = FakeSession()

    with pytest.raises(ConcurrentUpdateError):
        async with make_uow(session):
            raise StaleDataError("stale")

    assert session.rolled_back is True
    assert session.closed is True


@pytest.mark.asyncio
async def test_uow_translates_commit_integrity_error() -> None:
    error = IntegrityError("statement", {}, Exception("duplicate"))
    session = FakeSession(commit_error=error)

    with pytest.raises(ConflictError):
        async with make_uow(session):
            pass

    assert session.rolled_back is True
    assert session.closed is True


@pytest.mark.asyncio
async def test_uow_translates_flush_stale_error() -> None:
    session = FakeSession(flush_error=StaleDataError("stale"))
    uow = make_uow(session)

    with pytest.raises(ConcurrentUpdateError):
        async with uow:
            await uow.flush()

    assert session.rolled_back is True
    assert session.closed is True
