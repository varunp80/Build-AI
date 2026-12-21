"""Agent 7: Project Risk.

Assesses project-level risk across schedule, cost, safety, compliance and
technical categories from gate statuses, recovery items and recommendation
records. Produces a risk register with probability x impact scoring and
mitigation suggestions. Never assigns blame or predicts outcomes beyond stored
evidence.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from buildcycle.agents.common import agent_result, check_item, confidence_item, not_checked_item
from buildcycle.contracts.models import AgentRequest

_CATEGORIES = ("SCHEDULE", "COST", "SAFETY", "COMPLIANCE", "TECHNICAL")
_PROBABILITY_WEIGHT = {"LOW": 0.33, "MEDIUM": 0.66, "HIGH": 1.0}
_IMPACT_WEIGHT = {"LOW": 0.33, "MEDIUM": 0.66, "HIGH": 1.0}
_GATE_RISK_MAP = {
    "G1_AVAILABILITY": "TECHNICAL",
    "G2_TECHNICAL": "TECHNICAL",
    "G3_CONDITION": "SAFETY",
    "G4_AUTHORIZATION": "COMPLIANCE",
    "C_COMMERCIAL": "COST",
}


def _score(probability: str, impact: str) -> float:
    return round(_PROBABILITY_WEIGHT[probability] * _IMPACT_WEIGHT[impact], 2)


def _gate_risk_from_status(status: str) -> tuple[str, str]:
    if status == "FAIL":
        return "HIGH", "HIGH"
    if status == "UNRESOLVED":
        return "MEDIUM", "HIGH"
    return "LOW", "LOW"


async def run_project_risk(request: dict[str, Any], tool_ctx) -> dict[str, Any]:
    req = AgentRequest.model_validate(deepcopy(request))
    project_ids = list(req.project_ids)
    equipment_ids = list(req.equipment_ids)
    extra = req.constraints.model_extra or {}

    recovery_items = list(extra.get("recovery_items", []))
    recommendations = list(extra.get("recommendations", []))
    equipment_conditions = list(extra.get("equipment_conditions", []))
    gate_statuses = extra.get("gate_statuses") or {}

    errors: list[dict[str, Any]] = []
    checked: list[dict[str, Any]] = []
    not_checked: list[dict[str, Any]] = []
    confidence_items: list[dict[str, Any]] = []
    risk_register: list[dict[str, Any]] = []
    risk_by_category: dict[str, float] = {c: 0.0 for c in _CATEGORIES}
    top_risks: list[str] = []
    evidence_all: list[str] = []

    if not project_ids and not equipment_ids:
        missing_information = [
            {
                "item": "project_id(s) or equipment_id(s) are required to scope risk assessment",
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
                            "CHK-R-SCOPE",
                            "At least one project or equipment in scope",
                            "MISSING_DOCUMENT",
                            "project_ids|equipment_ids",
                        )
                    ],
                    "findings": [],
                    "evidence_ids": [],
                }
            ],
            payload={
                "risk_register": [],
                "overall_risk_score": 0.0,
                "risk_by_category": risk_by_category,
                "top_risks": [],
            },
            missing_information=missing_information,
            errors=errors,
            run_notes="No project_ids or equipment_ids supplied; risk assessment scoped to empty set.",
        )

    # Gate-based risks.
    for gate_id, status in gate_statuses.items():
        if status in {"PASS", "NOT_APPLICABLE"}:
            continue
        category = _GATE_RISK_MAP.get(gate_id, "TECHNICAL")
        probability, impact = _gate_risk_from_status(status)
        score_val = _score(probability, impact)
        risk_id = f"RISK-{gate_id}"
        risk_by_category[category] = max(risk_by_category.get(category, 0.0), score_val)
        risk_register.append(
            {
                "risk_id": risk_id,
                "project_id": project_ids[0] if project_ids else (equipment_ids[0] if equipment_ids else ""),
                "category": category,
                "gate_id": gate_id,
                "probability": probability,
                "impact": impact,
                "score": score_val,
                "description": f"{gate_id} gate is {status.lower()}; exposure to {category.lower()} risk.",
                "mitigation": f"Resolve {gate_id} gate before proceeding; review associated evidence.",
                "evidence_ids": [],
            }
        )
        checked.append(check_item(f"CHK-R-{gate_id}", f"Gate {gate_id} assessed: {status}"))
        confidence_items.append(
            confidence_item(f"CHK-R-{gate_id}", True, checked=True, tier="T2", source_reliability="MEDIUM")
        )
        top_risks.append(f"{gate_id}: {status}")

    # Recovery-item risks: unverified or unauthorized surplus.
    for item in recovery_items:
        item_id = str(item.get("id") or item.get("material_id") or "")
        kind = str(item.get("kind") or "")
        if kind != "AVAILABLE":
            continue
        project_id = str(item.get("project_id") or "")
        if project_ids and project_id not in project_ids:
            continue
        physical_verified = bool(item.get("physical_verified"))
        authorization_granted = bool(item.get("authorization_granted"))
        condition_status = str(item.get("condition_status") or "")
        qty = float(item.get("quantity") or 0)
        rate = float(item.get("rate") or 0)

        risks_found = []
        if not physical_verified:
            risks_found.append(("G1_AVAILABILITY", "UNRESOLVED"))
        if not authorization_granted:
            risks_found.append(("G4_AUTHORIZATION", "UNRESOLVED"))
        if condition_status == "NOT_RECOMMENDED":
            risks_found.append(("G3_CONDITION", "FAIL"))

        for gate_id, status in risks_found:
            category = _GATE_RISK_MAP.get(gate_id, "TECHNICAL")
            probability, impact = _gate_risk_from_status(status)
            score_val = _score(probability, impact)
            risk_by_category[category] = max(risk_by_category.get(category, 0.0), score_val)
            risk_register.append(
                {
                    "risk_id": f"RISK-REC-{item_id}",
                    "project_id": project_id,
                    "category": category,
                    "gate_id": gate_id,
                    "probability": probability,
                    "impact": impact,
                    "score": score_val,
                    "description": f"Recovery lot {item_id} has {gate_id} {status}; {qty} {item.get('unit') or ''} at risk.",
                    "mitigation": f"Complete {gate_id} verification before authorising transfer of {item_id}.",
                    "evidence_ids": list(item.get("evidence_ids") or []),
                }
            )
            evidence_all.extend(item.get("evidence_ids") or [])
            top_risks.append(f"Recovery {item_id}: {gate_id} {status}")

    # Recommendation-based risks: pending or rejected recommendations with high confidence.
    for rec in recommendations:
        rec_id = str(rec.get("id") or "")
        rec_project = str(rec.get("project_id") or "")
        if project_ids and rec_project not in project_ids:
            continue
        status = str(rec.get("status") or "")
        confidence = float(rec.get("confidence") or 0)
        risk_level = str(rec.get("risk") or "Medium")
        tier = str(rec.get("option_tier") or "")

        if status in {"pending", "review"} and confidence >= 70:
            category = "COST" if tier in {"CONDITIONAL", "ELIMINATED"} else "SCHEDULE"
            probability = "MEDIUM" if confidence < 85 else "HIGH"
            impact = "HIGH" if risk_level == "High" else "MEDIUM"
            score_val = _score(probability, impact)
            risk_by_category[category] = max(risk_by_category.get(category, 0.0), score_val)
            risk_register.append(
                {
                    "risk_id": f"RISK-REC-{rec_id}",
                    "project_id": rec_project,
                    "category": category,
                    "gate_id": None,
                    "probability": probability,
                    "impact": impact,
                    "score": score_val,
                    "description": f"Recommendation {rec_id} is {status} with {confidence}% confidence and {risk_level.lower()} risk.",
                    "mitigation": f"Obtain decision on recommendation {rec_id} before schedule impact.",
                    "evidence_ids": list(rec.get("evidence_ids") or []),
                }
            )
            evidence_all.extend(rec.get("evidence_ids") or [])
            top_risks.append(f"Recommendation {rec_id}: {status}")

    # Equipment condition risks.
    for cond in equipment_conditions:
        eq_id = str(cond.get("equipment_id") or "")
        readiness = str(cond.get("readiness_classification") or "")
        if readiness == "NOT_RECOMMENDED":
            category = "SAFETY"
            probability, impact = "HIGH", "HIGH"
            score_val = _score(probability, impact)
            risk_by_category[category] = max(risk_by_category.get(category, 0.0), score_val)
            risk_register.append(
                {
                    "risk_id": f"RISK-EQ-{eq_id}",
                    "project_id": "",
                    "category": category,
                    "gate_id": "G3_CONDITION",
                    "probability": probability,
                    "impact": impact,
                    "score": score_val,
                    "description": f"Equipment {eq_id} is NOT_RECOMMENDED for reuse; safety exposure.",
                    "mitigation": "Require engineering sign-off and re-test before any reuse consideration.",
                    "evidence_ids": [],
                }
            )
            top_risks.append(f"Equipment {eq_id}: NOT_RECOMMENDED")

    overall_risk_score = round(max(risk_by_category.values()) if risk_by_category else 0.0, 2)
    top_risks = sorted(set(top_risks))[:10]

    gate = {
        "gate_id": "C_COMMERCIAL",
        "checked": checked,
        "not_checked": not_checked,
        "findings": [],
        "evidence_ids": sorted(set(evidence_all)),
    }

    confidence_inputs = []
    if confidence_items:
        det_mode = "STATUS_PASS" if not risk_register else "STATUS_UNRESOLVED"
        confidence_inputs.append(
            {
                "gate_id": "C_COMMERCIAL",
                "determination_mode": det_mode,
                "items": confidence_items,
                "independent_agreeing_records": len(risk_register),
                "disagreeing_records": 0,
                "technical_uncertainty_flags": [],
                "unresolved_conflict": False,
                "has_t1_verification": False,
                "has_unit_level_evidence": bool(evidence_all),
                "agent_failed": False,
            }
        )

    status = "COMPLETE" if (risk_register or gate_statuses or recovery_items or recommendations) else "PARTIAL"
    return agent_result(
        req,
        status=status,
        gate_findings=[gate],
        payload={
            "risk_register": risk_register,
            "overall_risk_score": overall_risk_score,
            "risk_by_category": {k: v for k, v in risk_by_category.items() if v > 0},
            "top_risks": top_risks,
        },
        missing_information=[],
        confidence_inputs=confidence_inputs,
        errors=errors,
        run_notes=(
            f"Assessed {len(risk_register)} risk entry(ies) across {len(project_ids)} project(s) and "
            f"{len(equipment_ids)} equipment(ies). Scores derive from stored gate statuses and records only."
        ),
    )
