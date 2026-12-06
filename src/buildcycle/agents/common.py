"""Shared helpers for specialist agent implementations."""
from __future__ import annotations

from typing import Any

from buildcycle.contracts.models import AgentRequest


def agent_result(
    request: AgentRequest,
    *,
    status: str,
    gate_findings: list[dict[str, Any]] | None = None,
    payload: dict[str, Any] | None = None,
    proposed_updates: list[dict[str, Any]] | None = None,
    handoff_suggestions: list[dict[str, Any]] | None = None,
    missing_information: list[dict[str, Any]] | None = None,
    confidence_inputs: list[dict[str, Any]] | None = None,
    errors: list[dict[str, Any]] | None = None,
    run_notes: str = "",
) -> dict[str, Any]:
    return {
        "task_id": request.task_id,
        "agent_id": request.agent_id,
        "status": status,
        "data_origin": request.data_origin.value if hasattr(request.data_origin, "value") else request.data_origin,
        "gate_findings": gate_findings or [],
        "payload": payload or {},
        "proposed_updates": proposed_updates or [],
        "handoff_suggestions": handoff_suggestions or [],
        "missing_information": missing_information or [],
        "confidence_inputs": confidence_inputs or [],
        "errors": errors or [],
        "run_notes": run_notes[:900],
    }


def check_item(check_id: str, description: str, mandatory: bool = True, result_ref: str | None = None) -> dict[str, Any]:
    item = {"check_id": check_id, "description": description, "mandatory": mandatory}
    if result_ref is not None:
        item["result_ref"] = result_ref
    return item


def not_checked_item(
    check_id: str, description: str, reason: str, missing_item: str | None = None, mandatory: bool = True
) -> dict[str, Any]:
    return {
        "check_id": check_id,
        "description": description,
        "mandatory": mandatory,
        "reason": reason,
        "missing_item": missing_item,
    }


def finding(
    finding_id: str,
    subject_id: str,
    attribute: str,
    *,
    value: Any,
    evidence_ids: list[str],
    evidence_tier: str,
    verification_status: str = "UNVERIFIED",
    unit: str | None = None,
    epistemic_status: str = "EXTRACTED",
    premises: list[str] | None = None,
    method: str | None = None,
) -> dict[str, Any] | None:
    """Return a Finding or None when it has no resolvable evidence id."""
    clean_evidence = [e for e in evidence_ids if isinstance(e, str) and e]
    if not clean_evidence:
        return None
    # Note: Finding schema omits verification_event_id, so VERIFIED here would fail P9_VERIFIED_ATTR_REQUIRES_EVENT.
    eff_verification = "UNVERIFIED" if verification_status == "VERIFIED" else verification_status
    out: dict[str, Any] = {
        "finding_id": finding_id,
        "subject_id": subject_id,
        "attribute": attribute,
        "value": value,
        "unit": unit,
        "epistemic_status": epistemic_status,
        "evidence_ids": clean_evidence,
        "evidence_tier": evidence_tier,
        "verification_status": eff_verification,
        "premises": premises or [],
    }
    if method is not None:
        out["method"] = method
    return out


def confidence_item(
    item_id: str,
    mandatory: bool,
    *,
    checked: bool,
    evidence_id: str | None = None,
    tier: str | None = None,
    source_reliability: str = "MEDIUM",
) -> dict[str, Any]:
    best = None
    if checked and evidence_id:
        best = {
            "evidence_id": evidence_id,
            "tier": tier or "T3",
            "source_reliability": source_reliability,
        }
    return {"item_id": item_id, "mandatory": mandatory, "best_evidence": best, "checked": bool(checked and best is not None)}


def error_object(code: str, message: str, *, retryable: bool = False, tool: str | None = None, what: list[str] | None = None) -> dict[str, Any]:
    return {
        "error_code": code,
        "message": message,
        "retryable": retryable,
        "tool": tool,
        "field_errors": [],
        "what_could_not_be_determined": what or [],
    }
