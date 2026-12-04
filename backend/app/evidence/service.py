"""Evidence registration, provenance tracking, and deterministic validation (`validate_evidence`)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re
import sqlite3
from typing import Any

from app.database.connection import transaction
from app.models.enums import EpistemicStatus, ErrorCode, EvidenceTier, VerificationStatus
from app.schemas.validator import validate_schema
from app.store.errors import BuildCycleError
from app.store.hashing import canonicalize_location, compute_location_hash
from app.store.ids import mint_id

# Vetted unit conversion table -> (canonical_base_unit, multiplier)
_UNIT_CONVERSIONS: dict[str, tuple[str, float]] = {
    "v": ("V", 1.0),
    "kv": ("V", 1000.0),
    "a": ("A", 1.0),
    "ka": ("A", 1000.0),
    "va": ("VA", 1.0),
    "kva": ("VA", 1000.0),
    "mva": ("VA", 1_000_000.0),
    "w": ("W", 1.0),
    "kw": ("W", 1000.0),
    "mw": ("W", 1_000_000.0),
    "hz": ("Hz", 1.0),
    "khz": ("Hz", 1000.0),
    "s": ("s", 1.0),
    "sec": ("s", 1.0),
    "ms": ("s", 0.001),
    "mm": ("m", 0.001),
    "cm": ("m", 0.01),
    "m": ("m", 1.0),
    "km": ("m", 1000.0),
    "kg": ("kg", 1.0),
    "t": ("kg", 1000.0),
    "tonne": ("kg", 1000.0),
    "tonnes": ("kg", 1000.0),
    "days": ("days", 1.0),
    "day": ("days", 1.0),
    "weeks": ("days", 7.0),
    "week": ("days", 7.0),
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_timestamp(ts_or_date: str | None) -> str | None:
    if not ts_or_date:
        return None
    s = str(ts_or_date).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return f"{s}T00:00:00Z"
    return s


def register_evidence(
    conn: sqlite3.Connection,
    *,
    document_id: str,
    location: dict[str, Any],
    document_version: str | None = None,
    epistemic_status: str | None = None,
    supports: list[dict[str, str]] | None = None,
    supersedes_evidence_id: str | None = None,
    supplied_passage_text: str | None = None,
    supplied_tier: str | None = None,
) -> dict[str, Any]:
    """Idempotently register an Evidence object from a stored passage.

    Callers cannot supply quotation text or override evidence tiers.
    """
    if supplied_passage_text is not None:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "Callers cannot supply arbitrary quotation text; passage text is retrieved from stored passages",
            retryable=False,
            tool="evidence.register_evidence",
            field_errors=[{"path": "extracted_passage", "problem": "AGENT_SUPPLIED_PASSAGE_FORBIDDEN"}],
        )
    if supplied_tier is not None:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "Callers cannot assign or upgrade evidence_tier; tier is determined by the store",
            retryable=False,
            tool="evidence.register_evidence",
            field_errors=[{"path": "evidence_tier", "problem": "CALLER_SUPPLIED_TIER_FORBIDDEN"}],
        )

    doc_row = conn.execute(
        "SELECT * FROM documents WHERE document_id = ?",
        (document_id,),
    ).fetchone()
    if doc_row is None:
        raise BuildCycleError(
            ErrorCode.UNKNOWN_ENTITY,
            f"Unknown document_id '{document_id}'",
            retryable=False,
            tool="evidence.register_evidence",
        )

    ver = str(document_version or doc_row["document_version"])
    ver_row = conn.execute(
        "SELECT * FROM document_versions WHERE document_id = ? AND document_version = ?",
        (document_id, ver),
    ).fetchone()
    if ver_row is None:
        raise BuildCycleError(
            ErrorCode.UNKNOWN_ENTITY,
            f"Document '{document_id}' version '{ver}' not found",
            retryable=False,
            tool="evidence.register_evidence",
        )

    canon_loc = canonicalize_location(location)
    loc_hash = compute_location_hash(canon_loc)

    # Return existing evidence idempotently if already registered for (document_id, document_version, location_hash)
    existing_ev = conn.execute(
        """
        SELECT body_json FROM evidence
        WHERE document_id = ? AND document_version = ? AND location_hash = ?
        """,
        (document_id, ver, loc_hash),
    ).fetchone()
    if existing_ev is not None:
        return json.loads(existing_ev["body_json"])

    # Look up passage text from stored passages table
    passage_row = conn.execute(
        """
        SELECT text, location_json FROM passages
        WHERE document_id = ? AND document_version = ? AND location_hash = ?
        """,
        (document_id, ver, loc_hash),
    ).fetchone()

    # Fallback: if char_start/char_end slice is requested within a single stored passage
    passage_text: str | None = None
    if passage_row is not None:
        passage_text = passage_row["text"]
    elif "char_start" in canon_loc and "char_end" in canon_loc:
        c_start = int(canon_loc["char_start"])
        c_end = int(canon_loc["char_end"])
        candidate_rows = conn.execute(
            "SELECT location_json, text FROM passages WHERE document_id = ? AND document_version = ? ORDER BY passage_id",
            (document_id, ver),
        ).fetchall()
        for cand in candidate_rows:
            cand_loc = json.loads(cand["location_json"])
            p_start = cand_loc.get("char_start")
            p_end = cand_loc.get("char_end")
            if p_start is not None and p_end is not None and p_start <= c_start and c_end <= p_end:
                rel_s = c_start - p_start
                rel_e = c_end - p_start
                passage_text = cand["text"][rel_s:rel_e]
                break

    if passage_text is None:
        raise BuildCycleError(
            ErrorCode.EVIDENCE_UNRESOLVABLE,
            f"No stored passage found for document '{document_id}' v{ver} at location {canon_loc}",
            retryable=False,
            tool="evidence.register_evidence",
        )

    tier = ver_row["tier"]
    reliability = ver_row["reliability"]
    verifier = json.loads(ver_row["verifier_json"]) if ver_row["verifier_json"] else None
    source_ts = _normalize_timestamp(ver_row["issued_at"]) or ver_row["registered_at"]

    # Determine conservative epistemic status
    if epistemic_status is not None:
        if epistemic_status == EpistemicStatus.OBSERVED.value and tier != EvidenceTier.T1.value:
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"Cannot assign epistemic_status=OBSERVED to {tier} document",
                retryable=False,
                tool="evidence.register_evidence",
            )
        ep_status = epistemic_status
    else:
        if tier == EvidenceTier.T1.value:
            ep_status = EpistemicStatus.OBSERVED.value
        elif tier == EvidenceTier.T4.value and ver_row["doc_type"] == "DERIVED_OR_ESTIMATED":
            ep_status = EpistemicStatus.ESTIMATED.value
        else:
            ep_status = EpistemicStatus.EXTRACTED.value

    if supersedes_evidence_id is not None:
        sup_row = conn.execute(
            "SELECT evidence_id FROM evidence WHERE evidence_id = ?",
            (supersedes_evidence_id,),
        ).fetchone()
        if sup_row is None:
            raise BuildCycleError(
                ErrorCode.EVIDENCE_UNRESOLVABLE,
                f"supersedes_evidence_id '{supersedes_evidence_id}' does not exist",
                retryable=False,
                tool="evidence.register_evidence",
            )

    now = _utc_now_iso()
    ev_id = mint_id(conn, "Evidence", caller="evidence_store")

    ev_body: dict[str, Any] = {
        "evidence_id": ev_id,
        "source_document_id": document_id,
        "document_version": ver,
        "source_timestamp": source_ts,
        "ingested_at": now,
        "location": canon_loc,
        "extracted_passage": passage_text[:1500],
        "content_hash": ver_row["content_hash"],
        "evidence_tier": tier,
        "epistemic_status": ep_status,
        "verification_status": VerificationStatus.UNVERIFIED.value,
        "source_reliability": reliability,
        "issuer": ver_row["issuer"],
        "verifier": verifier,
        "supports": supports or [],
        "supersedes_evidence_id": supersedes_evidence_id,
        "data_origin": ver_row["data_origin"],
    }

    validation = validate_schema("Evidence", ev_body, run_invariants=True)
    if not validation["valid"]:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Constructed Evidence failed schema validation: {validation['errors']}",
            retryable=False,
            tool="evidence.register_evidence",
            field_errors=validation["errors"],
        )

    with transaction(conn, immediate=True):
        # Double check race condition inside transaction
        again = conn.execute(
            """
            SELECT body_json FROM evidence
            WHERE document_id = ? AND document_version = ? AND location_hash = ?
            """,
            (document_id, ver, loc_hash),
        ).fetchone()
        if again is not None:
            return json.loads(again["body_json"])

        conn.execute(
            """
            INSERT INTO evidence (
              evidence_id, document_id, document_version, location_hash, body_json, supersedes_evidence_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ev_id,
                document_id,
                ver,
                loc_hash,
                json.dumps(ev_body, sort_keys=True),
                supersedes_evidence_id,
                now,
            ),
        )

    return ev_body


