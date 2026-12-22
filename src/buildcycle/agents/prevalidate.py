"""Agent-specific prevalidation rules (wrapper step 1) and policy defaults.

The dispatcher injects the project-default policy values when the orchestrator
omits them, and records that it did so as an explicit ASSUMPTION.  The defaults
match ``buildcycle://policy/project-defaults`` in the shared contracts; they are
assumptions, not facts.
"""
from __future__ import annotations

import copy
from typing import Any

from buildcycle.contracts.models import AgentRequest

POLICY_DEFAULTS: dict[str, Any] = {
    "physical_verification_max_age_days": 30,
    "inspection_validity_days": 180,
    "engineering_signoff_required_classes": [
        "MV_SWITCHGEAR",
        "LV_SWITCHGEAR",
        "TRANSFORMER",
        "UPS",
        "DIESEL_GENERATOR",
    ],
    "min_gate_confidence_band": "MEDIUM",
}

_AGENT_DEFAULT_KEYS = {
    "discover_assets": ["physical_verification_max_age_days"],
    "assess_condition": ["inspection_validity_days"],
    "assess_interoperability": [],
    "assess_transfer_authorization": [],
    "analyse_procurement": [],
    "waste_intelligence": [],
    "project_risk": [],
    "construction_memory": [],
}


def apply_policy_defaults(raw: dict[str, Any], agent_id: str) -> dict[str, Any]:
    """Return a copy of the raw request with missing policy defaults injected.

    Injected values are recorded under ``constraints._policy_assumptions`` so the
    run log and the result can distinguish a supplied policy from an assumption.
    """
    out = copy.deepcopy(raw)
    constraints = out.get("constraints")
    if not isinstance(constraints, dict):
        constraints = {}
        out["constraints"] = constraints
    assumptions = constraints.setdefault("_policy_assumptions", {})
    for key in _AGENT_DEFAULT_KEYS.get(agent_id, []):
        if constraints.get(key) is None:
            constraints[key] = POLICY_DEFAULTS[key]
            assumptions[key] = {
                "value": POLICY_DEFAULTS[key],
                "epistemic_status": "ASSUMED",
                "confirmation_needed": True,
                "source": "buildcycle://policy/project-defaults",
            }
    return out


def _err(path: str, problem: str, received=None) -> dict:
    return {"path": path, "problem": problem, "received": received}


def prevalidate_discover_assets(req: AgentRequest) -> list[dict[str, str]]:
    errs = []
    if req.constraints.demand_filter is None:
        errs.append(_err("constraints.demand_filter", "required", None))
    else:
        dc = req.constraints.demand_filter.equipment_class
        if dc is not None and not str(dc).strip():
            errs.append(_err("constraints.demand_filter.equipment_class", "must be non-empty when provided", dc))
    if req.option_type not in {"NONE", "REUSE", "TRANSFER_AND_REUSE", "REFURBISH_AND_REUSE", "PROCURE_NEW"}:
        errs.append(_err("option_type", "invalid option_type", req.option_type))
    if req.constraints.physical_verification_max_age_days is None:
        errs.append(_err("constraints.physical_verification_max_age_days", "required (inject policy default before call if omitted)", None))
    return errs


def prevalidate_assess_interoperability(req: AgentRequest) -> list[dict[str, str]]:
    errs = []
    if not req.equipment_ids and not req.quotation_ids:
        errs.append(_err("equipment_ids|quotation_ids", "at least one equipment_id or quotation_id required", None))
    if not req.requirement_refs:
        errs.append(_err("requirement_refs", "at least one requirement_ref required", req.requirement_refs))
    for i, rr in enumerate(req.requirement_refs):
        # Non-empty mandatory_item_ids, or an explicit statement that there are none.
        if not rr.mandatory_item_ids:
            explicit_none = any("no mandatory" in q.lower() for q in req.specific_questions)
            if not explicit_none:
                errs.append(_err(f"requirement_refs[{i}].mandatory_item_ids", "non-empty, or include explicit statement that there are none in specific_questions", rr.mandatory_item_ids))
    return errs


def prevalidate_assess_condition(req: AgentRequest) -> list[dict[str, str]]:
    errs = []
    if not req.equipment_ids:
        errs.append(_err("equipment_ids", "at least one equipment_id required", req.equipment_ids))
    if req.option_type == "PROCURE_NEW":
        errs.append(_err("option_type", "must not be PROCURE_NEW", req.option_type))
    if req.constraints.inspection_validity_days is None:
        errs.append(_err("constraints.inspection_validity_days", "required (inject policy default before call if omitted)", None))
    return errs


def prevalidate_assess_transfer_authorization(req: AgentRequest) -> list[dict[str, str]]:
    errs = []
    if not req.equipment_ids:
        errs.append(_err("equipment_ids", "at least one equipment_id required", req.equipment_ids))
    if not req.project_ids:
        errs.append(_err("project_ids", "at least one receiving project_id required", req.project_ids))
    if req.option_type == "PROCURE_NEW":
        errs.append(_err("option_type", "must not be PROCURE_NEW", req.option_type))
    return errs


def prevalidate_analyse_procurement(req: AgentRequest) -> list[dict[str, str]]:
    errs = []
    if not req.requirement_refs:
        errs.append(_err("requirement_refs", "at least one requirement_ref required", req.requirement_refs))
    # Missing supplier/quotation IDs is allowed: accepted but COMPLETE with missing_information.
    return errs


def prevalidate_waste_intelligence(req: AgentRequest) -> list[dict[str, str]]:
    errs = []
    if not req.project_ids:
        errs.append(_err("project_ids", "at least one project_id required", req.project_ids))
    return errs


def prevalidate_project_risk(req: AgentRequest) -> list[dict[str, str]]:
    errs = []
    if not req.project_ids and not req.equipment_ids:
        errs.append(_err("project_ids|equipment_ids", "at least one project_id or equipment_id required", None))
    return errs


def prevalidate_construction_memory(req: AgentRequest) -> list[dict[str, str]]:
    errs = []
    if not req.project_ids:
        errs.append(_err("project_ids", "at least one project_id required", req.project_ids))
    return errs


PREVALIDATORS = {
    "discover_assets": prevalidate_discover_assets,
    "assess_interoperability": prevalidate_assess_interoperability,
    "assess_condition": prevalidate_assess_condition,
    "assess_transfer_authorization": prevalidate_assess_transfer_authorization,
    "analyse_procurement": prevalidate_analyse_procurement,
    "waste_intelligence": prevalidate_waste_intelligence,
    "project_risk": prevalidate_project_risk,
    "construction_memory": prevalidate_construction_memory,
}
