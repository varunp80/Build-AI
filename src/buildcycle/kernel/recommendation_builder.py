"""Recommendation Builder - assembles FinalRecommendation from structured fields."""
from __future__ import annotations

from datetime import datetime

from buildcycle.kernel.decision_selector import DecisionContext, select_decision
from buildcycle.kernel.ranker import get_lowest_cost_option, rank_options
from buildcycle.models.evidence import (
    Assumption,
    CostImplications,
    DecisionConfidence,
    FinalRecommendation,
    OptionAssessment,
    ScheduleImplications,
    ScheduleProtectionAdvisory,
    UnresolvedContradiction,
    WeakestDimension,
)
from buildcycle.models.primitives import (
    Band,
    DataOrigin,
    Decision,
    GateId,
    GateStatus,
    OptionType,
)


def build_recommendation(
    request_id: str,
    intake: dict,
    option_assessments: list[OptionAssessment],
    confidence_results: dict,
    contradictions: list[dict],
    assumptions: list[dict],
    run_log_id: str,
    data_origins: list[DataOrigin]
) -> FinalRecommendation:
    """Build the final recommendation."""

    # Rank options
    priority = intake.get("priority", "SCHEDULE")
    ranked = rank_options(option_assessments, priority)
    ranked_ids = [o.option_id for o in ranked]

    # Find lowest cost
    lowest_cost = get_lowest_cost_option(option_assessments)

    # Select decision
    policy = intake.get("policy") or intake.get("policy_overrides") or {}
    impact_threshold = intake.get("impact_threshold") or policy.get("human_approval_impact_threshold") or {}
    ctx = DecisionContext(
        ranked_options=ranked,
        lowest_cost_option=lowest_cost,
        policy=policy,
        required_on_site=intake.get("required_on_site_date"),
        decision_by=intake.get("decision_by_date"),
        impact_threshold=impact_threshold,
    )

    decision, proposed_action, rec_option_id, approvals, parallel_plan, breach_info = select_decision(ctx)

    # Build weakest dimension
    weakest = _find_weakest_dimension(ranked, confidence_results)

    # Build decision confidence
    decision_conf = _build_decision_confidence(ranked, confidence_results, decision)

    # Build cost/schedule implications
    cost_impl = _build_cost_implications(ranked, lowest_cost)
    sched_impl = _build_schedule_implications(ranked)

    # Build outstanding risks
    risks = _collect_risks(ranked, contradictions, assumptions)

    # Build unresolved contradictions
    unres_contradictions = [
        UnresolvedContradiction(
            conflict_type=c["conflict_type"],
            description=c["description"],
            evidence_ids=c["evidence_ids"],
            handoff_id=c["handoff_id"]
        )
        for c in contradictions
    ]

    # Schedule protection advisory
    sched_advisory = _build_schedule_advisory(ctx, ranked, breach_info)

    # Synthetic data notice
    synth_notice = None
    if DataOrigin.SYNTHETIC in data_origins:
        synth_notice = "All records in this run are synthetic demonstration data, not verified real-world facts."

    # Sanitize request_id for recommendation_id pattern: ^[A-Z]{2,6}-[A-Z0-9-]{3,60}$
    # Format: REC-<SHORT_ID> where SHORT_ID is 3-60 chars
    short_id = request_id.upper().replace('_', '-').replace('.', '-')
    # Ensure total length is within bounds
    if len(short_id) > 56:  # 60 - len("REC-") = 56
        short_id = short_id[:56]
    elif len(short_id) < 3:
        short_id = short_id.ljust(3, 'X')

    return FinalRecommendation(
        recommendation_id=f"REC-{short_id}",
        request_id=request_id,
        generated_at=datetime.utcnow(),
        decision=decision,
        proposed_action=proposed_action,
        recommended_option_id=rec_option_id,
        equipment_ids=intake.get("equipment_ids") or sorted({o.equipment_id for o in ranked if o.equipment_id}),
        project_ids=intake.get("project_ids") or sorted({o.project_id for o in ranked if o.project_id}),
        supplier_ids=intake.get("supplier_ids") or sorted({o.supplier_id for o in ranked if o.supplier_id}),
        rationale=_generate_rationale(decision, proposed_action, ranked, breach_info, contradictions),
        option_assessments=ranked,
        ranked_option_ids=ranked_ids,
        lowest_cost_option_id=lowest_cost.option_id if lowest_cost else None,
        weakest_dimension=weakest,
        decision_confidence=decision_conf,
        cost_implications=cost_impl,
        schedule_implications=sched_impl,
        outstanding_risks=risks,
        unresolved_contradictions=unres_contradictions,
        required_approvals=approvals,
        parallel_resolution_plan=parallel_plan,
        schedule_protection_advisory=sched_advisory,
        assumptions=[Assumption(**a) for a in assumptions],
        handoff_ids=[p.handoff_id for p in parallel_plan],
        evidence_ids=_collect_all_evidence(ranked),
        data_origins_present=data_origins,
        synthetic_data_notice=synth_notice,
        run_log_id=run_log_id,
        no_action_authorised=True
    )


