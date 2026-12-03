"""Controlled ProposedUpdate Engine (`propose_update`, Part 4 & Part 5 F5).

The store — never the caller — determines disposition:
1. Empty field -> ACCEPTED_UNVERIFIED
2. Higher-tier evidence over UNVERIFIED -> REPLACED_LOWER_TIER (previous saved in alternates)
3. Target field VERIFIED -> never overwritten; recorded as CONFLICTING alternate + handoff -> CONFLICT_RECORDED
4. Stale proposal (existing_value mismatch) -> REJECTED (STALE_BASE)
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import sqlite3
from typing import Any

from app.database.connection import transaction
from app.handoffs.service import create_handoff
from app.models.enums import ErrorCode, ProposedUpdateDisposition, VerificationStatus
from app.schemas.validator import validate_schema
from app.store.errors import BuildCycleError
from app.store.ids import mint_id
from app.store.repositories.entity_repo import get_entity_row, save_entity

_TIER_RANK: dict[str, int] = {"T1": 4, "T2": 3, "T3": 2, "T4": 1}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _max_tier_rank(conn: sqlite3.Connection, evidence_ids: list[str]) -> int:
    if not evidence_ids:
        return 0
    placeholders = ",".join("?" for _ in evidence_ids)
    rows = conn.execute(
        f"SELECT body_json FROM evidence WHERE evidence_id IN ({placeholders})",
        tuple(evidence_ids),
    ).fetchall()
    ranks = [_TIER_RANK.get(json.loads(r["body_json"]).get("evidence_tier", "T4"), 0) for r in rows]
    return max(ranks) if ranks else 0


def _get_attr_field(record: dict[str, Any], field_path: str) -> Any:
    """Resolve top-level Attr field or `attributes.<attribute_key>` on EquipmentSpecification."""
    if field_path.startswith("attributes.") and isinstance(record.get("attributes"), list):
        attr_key = field_path.split(".", 1)[1]
        for item in record["attributes"]:
            if item.get("attribute_key") == attr_key:
                return item.get("attr")
        return None
    return record.get(field_path)


def _set_attr_field(record: dict[str, Any], field_path: str, new_attr: dict[str, Any]) -> None:
    if field_path.startswith("attributes.") and isinstance(record.get("attributes"), list):
        attr_key = field_path.split(".", 1)[1]
        for item in record["attributes"]:
            if item.get("attribute_key") == attr_key:
                item["attr"] = new_attr
                return
        record["attributes"].append({"attribute_key": attr_key, "attr": new_attr})
        return
    record[field_path] = new_attr


def _strip_alternates(attr_dict: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in attr_dict.items() if k != "alternates"}


def _build_attr_core(proposal: dict[str, Any], verification_status: str) -> dict[str, Any]:
    now = _utc_now_iso()
    core: dict[str, Any] = {
        "value": proposal["proposed_value"],
        "epistemic_status": proposal["epistemic_status"],
        "verification_status": verification_status,
        "evidence_ids": list(proposal.get("evidence_ids") or []),
        "recorded_at": now,
        "recorded_by": proposal.get("proposed_by_task_id"),
    }
    if proposal.get("unit") is not None:
        core["unit"] = proposal["unit"]
    if proposal["epistemic_status"] == "INFERRED":
        core["premises"] = proposal.get("premises") or [proposal["justification"]]
    elif proposal["epistemic_status"] == "ESTIMATED":
        core["method"] = proposal.get("method") or proposal["justification"]
    elif proposal["epistemic_status"] == "ASSUMED":
        core["confirmation_needed"] = proposal.get("confirmation_needed", True)
    return core


def _record_proposal_audit(
    conn: sqlite3.Connection,
    proposal: dict[str, Any],
    disposition: str,
    decided_at: str,
) -> None:
    stored = dict(proposal)
    stored["disposition"] = disposition
    conn.execute(
        """
        INSERT OR REPLACE INTO proposed_updates (
          update_id, entity_type, entity_id, field, body_json, disposition, decided_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            stored["update_id"],
            stored["entity_type"],
            stored["entity_id"],
            stored["field"],
            json.dumps(stored, sort_keys=True),
            disposition,
            decided_at,
        ),
    )


