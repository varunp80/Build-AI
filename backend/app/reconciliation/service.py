"""Deterministic Inventory Reconciliation Service (`reconcile_inventory`, Part 5 F5).

Finds duplicates, contradictions, near-duplicates, incomplete records, stale records,
and unmapped records. Never merges records or makes compatibility/reuse decisions.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import json
import re
import sqlite3
from typing import Any

from app.models.enums import ErrorCode
from app.store.errors import BuildCycleError

_VALID_MATCH_KEYS = {"serial_normalised", "model_and_tag", "manufacturer_and_serial"}


def normalize_serial(serial: str | None) -> str | None:
    if not serial or not isinstance(serial, str):
        return None
    cleaned = re.sub(r"[^A-Z0-9]", "", serial.upper())
    return cleaned if cleaned else None


def _norm_token(val: Any) -> str | None:
    if val is None:
        return None
    s = re.sub(r"\s+", " ", str(val)).strip().upper()
    return s if s else None


def _extract_field(rec: dict[str, Any], *keys: str) -> Any:
    raw = rec.get("raw_fields") or {}
    for k in keys:
        if rec.get(k) not in (None, ""):
            return rec[k]
    for k in keys:
        if raw.get(k) not in (None, ""):
            return raw[k]
    return None


def _parse_ts(ts: str | None) -> datetime | None:
    if not ts:
        return None
    s = str(ts).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def reconcile_inventory(
    conn: sqlite3.Connection,
    *,
    asset_record_ids: list[str] | None = None,
    filter: dict[str, Any] | None = None,
    match_keys: list[str] | None = None,
    stale_after_days: int | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Reconcile AssetRecord entries for duplicates, contradictions, gaps, and staleness."""
    keys_to_use = match_keys or ["serial_normalised", "model_and_tag"]
    invalid_keys = [k for k in keys_to_use if k not in _VALID_MATCH_KEYS]
    if invalid_keys:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Invalid match_keys: {invalid_keys}",
            retryable=False,
            tool="reconcile_inventory",
        )

    rows = conn.execute(
        "SELECT body_json FROM entities_current WHERE entity_type = 'AssetRecord' ORDER BY entity_id ASC"
    ).fetchall()
    records = [json.loads(r["body_json"]) for r in rows]

    if asset_record_ids is not None:
        id_set = set(asset_record_ids)
        records = [r for r in records if r["asset_record_id"] in id_set]

    if filter:
        records = [
            r
            for r in records
            if all(r.get(fk) == fv for fk, fv in filter.items() if fv is not None)
        ]

    # Identify incomplete, stale, and unmapped records
    incomplete_records: list[dict[str, Any]] = []
    stale_records: list[str] = []
    unmapped_record_ids: list[str] = []

    as_of_dt = _parse_ts(as_of) or datetime.now(timezone.utc)

    for r in records:
        rid = r["asset_record_id"]
        missing_fields: list[str] = []
        if not r.get("recorded_location"):
            missing_fields.append("recorded_location")
        if not r.get("recorded_status"):
            missing_fields.append("recorded_status")
        if not r.get("recorded_custodian"):
            missing_fields.append("recorded_custodian")
        if not _extract_field(r, "serial_number", "serial"):
            missing_fields.append("serial_number")
        if missing_fields:
            incomplete_records.append({"record_id": rid, "missing_fields": missing_fields})

        if r.get("equipment_id") is None or "UNMAPPED" in (r.get("mapping_basis") or []):
            unmapped_record_ids.append(rid)

        if stale_after_days is not None:
            upd_dt = _parse_ts(r.get("last_updated_in_source"))
            if upd_dt is not None:
                age_days = (as_of_dt - upd_dt).total_seconds() / 86400.0
                if age_days > stale_after_days:
                    stale_records.append(rid)

    # Group by match keys
    clusters: list[dict[str, Any]] = []
    seen_groups: set[tuple[str, ...]] = set()
    cluster_idx = 1

    def _add_cluster(recs: list[dict[str, Any]], matched_on: list[str], force_near: bool = False) -> None:
        nonlocal cluster_idx
        rec_ids = tuple(sorted(r["asset_record_id"] for r in recs))
        if len(rec_ids) < 2 or rec_ids in seen_groups:
            return
        seen_groups.add(rec_ids)

        compare_fields = ["recorded_location", "recorded_status", "recorded_custodian", "recorded_project_id"]
        conflicts: list[dict[str, Any]] = []
        for field in compare_fields:
            vals = [
                {"record_id": r["asset_record_id"], "value": r.get(field)}
                for r in recs
                if r.get(field) is not None
            ]
            distinct = {_norm_token(v["value"]) for v in vals}
            if len(distinct) > 1:
                conflicts.append({"field": field, "values": vals})

        if conflicts:
            relation = "CONTRADICTORY"
        elif force_near:
            relation = "NEAR_DUPLICATE"
        else:
            relation = "DUPLICATE"

        clusters.append({
            "cluster_id": f"CLU-{cluster_idx:04d}",
            "record_ids": list(rec_ids),
            "relation": relation,
            "matching_keys": matched_on,
            "conflicts": conflicts,
        })
        cluster_idx += 1

    if "serial_normalised" in keys_to_use:
        by_serial: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in records:
            sn = normalize_serial(_extract_field(r, "serial_number", "serial"))
            if sn:
                by_serial[sn].append(r)
        for sn, group in sorted(by_serial.items()):
            if len(group) >= 2:
                _add_cluster(group, ["serial_normalised"])

    if "manufacturer_and_serial" in keys_to_use:
        by_mfr_serial: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for r in records:
            mfr = _norm_token(_extract_field(r, "manufacturer"))
            sn = normalize_serial(_extract_field(r, "serial_number", "serial"))
            if mfr and sn:
                by_mfr_serial[(mfr, sn)].append(r)
        for _, group in sorted(by_mfr_serial.items()):
            if len(group) >= 2:
                _add_cluster(group, ["manufacturer_and_serial"])

    if "model_and_tag" in keys_to_use:
        by_mt: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for r in records:
            model = _norm_token(_extract_field(r, "model"))
            tag = _norm_token(_extract_field(r, "tag_number", "tag"))
            if model and tag:
                by_mt[(model, tag)].append(r)
        for _, group in sorted(by_mt.items()):
            if len(group) >= 2:
                _add_cluster(group, ["model_and_tag"], force_near=True)

    return {
        "clusters": clusters,
        "incomplete_records": incomplete_records,
        "stale_records": stale_records,
        "unmapped_record_ids": unmapped_record_ids,
    }
