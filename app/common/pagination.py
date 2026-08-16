"""Page validation and metadata construction."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from app.common.response import PaginationMeta


@dataclass(frozen=True, slots=True)
class PageSpec:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    def metadata(self, total_items: int) -> PaginationMeta:
        total_pages = ceil(total_items / self.page_size) if total_items else 0
        return PaginationMeta(
            page=self.page,
            page_size=self.page_size,
            total_items=total_items,
            total_pages=total_pages,
            has_next_page=self.page < total_pages,
            has_previous_page=self.page > 1 and total_pages > 0,
        )
