"""Agent 3: Equipment Condition & Reuse Readiness.

Reports only what records show and what is missing.  It never certifies
equipment as safe or operational, never uses another serial's report, and never
estimates cost or remaining life.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any

from buildcycle.agents.common import agent_result, check_item, confidence_item, not_checked_item
from buildcycle.contracts.models import AgentRequest
from buildcycle.store.memory import parse_date

_REQUIRED_EVIDENCE = [
    "INSPECTION_REPORT",
    "MAINTENANCE_RECORD",
    "TEST_RECORD",
    "STORAGE_RECORD",
]

_INSPECTION_TYPE_ALIASES = {
    "INSPECTION_REPORT": "INSPECTION_REPORT",
    "PRE_REUSE": "INSPECTION_REPORT",
    "PHYSICAL_VERIFICATION": "INSPECTION_REPORT",
    "RECEIVING": "INSPECTION_REPORT",
    "OTHER": "INSPECTION_REPORT",
    "MAINTENANCE_RECORD": "MAINTENANCE_RECORD",
    "MAINTENANCE": "MAINTENANCE_RECORD",
    "TEST_RECORD": "TEST_RECORD",
    "ROUTINE_TEST": "TEST_RECORD",
    "FAT": "TEST_RECORD",
    "SAT": "TEST_RECORD",
    "COMMISSIONING": "TEST_RECORD",
    "LOAD_TEST": "TEST_RECORD",
    "THERMOGRAPHY": "TEST_RECORD",
    "PARTIAL_DISCHARGE": "TEST_RECORD",
    "OIL_ANALYSIS": "TEST_RECORD",
    "BATTERY_TEST": "TEST_RECORD",
    "STORAGE_RECORD": "STORAGE_RECORD",
    "STORAGE": "STORAGE_RECORD",
}


async def run_assess_condition(request: dict[str, Any], tool_ctx) -> dict[str, Any]:
    req = AgentRequest.model_validate(deepcopy(request))
    as_of = parse_date(req.constraints.as_of_date) or date.today()
    validity_days = req.constraints.inspection_validity_days or 180
    errors: list[dict[str, Any]] = []

    conditions: list[dict[str, Any]] = []
    checked: list[dict[str, Any]] = []
    not_checked: list[dict[str, Any]] = []
    confidence_items: list[dict[str, Any]] = []
    handoffs: list[dict[str, Any]] = []
    missing_information: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    evidence_all: list[str] = []
    any_defect = False
    any_stale = False

    for equipment_id in req.equipment_ids:
        condition_records: list[dict[str, Any]] = []
        try:
            resp = await tool_ctx.call(
                "search_records",
                {"entity_type": "EquipmentCondition", "filters": {"equipment_id": equipment_id}, "limit": 5},
            )
            condition_records = resp.get("records", [])
        except Exception as exc:  # noqa: BLE001
            errors.append(_tool_error("search_records(EquipmentCondition)", exc))

        inspection_records: list[dict[str, Any]] = []
        try:
            resp = await tool_ctx.call(
                "search_records",
                {"entity_type": "InspectionRecord", "filters": {"equipment_id": equipment_id}, "limit": 100},
            )
            inspection_records = resp.get("records", [])
        except Exception as exc:  # noqa: BLE001
            errors.append(_tool_error("search_records(InspectionRecord)", exc))

        base_condition = condition_records[-1] if condition_records else {}
        inventory = _build_inventory(inspection_records, as_of, validity_days)
        defects = _collect_defects(inspection_records)
        records_missing = [item["evidence_type"] for item in inventory if not item["present"]]
        if not condition_records:
            records_missing.append("EQUIPMENT_CONDITION_RECORD")
        for missing in records_missing:
            not_checked.append(
                not_checked_item(
                    f"CHK-{equipment_id}-{missing}",
                    f"Evidence type {missing} is not present for {equipment_id}",
                    "MISSING_DOCUMENT",
                    missing,
                )
            )
            confidence_items.append(confidence_item(f"CHK-{equipment_id}-{missing}", True, checked=False))
            missing_information.append(
                {"item": f"{missing} for {equipment_id}", "needed_for": "G3_CONDITION", "suggested_source": "SITE_ENGINEER"}
            )
        for item in inventory:
            if item["present"]:
                checked.append(
                    check_item(
                        f"CHK-{equipment_id}-{item['evidence_type']}",
                        f"Evidence type {item['evidence_type']} is present for {equipment_id}",
                    )
                )
                confidence_items.append(
                    confidence_item(
                        f"CHK-{equipment_id}-{item['evidence_type']}",
                        True,
                        checked=True,
                        evidence_id=(item.get("evidence_ids") or [None])[0],
                        tier="T1" if item["validity_status"] == "CURRENT" else "T2",
                        source_reliability="HIGH",
                    )
                )
                evidence_all.extend(item.get("evidence_ids") or [])
            if item.get("validity_status") == "STALE":
                any_stale = True
        if defects:
            any_defect = True
        for defect in defects:
            evidence_all.extend(defect.get("evidence_ids") or [])

        readiness = base_condition.get("readiness_classification") or _classify(
            condition_records, inspection_records, inventory, defects, validity_days
        )
        lifecycle = base_condition.get("lifecycle_state") or "UNKNOWN"
        warranty = base_condition.get("warranty_report") or {
            "warranty_documented": "UNKNOWN",
            "start": None,
            "expiry": None,
            "relocation_conditions_as_written": [],
            "evidence_ids": [],
        }

        default_ts = as_of.isoformat() + "T00:00:00Z"
        origin_val = req.data_origin.value if hasattr(req.data_origin, "value") else req.data_origin
        condition = {
            "condition_id": base_condition.get("condition_id") or f"CON-{equipment_id}",
            "equipment_id": equipment_id,
            "as_of": base_condition.get("as_of") or default_ts,
            "lifecycle_state": lifecycle,
            "readiness_classification": readiness,
            "evidence_inventory": inventory,
            "defects": defects,
            "refurbishment_scope": base_condition.get("refurbishment_scope") or [],
            "warranty_report": warranty,
            "records_missing": records_missing,
            "record_version": base_condition.get("record_version") or 1,
            "data_origin": base_condition.get("data_origin") or origin_val,
            "created_at": base_condition.get("created_at") or default_ts,
            "updated_at": base_condition.get("updated_at") or default_ts,
        }
        conditions.append(condition)

        for defect in defects:
            findings.append(
                {
                    "finding_id": f"FND-{equipment_id}-defect-{abs(hash(defect['description'])) % 10000}",
                    "subject_id": equipment_id,
                    "attribute": "defect",
                    "value": defect["description"],
                    "unit": None,
                    "epistemic_status": "EXTRACTED",
                    "evidence_ids": defect.get("evidence_ids") or [],
                    "evidence_tier": "T2",
                    "verification_status": "UNVERIFIED",
                    "premises": [],
                    "method": "inspection_record",
                }
            )

        if readiness in {"REQUIRES_INSPECTION", "INSUFFICIENT_INFORMATION"}:
            handoffs.append(
                {
                    "reason_code": "MISSING_TEST_OR_INSPECTION_DOCS",
                    "suggested_role": "SITE_ENGINEER",
                    "suggested_agent": None,
                    "question": f"Provide current inspection, maintenance and test records for {equipment_id}.",
                    "evidence_ids": sorted(set(evidence_all)),
                }
            )
        if readiness == "REQUIRES_REFURBISHMENT":
            handoffs.append(
                {
                    "reason_code": "ENGINEERING_SIGNOFF_REQUIRED",
                    "suggested_role": "SITE_ENGINEER",
                    "suggested_agent": None,
                    "question": f"Confirm the refurbishment scope and re-test hold points for {equipment_id}.",
                    "evidence_ids": sorted(set(evidence_all)),
                }
            )
        if readiness == "NOT_RECOMMENDED":
            handoffs.append(
                {
                    "reason_code": "ENGINEERING_SIGNOFF_REQUIRED",
                    "suggested_role": "ELECTRICAL_ENGINEER",
                    "suggested_agent": None,
                    "question": f"Review the evidenced damage or failed tests for {equipment_id}.",
                    "evidence_ids": sorted(set(evidence_all)),
                }
            )

    gate = {
        "gate_id": "G3_CONDITION",
        "checked": checked,
        "not_checked": not_checked,
        "findings": [f for f in findings if f.get("evidence_ids")],
        "evidence_ids": sorted(set(evidence_all)),
    }
    confidence_inputs = []
    if confidence_items:
        if conditions and all(c["readiness_classification"] == "READY_FOR_REUSE" for c in conditions) and not not_checked:
            det_mode = "STATUS_PASS"
        elif any(c["readiness_classification"] == "NOT_RECOMMENDED" for c in conditions):
            det_mode = "STATUS_FAIL"
        else:
            det_mode = "STATUS_UNRESOLVED"
        confidence_inputs.append(
            {
                "gate_id": "G3_CONDITION",
                "determination_mode": det_mode,
                "items": confidence_items,
                "independent_agreeing_records": sum(1 for c in conditions if c["readiness_classification"] == "READY_FOR_REUSE"),
                "disagreeing_records": 0,
                "technical_uncertainty_flags": (
                    [{"flag": "STALE_INSPECTION", "severity": "MEDIUM"}] if any_stale else []
                ),
                "unresolved_conflict": False,
                "has_t1_verification": any(
                    item["validity_status"] == "CURRENT" for c in conditions for item in c["evidence_inventory"]
                ),
                "has_unit_level_evidence": True,
                "agent_failed": False,
            }
        )

    status = "COMPLETE" if conditions and not not_checked else "PARTIAL"
    return agent_result(
        req,
        status=status,
        gate_findings=[gate],
        payload={"conditions": conditions},
        handoff_suggestions=handoffs,
        missing_information=missing_information,
        confidence_inputs=confidence_inputs,
        errors=errors,
        run_notes=(
            f"Classified {len(conditions)} equipment record(s). "
            "Readiness reflects documented evidence only; no safety or operational certification."
        ),
    )


def _build_inventory(inspections: list[dict[str, Any]], as_of: date, validity_days: int) -> list[dict[str, Any]]:
    inventory: list[dict[str, Any]] = []
    for inspection in inspections:
        performed = parse_date(inspection.get("performed_at"))
        valid_until = parse_date(inspection.get("valid_until")) or (
            performed.replace() + __import__("datetime").timedelta(days=validity_days) if performed else None
        )
        if valid_until is None:
            validity = "UNKNOWN"
        elif valid_until < as_of:
            validity = "STALE"
        else:
            validity = "CURRENT"
        performed_by = inspection.get("performed_by") or {}
        inventory.append(
            {
                "evidence_type": _INSPECTION_TYPE_ALIASES.get(
                    inspection.get("inspection_type", "OTHER"),
                    inspection.get("inspection_type", "OTHER"),
                ),
                "present": True,
                "inspection_record_id": inspection.get("inspection_record_id"),
                "issuer": performed_by.get("name") if isinstance(performed_by, dict) else None,
                "date": performed.isoformat() if performed else None,
                "covers_this_unit": "YES" if inspection.get("serial_observed") else "UNKNOWN",
                "validity_status": validity,
                "evidence_ids": inspection.get("evidence_ids") or [],
            }
        )
    present_types = {item["evidence_type"] for item in inventory}
    for expected in _REQUIRED_EVIDENCE:
        if expected not in present_types:
            inventory.append(
                {
                    "evidence_type": expected,
                    "present": False,
                    "inspection_record_id": None,
                    "issuer": None,
                    "date": None,
                    "covers_this_unit": "UNKNOWN",
                    "validity_status": "UNKNOWN",
                    "evidence_ids": [],
                }
            )
    return inventory


def _collect_defects(inspections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    defects: list[dict[str, Any]] = []
    for inspection in inspections:
        for item in inspection.get("findings") or []:
            severity = item.get("severity")
            status = item.get("status", "UNKNOWN")
            if severity in {"MAJOR", "CRITICAL"} and status != "CLOSED":
                defects.append(
                    {
                        "description": item.get("description", "Unspecified defect"),
                        "basis": "EVIDENCED",
                        "evidence_ids": inspection.get("evidence_ids") or [],
                    }
                )
    return defects


def _classify(
    condition_records: list[dict[str, Any]],
    inspections: list[dict[str, Any]],
    inventory: list[dict[str, Any]],
    defects: list[dict[str, Any]],
    validity_days: int,
) -> str:
    if any(i.get("result") == "FAIL" for i in inspections):
        return "NOT_RECOMMENDED"
    if defects:
        return "REQUIRES_REFURBISHMENT"
    if not condition_records or not inspections:
        return "INSUFFICIENT_INFORMATION"
    current = [item for item in inventory if item["validity_status"] == "CURRENT"]
    if current and not defects:
        return "READY_FOR_REUSE"
    if any(item["validity_status"] == "STALE" for item in inventory):
        return "REQUIRES_INSPECTION"
    return "INSUFFICIENT_INFORMATION"


def _tool_error(tool: str, exc: Exception) -> dict[str, Any]:
    return {
        "error_code": "TOOL_FAILURE",
        "message": str(exc),
        "retryable": True,
        "tool": tool,
        "field_errors": [],
        "what_could_not_be_determined": [tool],
    }
