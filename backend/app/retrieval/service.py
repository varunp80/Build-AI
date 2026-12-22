"""Deterministic Retrieval Services: get_record, search_records, search_passages, read_document_region."""

from __future__ import annotations

import base64
import json
import re
import sqlite3
from typing import Any

from app.evidence.service import register_evidence
from app.models.enums import ErrorCode
from app.store.errors import BuildCycleError
from app.store.repositories.entity_repo import compute_verification_summary, get_entity_row

GET_RECORD_ENTITY_TYPES = {
    "Project",
    "Equipment",
    "EquipmentSpecification",
    "AssetRecord",
    "EquipmentAvailability",
    "EquipmentCondition",
    "InspectionRecord",
    "OwnershipRecord",
    "TransferAuthorization",
    "ProjectRequirement",
    "Supplier",
    "SupplierQuotation",
    "DeliverySchedule",
    "Evidence",
    "HandoffRequest",
    "CostScheduleResult",
    "AgentResult",
}

SEARCH_RECORDS_ENTITY_TYPES = {
    "Equipment",
    "AssetRecord",
    "InspectionRecord",
    "SupplierQuotation",
    "Supplier",
}

ALLOWED_FILTERS: dict[str, set[str]] = {
    "Equipment": {
        "equipment_class",
        "recorded_project_id",
        "excluded_project_ids",
        "equipment_id",
        "record_status",
        "identification_status",
        "existence_status",
    },
    "AssetRecord": {
        "recorded_project_id",
        "excluded_project_ids",
        "equipment_id",
        "record_type",
    },
    "InspectionRecord": {
        "equipment_id",
        "inspection_type",
    },
    "SupplierQuotation": {
        "project_id",
        "requirement_id",
        "supplier_id",
    },
    "Supplier": {
        "country",
    },
}


def get_record(
    conn: sqlite3.Connection,
    *,
    entity_type: str,
    entity_id: str,
    version: int | None = None,
) -> dict[str, Any]:
    """Retrieve one canonical record by type and ID (Part 5 F5 `get_record`)."""
    if entity_type not in GET_RECORD_ENTITY_TYPES:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Unsupported entity_type '{entity_type}' for get_record",
            retryable=False,
            tool="get_record",
            field_errors=[{"path": "entity_type", "problem": "INVALID_ENTITY_TYPE", "received": entity_type}],
        )

    record: dict[str, Any] | None = None
    rec_version = 1

    if entity_type == "Evidence":
        row = conn.execute("SELECT body_json FROM evidence WHERE evidence_id = ?", (entity_id,)).fetchone()
        if row is not None:
            record = json.loads(row["body_json"])
    elif entity_type == "HandoffRequest":
        row = conn.execute("SELECT body_json FROM handoffs WHERE handoff_id = ?", (entity_id,)).fetchone()
        if row is not None:
            record = json.loads(row["body_json"])
    elif entity_type == "CostScheduleResult":
        row = conn.execute("SELECT body_json FROM computations WHERE computation_id = ?", (entity_id,)).fetchone()
        if row is not None:
            record = json.loads(row["body_json"])
    elif entity_type == "AgentResult":
        row = conn.execute(
            "SELECT result_json FROM agent_runs WHERE run_id = ? OR task_id = ?",
            (entity_id, entity_id),
        ).fetchone()
        if row is not None and row["result_json"]:
            record = json.loads(row["result_json"])
    else:
        record = get_entity_row(conn, entity_type, entity_id, version=version)
        if record is not None:
            rec_version = int(record.get("record_version", 1))

    if record is None:
        raise BuildCycleError(
            ErrorCode.UNKNOWN_ENTITY,
            f"{entity_type} '{entity_id}' not found",
            retryable=False,
            tool="get_record",
        )

    return {
        "record_version": rec_version,
        "record": record,
        "verification_summary": compute_verification_summary(record),
    }


def _encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(f"offset:{offset}".encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        if not decoded.startswith("offset:"):
            raise ValueError("Invalid cursor prefix")
        offset = int(decoded.split(":", 1)[1])
        if offset < 0:
            raise ValueError("Negative cursor offset")
        return offset
    except Exception as exc:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Invalid pagination cursor: {exc}",
            retryable=False,
            tool="search_records",
            field_errors=[{"path": "cursor", "problem": "INVALID_CURSOR", "received": cursor}],
        ) from exc


def _matches_filters(record: dict[str, Any], filters: dict[str, Any]) -> bool:
    for key, expected in filters.items():
        if expected is None:
            continue
        if key == "excluded_project_ids":
            proj = record.get("recorded_project_id") or record.get("project_id")
            if proj in expected:
                return False
        else:
            if record.get(key) != expected:
                return False
    return True