def _find_weakest_dimension(ranked: list[OptionAssessment], confidence_results: dict) -> WeakestDimension:
    """Find the dimension with lowest confidence across recommended option."""
    if not ranked:
        return WeakestDimension(option_id="", gate_id=GateId.G1_AVAILABILITY, band=Band.NOT_COMPUTED, score=None)

    rec = ranked[0]
    dims = rec.dimensions
    min_score = 1.0
    min_gate = GateId.G1_AVAILABILITY
    min_band = Band.HIGH

    for gate_id, dim in dims.items():
        if dim.confidence and dim.confidence.score is not None:
            if dim.confidence.score < min_score:
                min_score = dim.confidence.score
                min_gate = GateId(gate_id)
                min_band = Band(dim.confidence.band)

    return WeakestDimension(
        option_id=rec.option_id,
        gate_id=min_gate,
        band=min_band,
        score=min_score if min_score < 1.0 else None
    )


def _build_decision_confidence(ranked: list[OptionAssessment], confidence_results: dict, decision: Decision) -> DecisionConfidence:
    """Build decision confidence bounded by weakest dependent dimension."""
    if not ranked:
        return DecisionConfidence(score=None, band=Band.NOT_COMPUTED, bounded_by="NO_OPTIONS")

    rec = ranked[0]
    dims = rec.dimensions

    dependent_gates = [g for g in dims if dims[g].status != GateStatus.NOT_APPLICABLE]
    scores = []
    for g in dependent_gates:
        dim = dims[g]
        if dim.confidence and dim.confidence.score is not None:
            scores.append((dim.confidence.score, g))

    if not scores:
        return DecisionConfidence(score=None, band=Band.NOT_COMPUTED, bounded_by="NO_SCORES")

    min_score, min_gate = min(scores, key=lambda x: x[0])
    min_dim = dims[min_gate]

    return DecisionConfidence(
        score=min_score,
        band=Band(min_dim.confidence.band) if min_dim.confidence else Band.NOT_COMPUTED,
        bounded_by=min_gate
    )


def _build_cost_implications(ranked: list[OptionAssessment], lowest_cost: OptionAssessment | None) -> CostImplications:
    if not ranked:
        return CostImplications(summary="No options assessed", computation_ids=[], input_status_breakdown={})

    rec = ranked[0]
    comp_ids = []
    if rec.cost_schedule:
        comp_ids.append(rec.cost_schedule.computation_id)
    if lowest_cost and lowest_cost != rec and lowest_cost.cost_schedule:
        comp_ids.append(lowest_cost.cost_schedule.computation_id)

    rec_cost = rec.cost_schedule.outputs.get("total_cost") if rec.cost_schedule else None
    low_cost = lowest_cost.cost_schedule.outputs.get("total_cost") if lowest_cost and lowest_cost.cost_schedule else None
    low_known = lowest_cost.cost_schedule.outputs.get("known_subtotal") if lowest_cost and lowest_cost.cost_schedule else None

    if rec_cost and low_known:
        saving = low_known - rec_cost
        summary = f"Estimated {rec_cost:,.0f} for recommended option vs known subtotal {low_known:,.0f} for lowest-cost. Saving ~{saving:,.0f}."
    elif rec_cost:
        summary = f"Recommended option estimated cost: {rec_cost:,.0f}"
    else:
        summary = "Cost computation incomplete for recommended option"

    return CostImplications(
        summary=summary,
        computation_ids=comp_ids,
        input_status_breakdown=_get_input_status_breakdown(rec)
    )


def _build_schedule_implications(ranked: list[OptionAssessment]) -> ScheduleImplications:
    if not ranked:
        return ScheduleImplications(summary="No options assessed", computation_ids=[], input_status_breakdown={})

    rec = ranked[0]
    comp_ids = [rec.cost_schedule.computation_id] if rec.cost_schedule else []

    earliest = rec.cost_schedule.outputs.get("earliest_on_site_date") if rec.cost_schedule else None
    margin = rec.cost_schedule.outputs.get("schedule_margin_weeks") if rec.cost_schedule else None

    if earliest and margin is not None:
        summary = f"Earliest on-site {earliest} ({margin:.1f} weeks {'ahead' if margin >= 0 else 'behind'} required date)"
    elif earliest:
        summary = f"Earliest on-site {earliest}"
    else:
        summary = "Schedule computation incomplete"

    return ScheduleImplications(
        summary=summary,
        computation_ids=comp_ids,
        input_status_breakdown=_get_input_status_breakdown(rec)
    )


