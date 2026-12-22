"""Canonical Data Steward ID Generation Service (`store/ids.py`).

This is the ONLY service permitted to mint canonical BuildCycle IDs.
Agents and LLMs must never mint IDs.
"""

from __future__ import annotations

import re
import sqlite3

from app.database.connection import transaction
from app.models.enums import ErrorCode
from app.store.errors import BuildCycleError

ENTITY_PREFIXES: dict[str, str] = {
    "Project": "PRJ",
    "Equipment": "EQ",
    "Supplier": "SUP",
    "Document": "DOC",
    "Evidence": "EV",
    "AssetRecord": "AR",
    "EquipmentSpecification": "SPEC",
    "EquipmentAvailability": "AVAIL",
    "InspectionRecord": "INSP",
    "EquipmentCondition": "COND",
    "OwnershipRecord": "OWN",
    "TransferAuthorization": "AUTH",
    "ProjectRequirement": "REQ",
    "RequirementItem": "REQI",
    "SupplierQuotation": "QUO",
    "DeliverySchedule": "DELIV",
    "VerificationEvent": "VE",
    "ProposedUpdate": "UPD",
    "HandoffRequest": "HO",
    "CostScheduleResult": "CS",
    "FinalRecommendation": "REC",
    "AgentRun": "RUN",
    "OrchestrationRun": "ORCH",
}

_ID_PATTERNS: dict[str, re.Pattern[str]] = {
    "Project": re.compile(r"^(?:PRJ-[A-Z0-9-]{3,40}|prj-[a-z0-9-]{3,40})$"),
    "Equipment": re.compile(r"^EQ-[A-Z0-9-]{3,40}$"),
    "Supplier": re.compile(r"^SUP-[A-Z0-9-]{3,40}$"),
    "Document": re.compile(r"^DOC-[A-Z0-9-]{3,60}$"),
    "Evidence": re.compile(r"^EV-[A-Z0-9-]{3,60}$"),
}
_DEFAULT_RECORD_ID_PATTERN = re.compile(r"^[A-Z]{2,6}-[A-Z0-9-]{3,60}$")


def validate_id_format(entity_type: str, entity_id: str) -> bool:
    if entity_type not in ENTITY_PREFIXES:
        return False
    pattern = _ID_PATTERNS.get(entity_type, _DEFAULT_RECORD_ID_PATTERN)
    return bool(pattern.match(entity_id))


def mint_id(
    conn: sqlite3.Connection,
    entity_type: str,
    *,
    caller: str = "data_steward",
    scope_tag: str | None = None,
) -> str:
    """Transactionally mint a unique canonical ID for `entity_type`.

    Raises BuildCycleError(VALIDATION_ERROR) if an agent caller attempts to mint an ID
    or if `entity_type` is unknown.
    """
    if caller.startswith("agent:"):
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Caller '{caller}' is not permitted to mint canonical IDs",
            retryable=False,
            tool="store.ids.mint_id",
            field_errors=[{"path": "caller", "problem": "AGENTS_CANNOT_MINT_IDS", "received": caller}],
        )

    if entity_type not in ENTITY_PREFIXES:
        raise BuildCycleError(
            ErrorCode.UNKNOWN_ENTITY,
            f"Unknown entity_type '{entity_type}' for ID minting",
            retryable=False,
            tool="store.ids.mint_id",
            field_errors=[{"path": "entity_type", "problem": "UNKNOWN_ENTITY_TYPE", "received": entity_type}],
        )

    prefix = ENTITY_PREFIXES[entity_type]
    seq_key = f"{prefix}:{scope_tag.upper()}" if scope_tag else prefix

    with transaction(conn, immediate=True):
        row = conn.execute(
            "SELECT next_seq FROM id_sequences WHERE prefix = ?",
            (seq_key,),
        ).fetchone()
        if row is None:
            seq = 1
            conn.execute(
                "INSERT INTO id_sequences (prefix, next_seq) VALUES (?, ?)",
                (seq_key, 2),
            )
        else:
            seq = int(row["next_seq"])
            conn.execute(
                "UPDATE id_sequences SET next_seq = ? WHERE prefix = ?",
                (seq + 1, seq_key),
            )

    if scope_tag:
        clean_tag = re.sub(r"[^A-Z0-9-]", "", scope_tag.upper())[:12]
        candidate = f"{prefix}-{clean_tag}-{seq:04d}" if clean_tag else f"{prefix}-{seq:06d}"
    else:
        candidate = f"{prefix}-{seq:06d}"

    if not validate_id_format(entity_type, candidate):
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Minted ID '{candidate}' failed canonical pattern check for {entity_type}",
            retryable=False,
            tool="store.ids.mint_id",
        )
    return candidate