def search_records(
    conn: sqlite3.Connection,
    *,
    entity_type: str,
    filters: dict[str, Any] | None = None,
    limit: int = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    """Deterministic record filtering and pagination (Part 5 F5 `search_records`)."""
    if entity_type not in SEARCH_RECORDS_ENTITY_TYPES:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Unsupported entity_type '{entity_type}' for search_records",
            retryable=False,
            tool="search_records",
            field_errors=[{"path": "entity_type", "problem": "INVALID_ENTITY_TYPE", "received": entity_type}],
        )

    if not isinstance(limit, int) or limit < 1 or limit > 100:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "limit must be an integer between 1 and 100",
            retryable=False,
            tool="search_records",
            field_errors=[{"path": "limit", "problem": "OUT_OF_RANGE", "received": limit}],
        )

    clean_filters = filters or {}
    allowed = ALLOWED_FILTERS.get(entity_type, set())
    unknown_keys = [k for k in clean_filters if k not in allowed]
    if unknown_keys:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Unsupported filter(s) for {entity_type}: {unknown_keys}",
            retryable=False,
            tool="search_records",
            field_errors=[{"path": f"filters.{k}", "problem": "UNSUPPORTED_FILTER"} for k in unknown_keys],
        )

    offset = _decode_cursor(cursor)

    rows = conn.execute(
        "SELECT body_json FROM entities_current WHERE entity_type = ? ORDER BY entity_id ASC",
        (entity_type,),
    ).fetchall()
    matched = [
        rec
        for row in rows
        if _matches_filters((rec := json.loads(row["body_json"])), clean_filters)
    ]

    total = len(matched)
    page_items = matched[offset : offset + limit]
    next_cursor = _encode_cursor(offset + limit) if (offset + limit) < total else None

    return {
        "records": page_items,
        "next_cursor": next_cursor,
        "total_estimate": total,
    }


def _build_fts_query(raw_query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9_.-]+", raw_query)
    if not tokens:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "Search query must contain at least one searchable term",
            retryable=False,
            tool="search_passages",
        )
    clauses: list[str] = []
    for t in tokens:
        clauses.append('"' + t.replace('"', '""') + '"')
        # Handle comma-formatted numbers like 3,150 when user searches 3150
        if re.fullmatch(r"\d{4,}", t):
            grouped = f"{int(t):,}".replace(",", " ")
            clauses.append(f'"{grouped}"')
    return " OR ".join(clauses) if len(clauses) > 1 else clauses[0]


def search_passages(
    conn: sqlite3.Connection,
    *,
    document_ids: list[str],
    query: str,
    limit: int = 8,
) -> dict[str, Any]:
    """Full-text search across stored passages within `document_ids`; registers Evidence idempotently."""
    if not document_ids:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "document_ids must contain at least one DocumentId",
            retryable=False,
            tool="search_passages",
        )
    if not isinstance(query, str) or len(query.strip()) < 2:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "query must be at least 2 characters",
            retryable=False,
            tool="search_passages",
        )
    if not isinstance(limit, int) or limit < 1 or limit > 20:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "limit must be between 1 and 20",
            retryable=False,
            tool="search_passages",
        )

    # Validate all requested document_ids exist
    placeholders = ",".join("?" for _ in document_ids)
    found_docs = {
        r["document_id"]
        for r in conn.execute(
            f"SELECT document_id FROM documents WHERE document_id IN ({placeholders})",
            tuple(document_ids),
        ).fetchall()
    }
    missing_docs = [d for d in document_ids if d not in found_docs]
    if missing_docs:
        raise BuildCycleError(
            ErrorCode.UNKNOWN_ENTITY,
            f"Unknown document_id(s): {missing_docs}",
            retryable=False,
            tool="search_passages",
        )

    from app.database.connection import _is_pg_adapter

    if _is_pg_adapter(conn):
        like_pattern = f"%{query.strip()}%"
        rows = conn.execute(
            f"""
            SELECT p.document_id, p.document_version, p.location_json,
                   ts_rank(to_tsvector('english', p.text), plainto_tsquery('english', ?)) AS rank
            FROM passages p
            JOIN documents d ON d.document_id = p.document_id AND d.document_version = p.document_version
            WHERE p.document_id IN ({placeholders})
              AND (
                to_tsvector('english', p.text) @@ plainto_tsquery('english', ?)
                OR p.text ILIKE ?
              )
            ORDER BY rank DESC, p.passage_id ASC
            LIMIT ?
            """,
            (query, *document_ids, query, like_pattern, limit),
        ).fetchall()
    else:
        fts_expr = _build_fts_query(query)
        rows = conn.execute(
            f"""
            SELECT p.document_id, p.document_version, p.location_json, bm25(passages_fts) AS rank
            FROM passages_fts
            JOIN passages p ON p.passage_id = passages_fts.rowid
            JOIN documents d ON d.document_id = p.document_id AND d.document_version = p.document_version
            WHERE passages_fts MATCH ?
              AND p.document_id IN ({placeholders})
            ORDER BY rank ASC, p.passage_id ASC
            LIMIT ?
            """,
            (fts_expr, *document_ids, limit),
        ).fetchall()

    passages: list[dict[str, Any]] = []
    for row in rows:
        loc = json.loads(row["location_json"])
        ev = register_evidence(
            conn,
            document_id=row["document_id"],
            document_version=row["document_version"],
            location=loc,
        )
        passages.append(ev)

    return {"passages": passages}


def read_document_region(
    conn: sqlite3.Connection,
    *,
    document_id: str,
    location: dict[str, Any],
    document_version: str | None = None,
) -> dict[str, Any]:
    """Read an exact location from a stored document and return a registered Evidence object."""
    ev = register_evidence(
        conn,
        document_id=document_id,
        document_version=document_version,
        location=location,
    )
    return {"evidence": ev}
