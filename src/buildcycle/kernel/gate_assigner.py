"""Gate Assigner - assigns gate statuses per Part 2 Section 5 evidence standards."""
from __future__ import annotations

from buildcycle.models.evidence import DimensionAssessment
from buildcycle.models.primitives import (
    AssessmentState,
    AuthorizationState,
    AvailabilityStatus,
    ExistenceStatus,
    GateId,
    GateStatus,
    OptionType,
    ReadinessClass,
)


def assign_g1_availability(
    availability_record: dict,
    policy: dict
) -> tuple[GateStatus, AssessmentState, list[str], list[str]]:
    """Assign G1_AVAILABILITY per Section 5.1."""
    identification = availability_record.get("identification_status")
    existence = availability_record.get("existence") or {}
    availability = availability_record.get("availability") or {}

    existence_status = existence.get("status") or availability_record.get("existence_status")
    availability_status = availability.get("status") or availability_record.get("availability_status")

    # PASS requires all three
    identity_corroborated = identification == "IDENTITY_CORROBORATED"
    existence_verified = existence_status == ExistenceStatus.VERIFIED
    availability_confirmed = availability_status == AvailabilityStatus.RELEASE_CONFIRMED

    if identity_corroborated and existence_verified and availability_confirmed:
        return GateStatus.PASS, AssessmentState.COMPLETED, [], []

    # FAIL requires affirmative contrary evidence T1/T2
    if existence_status == ExistenceStatus.REFUTED:
        return GateStatus.FAIL, AssessmentState.COMPLETED, [], ["Existence refuted by T1/T2 evidence"]

    if availability_status == AvailabilityStatus.COMMITTED_ELSEWHERE:
        return GateStatus.FAIL, AssessmentState.COMPLETED, [], ["Committed elsewhere per T1/T2"]

    if identification == "IDENTITY_CONFLICTED":
        return GateStatus.FAIL, AssessmentState.COMPLETED, [], ["Identity conflict per T1/T2"]

    # UNRESOLVED otherwise
    missing = []
    if not identity_corroborated:
        missing.append("Identity not corroborated (only DOCUMENT_IDENTIFIED)")
    if not existence_verified:
        if existence_status == ExistenceStatus.STALE_VERIFICATION:
            missing.append("Verification stale")
        elif existence_status == ExistenceStatus.NOT_VERIFIED:
            missing.append("No physical verification")
        else:
            missing.append("Existence not verified")
    if not availability_confirmed:
        missing.append("Custodian release not confirmed")

    return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, missing, []


def assign_g2_technical(
    comparison_results: list[dict],
    requirement_items: list[dict],
    engineering_signoff: bool,
    signoff_required_classes: list[str],
    equipment_class: str
) -> tuple[GateStatus, AssessmentState, list[str], list[str]]:
    """Assign G2_TECHNICAL per Section 5.2."""
    mandatory_items = [r for r in requirement_items if r.get("mandatory", False)]

    # Check all mandatory requirements have results
    checked_reqs = set()
    for cr in comparison_results:
        checked_reqs.add(cr.get("requirement_item_id"))

    missing_checks = [m["requirement_item_id"] for m in mandatory_items if m["requirement_item_id"] not in checked_reqs]
    if missing_checks:
        return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, [f"Missing checks: {missing_checks}"], []

    # Check for MISMATCH on mandatory
    for cr in comparison_results:
        req_item = next((r for r in requirement_items if r["requirement_item_id"] == cr["requirement_item_id"]), None)
        if req_item and req_item.get("mandatory", False):
            res_val = cr.get("result") or cr.get("tool_result")
            if res_val == "MISMATCH":
                return GateStatus.FAIL, AssessmentState.COMPLETED, [], [f"Mandatory mismatch: {cr['requirement_item_id']}"]
            if res_val == "CONFLICTING":
                return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, [f"Conflicting evidence: {cr['requirement_item_id']}"], []
            if res_val in ("UNVERIFIABLE", "UNCHECKED", None):
                return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, [f"Unverifiable/unchecked: {cr['requirement_item_id']}"], []

    # Engineering sign-off for required classes
    if equipment_class in signoff_required_classes and not engineering_signoff:
        return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, ["Engineering sign-off required but not found"], []

    return GateStatus.PASS, AssessmentState.COMPLETED, [], []


