"""Human & T1 Verification Service (`verification.py`).

This is the ONLY module allowed to write a VERIFIED status or create a VerificationEvent.
Agents and LLMs are strictly prohibited from calling this service.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import sqlite3
from typing import Any

from app.database.connection import transaction
from app.models.enums import EpistemicStatus, ErrorCode, VerificationActorKind, VerificationStatus
from app.schemas.validator import validate_schema
from app.store.errors import BuildCycleError
from app.store.ids import mint_id
from app.store.repositories.entity_repo import get_entity_row, save_entity
from app.updates.service import _get_attr_field, _set_attr_field


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def record_verification(
    conn: sqlite3.Connection,
    *,
    entity_type: str,
    entity_id: str,
    field: str,
    verified_value: Any,
    actor: dict[str, Any],
    basis_evidence_ids: list[str],
    unit: str | None = None,
    note: str | None = None,
    occurred_at: str | None = None,
    caller: str = "human_reviewer",
) -> dict[str, Any]:
    """Persist a VerificationEvent and mark the target entity field VERIFIED."""
    if caller.startswith("agent:"):
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Agent caller '{caller}' cannot verify claims or create VerificationEvents",
            retryable=False,
            tool="verification.record_verification",
        )

    if not isinstance(actor, dict) or actor.get("kind") not in (
        VerificationActorKind.HUMAN.value,
        VerificationActorKind.T1_RECORD.value,
    ):
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "VerificationEvent actor.kind must be 'HUMAN' or 'T1_RECORD'; agents are never valid actors",
            retryable=False,
            tool="verification.record_verification",
            field_errors=[{"path": "actor.kind", "problem": "INVALID_VERIFICATION_ACTOR"}],
        )

    if not actor.get("name") or not str(actor["name"]).strip():
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "VerificationEvent actor.name must be non-empty",
            retryable=False,
            tool="verification.record_verification",
            field_errors=[{"path": "actor.name", "problem": "MISSING_ACTOR_NAME"}],
        )

    if not basis_evidence_ids:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "basis_evidence_ids must contain at least one EvidenceId",
            retryable=False,
            tool="verification.record_verification",
        )

    # Verify every evidence_id resolves in store, and enforce T1 rule when actor.kind == T1_RECORD
    ev_tiers: list[str] = []
    for ev_id in basis_evidence_ids:
        row = conn.execute("SELECT body_json FROM evidence WHERE evidence_id = ?", (ev_id,)).fetchone()
        if row is None:
            raise BuildCycleError(
                ErrorCode.EVIDENCE_UNRESOLVABLE,
                f"basis_evidence_id '{ev_id}' does not resolve in store",
                retryable=False,
                tool="verification.record_verification",
            )
        ev_tiers.append(json.loads(row["body_json"])["evidence_tier"])

    if actor["kind"] == VerificationActorKind.T1_RECORD.value and "T1" not in ev_tiers:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "actor.kind='T1_RECORD' requires at least one qualifying stored T1 evidence record",
            retryable=False,
            tool="verification.record_verification",
            field_errors=[{"path": "basis_evidence_ids", "problem": "NO_QUALIFYING_T1_EVIDENCE"}],
        )

    ts = occurred_at or _utc_now_iso()

    with transaction(conn, immediate=True):
        current_record = get_entity_row(conn, entity_type, entity_id)
        if current_record is None:
            raise BuildCycleError(
                ErrorCode.UNKNOWN_ENTITY,
                f"{entity_type} '{entity_id}' not found",
                retryable=False,
                tool="verification.record_verification",
            )

        ve_id = mint_id(conn, "VerificationEvent", caller="verification_service")
        ve_body: dict[str, Any] = {
            "verification_event_id": ve_id,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "field": field,
            "verified_value": verified_value,
            "unit": unit,
            "actor": actor,
            "occurred_at": ts,
            "basis_evidence_ids": list(basis_evidence_ids),
            "note": note,
        }
        val = validate_schema("VerificationEvent", ve_body, run_invariants=True)
        if not val["valid"]:
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"VerificationEvent failed schema validation: {val['errors']}",
                retryable=False,
                tool="verification.record_verification",
                field_errors=val["errors"],
            )

        conn.execute(
            """
            INSERT INTO verification_events (
              verification_event_id, entity_type, entity_id, field, body_json, occurred_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (ve_id, entity_type, entity_id, field, json.dumps(ve_body, sort_keys=True), ts),
        )

        # Apply VERIFIED update to target entity field
        updated = dict(current_record)
        if entity_type == "EquipmentAvailability" and field == "existence.status":
            ex = dict(updated.get("existence") or {})
            ex["status"] = verified_value
            ex["verified_by"] = actor["name"]
            ex["verified_at"] = ts
            ex["evidence_ids"] = list(dict.fromkeys((ex.get("evidence_ids") or []) + basis_evidence_ids))
            updated["existence"] = ex
        elif entity_type == "OwnershipRecord" and field == "verification_status":
            updated["verification_status"] = VerificationStatus.VERIFIED.value
        else:
            existing_attr = _get_attr_field(updated, field)
            alternates = []
            if isinstance(existing_attr, dict):
                alternates = list(existing_attr.get("alternates") or [])
                if existing_attr.get("value") is not None and existing_attr.get("value") != verified_value:
                    prior = {k: v for k, v in existing_attr.items() if k != "alternates"}
                    prior["verification_status"] = VerificationStatus.SUPERSEDED.value
                    alternates.append(prior)

            ep_status = (
                EpistemicStatus.OBSERVED.value
                if "T1" in ev_tiers
                else EpistemicStatus.EXTRACTED.value
            )
            verified_attr: dict[str, Any] = {
                "value": verified_value,
                "unit": unit,
                "epistemic_status": ep_status,
                "verification_status": VerificationStatus.VERIFIED.value,
                "evidence_ids": list(basis_evidence_ids),
                "recorded_at": ts,
                "recorded_by": actor["name"],
                "verification_event_id": ve_id,
                "alternates": alternates,
            }
            _set_attr_field(updated, field, verified_attr)

        saved_entity = save_entity(conn, entity_type, updated, caller="verification_service", validate=True)

    return {
        "verification_event": ve_body,
        "entity_version": int(saved_entity["record_version"]),
    }


def get_verification_event(conn: sqlite3.Connection, verification_event_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT body_json FROM verification_events WHERE verification_event_id = ?",
        (verification_event_id,),
    ).fetchone()
    return json.loads(row["body_json"]) if row is not None else None
