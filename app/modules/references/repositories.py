"""Generic persistence primitives for small catalogue master tables."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.exceptions import InvalidSortFieldError
from app.common.pagination import PageSpec
from app.modules.references.schemas import ReferenceListQuery


class ReferenceRepository:
    """Operate on configured master-data ORM types using whitelisted columns."""

    def __init__(self, session: AsyncSession, model: type[Any]) -> None:
        self._session = session
        self.model = model

    def add(self, entity: Any) -> None:
        self._session.add(entity)

    async def get(
        self, entity_id: uuid.UUID, *, include_deleted: bool = False, for_update: bool = False
    ) -> Any | None:
        query = select(self.model).where(self.model.id == entity_id)
        if hasattr(self.model, "is_deleted") and not include_deleted:
            query = query.where(self.model.is_deleted.is_(False))
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def duplicate_exists(
        self, field: str, value: Any, *, exclude_id: uuid.UUID | None = None
    ) -> bool:
        column = getattr(self.model, field)
        query = select(self.model.id).where(column == value)
        if hasattr(self.model, "is_deleted"):
            query = query.where(self.model.is_deleted.is_(False))
        if exclude_id:
            query = query.where(self.model.id != exclude_id)
        return await self._session.scalar(query.limit(1)) is not None

    async def list(
        self,
        *,
        query_model: ReferenceListQuery,
        page: PageSpec,
        allowed_sort_fields: dict[str, Any],
    ) -> tuple[list[Any], int]:
        query = select(self.model)
        count = select(func.count(self.model.id))
        if hasattr(self.model, "is_deleted") and not query_model.include_deleted:
            query = query.where(self.model.is_deleted.is_(False))
            count = count.where(self.model.is_deleted.is_(False))
        if query_model.is_active is not None and hasattr(self.model, "is_active"):
            query = query.where(self.model.is_active == query_model.is_active)
            count = count.where(self.model.is_active == query_model.is_active)
        if query_model.search:
            term = f"%{query_model.search.casefold()}%"
            clauses = [func.lower(self.model.name).like(term)]
            for field in ("code", "slug", "legal_name", "license_number", "standard_code"):
                if hasattr(self.model, field):
                    clauses.append(func.lower(func.coalesce(getattr(self.model, field), "")).like(term))
            query = query.where(or_(*clauses))
            count = count.where(or_(*clauses))
        sort_column = allowed_sort_fields.get(query_model.sort_by)
        if sort_column is None:
            raise InvalidSortFieldError(details={"allowed": sorted(allowed_sort_fields)})
        direction = sort_column.asc() if query_model.sort_order == "asc" else sort_column.desc()
        query = query.order_by(direction, self.model.id.asc()).offset(page.offset).limit(page.page_size)
        items = list((await self._session.scalars(query)).all())
        total = int(await self._session.scalar(count) or 0)
        return items, total

    async def all_categories(self) -> list[Any]:
        return list(
            (await self._session.scalars(
                select(self.model)
                .where(self.model.is_deleted.is_(False))
                .order_by(self.model.level, self.model.display_order, self.model.name, self.model.id)
            )).all()
        )

    async def descendants(self, path: str, *, for_update: bool = False) -> list[Any]:
        query = select(self.model).where(
            self.model.is_deleted.is_(False),
            self.model.path.like(f"{path}/%"),
        ).order_by(self.model.level, self.model.id)
        if for_update:
            query = query.with_for_update()
        return list((await self._session.scalars(query)).all())