def assign_g3_condition(
    condition_record: dict,
    option_type: OptionType
) -> tuple[GateStatus, AssessmentState, list[str], list[str]]:
    """Assign G3_CONDITION per Section 5.3."""
    if not condition_record:
        return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, ["Condition assessment missing"], []
    readiness = condition_record.get("readiness_classification")

    if option_type in (OptionType.REUSE, OptionType.TRANSFER_AND_REUSE):
        if readiness == ReadinessClass.READY_FOR_REUSE:
            return GateStatus.PASS, AssessmentState.COMPLETED, [], []
        if readiness == ReadinessClass.REQUIRES_REFURBISHMENT:
            return GateStatus.FAIL, AssessmentState.COMPLETED, [], ["Requires refurbishment for plain reuse"]
        if readiness == ReadinessClass.NOT_RECOMMENDED:
            return GateStatus.FAIL, AssessmentState.COMPLETED, [], ["Not recommended per inspection"]
        return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, [f"Readiness: {readiness}"], []

    if option_type == OptionType.REFURBISH_AND_REUSE:
        if readiness == ReadinessClass.REQUIRES_REFURBISHMENT:
            # Check if refurbishment scope exists with re-test hold points
            scope = condition_record.get("refurbishment_scope", [])
            if scope and all(s.get("required_retest") for s in scope):
                return GateStatus.PASS, AssessmentState.COMPLETED, [], []
            return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, ["Refurbishment scope missing re-test hold points"], []
        if readiness == ReadinessClass.READY_FOR_REUSE:
            return GateStatus.PASS, AssessmentState.COMPLETED, [], []
        return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, [f"Readiness: {readiness}"], []

    # PROCURE_NEW - NOT_APPLICABLE handled by option builder
    return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, [], []


def assign_g4_authorization(
    authorization_record: dict,
    option_type: OptionType,
    ownership_no_change: bool = False
) -> tuple[GateStatus, AssessmentState, list[str], list[str]]:
    """Assign G4_AUTHORIZATION per Section 5.4."""
    if option_type == OptionType.REUSE and ownership_no_change:
        return GateStatus.NOT_APPLICABLE, AssessmentState.COMPLETED, ["NO_CHANGE_OF_OWNER_CUSTODY_OR_PROJECT"], []

    if option_type == OptionType.PROCURE_NEW:
        return GateStatus.NOT_APPLICABLE, AssessmentState.COMPLETED, ["NEW_PURCHASE_NO_TRANSFER"], []

    auth = authorization_record.get("authorization") if isinstance(authorization_record.get("authorization"), dict) else authorization_record
    ownership = authorization_record.get("ownership") if isinstance(authorization_record.get("ownership"), dict) else authorization_record.get("ownership", {})

    auth_state = auth.get("authorization_state")
    if auth_state == AuthorizationState.AUTHORIZATION_RECORDED:
        return GateStatus.PASS, AssessmentState.COMPLETED, [], []

    if auth_state == AuthorizationState.PROHIBITED_BY_RECORD:
        return GateStatus.FAIL, AssessmentState.COMPLETED, [], ["Transfer prohibited by record"]

    missing = []
    if auth_state == AuthorizationState.APPROVAL_REQUIRED_NOT_OBTAINED:
        missing.append("Owner consent required but not obtained")
    if not ownership.get("ownership_class") or ownership.get("ownership_class") == "UNKNOWN":
        missing.append("Ownership class unknown")
    if not auth.get("required_approvers"):
        missing.append("Required approvers not identified")

    return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, missing, []


