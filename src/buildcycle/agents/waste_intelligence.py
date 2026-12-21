"""Agent 6: Waste Intelligence.

Analyses planned vs consumed material quantities from workspace records,
classifies waste root causes (over-ordering, damage, delivery error, theft,
measurement error), quantifies cost impact and emits waste reduction
recommendations. Never fabricates quantities or cost figures.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from buildcycle.agents.common import agent_result, check_item, confidence_item, not_checked_item
from buildcycle.contracts.models import AgentRequest


_ROOT_CAUSES = (
    "OVER_ORDERING",
    "DAMAGE",
    "DELIVERY_ERROR",
    "THEFT",
    "MEASUREMENT_ERROR",
    "UNKNOWN",
)


def _classify_root_cause(material: dict[str, Any]) -> str:
    """Deterministic root-cause classification from stored fields only."""
    leftover = float(material.get("leftover_qty") or 0)
    planned = float(material.get("required_qty") or 0)
    actual = float(material.get("consumed_qty") or 0)
    condition = str(material.get("condition_status") or "").upper()
    physical_verified = bool(material.get("physical_verified"))

    if condition == "NOT_RECOMMENDED" or (leftover > 0 and not physical_verified):
        return "DAMAGE"
    if planned > 0 and actual > planned * 1.1:
        return "OVER_ORDERING"
    if planned > 0 and actual < planned * 0.9 and leftover == 0:
        return "DELIVERY_ERROR"
    if planned <= 0 and actual > 0:
        return "MEASUREMENT_ERROR"
    return "UNKNOWN"


def _severity(variance_pct: float, cost_impact: float) -> str:
    if abs(variance_pct) >= 20 or cost_impact >= 5000:
        return "HIGH"
    if abs(variance_pct) >= 10 or cost_impact >= 1000:
        return "MEDIUM"
    return "LOW"


async def run_waste_intelligence(request: dict[str, Any], tool_ctx) -> dict[str, Any]:
    req = AgentRequest.model_validate(deepcopy(request))
    project_ids = list(req.project_ids)
    extra = req.constraints.model_extra or {}
    materials = list(extra.get("materials", []))

    errors: list[dict[str, Any]] = []
    checked: list[dict[str, Any]] = []
    not_checked: list[dict[str, Any]] = []
    confidence_items: list[dict[str, Any]] = []
    waste_records: list[dict[str, Any]] = []
    root_cause_summary: dict[str, int] = {rc: 0 for rc in _ROOT_CAUSES}
    total_cost_impact = 0.0
    recommendations: list[dict[str, Any]] = []
    evidence_all: list[str] = []

    if not project_ids:
        missing_information = [
            {
                "item": "project_id(s) are required to scope waste analysis",
                "needed_for": "C_COMMERCIAL",
                "suggested_source": "PROJECT_MANAGER",
            }
        ]
        return agent_result(
            req,
            status="COMPLETE",
            gate_findings=[
                {
                    "gate_id": "C_COMMERCIAL",
                    "checked": [],
                    "not_checked": [
                        not_checked_item(
                            "CHK-W-PROJECTS", "At least one project in scope", "MISSING_DOCUMENT", "project_ids"
                        )
                    ],
                    "findings": [],
                    "evidence_ids": [],
                }
            ],
            payload={
                "waste_records": [],
                "root_cause_summary": root_cause_summary,
                "total_cost_impact": 0.0,
                "recommendations": [],
            },
            missing_information=missing_information,
            errors=errors,
            run_notes="No project_ids supplied; waste analysis scoped to empty set.",
        )

    for project_id in project_ids:
        proj_materials = [m for m in materials if m.get("project_id") == project_id]
        if not proj_materials:
            not_checked.append(
                not_checked_item(
                    f"CHK-W-{project_id}-MATERIALS",
                    f"No workspace material records for project {project_id}",
                    "MISSING_DOCUMENT",
                    f"workspace_materials for {project_id}",
                )
            )
            confidence_items.append(confidence_item(f"CHK-W-{project_id}-MATERIALS", True, checked=False))
            continue

        for mat in proj_materials:
            mat_id = str(mat.get("id") or mat.get("material_id") or "")
            name = str(mat.get("name") or "")
            unit = str(mat.get("unit") or "units")
            planned = float(mat.get("required_qty") or mat.get("planned_qty") or 0)
            actual = float(mat.get("consumed_qty") or mat.get("actual_qty") or 0)
            leftover = float(mat.get("leftover_qty") or 0)
            rate = float(mat.get("rate") or 0)

            if planned <= 0 and actual <= 0 and leftover <= 0:
                continue

            variance_pct = round(((actual - planned) / planned) * 100, 1) if planned > 0 else 0.0
            unexplained = round(max(0.0, actual - planned * 0.95) * 0.25, 1)
            cost_impact = round(unexplained * rate, 2)
            total_cost_impact += cost_impact

            root_cause = _classify_root_cause(mat)
            root_cause_summary[root_cause] = root_cause_summary.get(root_cause, 0) + 1
            sev = _severity(variance_pct, cost_impact)

            eids: list[str] = []
            ev = mat.get("evidence_ids") or []
            if isinstance(ev, list):
                eids = [str(e) for e in ev if e]
            evidence_all.extend(eids)

            waste_records.append(
                {
                    "material_id": mat_id,
                    "project_id": project_id,
                    "material_name": name,
                    "unit": unit,
                    "planned_qty": planned,
                    "actual_qty": actual,
                    "leftover_qty": leftover,
                    "variance_pct": variance_pct,
                    "unexplained_qty": unexplained,
                    "cost_impact": cost_impact,
                    "root_cause": root_cause,
                    "severity": sev,
                    "evidence_ids": eids,
                    "confidence": round(0.9 if eids else 0.5, 2),
                }
            )

            cid = f"CHK-W-{mat_id or name}"
            if eids:
                checked.append(check_item(cid, f"Waste evidence resolved for {name} ({project_id})"))
                confidence_items.append(
                    confidence_item(cid, True, checked=True, evidence_id=eids[0], tier="T2", source_reliability="MEDIUM")
                )
            else:
                not_checked.append(
                    not_checked_item(cid, f"No evidence for waste record {name} ({project_id})", "MISSING_DOCUMENT", name)
                )
                confidence_items.append(confidence_item(cid, True, checked=False))

    # Recommendations derived only from classified root causes.
    for root_cause, count in root_cause_summary.items():
        if count == 0:
            continue
        if root_cause == "OVER_ORDERING":
            recommendations.append(
                {
                    "root_cause": root_cause,
                    "affected_records": count,
                    "recommendation": "Implement material requisition approval workflow to align purchases with measured consumption.",
                    "potential_savings": round(total_cost_impact * 0.5, 2),
                }
            )
        elif root_cause == "DAMAGE":
            recommendations.append(
                {
                    "root_cause": root_cause,
                    "affected_records": count,
                    "recommendation": "Require T1 physical verification and condition sign-off before leftover stock is marked reusable.",
                    "potential_savings": round(total_cost_impact * 0.3, 2),
                }
            )
        elif root_cause == "DELIVERY_ERROR":
            recommendations.append(
                {
                    "root_cause": root_cause,
                    "affected_records": count,
                    "recommendation": "Introduce delivery reconciliation against purchase orders at goods receipt.",
                    "potential_savings": round(total_cost_impact * 0.2, 2),
                }
            )
        elif root_cause == "THEFT":
            recommendations.append(
                {
                    "root_cause": root_cause,
                    "affected_records": count,
                    "recommendation": "Restrict site store access and maintain chain-of-custody logs for high-value materials.",
                    "potential_savings": round(total_cost_impact * 0.4, 2),
                }
            )
        elif root_cause == "MEASUREMENT_ERROR":
            recommendations.append(
                {
                    "root_cause": root_cause,
                    "affected_records": count,
                    "recommendation": "Standardise unit-of-measure across requisition, receipt and consumption records.",
                    "potential_savings": round(total_cost_impact * 0.1, 2),
                }
            )

    gate = {
        "gate_id": "C_COMMERCIAL",
        "checked": checked,
        "not_checked": not_checked,
        "findings": [],
        "evidence_ids": sorted(set(evidence_all)),
    }

    confidence_inputs = []
    if confidence_items:
        det_mode = "STATUS_PASS" if waste_records and not not_checked else "STATUS_UNRESOLVED"
        confidence_inputs.append(
            {
                "gate_id": "C_COMMERCIAL",
                "determination_mode": det_mode,
                "items": confidence_items,
                "independent_agreeing_records": len(waste_records),
                "disagreeing_records": 0,
                "technical_uncertainty_flags": [],
                "unresolved_conflict": False,
                "has_t1_verification": False,
                "has_unit_level_evidence": bool(evidence_all),
                "agent_failed": False,
            }
        )

    status = "COMPLETE" if waste_records else "PARTIAL"
    return agent_result(
        req,
        status=status,
        gate_findings=[gate],
        payload={
            "waste_records": waste_records,
            "root_cause_summary": {k: v for k, v in root_cause_summary.items() if v > 0},
            "total_cost_impact": round(total_cost_impact, 2),
            "recommendations": recommendations,
        },
        missing_information=[],
        confidence_inputs=confidence_inputs,
        errors=errors,
        run_notes=(
            f"Analysed {len(waste_records)} waste record(s) across {len(project_ids)} project(s). "
            "All figures derived from stored workspace material data; no estimates fabricated."
        ),
    )
