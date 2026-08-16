"""Business services for categories, brands, manufacturers, salts and units."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select, true

from app.common.exceptions import ConflictError, NotFoundError, ValidationError
from app.common.pagination import PageSpec
from app.db.uow import SQLAlchemyUnitOfWork
from app.models.catalog import Brands, Categories, DosageForms, Manufacturers, Salts, UnitsOfMeasure
from app.modules.references.repositories import ReferenceRepository
from app.modules.references.schemas import (
    CategoryTreeNode,
    CategoryTreeResponse,
    ReferenceListQuery,
    ReferenceListResponse,
    ReferenceMessageResponse,
    ReferenceResponse,
)
from app.utils.datetime_utils import utc_now
from app.utils.text import normalize_name, slugify


@dataclass(frozen=True, slots=True)
class ResourceDefinition:
    name: str
    model: type[Any]
    duplicate_fields: tuple[str, ...]
    sort_fields: tuple[str, ...]


RESOURCE_DEFINITIONS: dict[str, ResourceDefinition] = {
    "brands": ResourceDefinition("brand", Brands, ("name", "slug"), ("name", "createdAt", "updatedAt")),
    "manufacturers": ResourceDefinition("manufacturer", Manufacturers, ("license_number",), ("name", "createdAt", "updatedAt")),
    "salts": ResourceDefinition("salt", Salts, ("normalized_name",), ("name", "createdAt", "updatedAt")),
    "dosage-forms": ResourceDefinition("dosageForm", DosageForms, ("code",), ("name", "code", "createdAt", "updatedAt")),
    "units": ResourceDefinition("unit", UnitsOfMeasure, ("code",), ("name", "code", "createdAt", "updatedAt")),
}


class ReferenceService:
    """Apply explicit resource configuration to small, stable reference tables."""

    def __init__(self, *, uow: SQLAlchemyUnitOfWork, resource: str) -> None:
        self._uow = uow
        self._definition = RESOURCE_DEFINITIONS[resource]

    async def create(self, *, payload: Any, actor_user_id: uuid.UUID | None) -> ReferenceResponse:
        values = self._normalize(payload.model_dump())
        async with self._uow:
            repository = ReferenceRepository(self._uow.session, self._definition.model)
            await self._ensure_unique(repository, values)
            entity = self._definition.model(**values, created_by=actor_user_id, updated_by=actor_user_id)
            repository.add(entity)
            await self._uow.flush()
            return self._response(entity)

    async def get(self, *, entity_id: uuid.UUID, include_deleted: bool = False) -> ReferenceResponse:
        async with self._uow:
            entity = await ReferenceRepository(self._uow.session, self._definition.model).get(
                entity_id, include_deleted=include_deleted
            )
            if entity is None:
                raise NotFoundError(f"The {self._definition.name} was not found.")
            return self._response(entity)

    async def list(
        self, *, query: ReferenceListQuery, page: PageSpec
    ) -> tuple[ReferenceListResponse, int]:
        async with self._uow:
            repository = ReferenceRepository(self._uow.session, self._definition.model)
            allowed = {
                "name": self._definition.model.name,
                "createdAt": self._definition.model.created_at,
                "updatedAt": self._definition.model.updated_at,
            }
            if hasattr(self._definition.model, "code"):
                allowed["code"] = self._definition.model.code
            items, total = await repository.list(query_model=query, page=page, allowed_sort_fields=allowed)
            return ReferenceListResponse(items=[self._response(item) for item in items]), total

    async def update(
        self, *, entity_id: uuid.UUID, payload: Any, actor_user_id: uuid.UUID | None
    ) -> ReferenceResponse:
        values = self._normalize(payload.model_dump(exclude_unset=True))
        if not values:
            raise ValidationError("At least one field must be provided.")
        async with self._uow:
            repository = ReferenceRepository(self._uow.session, self._definition.model)
            entity = await repository.get(entity_id, for_update=True)
            if entity is None:
                raise NotFoundError(f"The {self._definition.name} was not found.")
            await self._ensure_unique(repository, values, entity_id)
            for field, value in values.items():
                setattr(entity, field, value)
            entity.updated_by = actor_user_id
            await self._uow.flush()
            return self._response(entity)

    async def deactivate(
        self, *, entity_id: uuid.UUID, actor_user_id: uuid.UUID | None
    ) -> ReferenceMessageResponse:
        async with self._uow:
            entity = await ReferenceRepository(self._uow.session, self._definition.model).get(
                entity_id, for_update=True
            )
            if entity is None:
                raise NotFoundError(f"The {self._definition.name} was not found.")
            if hasattr(entity, "is_active"):
                entity.is_active = False
            entity.is_deleted = True
            entity.deleted_at = utc_now()
            entity.deleted_by = actor_user_id
            entity.updated_by = actor_user_id
        return ReferenceMessageResponse(message=f"The {self._definition.name} has been deactivated.")

    async def reactivate(
        self, *, entity_id: uuid.UUID, actor_user_id: uuid.UUID | None
    ) -> ReferenceResponse:
        async with self._uow:
            repository = ReferenceRepository(self._uow.session, self._definition.model)
            entity = await repository.get(entity_id, include_deleted=True, for_update=True)
            if entity is None:
                raise NotFoundError(f"The {self._definition.name} was not found.")
            values = {field: getattr(entity, field) for field in self._definition.duplicate_fields}
            await self._ensure_unique(repository, values, entity.id)
            entity.is_deleted = False
            entity.deleted_at = None
            entity.deleted_by = None
            if hasattr(entity, "is_active"):
                entity.is_active = True
            entity.updated_by = actor_user_id
            await self._uow.flush()
            return self._response(entity)

    async def _ensure_unique(
        self,
        repository: ReferenceRepository,
        values: dict[str, Any],
        exclude_id: uuid.UUID | None = None,
    ) -> None:
        for field in self._definition.duplicate_fields:
            value = values.get(field)
            if value is not None and await repository.duplicate_exists(field, value, exclude_id=exclude_id):
                raise ConflictError(
                    f"An active {self._definition.name} with the same {field.replace('_', ' ')} already exists.",
                    code=f"{self._definition.name.upper()}_ALREADY_EXISTS",
                )
        # Manufacturers have no database uniqueness on name, but duplicate
        # normalized display names are rejected at the application boundary.
        if self._definition.model is Manufacturers and values.get("name"):
            existing = await self._uow.session.scalar(
                select(Manufacturers.id).where(
                    Manufacturers.is_deleted.is_(False),
                    func.lower(Manufacturers.name)
                    == normalize_name(values["name"]),
                    Manufacturers.id != exclude_id if exclude_id else true(),
                ).limit(1)
            )
            if existing:
                raise ConflictError("An active manufacturer with the same name already exists.", code="MANUFACTURER_ALREADY_EXISTS")

    def _normalize(self, values: dict[str, Any]) -> dict[str, Any]:
        if "name" in values and values["name"] is not None:
            values["name"] = " ".join(values["name"].split())
        if self._definition.model is Brands:
            if "slug" in values and values["slug"]:
                values["slug"] = slugify(values["slug"])
            elif values.get("name"):
                values["slug"] = slugify(values["name"])
            if "slug" in values and not values["slug"]:
                raise ValidationError(
                    "A URL-safe brand slug could not be generated."
                )
        if self._definition.model is Salts and values.get("name"):
            values["normalized_name"] = normalize_name(values["name"])
        if "code" in values and values["code"]:
            values["code"] = values["code"].strip().upper()
        if "country_code" in values and values["country_code"]:
            values["country_code"] = values["country_code"].upper()
        return values

    def _response(self, entity: Any) -> ReferenceResponse:
        metadata: dict[str, Any] = {}
        metadata_fields = {
            "legal_name": "legalName",
            "license_number": "licenseNumber",
            "country_code": "countryCode",
            "route_of_administration": "routeOfAdministration",
            "dimension": "dimension",
            "conversion_to_base": "conversionToBase",
            "standard_code": "standardCode",
            "logo_file_id": "logoFileId",
            "owner_organization_id": "ownerOrganizationId",
            "organization_id": "organizationId",
            "metadata_json": "metadataJson",
        }
        for field, external_name in metadata_fields.items():
            if hasattr(entity, field):
                value = getattr(entity, field)
                if value is not None:
                    metadata[external_name] = value
        return ReferenceResponse(
            id=entity.id,
            resource_type=self._definition.name,
            name=entity.name,
            code=getattr(entity, "code", None),
            slug=getattr(entity, "slug", None),
            description=getattr(entity, "description", None),
            parent_id=getattr(entity, "parent_id", None),
            path=getattr(entity, "path", None),
            level=getattr(entity, "level", None),
            display_order=getattr(entity, "display_order", None),
            is_active=getattr(entity, "is_active", None),
            metadata=metadata,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            row_version=entity.row_version,
        )


class CategoryService:
    """Manage hierarchical categories while preserving path and level invariants."""

    def __init__(self, *, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    async def create(self, *, payload: Any, actor_user_id: uuid.UUID | None) -> ReferenceResponse:
        slug = slugify(payload.slug or payload.name)
        if not slug:
            raise ValidationError("A URL-safe category slug could not be generated.")
        async with self._uow:
            repository = ReferenceRepository(self._uow.session, Categories)
            if await repository.duplicate_exists("slug", slug):
                raise ConflictError("An active category with this slug already exists.", code="CATEGORY_ALREADY_EXISTS")
            parent = None
            if payload.parent_id:
                parent = await repository.get(payload.parent_id)
                if parent is None:
                    raise NotFoundError("The parent category was not found.")
                if not parent.is_active:
                    raise ConflictError("The parent category must be active.")
            path = f"{parent.path}/{slug}" if parent else slug
            level = parent.level + 1 if parent else 0
            entity = Categories(
                parent_id=payload.parent_id,
                name=payload.name,
                slug=slug,
                path=path,
                level=level,
                display_order=payload.display_order,
                is_active=payload.is_active,
                metadata_json=payload.metadata_json,
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            repository.add(entity)
            await self._uow.flush()
            return self._response(entity)

    async def get(self, *, entity_id: uuid.UUID, include_deleted: bool = False) -> ReferenceResponse:
        async with self._uow:
            entity = await ReferenceRepository(self._uow.session, Categories).get(entity_id, include_deleted=include_deleted)
            if entity is None:
                raise NotFoundError("The category was not found.")
            return self._response(entity)

    async def list(self, *, query: ReferenceListQuery, page: PageSpec) -> tuple[ReferenceListResponse, int]:
        async with self._uow:
            repository = ReferenceRepository(self._uow.session, Categories)
            items, total = await repository.list(
                query_model=query,
                page=page,
                allowed_sort_fields={
                    "name": Categories.name,
                    "displayOrder": Categories.display_order,
                    "createdAt": Categories.created_at,
                    "updatedAt": Categories.updated_at,
                },
            )
            return ReferenceListResponse(items=[self._response(item) for item in items]), total

    async def tree(self, *, include_inactive: bool = False) -> CategoryTreeResponse:
        async with self._uow:
            categories = await ReferenceRepository(self._uow.session, Categories).all_categories()
        nodes = {
            item.id: CategoryTreeNode(
                id=item.id,
                name=item.name,
                slug=item.slug,
                path=item.path,
                level=item.level,
                display_order=item.display_order,
                is_active=item.is_active,
            )
            for item in categories
            if include_inactive or item.is_active
        }
        roots: list[CategoryTreeNode] = []
        for item in categories:
            node = nodes.get(item.id)
            if node is None:
                continue
            parent = nodes.get(item.parent_id) if item.parent_id else None
            if parent:
                parent.children.append(node)
            else:
                roots.append(node)
        return CategoryTreeResponse(items=roots)

    async def update(self, *, entity_id: uuid.UUID, payload: Any, actor_user_id: uuid.UUID | None) -> ReferenceResponse:
        values = payload.model_dump(exclude_unset=True)
        if not values:
            raise ValidationError("At least one field must be provided.")
        async with self._uow:
            repository = ReferenceRepository(self._uow.session, Categories)
            category = await repository.get(entity_id, for_update=True)
            if category is None:
                raise NotFoundError("The category was not found.")
            old_path = category.path
            old_level = category.level
            new_slug = slugify(
                values.get("slug")
                or (values.get("name") if "name" in values else category.slug)
            )
            if not new_slug:
                raise ValidationError("A URL-safe category slug could not be generated.")
            if new_slug != category.slug and await repository.duplicate_exists(
                "slug", new_slug, exclude_id=category.id
            ):
                raise ConflictError("An active category with this slug already exists.", code="CATEGORY_ALREADY_EXISTS")
            parent_id = values.get("parent_id", category.parent_id)
            if parent_id == category.id:
                raise ValidationError("A category cannot be its own parent.")
            parent = await repository.get(parent_id, for_update=True) if parent_id else None
            if parent_id and parent is None:
                raise NotFoundError("The parent category was not found.")
            if parent and not parent.is_active:
                raise ConflictError("The parent category must be active.")
            if parent and (
                parent.path == old_path or parent.path.startswith(f"{old_path}/")
            ):
                raise ValidationError("A category cannot be moved below one of its descendants.")
            new_path = f"{parent.path}/{new_slug}" if parent else new_slug
            new_level = parent.level + 1 if parent else 0
            descendants = await repository.descendants(old_path, for_update=True)
            category.parent_id = parent_id
            category.slug = new_slug
            category.path = new_path
            category.level = new_level
            for field in ("name", "display_order", "is_active", "metadata_json"):
                if field in values:
                    setattr(category, field, values[field])
            level_delta = new_level - old_level
            for descendant in descendants:
                suffix = descendant.path[len(old_path):]
                descendant.path = f"{new_path}{suffix}"
                descendant.level += level_delta
                descendant.updated_by = actor_user_id
            category.updated_by = actor_user_id
            await self._uow.flush()
            return self._response(category)

    async def deactivate(self, *, entity_id: uuid.UUID, actor_user_id: uuid.UUID | None) -> ReferenceMessageResponse:
        async with self._uow:
            repository = ReferenceRepository(self._uow.session, Categories)
            category = await repository.get(entity_id, for_update=True)
            if category is None:
                raise NotFoundError("The category was not found.")
            descendants = await repository.descendants(category.path)
            if any(not item.is_deleted for item in descendants):
                raise ConflictError("A category with active descendants cannot be deleted.", code="CATEGORY_HAS_DESCENDANTS")
            category.is_active = False
            category.is_deleted = True
            category.deleted_at = utc_now()
            category.deleted_by = actor_user_id
            category.updated_by = actor_user_id
        return ReferenceMessageResponse(message="The category has been deactivated.")

    async def reactivate(self, *, entity_id: uuid.UUID, actor_user_id: uuid.UUID | None) -> ReferenceResponse:
        async with self._uow:
            repository = ReferenceRepository(self._uow.session, Categories)
            category = await repository.get(entity_id, include_deleted=True, for_update=True)
            if category is None:
                raise NotFoundError("The category was not found.")
            if await repository.duplicate_exists(
                "slug", category.slug, exclude_id=category.id
            ):
                raise ConflictError(
                    "The category slug is now in use.",
                    code="CATEGORY_ALREADY_EXISTS",
                )
            if category.parent_id:
                parent = await repository.get(category.parent_id)
                if parent is None or not parent.is_active:
                    raise ConflictError(
                        "The parent category must be active before this category is restored.",
                        code="CATEGORY_PARENT_INACTIVE",
                    )
            category.is_deleted = False
            category.deleted_at = None
            category.deleted_by = None
            category.is_active = True
            category.updated_by = actor_user_id
            await self._uow.flush()
            return self._response(category)

    @staticmethod
    def _response(entity: Categories) -> ReferenceResponse:
        return ReferenceResponse(
            id=entity.id,
            resource_type="category",
            name=entity.name,
            slug=entity.slug,
            parent_id=entity.parent_id,
            path=entity.path,
            level=entity.level,
            display_order=entity.display_order,
            is_active=entity.is_active,
            metadata={"metadataJson": entity.metadata_json},
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            row_version=entity.row_version,
        )