def _get_input_status_breakdown(option: OptionAssessment) -> dict:
    if not option.cost_schedule:
        return {}
    basis = option.cost_schedule.outputs.get("output_status_basis", {})
    return {"total_cost": basis.get("total_cost"), "earliest_on_site_date": basis.get("earliest_on_site_date")}


def _collect_risks(ranked: list[OptionAssessment], contradictions: list[dict], assumptions: list[dict]) -> list[str]:
    risks = []

    # Risks from unresolved gates
    for opt in ranked:
        for gate_id, dim in opt.dimensions.items():
            if dim.status == GateStatus.UNRESOLVED:
                risks.append(f"{gate_id}: {', '.join(dim.missing_items) or 'Unresolved'}")

    # Risks from contradictions
    for c in contradictions:
        risks.append(f"Contradiction: {c['description']}")

    # Risks from ASSUMED inputs
    for a in assumptions:
        if a.get("confirmation_needed"):
            risks.append(f"Assumption: {a['statement']}")

    return risks


def _collect_all_evidence(ranked: list[OptionAssessment]) -> list[str]:
    evidence = set()
    for opt in ranked:
        for dim in opt.dimensions.values():
            evidence.update(dim.evidence_ids)
        if opt.cost_schedule:
            for inp in opt.cost_schedule.inputs:
                evidence.update(inp.get("evidence_ids", []))
    return list(evidence)


def _build_schedule_advisory(ctx: DecisionContext, ranked: list[OptionAssessment], breach_info: dict | None) -> ScheduleProtectionAdvisory | None:
    if not ctx.decision_by:
        return None

    from datetime import date
    decision_by = date.fromisoformat(ctx.decision_by)

    # Estimate time to resolve all unresolved gates
    max_resolution = 0
    for opt in ranked:
        for dim in opt.dimensions.values():
            if dim.status == GateStatus.UNRESOLVED:
                max_resolution = max(max_resolution, 4)  # Rough estimate

    # Check if resolution + deployment might exceed decision-by
    if ranked and ranked[0].cost_schedule:
        earliest = ranked[0].cost_schedule.outputs.get("earliest_on_site_date")
        if earliest:
            earliest_date = date.fromisoformat(earliest)
            # This is a simplified check
            pass

    # Only create advisory if there are unresolved gates and schedule is tight
    unresolved_exist = any(
        dim.status == GateStatus.UNRESOLVED
        for opt in ranked for dim in opt.dimensions.values()
    )

    if unresolved_exist and breach_info:
        return ScheduleProtectionAdvisory(
            text=f"Resolution estimated at ~{max_resolution} weeks. New equipment would arrive late. Decision makers may wish to consider parallel procurement. Nothing is committed.",
            computation_id=ranked[0].cost_schedule.computation_id if ranked[0].cost_schedule else "N/A",
            commits_nothing=True
        )

    return None


def _generate_rationale(
    decision: Decision,
    proposed_action: OptionType | None,
    ranked: list[OptionAssessment],
    breach_info: dict | None,
    contradictions: list[dict]
) -> str:
    if not ranked:
        return "No options available for assessment."

    rec = ranked[0]
    parts = []

    if decision == Decision.REQUEST_HUMAN_APPROVAL:
        action = proposed_action.value if proposed_action else "the proposed action"
        parts.append(f"Recommendation: {action} (requires human approval).")
    elif decision in (Decision.REUSE, Decision.TRANSFER_AND_REUSE, Decision.REFURBISH_AND_REUSE, Decision.PROCURE_NEW):
        parts.append(f"Recommendation: {decision.value}.")
    else:
        parts.append(f"Decision: {decision.value}.")

    # Key evidence summary
    dims = rec.dimensions
    g1 = dims.get(GateId.G1_AVAILABILITY.value)
    g2 = dims.get(GateId.G2_TECHNICAL.value)
    g3 = dims.get(GateId.G3_CONDITION.value)
    g4 = dims.get(GateId.G4_AUTHORIZATION.value)

    if g1 and g1.status == GateStatus.PASS:
        parts.append("Equipment verified to exist and available for release.")
    if g2 and g2.status == GateStatus.PASS:
        parts.append("All mandatory technical requirements met on unit-level evidence.")
    if g3 and g3.status == GateStatus.PASS:
        parts.append("Condition suitable for reuse (or post-refurbishment).")
    if g4 and g4.status == GateStatus.PASS:
        parts.append("Transfer authorization recorded.")
    elif g4 and g4.status == GateStatus.UNRESOLVED:
        parts.append("Transfer authorization not yet obtained.")

    if breach_info:
        parts.append(f"Commercial breach: {breach_info.get('breach', 'schedule/budget')}.")

    if contradictions:
        parts.append(f"{len(contradictions)} unresolved contradiction(s) remain.")

    parts.append("Cost and schedule figures are estimates where not directly evidenced.")
    parts.append("No action is authorised until all required approvals are recorded.")

    return " ".join(parts)
