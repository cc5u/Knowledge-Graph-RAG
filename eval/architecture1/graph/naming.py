from __future__ import annotations

import hashlib
import re


def normalize_entity_name(value: str) -> str:
    """Create a stable comparison form without guessing semantic aliases."""

    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def entity_id(name: str) -> str:
    normalized = normalize_entity_name(name)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    return f"entity_{digest}"
