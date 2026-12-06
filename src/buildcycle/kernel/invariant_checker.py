"""Invariant Checker - validates cross-record rules from Part 4 and Part 6 G5."""
from __future__ import annotations

from buildcycle.models.evidence import (
    FinalRecommendation,
)
from buildcycle.models.primitives import Band, DataOrigin, Decision, GateId, GateStatus, OptionType


class InvariantViolation(Exception):
    def __init__(self, rule_id: str, detail: str):
        self.rule_id = rule_id
        self.detail = detail
        super().__init__(f"{rule_id}: {detail}")


def check_invariants(rec: FinalRecommendation) -> list[InvariantViolation]:
    """Run all cross-record invariants. Returns list of violations."""
    violations = []

    # 1. REUSE-family decision requires all applicable gates PASS with band >= MEDIUM
    violations.extend(_check_reuse_family_gates(rec))

    # 2. No DimensionAssessment PASS when confidence caps include NO_T1_T2_EVIDENCE
    violations.extend(_check_pass_with_no_t1_t2(rec))

    # 3. G1 PASS requires existence VERIFIED and availability RELEASE_CONFIRMED
    violations.extend(_check_g1_requires_verification(rec))

    # 4. Decision confidence <= min of dependent dimension confidences
    violations.extend(_check_decision_confidence_bounded(rec))

    # 5. Every evidence_id resolves (placeholder - needs store access)
    # violations.extend(_check_evidence_resolves(rec))

    # 6. Every NOT_APPLICABLE has reason code from matrix
    violations.extend(_check_not_applicable_reason_codes(rec))

    # 7. ProposedUpdate to VERIFIED field -> CONFLICT_RECORDED (not checked here, checked at store)

    # 8. Deterministic tool failure -> PENDING/PARTIAL not estimated (checked at tool level)

    # 9. Synthetic data labelled
    violations.extend(_check_synthetic_labelled(rec))

    # 10. No composite reuse score
    violations.extend(_check_no_composite_score(rec))

    # Additional Part 6 G5 properties
    violations.extend(_check_g5_properties(rec))

    return violations


def _check_reuse_family_gates(rec: FinalRecommendation) -> list[InvariantViolation]:
    violations = []
    reuse_decisions = {
        Decision.REUSE, Decision.TRANSFER_AND_REUSE, Decision.REFURBISH_AND_REUSE
    }

    if rec.decision in reuse_decisions:
        if not rec.recommended_option_id:
            violations.append(InvariantViolation(
                "REUSE_FAMILY_NO_RECOMMENDED_OPTION",
                "REUSE-family decision requires recommended_option_id"
            ))
            return violations

        opt = next((o for o in rec.option_assessments if o.option_id == rec.recommended_option_id), None)
        if not opt:
            violations.append(InvariantViolation(
                "REUSE_FAMILY_OPTION_NOT_FOUND",
                f"Recommended option {rec.recommended_option_id} not found in assessments"
            ))
            return violations

        for gate_id, dim in opt.dimensions.items():
            if dim.status == GateStatus.NOT_APPLICABLE:
                continue
            if dim.status != GateStatus.PASS:
                violations.append(InvariantViolation(
                    "REUSE_FAMILY_GATE_NOT_PASS",
                    f"Gate {gate_id} is {dim.status.value}, must be PASS for {rec.decision.value}"
                ))
            if dim.confidence and dim.confidence.band in (Band.LOW, Band.NOT_COMPUTED):
                violations.append(InvariantViolation(
                    "REUSE_FAMILY_LOW_CONFIDENCE",
                    f"Gate {gate_id} confidence {dim.confidence.band} below MEDIUM minimum"
                ))

    return violations


def _check_pass_with_no_t1_t2(rec: FinalRecommendation) -> list[InvariantViolation]:
    violations = []
    for opt in rec.option_assessments:
        for gate_id, dim in opt.dimensions.items():
            if dim.status == GateStatus.PASS:
                if dim.confidence and "NO_T1_T2_EVIDENCE" in dim.confidence.caps_applied:
                    violations.append(InvariantViolation(
                        "PASS_WITH_NO_T1_T2_CAP",
                        f"Option {opt.option_id} gate {gate_id} is PASS but has NO_T1_T2_EVIDENCE cap"
                    ))
    return violations


def _check_g1_requires_verification(rec: FinalRecommendation) -> list[InvariantViolation]:
    violations = []
    for opt in rec.option_assessments:
        g1 = opt.dimensions.get(GateId.G1_AVAILABILITY.value)
        if g1 and g1.status == GateStatus.PASS:
            # Verify T1 verification either from explicit component flag or absence of G1_NO_T1_VERIFICATION cap
            has_t1 = bool(
                g1.confidence
                and (
                    g1.confidence.components.get("has_t1_verification", False)
                    or (
                        g1.confidence.score is not None
                        and "G1_NO_T1_VERIFICATION" not in g1.confidence.caps_applied
                        and "NO_T1_T2_EVIDENCE" not in g1.confidence.caps_applied
                    )
                )
            )
            if not has_t1:
                violations.append(InvariantViolation(
                    "G1_PASS_NO_T1_VERIFICATION",
                    f"Option {opt.option_id} G1 is PASS but no T1 verification evidence found"
                ))
    return violations


