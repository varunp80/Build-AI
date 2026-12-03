"""Persistent Handoff Service (`create_handoff`, Part 5 F5)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import sqlite3
from typing import Any

from app.database.connection import transaction
from app.models.enums import ErrorCode, HandoffStatus
from app.schemas.validator import validate_schema
from app.store.errors import BuildCycleError
from app.store.ids import mint_id


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _compute_dedupe_key(
    reason_code: str,
    blocking_gate: str,
    required_role: str,
    equipment_ids: list[str] | None,
) -> str:
    eq_part = ",".join(sorted(equipment_ids or []))
    return f"{reason_code}|{blocking_gate}|{required_role}|{eq_part}"


def create_handoff(
    conn: sqlite3.Connection,
    *,
    created_by: str = "orchestrator",
    reason_code: str,
    required_role: str,
    blocking_gate: str,
    question: str,
    option_ids: list[str] | None = None,
    equipment_ids: list[str] | None = None,
    evidence_ids: list[str] | None = None,
    requested_artifact: str | None = None,
    priority: str | None = None,
    due_by: str | None = None,
    caller: str = "orchestrator",
) -> dict[str, Any]:
    """Create or deduplicate a HandoffRequest in the persistent review queue.

    Only the orchestrator (or internal system conflict handler) may create operational handoffs.
    """
    if caller.startswith("agent:") or created_by not in ("orchestrator", "system"):
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Caller '{caller}' / created_by '{created_by}' is not allowed to create operational handoffs",
            retryable=False,
            tool="create_handoff",
        )

    dedupe_key = _compute_dedupe_key(reason_code, blocking_gate, required_role, equipment_ids)
    now = _utc_now_iso()

    with transaction(conn, immediate=True):
        existing = conn.execute(
            """
            SELECT handoff_id, status FROM handoffs
            WHERE dedupe_key = ? AND status IN ('OPEN', 'IN_PROGRESS')
            ORDER BY created_at ASC LIMIT 1
            """,
            (dedupe_key,),
        ).fetchone()
        if existing is not None:
            return {
                "handoff_id": existing["handoff_id"],
                "status": "OPEN",
                "deduplicated_of": existing["handoff_id"],
            }

        handoff_id = mint_id(conn, "HandoffRequest", caller="handoff_store")
        body: dict[str, Any] = {
            "handoff_id": handoff_id,
            "created_by": created_by,
            "created_at": now,
            "reason_code": reason_code,
            "required_role": required_role,
            "blocking_gate": blocking_gate,
            "option_ids": option_ids or [],
            "equipment_ids": equipment_ids or [],
            "question": question,
            "evidence_ids": evidence_ids or [],
            "status": HandoffStatus.OPEN.value,
        }
        if requested_artifact is not None:
            body["requested_artifact"] = requested_artifact
        if priority is not None:
            body["priority"] = priority
        if due_by is not None:
            body["due_by"] = due_by

        val = validate_schema("HandoffRequest", body, run_invariants=True)
        if not val["valid"]:
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"Invalid HandoffRequest: {val['errors']}",
                retryable=False,
                tool="create_handoff",
                field_errors=val["errors"],
            )

        conn.execute(
            """
            INSERT INTO handoffs (handoff_id, dedupe_key, status, body_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (handoff_id, dedupe_key, HandoffStatus.OPEN.value, json.dumps(body, sort_keys=True), now),
        )

    return {
        "handoff_id": handoff_id,
        "status": "OPEN",
        "deduplicated_of": None,
    }
