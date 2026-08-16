"""Text normalization helpers used by catalogue rules."""
from __future__ import annotations

import re
import unicodedata


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"-+", "-", re.sub(r"[^a-zA-Z0-9]+", "-", normalized).strip("-")).lower()


def normalize_name(value: str) -> str:
    return " ".join(value.casefold().split())
