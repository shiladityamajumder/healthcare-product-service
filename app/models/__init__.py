"""Runtime ORM mappings mirrored from healthcare_db.

Importing this package registers every mapped table. Schema ownership and
migration execution remain exclusively with the separate healthcare_db project.
"""

from app.models import catalog as catalog
from app.models import organization as organization
from app.models import pricing as pricing
from app.models import warehouse as warehouse
from app.models.base import Base

__all__ = ["Base", "catalog", "organization", "pricing", "warehouse"]