def propose_update(
    conn: sqlite3.Connection,
    updates: list[dict[str, Any]],
    *,
    caller: str = "orchestrator",
) -> dict[str, Any]:
    """Apply controlled store disposition rules to a batch of ProposedUpdate objects."""
    if caller.startswith("agent:"):
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Agent caller '{caller}' is not permitted to invoke propose_update",
            retryable=False,
            tool="propose_update",
        )

    if not updates or len(updates) > 50:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "updates must contain between 1 and 50 items",
            retryable=False,
            tool="propose_update",
        )

    results: list[dict[str, Any]] = []
    now = _utc_now_iso()

    with transaction(conn, immediate=True):
        for raw_upd in updates:
            upd = dict(raw_upd)
            if not upd.get("update_id"):
                upd["update_id"] = mint_id(conn, "ProposedUpdate", caller=caller)
            update_id = upd["update_id"]

            val = validate_schema("ProposedUpdate", upd, run_invariants=True)
            if not val["valid"]:
                raise BuildCycleError(
                    ErrorCode.VALIDATION_ERROR,
                    f"ProposedUpdate '{update_id}' failed schema validation: {val['errors']}",
                    retryable=False,
                    tool="propose_update",
                    field_errors=val["errors"],
                )

            entity_type = upd["entity_type"]
            entity_id = upd["entity_id"]
            field = upd["field"]
            ev_ids = upd.get("evidence_ids") or []

            # Verify every evidence_id resolves in store
            missing_ev = [
                eid
                for eid in ev_ids
                if conn.execute("SELECT 1 FROM evidence WHERE evidence_id = ?", (eid,)).fetchone() is None
            ]
            if missing_ev:
                _record_proposal_audit(conn, upd, ProposedUpdateDisposition.REJECTED.value, now)
                results.append({
                    "update_id": update_id,
                    "disposition": ProposedUpdateDisposition.REJECTED.value,
                    "reason": f"EVIDENCE_UNRESOLVABLE: {missing_ev}",
                    "record_version_after": None,
                    "conflict_handoff_id": None,
                })
                continue

            current_record = get_entity_row(conn, entity_type, entity_id)
            if current_record is None:
                _record_proposal_audit(conn, upd, ProposedUpdateDisposition.REJECTED.value, now)
                results.append({
                    "update_id": update_id,
                    "disposition": ProposedUpdateDisposition.REJECTED.value,
                    "reason": f"UNKNOWN_ENTITY: {entity_type} {entity_id}",
                    "record_version_after": None,
                    "conflict_handoff_id": None,
                })
                continue

            current_attr = _get_attr_field(current_record, field)
            current_val = current_attr.get("value") if isinstance(current_attr, dict) else current_attr
            current_ver_status = (
                current_attr.get("verification_status")
                if isinstance(current_attr, dict)
                else None
            )

            # Check stale base
            if "existing_value" in raw_upd:
                expected_val = raw_upd["existing_value"]
                if expected_val != current_val:
                    _record_proposal_audit(conn, upd, ProposedUpdateDisposition.REJECTED.value, now)
                    results.append({
                        "update_id": update_id,
                        "disposition": ProposedUpdateDisposition.REJECTED.value,
                        "reason": "STALE_BASE",
                        "record_version_after": int(current_record["record_version"]),
                        "conflict_handoff_id": None,
                    })
                    continue

            if "existing_verification_status" in raw_upd and raw_upd["existing_verification_status"] is not None:
                if raw_upd["existing_verification_status"] != current_ver_status:
                    _record_proposal_audit(conn, upd, ProposedUpdateDisposition.REJECTED.value, now)
                    results.append({
                        "update_id": update_id,
                        "disposition": ProposedUpdateDisposition.REJECTED.value,
                        "reason": "STALE_BASE",
                        "record_version_after": int(current_record["record_version"]),
                        "conflict_handoff_id": None,
                    })
                    continue

            # Rule 4/5/6: Target field is VERIFIED -> CONFLICT_RECORDED, never overwrite
            if current_ver_status == VerificationStatus.VERIFIED.value:
                conflict_core = _build_attr_core(upd, VerificationStatus.CONFLICTING.value)
                updated_attr = dict(current_attr)
                alternates = list(updated_attr.get("alternates") or [])
                alternates.append(conflict_core)
                updated_attr["alternates"] = alternates

                new_record = dict(current_record)
                _set_attr_field(new_record, field, updated_attr)
                saved = save_entity(conn, entity_type, new_record, caller=caller, validate=True)

                combined_ev = list(dict.fromkeys((current_attr.get("evidence_ids") or []) + ev_ids))
                eq_ids = [entity_id] if entity_type == "Equipment" else (
                    [current_record["equipment_id"]] if current_record.get("equipment_id") else []
                )
                ho = create_handoff(
                    conn,
                    created_by="system",
                    reason_code="UNRESOLVED_CONTRADICTION",
                    required_role="DATA_STEWARD",
                    blocking_gate="NONE",
                    equipment_ids=eq_ids,
                    evidence_ids=combined_ev,
                    question=(
                        f"Proposed update '{update_id}' for {entity_type} {entity_id}.{field} "
                        f"({upd['proposed_value']}) conflicts with VERIFIED value ({current_val}). "
                        f"Verify which value is authoritative."
                    ),
                    caller="system",
                )
                _record_proposal_audit(conn, upd, ProposedUpdateDisposition.CONFLICT_RECORDED.value, now)
                results.append({
                    "update_id": update_id,
                    "disposition": ProposedUpdateDisposition.CONFLICT_RECORDED.value,
                    "reason": "TARGET_FIELD_VERIFIED_CONFLICT_RECORDED",
                    "record_version_after": int(saved["record_version"]),
                    "conflict_handoff_id": ho["handoff_id"],
                })
                continue

            # Rule 1: Empty field -> ACCEPTED_UNVERIFIED
            if current_attr is None or current_val is None:
                new_attr = _build_attr_core(upd, VerificationStatus.UNVERIFIED.value)
                new_attr["alternates"] = []
                new_record = dict(current_record)
                _set_attr_field(new_record, field, new_attr)
                saved = save_entity(conn, entity_type, new_record, caller=caller, validate=True)
                _record_proposal_audit(conn, upd, ProposedUpdateDisposition.ACCEPTED_UNVERIFIED.value, now)
                results.append({
                    "update_id": update_id,
                    "disposition": ProposedUpdateDisposition.ACCEPTED_UNVERIFIED.value,
                    "reason": "ACCEPTED_INTO_EMPTY_FIELD",
                    "record_version_after": int(saved["record_version"]),
                    "conflict_handoff_id": None,
                })
                continue

            # Rule 2/3: Non-empty UNVERIFIED (or CONFLICTING) field -> compare evidence tiers
            existing_rank = _max_tier_rank(conn, current_attr.get("evidence_ids") or [])
            proposed_rank = _max_tier_rank(conn, ev_ids)

            if proposed_rank > existing_rank:
                new_attr = _build_attr_core(upd, VerificationStatus.UNVERIFIED.value)
                prior_alternates = list(current_attr.get("alternates") or [])
                prior_alternates.append(_strip_alternates(current_attr))
                new_attr["alternates"] = prior_alternates

                new_record = dict(current_record)
                _set_attr_field(new_record, field, new_attr)
                saved = save_entity(conn, entity_type, new_record, caller=caller, validate=True)
                _record_proposal_audit(conn, upd, ProposedUpdateDisposition.REPLACED_LOWER_TIER.value, now)
                results.append({
                    "update_id": update_id,
                    "disposition": ProposedUpdateDisposition.REPLACED_LOWER_TIER.value,
                    "reason": "HIGHER_TIER_EVIDENCE_REPLACED_UNVERIFIED",
                    "record_version_after": int(saved["record_version"]),
                    "conflict_handoff_id": None,
                })
            else:
                _record_proposal_audit(conn, upd, ProposedUpdateDisposition.REJECTED.value, now)
                results.append({
                    "update_id": update_id,
                    "disposition": ProposedUpdateDisposition.REJECTED.value,
                    "reason": "NOT_HIGHER_TIER_THAN_EXISTING",
                    "record_version_after": int(current_record["record_version"]),
                    "conflict_handoff_id": None,
                })

    return {"results": results}
