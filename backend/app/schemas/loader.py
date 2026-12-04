"""Loader for the canonical BuildCycle Draft 2020-12 JSON Schema bundle."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.1"
SCHEMA_ID = "https://buildcycle.example/schema/v1.1/bundle.json"
_SCHEMA_PATH = Path(__file__).with_name("buildcycle.schema.json")


@lru_cache(maxsize=1)
def get_schema_bundle() -> dict[str, Any]:
    with _SCHEMA_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def get_schema_version() -> str:
    return SCHEMA_VERSION


def get_def_schema(schema_ref: str) -> dict[str, Any]:
    bundle = get_schema_bundle()
    defs = bundle.get("$defs", {})
    if schema_ref not in defs:
        raise KeyError(f"Unknown schema definition '{schema_ref}' in bundle v{SCHEMA_VERSION}")
    return {
        "$schema": bundle["$schema"],
        "$id": f"{bundle['$id']}#/$defs/{schema_ref}",
        "$defs": defs,
        "$ref": f"#/$defs/{schema_ref}",
    }
