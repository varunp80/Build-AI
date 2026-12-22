"""Agent 1: Cross-Site Asset Discovery.

Retrieval and identification only.  It never judges technical compatibility,
condition, ownership or cost, never marks existence VERIFIED on a register, and
never invents equipment ids.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from buildcycle.agents.common import agent_result, check_item, confidence_item, finding, not_checked_item
from buildcycle.contracts.models import AgentRequest

_ATTR_FIELDS = ["manufacturer", "model", "serial_number", "tag_number", "recorded_location"]


async def run_discover_assets(request: dict[str, Any], tool_ctx) -> dict[str, Any]:
    req = AgentRequest.model_validate(deepcopy(request))
    demand = (req.constraints.demand_filter.model_dump() if req.constraints.demand_filter else {}) or {}
    equipment_class = demand.get("equipment_class")
    excluded = set(demand.get("excluded_project_ids") or [])
    errors: list[dict[str, Any]] = []

    filters: dict[str, Any] = {}
    if equipment_class:
        filters["equipment_class"] = equipment_class
    if excluded:
        filters["excluded_project_ids"] = sorted(excluded)

    equipment_records: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    checked: list[dict[str, Any]] = []
    not_checked: list[dict[str, Any]] = []
    evidence_all: list[str] = []
    confidence_items: list[dict[str, Any]] = []
    handoffs: list[dict[str, Any]] = []
    missing_information: list[dict[str, Any]] = []
    reconciliation_report: dict[str, Any] = {}
    unmatched_leads: list[str] = []

    if not equipment_class:
        not_checked.append(
            not_checked_item(
                "G1_DISCOVERY_SCOPE",
                "Cross-site equipment discovery skipped because equipment_class is missing.",
                "NOT_PROVIDED_IN_REQUEST",
                missing_item="equipment_class",
            )
        )
        missing_information.append(
            {
                "item": "equipment_class not specified in requirement or demand_filter; cannot safely match cross-site equipment.",
                "needed_for": "G1_AVAILABILITY",
                "suggested_source": "PROJECT_MANAGER",
            }
        )
        handoffs.append(
            {
                "reason_code": "REQUIREMENT_CONFIRMATION",
                "suggested_role": "PROJECT_MANAGER",
                "suggested_agent": None,
                "question": "Specify the required equipment_class before running cross-site equipment discovery.",
                "evidence_ids": [],
            }
        )
    else:
        try:
            search = await tool_ctx.call("search_records", {"entity_type": "Equipment", "filters": filters, "limit": 100})
            equipment_records = search.get("records", [])
        except Exception as exc:  # noqa: BLE001
            errors.append(_tool_error("search_records", exc))

    for equipment in equipment_records:
        equipment_id = equipment.get("equipment_id")
        if not equipment_id:
            unmatched_leads.append(str(equipment.get("asset_record_id") or equipment.get("record_id") or "unmapped"))
            continue

        extracted: list[dict[str, Any]] = []
        candidate_evidence: list[str] = []
        for field in _ATTR_FIELDS:
            attr = equipment.get(field)
            if not isinstance(attr, dict):
                continue
            eids = [e for e in attr.get("evidence_ids", []) if isinstance(e, str) and e]
            if not eids:
                continue
            meta = await _evidence_meta(tool_ctx, eids)
            tier = _best_tier(meta)
            built = finding(
                f"FND-{equipment_id}-{field}",
                equipment_id,
                field,
                value=attr.get("value"),
                unit=attr.get("unit"),
                evidence_ids=eids,
                evidence_tier=tier,
                verification_status=attr.get("verification_status", "UNVERIFIED"),
                epistemic_status=attr.get("epistemic_status", "EXTRACTED"),
                premises=attr.get("premises") or [],
                method=attr.get("method") or "asset_record",
            )
            if built is not None:
                extracted.append(built)
                candidate_evidence.extend(eids)

        asset_records: list[dict[str, Any]] = []
        try:
            asset_search = await tool_ctx.call(
                "search_records", {"entity_type": "AssetRecord", "filters": {"equipment_id": equipment_id}, "limit": 100}
            )
            asset_records = asset_search.get("records", [])
        except Exception as exc:  # noqa: BLE001
            errors.append(_tool_error("search_records(AssetRecord)", exc))

        cluster_rel = None
        if asset_records:
            try:
                rec = await tool_ctx.call(
                    "reconcile_inventory",
                    {
                        "asset_record_ids": [r.get("asset_record_id") for r in asset_records if r.get("asset_record_id")],
                        "as_of": req.constraints.as_of_date if hasattr(req.constraints, "as_of_date") else None,
                    },
                )
                reconciliation_report = rec
                for cluster in rec.get("clusters", []):
                    if set(cluster.get("record_ids", [])) & {r.get("asset_record_id") for r in asset_records}:
                        cluster_rel = cluster.get("relation")
            except Exception as exc:  # noqa: BLE001
                errors.append(_tool_error("reconcile_inventory", exc))

        identification_status = _identification_status(equipment, asset_records, cluster_rel)
        availability = await _get_availability(tool_ctx, equipment_id, errors)
        existence_status = "NOT_VERIFIED"
        availability_status = "UNKNOWN"
        existence_eids: list[str] = []
        availability_eids: list[str] = []
        if availability:
            ex = availability.get("existence") or {}
            av = availability.get("availability") or {}
            existence_status = ex.get("status", "NOT_VERIFIED")
            availability_status = av.get("status", "UNKNOWN")
            existence_eids = [e for e in ex.get("evidence_ids", []) if isinstance(e, str) and e]
            availability_eids = [e for e in av.get("evidence_ids", []) if isinstance(e, str) and e]

            # Validate existence evidence tier & freshness window
            ex_meta = await _evidence_meta(tool_ctx, existence_eids)
            has_real_t1 = any(
                m.get("resolves") and m.get("hash_ok", True) and m.get("tier") == "T1"
                for m in ex_meta.values()
            )
            max_age = req.constraints.physical_verification_max_age_days
            if existence_status == "VERIFIED" and max_age is not None:
                age_days = ex.get("age_days_at_as_of")
                if age_days is not None and age_days > max_age:
                    existence_status = "STALE_VERIFICATION"
                elif req.constraints.as_of_date and (ex.get("verified_at") or ex.get("observed_at")):
                    from buildcycle.store.memory import parse_date
                    as_of_d = parse_date(req.constraints.as_of_date)
                    ver_d = parse_date(ex.get("verified_at") or ex.get("observed_at"))
                    if as_of_d and ver_d and (as_of_d - ver_d).days > max_age:
                        existence_status = "STALE_VERIFICATION"

            if existence_status == "VERIFIED" and not has_real_t1:
                # Cannot recognise physical verification without valid T1 stored evidence
                existence_status = "NOT_VERIFIED"

            candidate_evidence.extend(existence_eids + availability_eids)
            if existence_status == "VERIFIED":
                findings.append(
                    finding(
                        f"FND-{equipment_id}-existence",
                        equipment_id,
                        "existence_status",
                        value=existence_status,
                        evidence_ids=existence_eids,
                        evidence_tier="T1",
                        verification_status="UNVERIFIED",
                        method="physical_verification",
                    )
                )  # type: ignore[arg-type]
            if availability_status == "RELEASE_CONFIRMED":
                av_meta = await _evidence_meta(tool_ctx, availability_eids)
                av_tier = _best_tier(av_meta) if av_meta else "T2"
                findings.append(
                    finding(
                        f"FND-{equipment_id}-availability",
                        equipment_id,
                        "availability_status",
                        value=availability_status,
                        evidence_ids=availability_eids,
                        evidence_tier=av_tier,
                        method="availability_record",
                    )
                )  # type: ignore[arg-type]

        quality_flags = _quality_flags(asset_records, cluster_rel)
        candidate = {
            "equipment_id": equipment_id,
            "asset_record_ids": [r.get("asset_record_id") for r in asset_records if r.get("asset_record_id")],
            "extracted_attributes": extracted,
            "identification_status": identification_status,
            "identification_basis": _identification_basis(equipment, asset_records),
            "existence_status": existence_status,
            "existence_evidence_ids": existence_eids,
            "availability_status": availability_status,
            "availability_evidence_ids": availability_eids,
            "record_quality_flags": quality_flags,
            "demand_filter_applied": filters,
        }
        candidates.append(candidate)
        evidence_all.extend(candidate_evidence)

        # G1 checks
        identity_ok = identification_status == "IDENTITY_CORROBORATED"
        t1_ok = existence_status == "VERIFIED"
        release_ok = availability_status == "RELEASE_CONFIRMED"
        id_ev = (
            existence_eids[0]
            if t1_ok and existence_eids
            else (availability_eids[0] if release_ok and availability_eids else (candidate_evidence[0] if candidate_evidence else None))
        )
        id_tier = "T1" if (t1_ok and existence_eids) else ("T2" if (release_ok and availability_eids) else "T3")
        for cid, ok, desc, reason, ev_id, ev_tier in [
            (f"CHK-{equipment_id}-IDENTITY", identity_ok, "Identity corroborated by independent records", "MISSING_DOCUMENT", id_ev, id_tier),
            (f"CHK-{equipment_id}-T1", t1_ok, "T1 physical verification within freshness window", "MISSING_DOCUMENT", existence_eids[0] if existence_eids else None, "T1"),
            (f"CHK-{equipment_id}-RELEASE", release_ok, "Custodian release confirmed", "MISSING_DOCUMENT", availability_eids[0] if availability_eids else None, "T2"),
        ]:
            if ok:
                checked.append(check_item(cid, desc))
            else:
                not_checked.append(not_checked_item(cid, desc, reason, equipment_id))
            confidence_items.append(
                confidence_item(
                    cid,
                    True,
                    checked=ok,
                    evidence_id=ev_id if ok else None,
                    tier=ev_tier if ok else "T3",
                    source_reliability="HIGH" if (ok and ev_tier in {"T1", "T2"}) else "MEDIUM",
                )
            )

        if existence_status != "VERIFIED":
            handoffs.append(
                {
                    "reason_code": "UNVERIFIED_PHYSICAL_AVAILABILITY",
                    "suggested_role": "CUSTODIAN",
                    "suggested_agent": None,
                    "question": f"Provide a dated physical verification with serial and photographs for {equipment_id}.",
                    "evidence_ids": existence_eids,
                }
            )
            missing_information.append(
                {"item": f"T1 physical verification for {equipment_id}", "needed_for": "G1_AVAILABILITY", "suggested_source": "CUSTODIAN"}
            )
        if availability_status != "RELEASE_CONFIRMED":
            missing_information.append(
                {"item": f"Custodian release confirmation for {equipment_id}", "needed_for": "G1_AVAILABILITY", "suggested_source": "CUSTODIAN"}
            )
        if identification_status == "IDENTITY_CONFLICTED":
            handoffs.append(
                {
                    "reason_code": "UNRESOLVED_CONTRADICTION",
                    "suggested_role": "DATA_STEWARD",
                    "suggested_agent": None,
                    "question": f"Resolve conflicting identity records for {equipment_id}.",
                    "evidence_ids": sorted(set(candidate_evidence)),
                }
            )
        if cluster_rel == "CONTRADICTORY":
            handoffs.append(
                {
                    "reason_code": "UNRESOLVED_CONTRADICTION",
                    "suggested_role": "DATA_STEWARD",
                    "suggested_agent": None,
                    "question": f"Resolve contradictory inventory records for {equipment_id}.",
                    "evidence_ids": sorted(set(candidate_evidence)),
                }
            )

    if not equipment_records:
        missing_information.append(
            {
                "item": f"No equipment records retrievable for class {equipment_class or 'ANY'}",
                "needed_for": "G1_AVAILABILITY",
                "suggested_source": "DATA_STEWARD",
            }
        )
        handoffs.append(
            {
                "reason_code": "UNRESOLVED_ENTITY",
                "suggested_role": "DATA_STEWARD",
                "suggested_agent": None,
                "question": f"No records were retrievable for equipment class {equipment_class or 'ANY'}.",
                "evidence_ids": [],
            }
        )

    gate = {
        "gate_id": "G1_AVAILABILITY",
        "checked": checked,
        "not_checked": not_checked,
        "findings": [f for f in findings if f],
        "evidence_ids": sorted(set(evidence_all)),
    }
    confidence_inputs = []
    if confidence_items:
        all_g1_ok = bool(candidates) and all(
            c["identification_status"] == "IDENTITY_CORROBORATED"
            and c["existence_status"] == "VERIFIED"
            and c["availability_status"] == "RELEASE_CONFIRMED"
            for c in candidates
        )
        det_mode = "STATUS_PASS" if all_g1_ok else "STATUS_UNRESOLVED"
        confidence_inputs.append(
            {
                "gate_id": "G1_AVAILABILITY",
                "determination_mode": det_mode,
                "items": confidence_items,
                "independent_agreeing_records": sum(
                    1 for c in candidates if c["identification_status"] == "IDENTITY_CORROBORATED"
                ),
                "disagreeing_records": sum(1 for c in candidates if c["identification_status"] == "IDENTITY_CONFLICTED"),
                "technical_uncertainty_flags": [],
                "unresolved_conflict": any(c["identification_status"] == "IDENTITY_CONFLICTED" for c in candidates),
                "has_t1_verification": any(c["existence_status"] == "VERIFIED" for c in candidates),
                "has_unit_level_evidence": any(c["existence_status"] == "VERIFIED" for c in candidates),
                "agent_failed": False,
            }
        )

    status = "COMPLETE" if equipment_records and not errors else "PARTIAL"
    return agent_result(
        req,
        status=status,
        gate_findings=[gate],
        payload={
            "candidates": candidates,
            "reconciliation_report": reconciliation_report,
            "unmatched_leads": unmatched_leads,
        },
        handoff_suggestions=handoffs,
        missing_information=missing_information,
        confidence_inputs=confidence_inputs,
        errors=errors,
        run_notes=(
            f"Retrieved {len(equipment_records)} equipment record(s); {len(candidates)} candidate(s). "
            "Identification only; no compatibility, condition, ownership or cost conclusion."
        ),
    )


async def _evidence_meta(tool_ctx, evidence_ids: list[str]) -> dict[str, dict[str, Any]]:
    if not evidence_ids:
        return {}
    try:
        resp = await tool_ctx.call("validate_evidence", {"claims": [{"evidence_id": eid} for eid in evidence_ids]})
        return {r.get("evidence_id"): r for r in resp.get("results", []) if isinstance(r, dict)}
    except Exception:  # noqa: BLE001
        return {}


def _best_tier(meta: dict[str, dict[str, Any]]) -> str:
    rank = {"T1": 4, "T2": 3, "T3": 2, "T4": 1}
    tiers = [r.get("tier") for r in meta.values() if r.get("tier")]
    return max(tiers, key=lambda t: rank.get(t, 0)) if tiers else "T3"


def _identification_status(equipment: dict[str, Any], asset_records: list[dict[str, Any]], cluster_rel: str | None) -> str:
    if cluster_rel == "CONTRADICTORY" or equipment.get("identification_status") == "IDENTITY_CONFLICTED":
        return "IDENTITY_CONFLICTED"
    serial = (equipment.get("serial_number") or {}).get("value") if isinstance(equipment.get("serial_number"), dict) else None
    corroborating = len(asset_records) + (1 if serial else 0)
    if equipment.get("identification_status") == "IDENTITY_CORROBORATED" or corroborating >= 2:
        return "IDENTITY_CORROBORATED"
    return "DOCUMENT_IDENTIFIED"


def _identification_basis(equipment: dict[str, Any], asset_records: list[dict[str, Any]]) -> list[str]:
    basis = []
    if equipment.get("serial_number"):
        basis.append("serial_number")
    if equipment.get("alternate_identifiers"):
        basis.append("alternate_identifiers")
    if asset_records:
        basis.append(f"asset_records={len(asset_records)}")
    return basis


def _quality_flags(asset_records: list[dict[str, Any]], cluster_rel: str | None) -> list[str]:
    flags: set[str] = set()
    for record in asset_records:
        for flag in record.get("quality_flags") or []:
            if flag in {"DUPLICATE", "INCOMPLETE", "CONTRADICTORY", "STALE_RECORD"}:
                flags.add(flag)
    if cluster_rel == "DUPLICATE":
        flags.add("DUPLICATE")
    elif cluster_rel == "CONTRADICTORY":
        flags.add("CONTRADICTORY")
    return sorted(flags)


async def _get_availability(tool_ctx, equipment_id: str, errors: list[dict[str, Any]]) -> dict[str, Any] | None:
    try:
        resp = await tool_ctx.call(
            "search_records",
            {"entity_type": "EquipmentAvailability", "filters": {"equipment_id": equipment_id}, "limit": 1},
        )
        records = resp.get("records", [])
        return records[0] if records else None
    except Exception as exc:  # noqa: BLE001
        errors.append(_tool_error("search_records(EquipmentAvailability)", exc))
        return None


def _tool_error(tool: str, exc: Exception) -> dict[str, Any]:
    return {
        "error_code": "TOOL_FAILURE",
        "message": str(exc),
        "retryable": True,
        "tool": tool,
        "field_errors": [],
        "what_could_not_be_determined": [tool],
    }
