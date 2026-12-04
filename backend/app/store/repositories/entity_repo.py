"""Append-only versioned Entity Repository."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import sqlite3
from typing import Any

from app.database.connection import transaction
from app.models.enums import DataOrigin, ErrorCode
from app.schemas.validator import validate_schema
from app.store.errors import BuildCycleError
from app.store.ids import mint_id

ENTITY_ID_FIELD: dict[str, str] = {
    "Project": "project_id",
    "Equipment": "equipment_id",
    "EquipmentSpecification": "specification_id",
    "AssetRecord": "asset_record_id",
    "EquipmentAvailability": "availability_id",
    "EquipmentCondition": "condition_id",
    "InspectionRecord": "inspection_record_id",
    "OwnershipRecord": "ownership_record_id",
    "TransferAuthorization": "authorization_id",
    "ProjectRequirement": "requirement_id",
    "Supplier": "supplier_id",
    "SupplierQuotation": "quotation_id",
    "DeliverySchedule": "delivery_schedule_id",
    "CostScheduleResult": "computation_id",
    "FinalRecommendation": "recommendation_id",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_verification_summary(record: dict[str, Any]) -> dict[str, list[str]]:
    """Walk a record and extract verified_fields and conflicting_fields."""
    verified: list[str] = []
    conflicting: list[str] = []

    def _walk(obj: Any, prefix: str) -> None:
        if isinstance(obj, dict):
            if "epistemic_status" in obj and "verification_status" in obj:
                vs = obj.get("verification_status")
                if vs == "VERIFIED":
                    verified.append(prefix)
                elif vs == "CONFLICTING":
                    conflicting.append(prefix)
                for alt in obj.get("alternates") or []:
                    if isinstance(alt, dict) and alt.get("verification_status") == "CONFLICTING":
                        if prefix not in conflicting:
                            conflicting.append(prefix)
                return
            for key, val in obj.items():
                if key == "alternates":
                    continue
                next_prefix = f"{prefix}.{key}" if prefix else key
                _walk(val, next_prefix)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                if isinstance(item, dict) and "attribute_key" in item and "attr" in item:
                    _walk(item["attr"], f"{prefix}.{item['attribute_key']}" if prefix else str(item["attribute_key"]))
                else:
                    _walk(item, f"{prefix}[{idx}]")

    _walk(record, "")

    # Check non-Attr verification fields on specific entities
    if isinstance(record, dict):
        if record.get("verification_status") == "VERIFIED" and "verification_status" not in verified:
            verified.append("verification_status")
        elif record.get("verification_status") == "CONFLICTING" and "verification_status" not in conflicting:
            conflicting.append("verification_status")
        ex = record.get("existence")
        if isinstance(ex, dict) and ex.get("status") == "VERIFIED":
            verified.append("existence.status")

    return {"verified_fields": verified, "conflicting_fields": conflicting}


def _collect_verified_attr_snapshots(obj: Any, path: str = "") -> dict[str, dict[str, Any]]:
    """Collect canonical snapshots of all VERIFIED Attr/AttrCore dicts keyed by logical path."""
    found: dict[str, dict[str, Any]] = {}
    if isinstance(obj, dict):
        if "epistemic_status" in obj and "verification_status" in obj:
            if obj.get("verification_status") == "VERIFIED":
                found[path or "/"] = {
                    "value": obj.get("value"),
                    "unit": obj.get("unit"),
                    "epistemic_status": obj.get("epistemic_status"),
                    "verification_status": obj.get("verification_status"),
                    "evidence_ids": list(obj.get("evidence_ids") or []),
                    "verification_event_id": obj.get("verification_event_id"),
                }
            for idx, alt in enumerate(obj.get("alternates") or []):
                found.update(_collect_verified_attr_snapshots(alt, f"{path}.alternates[{idx}]"))
            return found
        for key, val in obj.items():
            if key == "alternates":
                continue
            next_path = f"{path}.{key}" if path else key
            found.update(_collect_verified_attr_snapshots(val, next_path))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            if isinstance(item, dict) and "attribute_key" in item and "attr" in item:
                found.update(
                    _collect_verified_attr_snapshots(
                        item["attr"], f"{path}.{item['attribute_key']}" if path else str(item["attribute_key"])
                    )
                )
            else:
                found.update(_collect_verified_attr_snapshots(item, f"{path}[{idx}]"))
    return found


def _validate_verified_writes(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_id: str,
    record: dict[str, Any],
    prior_record: dict[str, Any] | None,
    caller: str,
) -> None:
    """Enforce that only verification.py (caller='verification_service') may write VERIFIED,
    and every VERIFIED field references a valid stored Human/T1 VerificationEvent."""
    new_verified = _collect_verified_attr_snapshots(record)
    prior_verified = _collect_verified_attr_snapshots(prior_record) if prior_record is not None else {}

    # Check non-Attr OwnershipRecord.verification_status == VERIFIED
    if entity_type == "OwnershipRecord" and record.get("verification_status") == "VERIFIED":
        prior_own_ver = prior_record.get("verification_status") if prior_record is not None else None
        if caller != "verification_service" and prior_own_ver != "VERIFIED":
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"Caller '{caller}' is not authorized to write VERIFIED status on OwnershipRecord; "
                "only verification.py may write VERIFIED",
                retryable=False,
                tool="store.save_entity",
                field_errors=[{"path": "verification_status", "problem": "UNAUTHORIZED_VERIFIED_WRITE", "received": caller}],
            )

    if caller != "verification_service":
        for path, snap in new_verified.items():
            if path not in prior_verified or prior_verified[path] != snap:
                raise BuildCycleError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Caller '{caller}' is not authorized to write VERIFIED status at '{path}'; "
                    "only verification.py may write VERIFIED",
                    retryable=False,
                    tool="store.save_entity",
                    field_errors=[{"path": path, "problem": "UNAUTHORIZED_VERIFIED_WRITE", "received": caller}],
                )

    # Validate every VERIFIED Attr against verification_events and evidence tables
    for path, snap in new_verified.items():
        ve_id = snap.get("verification_event_id")
        if not ve_id or not isinstance(ve_id, str):
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"VERIFIED field '{path}' requires a verification_event_id",
                retryable=False,
                tool="store.save_entity",
                field_errors=[{"path": f"{path}.verification_event_id", "problem": "MISSING_VERIFICATION_EVENT_ID"}],
            )
        ve_row = conn.execute(
            "SELECT body_json FROM verification_events WHERE verification_event_id = ?",
            (ve_id,),
        ).fetchone()
        if ve_row is None:
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"Referenced verification_event_id '{ve_id}' for '{path}' does not exist in database",
                retryable=False,
                tool="store.save_entity",
                field_errors=[{"path": f"{path}.verification_event_id", "problem": "VERIFICATION_EVENT_NOT_FOUND", "received": ve_id}],
            )
        ve = json.loads(ve_row["body_json"])
        actor = ve.get("actor") or {}
        if actor.get("kind") not in ("HUMAN", "T1_RECORD") or not str(actor.get("name") or "").strip():
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"VerificationEvent '{ve_id}' has invalid actor; must be HUMAN or T1_RECORD with non-empty name",
                retryable=False,
                tool="store.save_entity",
                field_errors=[{"path": f"{path}.verification_event_id", "problem": "INVALID_VERIFICATION_ACTOR"}],
            )
        if ve.get("entity_type") != entity_type or ve.get("entity_id") != entity_id:
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"VerificationEvent '{ve_id}' targets {ve.get('entity_type')} {ve.get('entity_id')}, "
                f"not {entity_type} {entity_id}",
                retryable=False,
                tool="store.save_entity",
                field_errors=[{"path": f"{path}.verification_event_id", "problem": "VERIFICATION_EVENT_ENTITY_MISMATCH"}],
            )
        if ve.get("verified_value") != snap.get("value"):
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"VerificationEvent '{ve_id}' verified_value does not match Attr value at '{path}'",
                retryable=False,
                tool="store.save_entity",
                field_errors=[{"path": path, "problem": "VERIFICATION_VALUE_MISMATCH"}],
            )
        basis_ids = ve.get("basis_evidence_ids") or []
        if not basis_ids:
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"VerificationEvent '{ve_id}' has no basis_evidence_ids",
                retryable=False,
                tool="store.save_entity",
            )
        tiers: list[str] = []
        for ev_id in basis_ids:
            ev_row = conn.execute("SELECT body_json FROM evidence WHERE evidence_id = ?", (ev_id,)).fetchone()
            if ev_row is None:
                raise BuildCycleError(
                    ErrorCode.EVIDENCE_UNRESOLVABLE,
                    f"VerificationEvent '{ve_id}' cites unresolvable evidence_id '{ev_id}'",
                    retryable=False,
                    tool="store.save_entity",
                )
            tiers.append(json.loads(ev_row["body_json"]).get("evidence_tier", ""))
        if actor.get("kind") == "T1_RECORD" and "T1" not in tiers:
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"VerificationEvent '{ve_id}' has actor.kind=T1_RECORD without qualifying stored T1 evidence",
                retryable=False,
                tool="store.save_entity",
            )


def save_entity(
    conn: sqlite3.Connection,
    entity_type: str,
    body: dict[str, Any],
    *,
    caller: str = "data_steward",
    validate: bool = True,
) -> dict[str, Any]:
    """Insert a new append-only version of an entity into `entities`.

    If the primary ID field is absent and `caller` is authorized, mints a canonical ID.
    Agents (`caller.startswith('agent:')`) cannot write directly to entity tables.
    Only `caller == 'verification_service'` (via verification.py) may write VERIFIED status.
    """
    if caller.startswith("agent:"):
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Agent caller '{caller}' cannot write directly to entity tables; use ProposedUpdate",
            retryable=False,
            tool="store.save_entity",
        )

    if entity_type not in ENTITY_ID_FIELD:
        raise BuildCycleError(
            ErrorCode.UNKNOWN_ENTITY,
            f"Unsupported entity_type '{entity_type}'",
            retryable=False,
            tool="store.save_entity",
        )

    id_field = ENTITY_ID_FIELD[entity_type]
    record = dict(body)
    now = _utc_now_iso()

    if not record.get(id_field):
        record[id_field] = mint_id(conn, entity_type, caller=caller)
    entity_id = record[id_field]

    record.setdefault("data_origin", DataOrigin.SYNTHETIC.value)
    record.setdefault("created_at", now)
    record.setdefault("updated_at", now)

    with transaction(conn, immediate=True):
        prior_record = get_entity_row(conn, entity_type, entity_id)
        row = conn.execute(
            "SELECT MAX(record_version) AS max_v FROM entities WHERE entity_type = ? AND entity_id = ?",
            (entity_type, entity_id),
        ).fetchone()
        current_v = int(row["max_v"]) if row and row["max_v"] is not None else 0
        next_v = current_v + 1

        if "record_version" in record and record["record_version"] != next_v and current_v > 0:
            # Allow callers passing explicit next_v, otherwise advance monotonically
            record["record_version"] = next_v
        else:
            record.setdefault("record_version", next_v)
            if current_v > 0:
                record["record_version"] = next_v
                record["supersedes_version"] = current_v
                record["updated_at"] = now

        _validate_verified_writes(conn, entity_type, entity_id, record, prior_record, caller)

        if validate:
            res = validate_schema(entity_type, record, run_invariants=True)
            if not res["valid"]:
                raise BuildCycleError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Schema validation failed for {entity_type} ({entity_id})",
                    retryable=False,
                    tool="store.save_entity",
                    field_errors=res["errors"] + [
                        {"path": "/", "problem": f"{v['rule_id']}: {v['detail']}"}
                        for v in res["invariant_violations"]
                    ],
                )

        conn.execute(
            """
            INSERT INTO entities (
              entity_type, entity_id, record_version, body_json, data_origin, created_at, supersedes_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entity_type,
                entity_id,
                int(record["record_version"]),
                json.dumps(record, sort_keys=True),
                record["data_origin"],
                now,
                record.get("supersedes_version"),
            ),
        )

    return record


def get_entity_row(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_id: str,
    version: int | None = None,
) -> dict[str, Any] | None:
    if version is not None:
        row = conn.execute(
            """
            SELECT entity_type, entity_id, record_version, body_json, data_origin, created_at, supersedes_version
            FROM entities
            WHERE entity_type = ? AND entity_id = ? AND record_version = ?
            """,
            (entity_type, entity_id, version),
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT entity_type, entity_id, record_version, body_json, data_origin, created_at, supersedes_version
            FROM entities_current
            WHERE entity_type = ? AND entity_id = ?
            """,
            (entity_type, entity_id),
        ).fetchone()
    if row is None:
        return None
    return json.loads(row["body_json"])