def _candidate_numeric_forms(val: float, unit: str | None) -> list[tuple[float, str | None]]:
    forms: list[tuple[float, str | None]] = [(val, unit)]
    if unit:
        u_key = unit.strip().lower()
        if u_key in _UNIT_CONVERSIONS:
            base_u, mult = _UNIT_CONVERSIONS[u_key]
            base_val = val * mult
            forms.append((base_val, base_u))
            for other_u, (other_base, other_mult) in _UNIT_CONVERSIONS.items():
                if other_base == base_u:
                    forms.append((base_val / other_mult, other_u))
    return forms


def _check_value_in_passage(passage: str, claimed_value: Any, unit: str | None) -> str:
    if claimed_value is None:
        return "NOT_CHECKED"

    # Strip thousand separators for numeric matching
    passage_no_commas = re.sub(r"(?<=\d),(?=\d{3}\b)", "", passage)
    passage_norm = re.sub(r"\s+", " ", passage_no_commas).strip().lower()

    if isinstance(claimed_value, (int, float)) and not isinstance(claimed_value, bool):
        num = float(claimed_value)
        for cand_num, cand_unit in _candidate_numeric_forms(num, unit):
            if cand_num == int(cand_num):
                num_strs = [str(int(cand_num)), f"{cand_num:.1f}"]
            else:
                num_strs = [f"{cand_num:g}", f"{cand_num:.2f}".rstrip("0").rstrip(".")]
            for ns in num_strs:
                pattern = rf"(?<![0-9.]){re.escape(ns)}(?![0-9.])"
                if re.search(pattern, passage_norm):
                    if cand_unit is None:
                        return "FOUND_IN_PASSAGE"
                    u_low = cand_unit.lower()
                    if re.search(rf"(?<![0-9.]){re.escape(ns)}\s*{re.escape(u_low)}\b", passage_norm) or u_low in passage_norm:
                        return "FOUND_IN_PASSAGE"
                    # If no unit in passage at all, matching numeric value in structured field counts as found
                    if unit is None:
                        return "FOUND_IN_PASSAGE"
        return "NOT_FOUND"

    if isinstance(claimed_value, str):
        val_norm = re.sub(r"\s+", " ", claimed_value).strip().lower()
        if not val_norm:
            return "NOT_CHECKED"
        if val_norm in passage_norm:
            return "FOUND_IN_PASSAGE"
        return "NEEDS_REVIEW"

    return "NEEDS_REVIEW"