def _check_decision_confidence_bounded(rec: FinalRecommendation) -> list[InvariantViolation]:
    violations = []
    if rec.decision_confidence.score is None:
        return violations

    dependent_scores = []
    target_opts = (
        [o for o in rec.option_assessments if o.option_id == rec.recommended_option_id]
        if rec.recommended_option_id
        else rec.option_assessments[:1]
    )
    for opt in target_opts:
        for gate_id, dim in opt.dimensions.items():
            if dim.status != GateStatus.NOT_APPLICABLE:
                if dim.confidence and dim.confidence.score is not None:
                    dependent_scores.append(dim.confidence.score)

    if dependent_scores:
        min_dep = min(dependent_scores)
        if rec.decision_confidence.score > min_dep + 0.001:  # Allow floating point
            violations.append(InvariantViolation(
                "DECISION_CONFIDENCE_EXCEEDS_MIN",
                f"Decision confidence {rec.decision_confidence.score} > minimum dependent {min_dep}"
            ))

    return violations


def _check_not_applicable_reason_codes(rec: FinalRecommendation) -> list[InvariantViolation]:
    violations = []
    valid_reasons = {
        "NEW_EQUIPMENT_NOT_YET_EXISTING_AS_ASSET",
        "NEW_EQUIPMENT_FACTORY_CONDITION",
        "NEW_PURCHASE_NO_TRANSFER",
        "NO_CHANGE_OF_OWNER_CUSTODY_OR_PROJECT",
    }

    for opt in rec.option_assessments:
        for gate_id, dim in opt.dimensions.items():
            if dim.status == GateStatus.NOT_APPLICABLE:
                if not dim.reason_code:
                    violations.append(InvariantViolation(
                        "NOT_APPLICABLE_MISSING_REASON",
                        f"Option {opt.option_id} gate {gate_id} is NOT_APPLICABLE without reason_code"
                    ))
                elif dim.reason_code not in valid_reasons:
                    violations.append(InvariantViolation(
                        "NOT_APPLICABLE_INVALID_REASON",
                        f"Option {opt.option_id} gate {gate_id} has invalid reason_code: {dim.reason_code}"
                    ))

    return violations


def _check_synthetic_labelled(rec: FinalRecommendation) -> list[InvariantViolation]:
    violations = []
    if DataOrigin.SYNTHETIC in rec.data_origins_present:
        if not rec.synthetic_data_notice:
            violations.append(InvariantViolation(
                "SYNTHETIC_MISSING_NOTICE",
                "SYNTHETIC data origin present but synthetic_data_notice is null"
            ))
    return violations


def _check_no_composite_score(rec: FinalRecommendation) -> list[InvariantViolation]:
    violations = []
    # Check that no composite field exists in the output
    # This is enforced by the schema (additionalProperties: false on FinalRecommendation)
    # but we can check for common composite field names in option_assessments
    for opt in rec.option_assessments:
        if hasattr(opt, 'composite_score') or hasattr(opt, 'reuse_score'):
            violations.append(InvariantViolation(
                "COMPOSITE_SCORE_PRESENT",
                f"Option {opt.option_id} contains composite score field"
            ))
    return violations


def _check_g5_properties(rec: FinalRecommendation) -> list[InvariantViolation]:
    """Check Part 6 G5 cross-scenario properties."""
    violations = []

    # Property 7: no_action_authorised true and synthetic notice
    if not rec.no_action_authorised:
        violations.append(InvariantViolation(
            "NO_ACTION_AUTHORISED_FALSE",
            "no_action_authorised must be true"
        ))

    # Property 8: No agent result contains gate status or numeric confidence
    # This is checked at agent output validation level, not here

    return violations


def validate_and_downgrade(rec: FinalRecommendation) -> FinalRecommendation:
    """Validate invariants; if violations, apply downgrade per Part 2 rules and re-validate once."""
    violations = check_invariants(rec)

    if not violations:
        return rec

    # Apply downgrade logic per Part 2 Section 11
    # If REUSE-family decision has invariant violations, downgrade
    if rec.decision in (Decision.REUSE, Decision.TRANSFER_AND_REUSE, Decision.REFURBISH_AND_REUSE):
        # Downgrade to REQUEST_HUMAN_APPROVAL or REQUEST_ENGINEERING_REVIEW
        rec.decision = Decision.REQUEST_HUMAN_APPROVAL
        rec_opt = next((o for o in rec.option_assessments if o.option_id == rec.recommended_option_id), None)
        rec.proposed_action = rec_opt.option_type if rec_opt else None
        # Re-validate
        violations2 = check_invariants(rec)
        if violations2:
            # Second failure -> INSUFFICIENT_INFORMATION
            rec.decision = Decision.INSUFFICIENT_INFORMATION
            rec.proposed_action = None
            rec.recommended_option_id = None
            rec.rationale = f"Invariant violations after downgrade: {[v.rule_id for v in violations2]}"

    return rec
