"""Deterministic tool implementations (Part 5 F5).

These are the services with no LLM inside.  They are pure functions over the
reference store plus validated arguments, and they return the output shapes
published in the shared contracts.  The registry wraps them as MCP tools.

Design notes
------------
* The store assigns evidence tier/reliability; none of these tools invent a
  tier.  ``validate_evidence`` recomputes the document hash.
* ``compare_specifications`` applies the mandatory P5 precedence rule: values
  at the highest tier decide, specificity breaks ties, lower-tier values are
  returned as ``alternates`` and never decide.
* ``compute_cost_schedule`` never fills a missing input with a default.  A
  missing required input makes the result ``PARTIAL`` and the dependent outputs
  null.
"""
from __future__ import annotations

import copy
import json
import math
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, ValidationError

from buildcycle.contracts import models as m
from buildcycle.store.memory import (
    EvidenceUnresolvableError,
    InMemoryStore,
    StoreError,
    StoreValidationError,
    UnknownEntityError,
    parse_date,
)

TIER_RANK = {"T1": 4, "T2": 3, "T3": 2, "T4": 1}
RELIABILITY_RANK = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
EPISTEMIC_RANK = {"OBSERVED": 5, "EXTRACTED": 4, "INFERRED": 3, "ESTIMATED": 2, "ASSUMED": 1}
READINESS_ORDER = [
    "READY_FOR_REUSE",
    "REQUIRES_INSPECTION",
    "REQUIRES_REFURBISHMENT",
    "NOT_RECOMMENDED",
    "INSUFFICIENT_INFORMATION",
]
READINESS_SEVERITY = {name: idx for idx, name in enumerate(READINESS_ORDER)}


