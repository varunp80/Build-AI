"""Agent 8: Construction Memory.

Matches surplus materials from completed projects to active project needs,
enabling cross-project reuse. Records consumption feedback (estimated vs
actual rates) to refine historical planning rates. Never assumes reuse is
possible without verified, authorized surplus stock.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from buildcycle.agents.common import agent_result, check_item, confidence_item, not_checked_item
from buildcycle.contracts.models import AgentRequest


async def run_construction_memory(request: dict[str, Any], tool_ctx) -> dict[str, Any]:
    req = AgentRequest.model_validate(deepcopy(request))
    project_ids = list(req.project_ids)
    extra = req.constraints.model_extra or {}

    recovery_items = list(extra.get("recovery_items", []))
    projects = list(extra.get("projects", []))
    consumption_feedback = list(extra.get("consumption_feedback", []))

    errors: list[dict[str, Any]] = []
    checked: list[dict[str, Any]] = []
    not_checked: list[dict[str, Any]] = []
    confidence_items: list[dict[str, Any]] = []
    reuse_opportunities: list[dict[str, Any]] = []
    learning_feedback: list[dict[str, Any]] = []
    total_estimated_savings = 0.0
    evidence_all: list[str] = []

    if not project_ids:
        missing_information = [
            {
                "item": "project_id(s) are required to scope construction memory",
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
                            "CHK-M-PROJECTS", "At least one project in scope", "MISSING_DOCUMENT", "project_ids"
                        )
                    ],
                    "findings": [],
                    "evidence_ids": [],
                }
            ],
            payload={
                "reuse_opportunities": [],
                "learning_feedback": [],
                "total_estimated_savings": 0.0,
            },
            missing_information=missing_information,
            errors=errors,
            run_notes="No project_ids supplied; construction memory scoped to empty set.",
        )

    # Build a lookup of available surplus by material from completed projects.
    available_by_material: dict[str, list[dict[str, Any]]] = {}
    for item in recovery_items:
        if str(item.get("kind") or "") != "AVAILABLE":
            continue
        if float(item.get("quantity") or 0) <= 0:
            continue
        physical_verified = bool(item.get("physical_verified"))
        authorization_granted = bool(item.get("authorization_granted"))
        condition_status = str(item.get("condition_status") or "")
        # Only verified + authorized READY_FOR_REUSE surplus is eligible for reuse.
        if not physical_verified or not authorization_granted or condition_status != "READY_FOR_REUSE":
            continue
        material = str(item.get("material_name") or "").lower()
        available_by_material.setdefault(material, []).append(item)

    dest_projects = [p for p in projects if p.get("id") in project_ids]
    for dest in dest_projects:
        dest_id = str(dest.get("id") or "")
        dest_name = str(dest.get("name") or dest_id)
        materials_needed = list(dest.get("materials", []) or [])
        for mat in materials_needed:
            name = str(mat.get("name") or "").lower()
            unit = str(mat.get("unit") or "units")
            required_qty = float(mat.get("required_qty") or mat.get("required") or 0)
            if required_qty <= 0 or name not in available_by_material:
                continue
            for src in available_by_material[name]:
                src_project = str(src.get("project_id") or "")
                if src_project == dest_id:
                    continue  # cannot reuse from same project
                available_qty = float(src.get("quantity") or 0)
                match_qty = round(min(available_qty, required_qty), 2)
                if match_qty <= 0:
                    continue
                rate = float(src.get("rate") or 0)
                estimated_savings = round(match_qty * rate, 2)
                total_estimated_savings += estimated_savings
                eids = list(src.get("evidence_ids") or [])
                evidence_all.extend(eids)
                reuse_opportunities.append(
                    {
                        "source_project_id": src_project,
                        "dest_project_id": dest_id,
                        "source_project_name": str(src.get("project_name") or ""),
                        "dest_project_name": dest_name,
                        "material_name": str(src.get("material_name") or name),
                        "unit": str(src.get("unit") or unit),
                        "available_qty": available_qty,
                        "needed_qty": required_qty,
                        "match_qty": match_qty,
                        "estimated_savings": estimated_savings,
                        "confidence": round(0.9 if eids else 0.5, 2),
                        "evidence_ids": eids,
                    }
                )
                required_qty -= match_qty
                if required_qty <= 0:
                    break

    # Consumption feedback: compare estimated vs actual rates from completed projects.
    for fb in consumption_feedback:
        proj_id = str(fb.get("project_id") or "")
        if project_ids and proj_id not in project_ids:
            continue
        material_name = str(fb.get("material_name") or "")
        estimated_rate = float(fb.get("estimated_rate") or 0)
        actual_rate = float(fb.get("actual_rate") or 0)
        variance_pct = round(((actual_rate - estimated_rate) / estimated_rate) * 100, 1) if estimated_rate > 0 else 0.0
        eids = list(fb.get("evidence_ids") or [])
        evidence_all.extend(eids)
        learning_feedback.append(
            {
                "project_id": proj_id,
                "material_name": material_name,
                "estimated_rate": estimated_rate,
                "actual_rate": actual_rate,
                "variance_pct": variance_pct,
                "evidence_ids": eids,
                "confidence": round(0.9 if eids else 0.5, 2),
            }
        )

    # Checks: one per destination project for whether reusable surplus exists.
    for dest in dest_projects:
        dest_id = str(dest.get("id") or "")
        has_match = any(o["dest_project_id"] == dest_id for o in reuse_opportunities)
        cid = f"CHK-M-{dest_id}"
        if has_match:
            checked.append(check_item(cid, f"Reusable surplus identified for {dest_id}"))
            confidence_items.append(confidence_item(cid, True, checked=True, tier="T3", source_reliability="MEDIUM"))
        else:
            not_checked.append(
                not_checked_item(cid, f"No verified reusable surplus for {dest_id}", "MISSING_DOCUMENT", dest_id)
            )
            confidence_items.append(confidence_item(cid, True, checked=False))

    gate = {
        "gate_id": "C_COMMERCIAL",
        "checked": checked,
        "not_checked": not_checked,
        "findings": [],
        "evidence_ids": sorted(set(evidence_all)),
    }

    confidence_inputs = []
    if confidence_items:
        det_mode = "STATUS_PASS" if reuse_opportunities and not not_checked else "STATUS_UNRESOLVED"
        confidence_inputs.append(
            {
                "gate_id": "C_COMMERCIAL",
                "determination_mode": det_mode,
                "items": confidence_items,
                "independent_agreeing_records": len(reuse_opportunities),
                "disagreeing_records": 0,
                "technical_uncertainty_flags": [],
                "unresolved_conflict": False,
                "has_t1_verification": False,
                "has_unit_level_evidence": bool(evidence_all),
                "agent_failed": False,
            }
        )

    status = "COMPLETE" if (reuse_opportunities or learning_feedback) else "PARTIAL"
    return agent_result(
        req,
        status=status,
        gate_findings=[gate],
        payload={
            "reuse_opportunities": reuse_opportunities,
            "learning_feedback": learning_feedback,
            "total_estimated_savings": round(total_estimated_savings, 2),
        },
        missing_information=[],
        confidence_inputs=confidence_inputs,
        errors=errors,
        run_notes=(
            f"Identified {len(reuse_opportunities)} reuse opportunity(ies) and "
            f"{len(learning_feedback)} consumption feedback record(s). "
            "Only verified, authorized READY_FOR_REUSE surplus is eligible for reuse."
        ),
    )
