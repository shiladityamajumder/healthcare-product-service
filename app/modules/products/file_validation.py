"""Optional boundary for validating file-service metadata references."""

from __future__ import annotations

import uuid
from typing import Protocol


class FileMetadataValidator(Protocol):
    async def validate_available(self, file_object_ids: set[uuid.UUID]) -> None: ...


class DeferredFileMetadataValidator:
    """Trust foreign-key validity until a file-service client is standardized."""

    async def validate_available(self, file_object_ids: set[uuid.UUID]) -> None:
        # Availability validation belongs behind this interface; no network
        # dependency is introduced until a platform client contract exists.
        _ = file_object_ids