def assign_c_commercial(
    cost_schedule_result: dict,
    required_on_site: str = None,
    budget_limit: float = None
) -> tuple[GateStatus, AssessmentState, list[str], list[str]]:
    """Assign C_COMMERCIAL per Section 5.5."""
    status = cost_schedule_result.get("status")
    outputs = cost_schedule_result.get("outputs", {})

    if status in ("FAILED", "PENDING", None):
        return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, ["Cost computation incomplete"], []

    total_cost = outputs.get("total_cost")
    earliest_on_site = outputs.get("earliest_on_site_date")

    if status == "PARTIAL":
        return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, list(cost_schedule_result.get("pending_items") or ["Partial cost/schedule inputs"]), []

    if total_cost is None:
        return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, ["Missing required cost inputs"], []

    if earliest_on_site is None:
        return GateStatus.UNRESOLVED, AssessmentState.COMPLETED, ["Missing schedule inputs"], []

    # Check schedule
    if required_on_site and earliest_on_site:
        from datetime import date
        req = date.fromisoformat(required_on_site)
        earliest = date.fromisoformat(earliest_on_site)
        if earliest > req:
            return GateStatus.FAIL, AssessmentState.COMPLETED, [], [f"Misses required date by {(earliest - req).days} days"]

    # Check budget
    if budget_limit is not None and total_cost is not None:
        if total_cost > budget_limit:
            return GateStatus.FAIL, AssessmentState.COMPLETED, [], [f"Exceeds budget: {total_cost} > {budget_limit}"]

    return GateStatus.PASS, AssessmentState.COMPLETED, [], []


def assign_gate_status(
    gate: GateId,
    option_type: OptionType,
    availability_record: dict = None,
    comparison_results: list[dict] = None,
    requirement_items: list[dict] = None,
    engineering_signoff: bool = False,
    signoff_required_classes: list[str] = None,
    equipment_class: str = None,
    condition_record: dict = None,
    authorization_record: dict = None,
    cost_schedule_result: dict = None,
    required_on_site: str = None,
    budget_limit: float = None,
    ownership_no_change: bool = False,
    short_circuit: bool = False,
    evidence_ids: list[str] = None,
    key_findings: list[str] = None,
) -> DimensionAssessment:
    """Main entry point for gate assignment."""
    from buildcycle.kernel.option_builder import NOT_APPLICABLE_REASONS

    if (option_type, gate) in NOT_APPLICABLE_REASONS:
        if gate != GateId.G4_AUTHORIZATION or option_type != OptionType.REUSE or ownership_no_change:
            return DimensionAssessment(
                status=GateStatus.NOT_APPLICABLE,
                assessment_state=AssessmentState.COMPLETED,
                reason_code=NOT_APPLICABLE_REASONS[(option_type, gate)],
                confidence=None,
                evidence_ids=[],
                key_findings=[],
                missing_items=[],
            )

    if short_circuit:
        return DimensionAssessment(
            status=GateStatus.UNRESOLVED,
            assessment_state=AssessmentState.SKIPPED_AFTER_FAIL,
            evidence_ids=[],
            key_findings=[],
            missing_items=["Skipped after verified FAIL on another gate"]
        )

    if gate == GateId.G1_AVAILABILITY:
        status, state, missing, findings = assign_g1_availability(availability_record or {}, {})
    elif gate == GateId.G2_TECHNICAL:
        status, state, missing, findings = assign_g2_technical(
            comparison_results or [], requirement_items or [],
            engineering_signoff, signoff_required_classes or [], equipment_class or ""
        )
    elif gate == GateId.G3_CONDITION:
        status, state, missing, findings = assign_g3_condition(condition_record or {}, option_type)
    elif gate == GateId.G4_AUTHORIZATION:
        status, state, missing, findings = assign_g4_authorization(
            authorization_record or {}, option_type, ownership_no_change
        )
    elif gate == GateId.C_COMMERCIAL:
        status, state, missing, findings = assign_c_commercial(
            cost_schedule_result or {}, required_on_site, budget_limit
        )
    else:
        status, state, missing, findings = GateStatus.UNRESOLVED, AssessmentState.COMPLETED, [], []

    return DimensionAssessment(
        status=status,
        assessment_state=state,
        evidence_ids=list(dict.fromkeys(evidence_ids or [])),
        key_findings=list(key_findings or []) + findings,
        missing_items=missing
    )
