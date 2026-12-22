"""Decision Selector - implements Part 2 Section 11 decision rules with G0 A2 amendments."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from buildcycle.kernel.ranker import compute_tier
from buildcycle.models.evidence import (
    OptionAssessment,
    ParallelResolutionPlan,
    RequiredApproval,
)
from buildcycle.models.primitives import Decision, GateId, GateStatus, OptionType


@dataclass
class DecisionContext:
    ranked_options: list[OptionAssessment]
    lowest_cost_option: OptionAssessment | None
    policy: dict
    required_on_site: str
    decision_by: str
    impact_threshold: dict


def select_decision(ctx: DecisionContext) -> tuple[Decision, OptionType | None, str | None, list[RequiredApproval], list[ParallelResolutionPlan], Any]:
    """Main decision selection per Section 11 with A2 amendments."""

    if not ctx.ranked_options:
        return (
            Decision.INSUFFICIENT_INFORMATION,
            None,
            None,
            [],
            _build_parallel_resolution(ctx),
            None,
        )

    # Rule 1: Check for CLEARED options
    cleared = [o for o in ctx.ranked_options if compute_tier(o) == "CLEARED"]
    if cleared:
        best = cleared[0]
        # Check impact threshold
        if _exceeds_threshold(best, ctx.impact_threshold):
            return (
                Decision.REQUEST_HUMAN_APPROVAL,
                best.option_type,
                best.option_id,
                _build_required_approvals(best, ctx),
                _build_parallel_resolution(ctx),
                None
            )
        return (
            Decision(best.option_type.value),  # REUSE, TRANSFER_AND_REUSE, etc.
            None,
            best.option_id,
            _build_required_approvals(best, ctx),
            _build_parallel_resolution(ctx),
            None
        )

    # Rule 2: No CLEARED, check CONDITIONAL
    conditional = [o for o in ctx.ranked_options if compute_tier(o) == "CONDITIONAL"]
    if conditional:
        best = conditional[0]
        # Find earliest unresolved gate in order G1->G2->G3->G4
        gate_order = [GateId.G1_AVAILABILITY, GateId.G2_TECHNICAL, GateId.G3_CONDITION, GateId.G4_AUTHORIZATION]
        dims = best.dimensions

        for gate in gate_order:
            dim = dims.get(gate.value)
            if dim and dim.status == GateStatus.UNRESOLVED:
                return _map_gate_to_decision(gate, best, ctx)

        # All gates PASS but something else UNRESOLVED (shouldn't happen for CONDITIONAL)
        return (Decision.REQUEST_ENGINEERING_REVIEW, None, None, [], _build_parallel_resolution(ctx), None)

    # Rule 3 (A2): No CLEARED or CONDITIONAL
    # Consider options eliminated only by C_COMMERCIAL
    commercial_only_eliminated = []
    for opt in ctx.ranked_options:
        dims = opt.dimensions
        applicable = [g for g in dims if dims[g].status != GateStatus.NOT_APPLICABLE]
        gate_fails = [g for g in applicable if g != GateId.C_COMMERCIAL.value and dims[g].status == GateStatus.FAIL]
        commercial = dims.get(GateId.C_COMMERCIAL.value)
        commercial_fail = commercial and commercial.status == GateStatus.FAIL

        if not gate_fails and commercial_fail:
            commercial_only_eliminated.append(opt)

    if commercial_only_eliminated:
        # Select smallest evidenced breach
        best = min(commercial_only_eliminated, key=lambda o: _compute_breach(o, ctx))
        dims = best.dimensions
        all_gates_pass = all(
            dims[g].status == GateStatus.PASS
            for g in dims if dims[g].status != GateStatus.NOT_APPLICABLE and g != GateId.C_COMMERCIAL.value
        )

        if all_gates_pass:
            return (
                Decision.REQUEST_HUMAN_APPROVAL,
                best.option_type,
                None,  # recommended_option_id null for escalation
                _build_required_approvals(best, ctx),
                _build_parallel_resolution(ctx),
                {"breach": _compute_breach(best, ctx)}
            )
        else:
            # Find unresolved gate
            for gate in [GateId.G1_AVAILABILITY, GateId.G2_TECHNICAL, GateId.G3_CONDITION, GateId.G4_AUTHORIZATION]:
                dim = dims.get(gate.value)
                if dim and dim.status == GateStatus.UNRESOLVED:
                    return _map_gate_to_decision(gate, best, ctx)

    # Rule 3 continued: Every option has a gate FAIL
    return (Decision.REQUEST_ENGINEERING_REVIEW, None, None, [], _build_parallel_resolution(ctx), None)


def _exceeds_threshold(option: OptionAssessment, threshold: dict) -> bool:
    """Check if option exceeds human approval impact threshold."""
    cost = threshold.get("cost")
    schedule = threshold.get("schedule_weeks")

    if cost is None and schedule is None:
        return True  # Unset = treat as exceeded (safe default)

    outputs = option.cost_schedule.outputs if option.cost_schedule else {}
    total_cost = outputs.get("total_cost")
    margin_weeks = outputs.get("schedule_margin_weeks")

    if cost is not None and total_cost is not None:
        if total_cost > cost:
            return True

    if schedule is not None and margin_weeks is not None:
        if margin_weeks < -schedule:  # Negative margin exceeds threshold
            return True

    return False


def _compute_breach(option: OptionAssessment, ctx: DecisionContext) -> float:
    """Compute breach magnitude for commercial-only eliminated options."""
    outputs = option.cost_schedule.outputs if option.cost_schedule else {}
    breach = 0.0

    if ctx.required_on_site:
        margin = outputs.get("schedule_margin_weeks")
        if margin is not None and margin < 0:
            breach += abs(margin)

    budget = ctx.policy.get("budget_limit")
    total_cost = outputs.get("total_cost")
    if budget and total_cost and total_cost > budget:
        breach += float(total_cost - budget) / 100000  # Normalize

    return breach


def _map_gate_to_decision(gate: GateId, option: OptionAssessment, ctx: DecisionContext) -> tuple[Decision, OptionType | None, str | None, list[RequiredApproval], list[ParallelResolutionPlan], Any]:
    """Map unresolved gate to decision per Section 11 Rule 2."""
    dims = option.dimensions
    dim = dims.get(gate.value)

    if gate == GateId.G1_AVAILABILITY:
        return (Decision.INSUFFICIENT_INFORMATION, None, None, [], _build_parallel_resolution(ctx), None)
    elif gate == GateId.G2_TECHNICAL:
        return (Decision.REQUEST_ENGINEERING_REVIEW, None, None, [], _build_parallel_resolution(ctx), None)
    elif gate == GateId.G3_CONDITION:
        # Check if inspection/testing needed vs records can be supplied
        missing = dim.missing_items if dim else []
        if any("inspection" in m.lower() or "test" in m.lower() for m in missing):
            return (Decision.REQUEST_ENGINEERING_REVIEW, None, None, [], _build_parallel_resolution(ctx), None)
        return (Decision.INSUFFICIENT_INFORMATION, None, None, [], _build_parallel_resolution(ctx), None)
    elif gate == GateId.G4_AUTHORIZATION:
        # Check if all other gates PASS
        other_gates = [g for g in [GateId.G1_AVAILABILITY, GateId.G2_TECHNICAL, GateId.G3_CONDITION]
                       if dims.get(g.value) and dims[g.value].status == GateStatus.PASS]
        if len(other_gates) == 3:
            return (Decision.REQUEST_HUMAN_APPROVAL, option.option_type, None, _build_required_approvals(option, ctx), _build_parallel_resolution(ctx), None)
        return (Decision.REQUEST_ENGINEERING_REVIEW, None, None, [], _build_parallel_resolution(ctx), None)

    return (Decision.INSUFFICIENT_INFORMATION, None, None, [], _build_parallel_resolution(ctx), None)


def _build_required_approvals(option: OptionAssessment, ctx: DecisionContext) -> list[RequiredApproval]:
    """Build required approvals list."""
    approvals = []
    dims = option.dimensions

    # G4 approvals
    g4 = dims.get(GateId.G4_AUTHORIZATION.value)
    if g4 and g4.status != GateStatus.NOT_APPLICABLE:
        approvals.append(RequiredApproval(
            role="OWNER_REPRESENTATIVE",
            authority="Owner per contract transfer clause",
            document_needed="Signed written consent naming equipment, receiving project, and scope",
            blocking_gate=GateId.G4_AUTHORIZATION
        ))

    # Engineering sign-off if required
    g2 = dims.get(GateId.G2_TECHNICAL.value)
    if g2 and g2.status == GateStatus.PASS:
        approvals.append(RequiredApproval(
            role="ELECTRICAL_ENGINEER",
            authority="Engineering acceptance before energisation",
            document_needed="Written acceptance of post-verification test results",
            blocking_gate=GateId.G2_TECHNICAL
        ))

    # Commercial approval if threshold exceeded
    if _exceeds_threshold(option, ctx.impact_threshold):
        approvals.append(RequiredApproval(
            role="PROJECT_MANAGER",
            authority="Receiving project decision authority above impact threshold",
            document_needed="Signed approval of the selected plan",
            blocking_gate=GateId.C_COMMERCIAL
        ))

    return approvals


def _build_parallel_resolution(ctx: DecisionContext) -> list[ParallelResolutionPlan]:
    """Build parallel resolution plan for all unresolved gates."""
    plans = []
    for opt in ctx.ranked_options:
        dims = opt.dimensions
        for gate_id, dim in dims.items():
            if dim.status == GateStatus.UNRESOLVED:
                gate = GateId(gate_id)
                role = _gate_to_role(gate)
                suffix = f"{gate_id}-{opt.option_id}".upper().replace("_", "-")[:60]
                plans.append(ParallelResolutionPlan(
                    handoff_id=f"HO-{suffix}",
                    gate_id=gate,
                    owner_role=role,
                    question=_gate_to_question(gate, opt),
                    estimated_time_to_resolve_weeks=_estimate_resolution_weeks(gate)
                ))
    return plans


def _gate_to_role(gate: GateId) -> str:
    mapping = {
        GateId.G1_AVAILABILITY: "CUSTODIAN",
        GateId.G2_TECHNICAL: "ELECTRICAL_ENGINEER",
        GateId.G3_CONDITION: "ELECTRICAL_ENGINEER",
        GateId.G4_AUTHORIZATION: "OWNER_REPRESENTATIVE",
        GateId.C_COMMERCIAL: "PROCUREMENT_LEAD",
    }
    return mapping.get(gate, "PROJECT_MANAGER")


def _gate_to_question(gate: GateId, option: OptionAssessment) -> str:
    questions = {
        GateId.G1_AVAILABILITY: f"Can physical verification be completed for {option.equipment_id}?",
        GateId.G2_TECHNICAL: f"Does {option.equipment_id} meet all mandatory technical requirements?",
        GateId.G3_CONDITION: f"What is the post-refurbishment condition of {option.equipment_id}?",
        GateId.G4_AUTHORIZATION: f"Will the owner consent to transfer {option.equipment_id}?",
        GateId.C_COMMERCIAL: f"What are the firm costs and schedule for {option.option_id}?",
    }
    return questions.get(gate, f"Resolve {gate.value} for {option.option_id}")


def _estimate_resolution_weeks(gate: GateId) -> float:
    estimates = {
        GateId.G1_AVAILABILITY: 2.0,
        GateId.G2_TECHNICAL: 3.0,
        GateId.G3_CONDITION: 4.0,
        GateId.G4_AUTHORIZATION: 4.0,
        GateId.C_COMMERCIAL: 2.0,
    }
    return estimates.get(gate, 2.0)
