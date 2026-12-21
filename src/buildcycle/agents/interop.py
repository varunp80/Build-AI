"""Agent 2: Technical Interoperability.

Deterministic-first implementation of the agent contract:

* builds the requirement list from the request,
* submits every attribute pair to ``compare_specifications`` (never does
  arithmetic or unit conversion itself),
* emits per-requirement results, an interoperability classification, engineering
  review flags and advisory checks,
* emits ``checked`` and exhaustive ``not_checked`` items plus confidence inputs,
* never assigns a gate status and never outputs a numeric confidence.

The same function is used as the deterministic "model" behind the shared
wrapper, and directly for offline tests.  When a real LLM adapter is configured
the wrapper can call the model instead; the post-validation and evidence checks
are identical either way.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
from typing import Any

from buildcycle.agents.common import agent_result, check_item, confidence_item, finding, not_checked_item
from buildcycle.contracts.models import AgentRequest

_NON_MATCH = {"MISMATCH", "UNCHECKED", "UNVERIFIABLE", "CONFLICTING", "WITHIN_TOLERANCE"}


async def run_assess_interoperability(request: dict[str, Any], tool_ctx) -> dict[str, Any]:
    req_dict = deepcopy(request)
    # Strip wrapper-injected retry fields that are not part of AgentRequest.
    req_dict.pop("_instruction", None)
    req_dict.pop("_validation_errors", None)
    # Permit an ergonomic top-level comparison_bundle for local/dev calls; the
    # canonical location is constraints.comparison_bundle.
    top_bundle = req_dict.pop("comparison_bundle", None)
    if top_bundle is not None:
        constraints = req_dict.setdefault("constraints", {})
        if isinstance(constraints, dict):
            constraints.setdefault("comparison_bundle", top_bundle)
    req = AgentRequest.model_validate(req_dict)

    constraints = req.constraints.model_dump() if req.constraints else {}
    bundle = constraints.get("comparison_bundle") or {}
    comparisons = bundle.get("comparisons") or []
    subject_type = bundle.get("subject_type") or ("QUOTED_ITEM" if req.quotation_ids and not req.equipment_ids else "EQUIPMENT")

    subject_equipment = req.equipment_ids[0] if req.equipment_ids else None
    subject_quotation = req.quotation_ids[0] if req.quotation_ids else None
    subject_id = subject_equipment or subject_quotation or "UNKNOWN"

    cmp_results: dict[str, dict[str, Any]] = {}
    errors: list[dict[str, Any]] = []
    if comparisons:
        try:
            cmp_resp = await tool_ctx.call(
                "compare_specifications", {"subject_type": subject_type, "comparisons": comparisons}
            )
            cmp_results = {
                r.get("requirement_item_id"): r
                for r in cmp_resp.get("results", [])
                if isinstance(r, dict) and r.get("requirement_item_id")
            }
        except Exception as exc:  # noqa: BLE001 - tool failure becomes PARTIAL
            errors.append(
                {
                    "error_code": "TOOL_FAILURE",
                    "message": str(exc),
                    "retryable": True,
                    "tool": "compare_specifications",
                    "field_errors": [],
                    "what_could_not_be_determined": ["specification comparisons"],
                }
            )

    requirement_results: list[dict[str, Any]] = []
    checked: list[dict[str, Any]] = []
    not_checked: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    evidence_ids_all: list[str] = []
    engineering_flags: list[dict[str, Any]] = []
    confidence_items: list[dict[str, Any]] = []

    required_items = _ordered_required_items(req)
    for item_id in required_items:
        cmp = cmp_results.get(item_id)
        if cmp is None:
            reason = "TOOL_FAILURE" if errors else "MISSING_ATTRIBUTE"
            not_checked.append(not_checked_item(f"CHK-{item_id}", f"Requirement {item_id} has no comparison result", reason, item_id))
            confidence_items.append(confidence_item(f"CHK-{item_id}", True, checked=False))
            continue

        result = cmp.get("result", "UNCHECKED")
        eids = [e for e in cmp.get("evidence_ids", []) if isinstance(e, str) and e]
        normalised = cmp.get("normalised") or {}
        row = {
            "requirement_item_id": item_id,
            "equipment_id": subject_equipment,
            "quotation_id": subject_quotation,
            "required": normalised.get("required"),
            "actual": normalised.get("actual"),
            "unit": normalised.get("unit"),
            "tool_result": result,
            "evidence_ids": eids,
            "evidence_tier": cmp.get("tier_used"),
            "specificity": cmp.get("specificity_used"),
            "notes": cmp.get("reason"),
        }
        requirement_results.append(row)
        evidence_ids_all.extend(eids)

        if result in {"UNCHECKED", "UNVERIFIABLE"}:
            reason = "MISSING_ATTRIBUTE" if result == "UNCHECKED" else "ONLY_T3_T4_EVIDENCE"
            not_checked.append(
                not_checked_item(
                    f"CHK-{item_id}",
                    f"Requirement {item_id} could not be determined ({result})",
                    reason,
                    item_id,
                )
            )
            confidence_items.append(confidence_item(f"CHK-{item_id}", True, checked=False))
        else:
            checked.append(
                check_item(f"CHK-{item_id}", f"Compared requirement {item_id}: {result}", True, item_id)
            )
            confidence_items.append(
                confidence_item(
                    f"CHK-{item_id}",
                    True,
                    checked=True,
                    evidence_id=eids[0] if eids else None,
                    tier=cmp.get("tier_used"),
                    source_reliability="HIGH" if cmp.get("tier_used") in {"T1", "T2"} else "MEDIUM",
                )
            )

        built = finding(
            f"FND-{item_id}",
            subject_id,
            f"requirement.{item_id}",
            value=result,
            evidence_ids=eids,
            evidence_tier=cmp.get("tier_used") or "T3",
            verification_status="CONFLICTING" if result == "CONFLICTING" else "UNVERIFIED",
            method="compare_specifications",
        )
        if built is not None:
            findings.append(built)

        if result != "MATCH":
            engineering_flags.append(
                {
                    "reason": result,
                    "question": f"Engineering review required for requirement {item_id}: {cmp.get('reason', result)}",
                    "equipment_id": subject_equipment,
                }
            )

    interop_class = _classify(subject_type, requirement_results, required_items)
    if interop_class != "EXACT_MATCH":
        engineering_flags.append(
            {
                "reason": interop_class,
                "question": f"Confirm the engineering basis for interoperability class {interop_class} for {subject_id}.",
                "equipment_id": subject_equipment,
            }
        )

    status = "COMPLETE" if not not_checked and not errors else "PARTIAL"
    if not requirement_results and not comparisons:
        status = "PARTIAL"

    gate = {
        "gate_id": "G2_TECHNICAL",
        "checked": checked,
        "not_checked": not_checked,
        "findings": findings,
        "evidence_ids": sorted(set(evidence_ids_all)),
    }
    confidence_inputs = []
    if confidence_items:
        confidence_inputs.append(
            {
                "gate_id": "G2_TECHNICAL",
                "determination_mode": _determination_mode(interop_class, requirement_results),
                "items": confidence_items,
                "independent_agreeing_records": 1 if requirement_results else 0,
                "disagreeing_records": sum(1 for r in requirement_results if r["tool_result"] == "CONFLICTING"),
                "technical_uncertainty_flags": [
                    {"flag": flag["reason"], "severity": "HIGH" if flag["reason"] == "INCOMPATIBLE" else "MEDIUM"}
                    for flag in engineering_flags
                    if flag["reason"] in {"MISMATCH", "CONFLICTING", "INCOMPATIBLE", "UNVERIFIABLE"}
                ],
                "unresolved_conflict": any(r["tool_result"] == "CONFLICTING" for r in requirement_results),
                "has_t1_verification": any(r.get("evidence_tier") == "T1" for r in requirement_results),
                "has_unit_level_evidence": any(r.get("specificity") == "UNIT_LEVEL" for r in requirement_results),
                "agent_failed": False,
            }
        )

    handoffs = []
    if not_checked:
        handoffs.append(
            {
                "reason_code": "INCOMPLETE_SPEC",
                "suggested_role": "ELECTRICAL_ENGINEER",
                "suggested_agent": None,
                "question": f"Provide the missing specification data for: {', '.join(sorted({n['missing_item'] or n['check_id'] for n in not_checked}))}.",
                "evidence_ids": sorted(set(evidence_ids_all)),
            }
        )
    if interop_class in {"POTENTIALLY_COMPATIBLE", "INCOMPATIBLE", "UNDETERMINED"}:
        handoffs.append(
            {
                "reason_code": "UNCLEAR_COMPATIBILITY",
                "suggested_role": "ELECTRICAL_ENGINEER",
                "suggested_agent": None,
                "question": f"Review interoperability result {interop_class} for subject {subject_id}.",
                "evidence_ids": sorted(set(evidence_ids_all)),
            }
        )

    return agent_result(
        req,
        status=status,
        gate_findings=[gate],
        payload={
            "requirement_results": requirement_results,
            "interoperability": [
                {"equipment_id": subject_equipment, "quotation_id": subject_quotation, "interoperability_class": interop_class}
            ],
            "engineering_review_flags": engineering_flags,
            "advisory_checks": [],
        },
        handoff_suggestions=handoffs,
        missing_information=[
            {
                "item": n["description"],
                "needed_for": "G2_TECHNICAL",
                "suggested_source": n.get("missing_item"),
            }
            for n in not_checked
        ],
        confidence_inputs=confidence_inputs,
        errors=errors,
        run_notes=(
            f"Compared {len(checked)} requirement(s); {len(not_checked)} not checked. "
            f"Interoperability={interop_class}. No gate status or confidence score is assigned."
        ),
    )


def _ordered_required_items(req: AgentRequest) -> list[str]:
    seen: list[str] = []
    for ref in req.requirement_refs:
        for item_id in ref.mandatory_item_ids:
            if item_id not in seen:
                seen.append(item_id)
    return seen


def _classify(subject_type: str, rows: list[dict[str, Any]], required_items: list[str]) -> str:
    if not required_items or not rows:
        return "UNDETERMINED"
    results = {r["requirement_item_id"]: r for r in rows}
    mandatory_rows = [results[i] for i in required_items if i in results]
    if not mandatory_rows:
        return "UNDETERMINED"

    mismatches = [r for r in mandatory_rows if r["tool_result"] == "MISMATCH"]
    if mismatches:
        # Only a mismatch backed by usable evidence can make a hard incompatibility.
        usable = [
            r
            for r in mismatches
            if r.get("evidence_tier") in {"T1", "T2"}
            and (subject_type == "QUOTED_ITEM" or r.get("specificity") == "UNIT_LEVEL")
        ]
        return "INCOMPATIBLE" if usable else "POTENTIALLY_COMPATIBLE"

    if all(r["tool_result"] == "MATCH" for r in mandatory_rows):
        if subject_type == "QUOTED_ITEM":
            usable = all(r.get("evidence_tier") in {"T1", "T2"} for r in mandatory_rows)
            # A supplier's T2 claim is the best available basis but is not a
            # verified unit-level match.
            return "POTENTIALLY_COMPATIBLE" if usable else "UNDETERMINED"
        exact = all(
            r.get("evidence_tier") in {"T1", "T2"} and r.get("specificity") == "UNIT_LEVEL"
            for r in mandatory_rows
        )
        return "EXACT_MATCH" if exact else "POTENTIALLY_COMPATIBLE"

    return "POTENTIALLY_COMPATIBLE"


def _determination_mode(interop_class: str, rows: list[dict[str, Any]]) -> str:
    if interop_class == "INCOMPATIBLE":
        return "STATUS_FAIL"
    if interop_class == "EXACT_MATCH":
        return "STATUS_PASS"
    return "STATUS_UNRESOLVED"


# A synchronous fallback used by the deterministic adapter in tests/tools that
# cannot await.  The registry always uses the async form.
def run_assess_interoperability_sync(request: dict[str, Any], tool_ctx) -> dict[str, Any]:
    return asyncio.get_event_loop().run_until_complete(run_assess_interoperability(request, tool_ctx))