def _utc_now() -> str:
    """UTC timestamp in the shared-contract ``...Z`` form."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------------------
# validate_schema
# ---------------------------------------------------------------------------
_SCHEMA_MODELS: dict[str, type[BaseModel]] = {
    "AgentRequest": m.AgentRequest,
    "AgentResult": m.AgentResult,
    "Agent1Payload": m.Agent1Payload,
    "Agent2Payload": m.Agent2Payload,
    "Agent3Payload": m.Agent3Payload,
    "Agent4Payload": m.Agent4Payload,
    "Agent5Payload": m.Agent5Payload,
    "ConfidenceInputs": m.ConfidenceInputs,
    "ConfidenceItem": m.ConfidenceItem,
    "GateFinding": m.GateFinding,
    "Finding": m.Finding,
    "ProposedUpdate": m.ProposedUpdate,
    "ErrorObject": m.ErrorObject,
    "ProjectRequirement": m.ProjectRequirement,
    "EquipmentSpecification": m.EquipmentSpecification,
    "EquipmentCondition": m.EquipmentCondition,
    "OwnershipRecord": m.OwnershipRecord,
    "TransferAuthorization": m.TransferAuthorization,
    "SupplierQuotation": m.SupplierQuotation,
    "DeliverySchedule": m.DeliverySchedule,
    "InspectionRecord": m.InspectionRecord,
}


def validate_schema(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    schema_ref = args.get("schema_ref")
    instance = args.get("instance")
    run_invariants = bool(args.get("run_invariants", True))
    errors: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []

    model = _SCHEMA_MODELS.get(str(schema_ref))
    if model is None:
        return {
            "valid": False,
            "errors": [{"path": "schema_ref", "problem": f"Unknown schema_ref: {schema_ref!r}"}],
            "invariant_violations": [],
        }
    if not isinstance(instance, dict):
        return {
            "valid": False,
            "errors": [{"path": "instance", "problem": "instance must be an object"}],
            "invariant_violations": [],
        }
    try:
        model.model_validate(instance)
    except ValidationError as exc:
        for e in exc.errors():
            path = ".".join(str(x) for x in e.get("loc", []))
            errors.append({"path": path, "problem": e.get("msg", "invalid")})

    if run_invariants:
        violations.extend(_run_invariants(schema_ref, instance, store))

    return {"valid": not errors and not violations, "errors": errors, "invariant_violations": violations}


def _run_invariants(schema_ref: str, instance: dict[str, Any], store: InMemoryStore) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    if schema_ref == "AgentResult":
        for idx, gf in enumerate(instance.get("gate_findings", []) or []):
            if "status" in gf:
                violations.append(
                    {"rule_id": "GATE_FINDING_NO_STATUS", "detail": f"gate_findings[{idx}] must not carry status"}
                )
        for gi, ci in enumerate(instance.get("confidence_inputs", []) or []):
            for ii, item in enumerate(ci.get("items", []) or []):
                if not isinstance(item.get("checked"), bool):
                    violations.append(
                        {
                            "rule_id": "P6_CHECKED_REQUIRED",
                            "detail": f"confidence_inputs[{gi}].items[{ii}].checked must be boolean",
                        }
                    )
                if item.get("checked") is False and item.get("best_evidence") is not None:
                    violations.append(
                        {
                            "rule_id": "P6_UNCHECKED_HAS_EVIDENCE",
                            "detail": f"confidence_inputs[{gi}].items[{ii}] unchecked but best_evidence set",
                        }
                    )
        # Every evidence id must resolve when the store knows about evidence.
        for eid in _collect_evidence_ids(instance):
            try:
                store.get_evidence(eid)
            except EvidenceUnresolvableError:
                violations.append({"rule_id": "EVIDENCE_UNRESOLVED", "detail": f"{eid} does not resolve in the store"})
    return violations


def _collect_evidence_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"evidence_ids", "basis_evidence_ids"} and isinstance(child, list):
                found.update(x for x in child if isinstance(x, str))
            else:
                found |= _collect_evidence_ids(child)
    elif isinstance(value, list):
        for child in value:
            found |= _collect_evidence_ids(child)
    return found


# ---------------------------------------------------------------------------
# get_record / search_records / passages
# ---------------------------------------------------------------------------
def get_record(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    entity_type = args.get("entity_type")
    entity_id = args.get("entity_id")
    if not entity_type or not entity_id:
        raise StoreValidationError("entity_type and entity_id are required")
    return store.get_record(str(entity_type), str(entity_id), args.get("version"))


def search_records(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    entity_type = args.get("entity_type")
    if not entity_type:
        raise StoreValidationError("entity_type is required")
    result = store.search_records(
        str(entity_type),
        args.get("filters") or {},
        limit=int(args.get("limit", 50)),
        cursor=args.get("cursor"),
    )
    return {"records": result.records, "next_cursor": result.next_cursor, "total_estimate": result.total_estimate}


def search_passages(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    document_ids = args.get("document_ids")
    query = args.get("query")
    if not isinstance(document_ids, list) or not document_ids:
        raise StoreValidationError("document_ids must contain at least one id")
    if not isinstance(query, str) or len(query) < 2:
        raise StoreValidationError("query must be at least 2 characters")
    return {"passages": store.search_passages([str(d) for d in document_ids], query, int(args.get("limit", 8)))}


def read_document_region(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    document_id = args.get("document_id")
    location = args.get("location")
    if not document_id or not isinstance(location, dict) or not location:
        raise StoreValidationError("document_id and a non-empty location are required")
    return {"evidence": store.read_document_region(str(document_id), location)}


# ---------------------------------------------------------------------------
# validate_evidence
# ---------------------------------------------------------------------------
def validate_evidence(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    claims = args.get("claims")
    if not isinstance(claims, list) or not claims:
        raise StoreValidationError("claims must contain at least one item")
    if len(claims) > 200:
        raise StoreValidationError("claims must contain at most 200 items")
    results = []
    for claim in claims:
        eid = claim.get("evidence_id")
        results.append(_validate_one_evidence(store, str(eid) if eid else "", claim))
    return {"results": results}


def _validate_one_evidence(store: InMemoryStore, evidence_id: str, claim: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "evidence_id": evidence_id,
        "resolves": False,
        "hash_ok": False,
        "superseded": False,
        "value_check": "NOT_CHECKED",
        "issues": [],
    }
    try:
        evidence = store.get_evidence(evidence_id)
    except EvidenceUnresolvableError:
        out["issues"].append("evidence_id does not resolve")
        return out
    out["resolves"] = True
    out["tier"] = evidence.get("evidence_tier")
    out["verification_status"] = evidence.get("verification_status")

    try:
        document = store.get_document(str(evidence.get("source_document_id")))
        expected = evidence.get("content_hash")
        actual = document.hash
        if evidence.get("document_version") != document.version:
            out["issues"].append("evidence references a different document version")
        out["hash_ok"] = bool(expected) and expected == actual
        if not out["hash_ok"]:
            out["issues"].append("content hash mismatch")
    except UnknownEntityError:
        out["issues"].append("source document does not resolve")

    for other in store.all_evidence():
        if other.get("supersedes_evidence_id") == evidence_id:
            out["superseded"] = True
            break

    if "claimed_value" in claim and claim.get("claimed_value") is not None:
        passage = evidence.get("extracted_passage")
        if not passage:
            out["value_check"] = "NOT_FOUND"
            out["issues"].append("evidence has no extracted passage")
        else:
            found = _value_in_text(claim.get("claimed_value"), passage, claim.get("unit"))
            out["value_check"] = "FOUND_IN_PASSAGE" if found else "NOT_FOUND"
            if not found:
                out["issues"].append("claimed value not found in passage after normalisation")
    elif evidence.get("extracted_passage"):
        # The deterministic tool cannot judge semantic support.
        out["value_check"] = "NEEDS_REVIEW"
    else:
        out["value_check"] = "NOT_CHECKED"
    return out


def _value_in_text(value: Any, passage: str, unit: str | None = None) -> bool:
    text = passage.replace(",", "")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        candidates = {str(value), f"{value:g}"}
        if unit:
            candidates.add(f"{value:g}{unit}")
            candidates.add(f"{value:g} {unit}")
        return any(c.lower() in text.lower() for c in candidates)
    needle = str(value).strip().lower()
    return needle in text.lower() if needle else False


# ---------------------------------------------------------------------------
# Unit normalisation and compare_specifications
# ---------------------------------------------------------------------------
_DIMENSIONS: dict[str, tuple[str, float]] = {}


def _register_units(dimension: str, units: dict[str, float]) -> None:
    for unit, factor in units.items():
        _DIMENSIONS[unit.lower()] = (dimension, factor)


_register_units("voltage", {"v": 1.0, "kv": 1_000.0, "mv": 1_000_000.0})
_register_units("current", {"a": 1.0, "ka": 1_000.0, "ma": 0.001})
_register_units("power", {"va": 1.0, "kva": 1_000.0, "mva": 1_000_000.0, "w": 1.0, "kw": 1_000.0, "mw": 1_000_000.0})
_register_units("length", {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1_000.0})
_register_units("frequency", {"hz": 1.0, "khz": 1_000.0})
_register_units("time", {"s": 1.0, "sec": 1.0, "min": 60.0, "h": 3_600.0, "hr": 3_600.0})
_register_units("mass", {"kg": 1.0, "t": 1_000.0, "tonne": 1_000.0})
_register_units("temperature", {"c": 1.0, "degc": 1.0})
_register_units("percent", {"%": 1.0, "pct": 1.0})
_register_units("angle", {"deg": 1.0, "degree": 1.0})


def _normalise_amount(value: Any, unit: str | None) -> tuple[float | None, str]:
    key = (unit or "").strip().lower()
    info = _DIMENSIONS.get(key)
    if info is None:
        return None, "UNKNOWN_UNIT"
    dimension, factor = info
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return None, "NOT_NUMERIC"
    return amount * factor, dimension


def _convert(value: Any, from_unit: str | None, to_unit: str | None) -> tuple[float | None, list[str], str | None]:
    notes: list[str] = []
    from_key = (from_unit or "").strip().lower()
    to_key = (to_unit or "").strip().lower()
    if not to_key:
        try:
            return float(value), notes, None
        except (TypeError, ValueError):
            # Operators such as IN/EXISTS/TEXT_MATCH compare non-numeric values;
            # without a requested unit there is nothing to convert.
            return value, notes, None
    if from_key == to_key:
        try:
            return float(value), notes, None
        except (TypeError, ValueError):
            return value, notes, None
    from_info = _DIMENSIONS.get(from_key)
    to_info = _DIMENSIONS.get(to_key)
    if from_info is None or to_info is None:
        return None, notes, "UNIT_UNCONVERTIBLE"
    if from_info[0] != to_info[0]:
        return None, notes, "UNIT_UNCONVERTIBLE"
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return None, notes, "NOT_NUMERIC"
    converted = amount * from_info[1] / to_info[1]
    notes.append(f"Converted {amount}{from_unit} to {converted:g}{to_unit}.")
    return converted, notes, None


def _tier_specificity_rank(tier: str | None, specificity: str | None) -> tuple[int, int]:
    return (TIER_RANK.get(tier or "", 0), 2 if specificity == "UNIT_LEVEL" else 1 if specificity == "MODEL_LEVEL" else 0)


def _satisfied(operator: str, required: Any, actual: Any, tolerance: dict[str, Any] | None) -> tuple[bool | None, str]:
    if operator == "EXISTS":
        return (actual is not None), "EXISTS"
    if operator == "TEXT_MATCH":
        if str(required).strip().lower() == str(actual).strip().lower():
            return True, "TEXT_EQUAL"
        return None, "TEXT_NOT_EQUAL_NEEDS_REVIEW"
    if operator == "IN":
        options = required if isinstance(required, list) else [required]
        return any(_loose_equal(actual, o) for o in options), "IN"
    if operator == "RANGE":
        if isinstance(required, dict):
            low, high = required.get("min"), required.get("max")
        elif isinstance(required, (list, tuple)) and len(required) == 2:
            low, high = required
        else:
            return None, "RANGE_INVALID"
        try:
            low_f, high_f, actual_f = float(low), float(high), float(actual)
        except (TypeError, ValueError):
            return None, "NOT_NUMERIC"
        return (low_f <= actual_f <= high_f), "RANGE"
    try:
        required_f = float(required)
        actual_f = float(actual)
    except (TypeError, ValueError):
        return None, "NOT_NUMERIC"
    if operator == "EQ":
        if tolerance:
            tol_type = tolerance.get("type")
            tol_value = float(tolerance.get("value", 0))
            allowed = tol_value * abs(required_f) if tol_type == "REL" else tol_value
            delta = abs(actual_f - required_f)
            if delta == 0:
                return True, "EQUAL"
            if delta <= allowed:
                return True, "WITHIN_TOLERANCE"
            return False, "OUTSIDE_TOLERANCE"
        return (actual_f == required_f), "EQUAL"
    if operator == "GTE":
        return (actual_f >= required_f), "GTE"
    if operator == "LTE":
        return (actual_f <= required_f), "LTE"
    return None, "UNKNOWN_OPERATOR"


def _loose_equal(a: Any, b: Any) -> bool:
    if a == b:
        return True
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a).strip().lower() == str(b).strip().lower()


def compare_specifications(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    subject_type = args.get("subject_type")
    comparisons = args.get("comparisons")
    if subject_type not in {"EQUIPMENT", "QUOTED_ITEM"}:
        raise StoreValidationError("subject_type must be EQUIPMENT or QUOTED_ITEM")
    if not isinstance(comparisons, list) or not comparisons:
        raise StoreValidationError("comparisons must contain at least one item")

    results = []
    for comp in comparisons:
        results.append(_compare_one(subject_type, comp))
    return {"results": results}


def _compare_one(subject_type: str, comp: dict[str, Any]) -> dict[str, Any]:
    item_id = comp.get("requirement_item_id")
    operator = comp.get("operator")
    required = comp.get("required_value")
    required_unit = comp.get("required_unit")
    tolerance = comp.get("tolerance")
    candidates = comp.get("candidate_values") or []

    base = {
        "requirement_item_id": item_id,
        "result": "UNCHECKED",
        "reason": "",
        "normalised": {"required": required, "actual": None, "unit": required_unit},
        "conversion_notes": [],
        "evidence_ids": [],
        "tier_used": None,
        "specificity_used": None,
        "basis": None,
        "alternates": [],
    }
    if not candidates:
        base["reason"] = "NO_VALUE"
        return base

    # Apply P5: highest tier wins; specificity breaks ties.  For a specific
    # unit, model-level values never prove the unit's configuration.
    usable = []
    for c in candidates:
        tier = c.get("tier")
        specificity = c.get("specificity")
        if tier not in {"T1", "T2"}:
            continue
        if subject_type == "EQUIPMENT" and specificity != "UNIT_LEVEL":
            continue
        usable.append(c)

    if not usable:
        tiers = {c.get("tier") for c in candidates}
        if tiers <= {"T3", "T4"}:
            base["reason"] = "ONLY_T3_T4_EVIDENCE"
            base["result"] = "UNVERIFIABLE"
        elif subject_type == "EQUIPMENT" and all(c.get("specificity") == "MODEL_LEVEL" for c in candidates):
            base["reason"] = "MODEL_LEVEL_EVIDENCE_ONLY"
            base["result"] = "UNVERIFIABLE"
        else:
            base["reason"] = "NO_USABLE_VALUE"
            base["result"] = "UNVERIFIABLE"
        base["alternates"] = [_alternate(c) for c in candidates]
        return base

    top_rank = max(_tier_specificity_rank(c.get("tier"), c.get("specificity")) for c in usable)
    selected = [c for c in usable if _tier_specificity_rank(c.get("tier"), c.get("specificity")) == top_rank]
    selected_ids = {id(c) for c in selected}
    base["alternates"] = [_alternate(c) for c in candidates if id(c) not in selected_ids]

    # Supersession: drop a selected value that is explicitly superseded by
    # another selected value.
    if len(selected) > 1:
        superseded = {c.get("supersedes_evidence_id") for c in selected if c.get("supersedes_evidence_id")}
        if superseded:
            selected = [c for c in selected if c.get("evidence_id") not in superseded] or selected

    tier_used = selected[0].get("tier")
    specificity_used = selected[0].get("specificity")
    base["tier_used"] = tier_used
    base["specificity_used"] = specificity_used
    base["evidence_ids"] = [c.get("evidence_id") for c in selected if c.get("evidence_id")]
    base["basis"] = "SUPPLIER_CLAIM" if subject_type == "QUOTED_ITEM" else (
        "MEASURED_OR_NAMEPLATE" if tier_used == "T1" else "DOCUMENTED_UNIT"
    )

    outcomes: list[tuple[bool | None, str, dict[str, Any], float | None]] = []
    for c in selected:
        actual, notes, conv_error = _convert(c.get("value"), c.get("unit"), required_unit)
        base["conversion_notes"].extend(notes)
        if conv_error:
            outcomes.append((None, conv_error, c, None))
            continue
        satisfied, reason = _satisfied(operator, required, actual, tolerance)
        outcomes.append((satisfied, reason, c, actual))

    if any(reason == "UNIT_UNCONVERTIBLE" for _s, reason, _c, _a in outcomes):
        base["result"] = "UNCHECKED"
        base["reason"] = "UNIT_UNCONVERTIBLE"
        return base

    concrete = [o for o in outcomes if o[0] is not None]
    if not concrete:
        base["result"] = "UNCHECKED"
        base["reason"] = outcomes[0][1] if outcomes else "NO_VALUE"
        return base

    satisfied_values = {o[0] for o in concrete}
    if len(satisfied_values) > 1:
        base["result"] = "CONFLICTING"
        base["reason"] = "CONFLICTING_VALUES"
        return base

    # Two usable values that differ beyond tolerance from each other are
    # conflicting even if both happen to satisfy the requirement.
    if len(concrete) > 1:
        actuals = [o[3] for o in concrete if o[3] is not None]
        if len(actuals) > 1 and not _all_close(actuals, tolerance, required):
            base["result"] = "CONFLICTING"
            base["reason"] = "CONFLICTING_VALUES"
            return base

    satisfied, reason, chosen, actual = concrete[0]
    base["normalised"]["actual"] = actual
    base["evidence_ids"] = [chosen.get("evidence_id")] if chosen.get("evidence_id") else []
    if satisfied is None:
        base["result"] = "UNCHECKED"
        base["reason"] = reason
    elif reason == "WITHIN_TOLERANCE":
        base["result"] = "WITHIN_TOLERANCE"
        base["reason"] = reason
    elif satisfied:
        base["result"] = "MATCH"
        base["reason"] = reason
    else:
        # Free text never produces MISMATCH.
        base["result"] = "UNCHECKED" if operator == "TEXT_MATCH" else "MISMATCH"
        base["reason"] = reason
    return base


def _all_close(values: list[float], tolerance: dict[str, Any] | None, required: Any) -> bool:
    if len(set(values)) <= 1:
        return True
    if tolerance:
        tol_value = float(tolerance.get("value", 0))
        allowed = tol_value * abs(float(required)) if tolerance.get("type") == "REL" else tol_value
        return max(values) - min(values) <= allowed
    return False


def _alternate(c: dict[str, Any]) -> dict[str, Any]:
    return {
        "value": c.get("value"),
        "unit": c.get("unit"),
        "evidence_id": c.get("evidence_id"),
        "tier": c.get("tier"),
        "specificity": c.get("specificity"),
        "verification_status": c.get("verification_status"),
    }


# ---------------------------------------------------------------------------
# reconcile_inventory
# ---------------------------------------------------------------------------
def _normalise_serial(value: Any) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", str(value or "")).upper()


def reconcile_inventory(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    record_ids = args.get("asset_record_ids")
    filters = args.get("filter") or {}
    match_keys = args.get("match_keys") or ["serial_normalised", "model_and_tag"]
    stale_after_days = args.get("stale_after_days")
    as_of = parse_date(args.get("as_of")) or date.today()

    records: list[dict[str, Any]] = []
    if record_ids:
        for rid in record_ids:
            records.append(store.get_record("AssetRecord", str(rid))["record"])
    else:
        records = store.search_records("AssetRecord", filters, limit=100).records

    clusters: list[dict[str, Any]] = []
    incomplete: list[dict[str, Any]] = []
    stale: list[str] = []
    unmapped: list[str] = []

    by_serial: dict[str, list[dict[str, Any]]] = {}
    by_model_tag: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        rid = record.get("asset_record_id")
        raw = record.get("raw_fields") or {}
        manufacturer = raw.get("manufacturer") or record.get("manufacturer")
        model = raw.get("model") or record.get("model")
        serial = raw.get("serial_number") or record.get("serial_number")
        tag = raw.get("tag_number") or record.get("tag_number")
        missing = [name for name, val in [("manufacturer", manufacturer), ("model", model), ("serial_number", serial)] if not val]
        if missing:
            incomplete.append({"record_id": rid, "missing_fields": missing})
        if not record.get("equipment_id"):
            unmapped.append(str(rid))
        if stale_after_days is not None:
            updated = parse_date(record.get("last_updated_in_source") or record.get("updated_at"))
            if updated and (as_of - updated).days > int(stale_after_days):
                stale.append(str(rid))
        if "serial_normalised" in match_keys and _normalise_serial(serial):
            by_serial.setdefault(_normalise_serial(serial), []).append(record)
        if "model_and_tag" in match_keys and model and tag:
            by_model_tag.setdefault(f"{str(model).strip().lower()}|{str(tag).strip().lower()}", []).append(record)

    cluster_idx = 0
    for serial, group in sorted(by_serial.items()):
        if len(group) < 2:
            continue
        cluster_idx += 1
        relation, conflicts = _classify_cluster(group, ["recorded_location", "recorded_status", "recorded_custodian"])
        clusters.append(
            {
                "cluster_id": f"CLU-{cluster_idx:03d}",
                "record_ids": [r.get("asset_record_id") for r in group],
                "relation": relation,
                "matching_keys": ["serial_normalised"],
                "conflicts": conflicts,
            }
        )
    for key, group in sorted(by_model_tag.items()):
        if len(group) < 2 or any(set(r.get("asset_record_id") for r in group) <= set(c["record_ids"]) for c in clusters):
            continue
        cluster_idx += 1
        clusters.append(
            {
                "cluster_id": f"CLU-{cluster_idx:03d}",
                "record_ids": [r.get("asset_record_id") for r in group],
                "relation": "NEAR_DUPLICATE",
                "matching_keys": ["model_and_tag"],
                "conflicts": [],
            }
        )

    return {
        "clusters": clusters,
        "incomplete_records": incomplete,
        "stale_records": stale,
        "unmapped_record_ids": unmapped,
    }


def _classify_cluster(group: list[dict[str, Any]], fields: list[str]) -> tuple[str, list[dict[str, Any]]]:
    conflicts: list[dict[str, Any]] = []
    for field in fields:
        values = {}
        for record in group:
            value = record.get(field)
            if value is not None:
                values[str(record.get("asset_record_id"))] = value
        distinct = {json.dumps(v, sort_keys=True, default=str) for v in values.values()}
        if len(distinct) > 1:
            conflicts.append(
                {
                    "field": field,
                    "values": [{"record_id": rid, "value": value} for rid, value in values.items()],
                }
            )
    return ("CONTRADICTORY" if conflicts else "DUPLICATE"), conflicts


# ---------------------------------------------------------------------------
# compute_cost_schedule
# ---------------------------------------------------------------------------
def compute_cost_schedule(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    mode = args.get("mode")
    if mode not in {"NORMALISE_QUOTE", "OPTION_PLAN"}:
        raise StoreValidationError("mode must be NORMALISE_QUOTE or OPTION_PLAN")
    option_id = args.get("option_id")
    if not option_id:
        raise StoreValidationError("option_id is required")
    as_of = parse_date(args.get("as_of_date"))
    if not as_of:
        raise StoreValidationError("as_of_date must be a valid date")
    target_currency = args.get("currency")
    fx_rates = args.get("fx_rates") or []
    computation_id = args.get("computation_id") or _computation_id(option_id, as_of)

    pending: list[str] = []
    cost_breakdown: dict[str, Any] = {}
    total = 0.0
    have_any = False
    weakest_status = None

    for item in args.get("cost_items") or []:
        name = item.get("name", "item")
        amount = item.get("amount")
        status = item.get("epistemic_status", "ESTIMATED")
        if amount is None:
            if item.get("required", True):
                pending.append(f"cost item '{name}' has no amount")
            cost_breakdown[name] = None
            continue
        converted, note = _convert_currency(
            float(amount), item.get("currency"), target_currency, fx_rates, as_of, pending, name
        )
        if converted is None:
            cost_breakdown[name] = None
            continue
        total += converted
        have_any = True
        cost_breakdown[name] = converted
        weakest_status = _weakest(weakest_status, status)

    freight = args.get("freight_calc")
    if freight:
        fields = [freight.get("weight_tonnes"), freight.get("distance_km"), freight.get("rate_per_tonne_km")]
        if all(v is not None for v in fields):
            freight_amount = float(fields[0]) * float(fields[1]) * float(fields[2])
            total += freight_amount
            cost_breakdown["freight"] = freight_amount
            have_any = True
            weakest_status = _weakest(weakest_status, freight.get("epistemic_status", "ESTIMATED"))
        else:
            pending.append("freight_calc is incomplete")

    steps = args.get("schedule_steps") or []
    duration_weeks, critical_status = _critical_path(steps, pending)
    earliest_on_site = as_of + timedelta(weeks=duration_weeks) if duration_weeks is not None else None

    required_on_site = parse_date(args.get("required_on_site_date"))
    margin_weeks = None
    if earliest_on_site and required_on_site:
        margin_weeks = round((required_on_site - earliest_on_site).days / 7.0, 4)

    status = "FAILED" if not have_any and not steps else ("PARTIAL" if pending else "COMPLETE")
    outputs = {
        "total_cost": None if pending else (round(total, 2) if have_any else None),
        "known_subtotal": round(total, 2) if have_any else None,
        "currency": target_currency,
        "cost_breakdown": cost_breakdown,
        "earliest_on_site_date": earliest_on_site.isoformat() if earliest_on_site else None,
        "duration_weeks": duration_weeks,
        "schedule_margin_weeks": margin_weeks,
        "cost_of_waiting_per_week": args.get("cost_of_waiting_per_week"),
    }
    result = {
        "computation_id": computation_id,
        "option_id": option_id,
        "status": status,
        "inputs": _cost_inputs(args),
        "outputs": outputs,
        "pending_items": pending,
        "output_status_basis": {
            "total_cost": weakest_status,
            "earliest_on_site_date": _weakest(weakest_status, critical_status),
        },
        "delta_vs_baseline": _delta_vs_baseline(store, args.get("baseline_computation_id"), outputs),
    }
    store.save_computation(result)
    return result


def _computation_id(option_id: str, as_of: date) -> str:
    safe = re.sub(r"[^A-Z0-9]", "", str(option_id).upper())[:12] or "OPT"
    return f"CMP-{safe}-{as_of.strftime('%Y%m%d')}"


def _convert_currency(amount: float, from_currency: str | None, to_currency: str | None, fx_rates: list[dict[str, Any]], as_of: date, pending: list[str], name: str) -> tuple[float | None, str]:
    if not to_currency or not from_currency or from_currency == to_currency:
        return amount, ""
    for rate in fx_rates:
        if rate.get("from") == from_currency and rate.get("to") == to_currency:
            rate_date = parse_date(rate.get("as_of"))
            if rate_date and rate_date <= as_of:
                return amount * float(rate["rate"]), f"Converted {from_currency}->{to_currency} at {rate['rate']}"
    pending.append(f"no usable FX rate {from_currency}->{to_currency} for '{name}'")
    return None, ""


def _critical_path(steps: list[dict[str, Any]], pending: list[str]) -> tuple[float | None, str | None]:
    if not steps:
        return 0.0, None
    durations: dict[str, float | None] = {}
    deps: dict[str, list[str]] = {}
    statuses: dict[str, str] = {}
    for step in steps:
        sid = step.get("step_id")
        if not sid:
            raise StoreValidationError("each schedule step needs step_id")
        duration = step.get("duration")
        if not duration or duration.get("value") is None:
            durations[sid] = None
            pending.append(f"schedule step '{sid}' has no duration")
        else:
            factor = 7.0 if duration.get("unit") == "WEEKS" else 1.0
            durations[sid] = float(duration["value"]) * factor / 7.0
        deps[sid] = list(step.get("depends_on") or [])
        statuses[sid] = step.get("epistemic_status", "ESTIMATED")

    memo: dict[str, float] = {}
    visiting: set[str] = set()

    def longest(sid: str) -> float:
        if sid in memo:
            return memo[sid]
        if sid in visiting:
            raise StoreValidationError("schedule_steps contain a cycle")
        visiting.add(sid)
        own = durations.get(sid)
        if own is None:
            visiting.discard(sid)
            raise _PendingStep(f"schedule step '{sid}' has no duration")
        best = 0.0
        for dep in deps.get(sid, []):
            if dep not in durations:
                raise StoreValidationError(f"unknown dependency '{dep}'")
            best = max(best, longest(dep))
        visiting.discard(sid)
        memo[sid] = own + best
        return memo[sid]

    try:
        total = max(longest(sid) for sid in durations) if durations else 0.0
    except _PendingStep:
        return None, _weakest_many(statuses.values())
    return round(total, 4), _weakest_many(statuses.values())


class _PendingStep(Exception):
    pass


def _weakest_many(statuses: Any) -> str | None:
    result = None
    for status in statuses:
        result = _weakest(result, status)
    return result


def _weakest(current: str | None, candidate: str | None) -> str | None:
    if candidate is None:
        return current
    if current is None:
        return candidate
    return candidate if EPISTEMIC_RANK.get(candidate, 0) < EPISTEMIC_RANK.get(current, 0) else current


def _cost_inputs(args: dict[str, Any]) -> list[dict[str, Any]]:
    inputs = []
    for item in args.get("cost_items") or []:
        inputs.append(
            {
                "name": item.get("name", "item"),
                "value": item.get("amount"),
                "unit": item.get("currency"),
                "epistemic_status": item.get("epistemic_status", "ESTIMATED"),
                "evidence_ids": item.get("evidence_ids", []),
            }
        )
    return inputs


def _delta_vs_baseline(store: InMemoryStore, baseline_id: str | None, outputs: dict[str, Any]) -> dict[str, Any] | None:
    if not baseline_id:
        return None
    baseline = store.computations.get(str(baseline_id))
    if not baseline:
        return None
    base_out = baseline.get("outputs", {})
    delta_cost = None
    delta_schedule = None
    if outputs.get("total_cost") is not None and base_out.get("total_cost") is not None:
        delta_cost = round(outputs["total_cost"] - base_out["total_cost"], 2)
    if outputs.get("duration_weeks") is not None and base_out.get("duration_weeks") is not None:
        delta_schedule = round(outputs["duration_weeks"] - base_out["duration_weeks"], 4)
    return {"baseline_computation_id": baseline_id, "cost_delta": delta_cost, "schedule_weeks_delta": delta_schedule}


# ---------------------------------------------------------------------------
# score_confidence
# ---------------------------------------------------------------------------
CONFIDENCE_POLICY = {
    "tier_weight": {"T1": 1.0, "T2": 0.85, "T3": 0.40, "T4": 0.10},
    "reliability_multiplier": {"HIGH": 1.0, "MEDIUM": 0.8, "LOW": 0.5},
    "flag_penalty": {"LOW": 0.05, "MEDIUM": 0.15, "HIGH": 0.30},
    "exponents": {"evidence_quality": 0.35, "completeness": 0.30, "agreement": 0.15, "uncertainty": 0.20},
    "bands": {"HIGH_min": 0.80, "MEDIUM_min": 0.55},
}


def score_confidence(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    mode = args.get("mode")
    if mode == "GATE":
        gates = args.get("gate_inputs") or []
        if not gates:
            raise StoreValidationError("GATE mode requires gate_inputs")
        return {"results": [_score_gate(g) for g in gates]}
    if mode == "DECISION":
        dims = args.get("dimension_results") or []
        if not dims:
            raise StoreValidationError("DECISION mode requires dimension_results")
        scored = [(d.get("gate_id"), d.get("score"), d.get("band")) for d in dims]
        scored = [s for s in scored if s[1] is not None]
        if not scored:
            return {"decision": {"score": None, "band": "NOT_COMPUTED", "bounded_by": "NO_SCORE"}}
        bounded_by, score, _band_name = min(scored, key=lambda s: s[1])
        return {"decision": {"score": round(float(score), 4), "band": _band(score), "bounded_by": bounded_by}}
    raise StoreValidationError("mode must be GATE or DECISION")


def _score_gate(gate_input: dict[str, Any]) -> dict[str, Any]:
    gate_id = gate_input.get("gate_id")
    items = gate_input.get("items") or []
    if not items:
        raise StoreValidationError("ConfidenceInputs.items must not be empty")
    weights = CONFIDENCE_POLICY["tier_weight"]
    reliability = CONFIDENCE_POLICY["reliability_multiplier"]
    penalties = CONFIDENCE_POLICY["flag_penalty"]
    exponents = CONFIDENCE_POLICY["exponents"]

    quality_sum = 0.0
    checked = 0
    missing_mandatory = False
    has_t12 = False
    for item in items:
        mandatory = bool(item.get("mandatory"))
        is_checked = bool(item.get("checked"))
        best = item.get("best_evidence")
        if is_checked:
            checked += 1
        if best:
            tier = best.get("tier")
            rel = best.get("source_reliability")
            quality_sum += weights.get(tier, 0.0) * reliability.get(rel, 0.0)
            if tier in {"T1", "T2"}:
                has_t12 = True
        elif mandatory:
            missing_mandatory = True
        if mandatory and not is_checked:
            missing_mandatory = True

    evidence_quality = quality_sum / len(items)
    completeness = checked / len(items)
    agreeing = int(gate_input.get("independent_agreeing_records", 0))
    disagreeing = int(gate_input.get("disagreeing_records", 0))
    if agreeing + disagreeing == 0:
        agreement = 0.0
    else:
        agreement = min(1.0, agreeing / 2.0) * (1.0 - disagreeing / (agreeing + disagreeing))

    flags = gate_input.get("technical_uncertainty_flags") or []
    uncertainty = max(0.0, 1.0 - sum(penalties.get(f.get("severity"), 0.0) for f in flags))

    score = _geomean(evidence_quality, completeness, agreement, uncertainty, exponents)

    caps_applied: list[str] = []
    determination_mode = gate_input.get("determination_mode")
    if missing_mandatory and determination_mode != "STATUS_FAIL":
        score = min(score, 0.49)
        caps_applied.append("MISSING_MANDATORY_ITEM")
    if not has_t12:
        score = min(score, 0.30)
        caps_applied.append("NO_T1_T2_EVIDENCE")
    if gate_input.get("unresolved_conflict"):
        score = min(score, 0.40)
        caps_applied.append("UNRESOLVED_CONFLICT")
    if gate_id == "G1_AVAILABILITY" and not gate_input.get("has_t1_verification"):
        score = min(score, 0.35)
        caps_applied.append("G1_NO_T1_VERIFICATION")
    if gate_id == "G2_TECHNICAL" and not gate_input.get("has_unit_level_evidence"):
        score = min(score, 0.50)
        caps_applied.append("G2_NO_UNIT_LEVEL_EVIDENCE")

    if gate_input.get("agent_failed"):
        return {
            "gate_id": gate_id,
            "score": None,
            "band": "NOT_COMPUTED",
            "components": {},
            "caps_applied": caps_applied,
            "drivers": ["agent_failed"],
            "calibration_status": "UNCALIBRATED",
            "score_source": "SCORER_TOOL",
        }

    drivers = [
        f"evidence_quality={evidence_quality:.3f}",
        f"completeness={completeness:.3f}",
        f"agreement={agreement:.3f}",
        f"uncertainty={uncertainty:.3f}",
    ]
    return {
        "gate_id": gate_id,
        "score": round(score, 4),
        "band": _band(score),
        "components": {
            "evidence_quality": round(evidence_quality, 4),
            "completeness": round(completeness, 4),
            "agreement": round(agreement, 4),
            "uncertainty": round(uncertainty, 4),
        },
        "caps_applied": caps_applied,
        "drivers": drivers,
        "calibration_status": "UNCALIBRATED",
        "score_source": "SCORER_TOOL",
    }


def _geomean(q: float, c: float, a: float, u: float, exponents: dict[str, float]) -> float:
    if min(q, c, a, u) <= 0:
        return 0.0
    return (q ** exponents["evidence_quality"]) * (c ** exponents["completeness"]) * (a ** exponents["agreement"]) * (u ** exponents["uncertainty"])


def _band(score: float | None) -> str:
    if score is None:
        return "NOT_COMPUTED"
    if score >= CONFIDENCE_POLICY["bands"]["HIGH_min"]:
        return "HIGH"
    if score >= CONFIDENCE_POLICY["bands"]["MEDIUM_min"]:
        return "MEDIUM"
    return "LOW"


# ---------------------------------------------------------------------------
# propose_update / create_handoff
# ---------------------------------------------------------------------------
_ENTITY_FOR_TYPE = {
    "Equipment": "Equipment",
    "EquipmentSpecification": "EquipmentSpecification",
    "EquipmentCondition": "EquipmentCondition",
    "OwnershipRecord": "OwnershipRecord",
    "TransferAuthorization": "TransferAuthorization",
    "SupplierQuotation": "SupplierQuotation",
    "InspectionRecord": "InspectionRecord",
    "ProjectRequirement": "ProjectRequirement",
    "Project": "Project",
}


def propose_update(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    updates = args.get("updates")
    if not isinstance(updates, list) or not updates:
        raise StoreValidationError("updates must contain at least one item")
    if len(updates) > 50:
        raise StoreValidationError("updates must contain at most 50 items")
    results = []
    for update in updates:
        results.append(_apply_update(store, update))
    return {"results": results}


def _apply_update(store: InMemoryStore, update: dict[str, Any]) -> dict[str, Any]:
    entity_type = update.get("entity_type")
    entity_id = update.get("entity_id")
    field = update.get("field")
    update_id = update.get("update_id") or f"UPD-{abs(hash((entity_type, entity_id, field))) % 10**8:08d}"
    if not entity_type or not entity_id or not field:
        raise StoreValidationError("entity_type, entity_id and field are required")

    try:
        current = store.get_record(str(entity_type), str(entity_id))["record"]
    except UnknownEntityError:
        return {"update_id": update_id, "disposition": "REJECTED", "reason": "UNKNOWN_ENTITY", "record_version_after": None, "conflict_handoff_id": None}

    existing_value = current.get(field)
    existing_status = _verification_status_for(current, field)
    if update.get("existing_value") is not None and not _loose_equal(update.get("existing_value"), existing_value):
        return {"update_id": update_id, "disposition": "REJECTED", "reason": "STALE_BASE", "record_version_after": current.get("record_version"), "conflict_handoff_id": None}

    if existing_status == "VERIFIED":
        conflict_id = f"HND-{abs(hash((entity_id, field))) % 10**8:08d}"
        store.append_handoff(
            {
                "handoff_id": conflict_id,
                "reason_code": "UNRESOLVED_CONTRADICTION",
                "required_role": "DATA_STEWARD",
                "blocking_gate": "NONE",
                "question": f"Proposed update to VERIFIED field {field} on {entity_type}:{entity_id} was recorded as a conflict.",
                "status": "OPEN",
                "created_by": "system",
            }
        )
        return {"update_id": update_id, "disposition": "CONFLICT_RECORDED", "reason": "FIELD_IS_VERIFIED", "record_version_after": current.get("record_version"), "conflict_handoff_id": conflict_id}

    new_tier = _best_tier_for_evidence(store, update.get("evidence_ids") or [])
    existing_tier = _best_tier_for_record_field(store, current, field)
    if existing_value is None:
        disposition = "ACCEPTED_UNVERIFIED"
    elif TIER_RANK.get(new_tier or "", 0) > TIER_RANK.get(existing_tier or "", 0):
        disposition = "REPLACED_LOWER_TIER"
    else:
        return {"update_id": update_id, "disposition": "REJECTED", "reason": "NOT_HIGHER_TIER", "record_version_after": current.get("record_version"), "conflict_handoff_id": None}

    updated = copy.deepcopy(current)
    updated[field] = update.get("proposed_value")
    if isinstance(updated.get(field), dict):
        updated[field]["evidence_ids"] = update.get("evidence_ids", [])
        updated[field]["epistemic_status"] = update.get("epistemic_status", "EXTRACTED")
        updated[field]["verification_status"] = "UNVERIFIED"
        if disposition == "REPLACED_LOWER_TIER" and existing_value is not None:
            updated[field].setdefault("alternates", [])
    updated["updated_at"] = _utc_now()
    saved = store.put_record(str(entity_type), str(entity_id), updated)
    return {"update_id": update_id, "disposition": disposition, "reason": None, "record_version_after": saved.get("record_version"), "conflict_handoff_id": None}


def _verification_status_for(record: dict[str, Any], field: str) -> str | None:
    value = record.get(field)
    if isinstance(value, dict):
        return value.get("verification_status")
    return None


def _best_tier_for_evidence(store: InMemoryStore, evidence_ids: list[str]) -> str | None:
    tiers = []
    for eid in evidence_ids:
        try:
            tiers.append(store.get_evidence(eid).get("evidence_tier"))
        except EvidenceUnresolvableError:
            continue
    return max(tiers, key=lambda t: TIER_RANK.get(t or "", 0)) if tiers else None


def _best_tier_for_record_field(store: InMemoryStore, record: dict[str, Any], field: str) -> str | None:
    value = record.get(field)
    if isinstance(value, dict):
        return _best_tier_for_evidence(store, value.get("evidence_ids") or [])
    return None


def create_handoff(store: InMemoryStore, args: dict[str, Any]) -> dict[str, Any]:
    required = ["created_by", "reason_code", "required_role", "blocking_gate", "question"]
    missing = [field for field in required if not args.get(field)]
    if missing:
        raise StoreValidationError(f"missing required fields: {', '.join(missing)}")
    if args.get("created_by") != "orchestrator":
        raise StoreValidationError("created_by must be 'orchestrator'")
    if len(str(args.get("question", ""))) < 10:
        raise StoreValidationError("question must be at least 10 characters")

    equipment = tuple(args.get("equipment_ids") or [])
    for existing in store.handoffs.values():
        if (
            existing.get("status") == "OPEN"
            and existing.get("reason_code") == args.get("reason_code")
            and existing.get("required_role") == args.get("required_role")
            and existing.get("blocking_gate") == args.get("blocking_gate")
            and tuple(existing.get("equipment_ids") or []) == equipment
        ):
            return {"handoff_id": existing["handoff_id"], "status": "OPEN", "deduplicated_of": existing["handoff_id"]}

    handoff_id = args.get("handoff_id") or f"HND-{abs(hash((args.get('reason_code'), args.get('required_role'), equipment, _utc_now()))) % 10**8:08d}"
    handoff = {
        "handoff_id": handoff_id,
        "created_by": "orchestrator",
        "created_at": _utc_now(),
        "reason_code": args.get("reason_code"),
        "required_role": args.get("required_role"),
        "blocking_gate": args.get("blocking_gate"),
        "option_ids": args.get("option_ids") or [],
        "equipment_ids": list(equipment),
        "question": args.get("question"),
        "evidence_ids": args.get("evidence_ids") or [],
        "requested_artifact": args.get("requested_artifact"),
        "priority": args.get("priority") or "NORMAL",
        "due_by": args.get("due_by"),
        "status": "OPEN",
    }
    store.append_handoff(handoff)
    return {"handoff_id": handoff_id, "status": "OPEN", "deduplicated_of": None}


__all__ = [
    "validate_schema",
    "get_record",
    "search_records",
    "search_passages",
    "read_document_region",
    "validate_evidence",
    "compare_specifications",
    "reconcile_inventory",
    "compute_cost_schedule",
    "score_confidence",
    "propose_update",
    "create_handoff",
]
