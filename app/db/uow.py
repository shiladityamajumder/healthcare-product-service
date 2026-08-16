"""Single transaction boundary for application write workflows."""

from __future__ import annotations

from types import TracebackType

from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm.exc import StaleDataError

from app.common.exceptions import ConcurrentUpdateError, ConflictError


class SQLAlchemyUnitOfWork:
    """Create one AsyncSession and commit or roll it back atomically."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self.session: AsyncSession

    async def __aenter__(self) -> "SQLAlchemyUnitOfWork":
        self.session = self._session_factory()
        await self.session.begin()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        try:
            if exc_type is None:
                await self.session.commit()
            else:
                await self.session.rollback()
        except StaleDataError as stale:
            await self.session.rollback()
            raise ConcurrentUpdateError() from stale
        except IntegrityError as integrity:
            await self.session.rollback()
            raise ConflictError(
                "The operation conflicts with an existing record."
            ) from integrity
        except DBAPIError:
            await self.session.rollback()
            raise
        finally:
            await self.session.close()

        # Flush-time ORM errors are raised inside the context body. Translate
        # them after rollback so infrastructure exception types never escape.
        if isinstance(exc, StaleDataError):
            raise ConcurrentUpdateError() from exc
        if isinstance(exc, IntegrityError):
            raise ConflictError(
                "The operation conflicts with an existing record."
            ) from exc
        return False

    async def flush(self) -> None:
        try:
            await self.session.flush()
        except StaleDataError as exc:
            raise ConcurrentUpdateError() from exc
        except IntegrityError as exc:
            raise ConflictError(
                "The operation conflicts with an existing record."
            ) from exc
