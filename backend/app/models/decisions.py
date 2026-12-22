"""Canonical Handoff, CostScheduleResult, Dimension/OptionAssessment, FinalRecommendation (Part 4 E6 + P2-P5)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .enums import (
    AssessmentState,
    ComparisonResultCode,
    ConfidenceBand,
    ConflictType,
    DataOrigin,
    Decision,
    DocumentedToolBasis,
    EpistemicStatus,
    EquipmentId,
    EvidenceId,
    EvidenceTier,
    GateId,
    GateStatus,
    HandoffPriority,
    HandoffReason,
    HandoffRole,
    HandoffStatus,
    OptionType,
    ProjectId,
    RecordId,
    Specificity,
    SupplierId,
)
from .evidence import ConfidenceResult


class HandoffRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    handoff_id: RecordId
    created_by: Literal[
        "orchestrator",
        "discover_assets",
        "assess_interoperability",
        "assess_condition",
        "assess_transfer_authorization",
        "analyse_procurement",
        "system",
    ]
    created_at: datetime
    reason_code: HandoffReason
    required_role: HandoffRole
    blocking_gate: GateId | Literal["NONE"]
    option_ids: list[str] = Field(default_factory=list)
    equipment_ids: list[EquipmentId] = Field(default_factory=list)
    question: str = Field(min_length=10)
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    requested_artifact: str | None = None
    priority: HandoffPriority | None = None
    due_by: date | None = None
    status: HandoffStatus
    resolution_note: str | None = None
    resolving_verification_event_id: str | None = None


class CostScheduleInputItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    value: Any = None
    unit: str | None = None
    epistemic_status: EpistemicStatus
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class CostScheduleOutputs(BaseModel):
    model_config = ConfigDict(extra="allow")

    total_cost: float | None = None
    currency: str | None = None
    cost_breakdown: dict[str, Any] = Field(default_factory=dict)
    earliest_on_site_date: date | None = None
    duration_weeks: float | None = None
    schedule_margin_weeks: float | None = None
    cost_of_waiting_per_week: float | None = None
    output_status_basis: dict[str, Any] | None = None
    delta_vs_baseline: dict[str, Any] | None = None


class CostScheduleResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    computation_id: RecordId
    option_id: str
    status: Literal["COMPLETE", "PARTIAL", "FAILED"]
    inputs: list[CostScheduleInputItem]
    outputs: CostScheduleOutputs
    pending_items: list[str]


class DimensionAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: GateStatus
    assessment_state: AssessmentState
    reason_code: str | None = None
    confidence: ConfidenceResult | None
    evidence_ids: list[EvidenceId]
    key_findings: list[str]
    missing_items: list[str]

    @model_validator(mode="after")
    def _validate_not_applicable_reason(self) -> "DimensionAssessment":
        if self.status == GateStatus.NOT_APPLICABLE and not self.reason_code:
            raise ValueError("reason_code is mandatory when status is NOT_APPLICABLE")
        if not self.option_assessments:
            if (
                self.decision != Decision.INSUFFICIENT_INFORMATION
                or self.recommended_option_id is not None
                or self.proposed_action is not None
                or not self.no_action_authorised
            ):
                raise ValueError(
                    "option_assessments must contain at least 1 item unless decision is INSUFFICIENT_INFORMATION with no action authorised"
                )
        return self


class OptionDimensions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    G1_AVAILABILITY: DimensionAssessment
    G2_TECHNICAL: DimensionAssessment
    G3_CONDITION: DimensionAssessment
    G4_AUTHORIZATION: DimensionAssessment
    C_COMMERCIAL: DimensionAssessment


class OptionAssessment(BaseModel):
    """Part 4 E6 + Patches P2 & P3."""

    model_config = ConfigDict(extra="forbid")

    option_id: str
    option_type: OptionType
    equipment_id: EquipmentId | None = None
    project_id: ProjectId
    supplier_id: SupplierId | None = None
    tier: Literal["CLEARED", "CONDITIONAL", "ELIMINATED"]
    elimination_reasons: list[GateId] = Field(default_factory=list)
    dimensions: OptionDimensions
    cost_schedule: CostScheduleResult | None = None

    @model_validator(mode="after")
    def _validate_p2_p3_option_tier_rules(self) -> "OptionAssessment":
        dim_map = {
            GateId.G1_AVAILABILITY: self.dimensions.G1_AVAILABILITY,
            GateId.G2_TECHNICAL: self.dimensions.G2_TECHNICAL,
            GateId.G3_CONDITION: self.dimensions.G3_CONDITION,
            GateId.G4_AUTHORIZATION: self.dimensions.G4_AUTHORIZATION,
            GateId.C_COMMERCIAL: self.dimensions.C_COMMERCIAL,
        }
        failing = [gid for gid, dim in dim_map.items() if dim.status == GateStatus.FAIL]
        unresolved = [gid for gid, dim in dim_map.items() if dim.status == GateStatus.UNRESOLVED]

        if self.tier == "ELIMINATED":
            if not failing:
                raise ValueError("P3: tier=ELIMINATED requires at least one FAIL dimension")
            if set(self.elimination_reasons) != set(failing):
                raise ValueError(
                    f"P2: elimination_reasons {self.elimination_reasons} must list every failing dimension {failing}"
                )
        elif self.tier == "CLEARED":
            if failing or unresolved:
                raise ValueError(
                    "P3: tier=CLEARED requires every applicable gate and C_COMMERCIAL to be PASS"
                )
            if dim_map[GateId.C_COMMERCIAL].status != GateStatus.PASS:
                raise ValueError("P3: tier=CLEARED requires C_COMMERCIAL == PASS")
            if self.elimination_reasons:
                raise ValueError("P2: elimination_reasons must be empty when tier != ELIMINATED")
        elif self.tier == "CONDITIONAL":
            if failing:
                raise ValueError("P3: tier=CONDITIONAL cannot have any FAIL dimension")
            if not unresolved:
                raise ValueError("P3: tier=CONDITIONAL requires at least one UNRESOLVED dimension")
            if self.elimination_reasons:
                raise ValueError("P2: elimination_reasons must be empty when tier != ELIMINATED")
        if not self.option_assessments:
            if (
                self.decision != Decision.INSUFFICIENT_INFORMATION
                or self.recommended_option_id is not None
                or self.proposed_action is not None
                or not self.no_action_authorised
            ):
                raise ValueError(
                    "option_assessments must contain at least 1 item unless decision is INSUFFICIENT_INFORMATION with no action authorised"
                )
        return self


class WeakestDimension(BaseModel):
    model_config = ConfigDict(extra="allow")

    option_id: str
    gate_id: GateId
    band: ConfidenceBand
    score: float | None = None


class DecisionConfidence(BaseModel):
    model_config = ConfigDict(extra="allow")

    score: float | None = None
    band: ConfidenceBand
    bounded_by: str


class ImplicationSummary(BaseModel):
    model_config = ConfigDict(extra="allow")

    summary: str | None = None
    computation_ids: list[RecordId] = Field(default_factory=list)
    input_status_breakdown: dict[str, Any] = Field(default_factory=dict)


class UnresolvedContradiction(BaseModel):
    model_config = ConfigDict(extra="allow")

    conflict_type: ConflictType
    description: str
    evidence_ids: list[EvidenceId]
    handoff_id: RecordId


class RequiredApproval(BaseModel):
    model_config = ConfigDict(extra="allow")

    role: HandoffRole
    authority: str
    document_needed: str
    blocking_gate: GateId | None = None


class ParallelResolutionItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    handoff_id: RecordId
    gate_id: GateId
    owner_role: HandoffRole
    question: str
    estimated_time_to_resolve_weeks: float | None = None


class ScheduleProtectionAdvisory(BaseModel):
    model_config = ConfigDict(extra="allow")

    text: str | None = None
    computation_id: RecordId | None = None
    commits_nothing: Literal[True] = True


class RecommendationAssumption(BaseModel):
    model_config = ConfigDict(extra="allow")

    statement: str
    confirmation_needed: bool


class FinalRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recommendation_id: RecordId
    request_id: str
    generated_at: datetime
    decision: Decision
    proposed_action: OptionType | None = None
    recommended_option_id: str | None = None
    equipment_ids: list[EquipmentId] = Field(default_factory=list)
    project_ids: list[ProjectId] = Field(default_factory=list)
    supplier_ids: list[SupplierId] = Field(default_factory=list)
    rationale: str
    option_assessments: list[OptionAssessment] = Field(default_factory=list)
    ranked_option_ids: list[str]
    lowest_cost_option_id: str | None
    weakest_dimension: WeakestDimension
    decision_confidence: DecisionConfidence
    cost_implications: ImplicationSummary | None = None
    schedule_implications: ImplicationSummary | None = None
    outstanding_risks: list[str]
    unresolved_contradictions: list[UnresolvedContradiction]
    required_approvals: list[RequiredApproval]
    parallel_resolution_plan: list[ParallelResolutionItem]
    schedule_protection_advisory: ScheduleProtectionAdvisory | None = None
    assumptions: list[RecommendationAssumption]
    handoff_ids: list[RecordId] = Field(default_factory=list)
    evidence_ids: list[EvidenceId]
    data_origins_present: list[DataOrigin]
    synthetic_data_notice: str | None = None
    run_log_id: str | None = None
    no_action_authorised: Literal[True] = True

    @model_validator(mode="after")
    def _validate_recommendation_rules(self) -> "FinalRecommendation":
        if self.decision == Decision.REQUEST_HUMAN_APPROVAL and not self.proposed_action:
            raise ValueError("proposed_action is required when decision is REQUEST_HUMAN_APPROVAL")
        if DataOrigin.SYNTHETIC in self.data_origins_present and not self.synthetic_data_notice:
            raise ValueError(
                "synthetic_data_notice is required non-null whenever SYNTHETIC is in data_origins_present"
            )
        # P4: recommended_option_id non-null only when option tier is CLEARED
        if self.recommended_option_id is not None:
            matched = [o for o in self.option_assessments if o.option_id == self.recommended_option_id]
            if not matched or matched[0].tier != "CLEARED":
                raise ValueError(
                    "P4: recommended_option_id may be non-null only when the referenced option tier is CLEARED"
                )
        if not self.option_assessments:
            if (
                self.decision != Decision.INSUFFICIENT_INFORMATION
                or self.recommended_option_id is not None
                or self.proposed_action is not None
                or not self.no_action_authorised
            ):
                raise ValueError(
                    "option_assessments must contain at least 1 item unless decision is INSUFFICIENT_INFORMATION with no action authorised"
                )
        return self


class ComparisonAlternate(BaseModel):
    """P5: Lower-tier or superseded values retained in alternates on compare_specifications output."""

    model_config = ConfigDict(extra="allow")

    value: Any
    unit: str | None = None
    evidence_id: EvidenceId
    tier: EvidenceTier
    specificity: Specificity | None = None


class ComparisonItemResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    requirement_item_id: RecordId
    result: ComparisonResultCode
    reason: str
    normalised: dict[str, Any] | None = None
    conversion_notes: list[str] = Field(default_factory=list)
    evidence_ids: list[EvidenceId]
    tier_used: EvidenceTier | None = None
    specificity_used: Specificity | None = None
    basis: DocumentedToolBasis | None = None
    alternates: list[ComparisonAlternate] = Field(default_factory=list)


class CompareSpecificationsOutput(BaseModel):
    model_config = ConfigDict(extra="allow")

    results: list[ComparisonItemResult]
