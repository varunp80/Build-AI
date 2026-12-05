"""Decision Kernel Package."""
from buildcycle.kernel.decision_selector import (
    DecisionContext,
    _build_parallel_resolution,
    _build_required_approvals,
    _compute_breach,
    _exceeds_threshold,
    _map_gate_to_decision,
    select_decision,
)
from buildcycle.kernel.gate_assigner import (
    assign_c_commercial,
    assign_g1_availability,
    assign_g2_technical,
    assign_g3_condition,
    assign_g4_authorization,
    assign_gate_status,
)
from buildcycle.kernel.invariant_checker import (
    InvariantViolation,
    check_invariants,
    validate_and_downgrade,
)
from buildcycle.kernel.option_builder import (
    NOT_APPLICABLE_REASONS,
    OptionCandidate,
    apply_not_applicable,
    build_option_candidates,
    create_dimension_assessment,
    create_empty_dimensions,
)
from buildcycle.kernel.ranker import (
    RankedOption,
    compute_tier,
    get_lowest_cost_option,
    rank_options,
)
from buildcycle.kernel.recommendation_builder import (
    _build_cost_implications,
    _build_decision_confidence,
    _build_schedule_advisory,
    _build_schedule_implications,
    _collect_all_evidence,
    _collect_risks,
    _find_weakest_dimension,
    _generate_rationale,
    build_recommendation,
)

__all__ = [
    # option_builder
    "build_option_candidates",
    "apply_not_applicable",
    "create_dimension_assessment",
    "create_empty_dimensions",
    "OptionCandidate",
    "NOT_APPLICABLE_REASONS",
    # gate_assigner
    "assign_g1_availability",
    "assign_g2_technical",
    "assign_g3_condition",
    "assign_g4_authorization",
    "assign_c_commercial",
    "assign_gate_status",
    # ranker
    "rank_options",
    "get_lowest_cost_option",
    "compute_tier",
    "RankedOption",
    # decision_selector
    "select_decision",
    "DecisionContext",
    "_exceeds_threshold",
    "_compute_breach",
    "_map_gate_to_decision",
    "_build_required_approvals",
    "_build_parallel_resolution",
    # recommendation_builder
    "build_recommendation",
    "_find_weakest_dimension",
    "_build_decision_confidence",
    "_build_cost_implications",
    "_build_schedule_implications",
    "_collect_risks",
    "_collect_all_evidence",
    "_build_schedule_advisory",
    "_generate_rationale",
    # invariant_checker
    "check_invariants",
    "validate_and_downgrade",
    "InvariantViolation",
]
