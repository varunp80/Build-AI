"""Deterministic content and location hashing utilities."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def compute_content_hash(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


def canonicalize_location(location: dict[str, Any]) -> dict[str, Any]:
    """Strip None values and normalize key order for deterministic location hashing."""
    return {k: v for k, v in sorted(location.items()) if v is not None}


def compute_location_hash(location: dict[str, Any]) -> str:
    canon = canonicalize_location(location)
    encoded = json.dumps(canon, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