def validate_evidence(
    conn: sqlite3.Connection,
    claims: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministic evidence verification matching Part 5 F5 `validate_evidence`."""
    if not claims or len(claims) > 200:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "claims must contain between 1 and 200 items",
            retryable=False,
            tool="validate_evidence",
        )

    results: list[dict[str, Any]] = []
    for claim in claims:
        ev_id = claim.get("evidence_id")
        if not ev_id:
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                "Each claim requires evidence_id",
                retryable=False,
                tool="validate_evidence",
            )

        row = conn.execute(
            "SELECT * FROM evidence WHERE evidence_id = ?",
            (ev_id,),
        ).fetchone()
        if row is None:
            results.append({
                "evidence_id": ev_id,
                "resolves": False,
                "hash_ok": False,
                "superseded": False,
                "value_check": "NOT_CHECKED",
                "issues": ["EVIDENCE_NOT_FOUND"],
            })
            continue

        ev_body = json.loads(row["body_json"])
        doc_ver = conn.execute(
            "SELECT content_hash FROM document_versions WHERE document_id = ? AND document_version = ?",
            (row["document_id"], row["document_version"]),
        ).fetchone()

        issues: list[str] = []
        hash_ok = doc_ver is not None and doc_ver["content_hash"] == ev_body.get("content_hash")
        if not hash_ok:
            issues.append("CONTENT_HASH_MISMATCH")

        sup_row = conn.execute(
            "SELECT evidence_id FROM evidence WHERE supersedes_evidence_id = ?",
            (ev_id,),
        ).fetchone()
        superseded = sup_row is not None or ev_body.get("verification_status") == "SUPERSEDED"
        if superseded:
            issues.append("EVIDENCE_SUPERSEDED")

        if "claimed_value" in claim and claim["claimed_value"] is not None:
            passage = ev_body.get("extracted_passage") or ""
            value_check = _check_value_in_passage(passage, claim["claimed_value"], claim.get("unit"))
            if value_check == "NOT_FOUND":
                issues.append("CLAIMED_VALUE_NOT_FOUND_IN_PASSAGE")
        else:
            value_check = "NOT_CHECKED"

        results.append({
            "evidence_id": ev_id,
            "resolves": True,
            "hash_ok": hash_ok,
            "superseded": superseded,
            "tier": ev_body["evidence_tier"],
            "verification_status": ev_body["verification_status"],
            "value_check": value_check,
            "issues": issues,
        })

    return {"results": results}
