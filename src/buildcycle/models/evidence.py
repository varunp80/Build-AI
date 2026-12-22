"""Evidence, verification, updates, and confidence models for BuildCycle."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from buildcycle.models.primitives import (
    AssessmentState,
    Band,
    DataOrigin,
    Decision,
    DocumentId,
    EpistemicStatus,
    EquipmentId,
    EvidenceId,
    EvidenceTier,
    GateId,
    GateStatus,
    HandoffRole,
    OptionType,
    ProjectId,
    RecordId,
    SourceReliability,
    SupplierId,
    VerificationStatus,
)


class Evidence(BaseModel):
    evidence_id: EvidenceId
    source_document_id: DocumentId
    document_version: str
    source_timestamp: datetime | None = None
    ingested_at: datetime
    location: dict = Field(default_factory=dict)
    extracted_passage: str | None = Field(default=None, max_length=1500)
    content_hash: str
    evidence_tier: EvidenceTier
    epistemic_status: EpistemicStatus
    verification_status: VerificationStatus
    source_reliability: SourceReliability
    issuer: str | None = None
    verifier: dict | None = None
    supports: list[dict] = Field(default_factory=list)
    supersedes_evidence_id: EvidenceId | None = None
    data_origin: DataOrigin


class VerificationEvent(BaseModel):
    verification_event_id: RecordId
    entity_type: str
    entity_id: str
    field: str
    verified_value: Any
    unit: str | None = None
    actor: dict = Field(default_factory=dict)
    occurred_at: datetime
    basis_evidence_ids: list[EvidenceId] = Field(min_length=1)
    note: str | None = None


class ProposedUpdate(BaseModel):
    update_id: RecordId
    proposed_by_task_id: str
    entity_type: str
    entity_id: str
    field: str
    proposed_value: Any
    unit: str | None = None
    epistemic_status: EpistemicStatus
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    existing_value: Any = None
    existing_verification_status: VerificationStatus | None = None
    justification: str = Field(min_length=10)
    disposition: str = Field(default="PROPOSED", pattern="^(PROPOSED|ACCEPTED_UNVERIFIED|REPLACED_LOWER_TIER|CONFLICT_RECORDED|REJECTED)$")


class ConfidenceItem(BaseModel):
    item_id: str
    mandatory: bool
    best_evidence: dict | None = None
    checked: bool


class ConfidenceInputs(BaseModel):
    gate_id: GateId
    determination_mode: str = Field(pattern="^(STATUS_PASS|STATUS_FAIL|STATUS_UNRESOLVED)$")
    items: list[ConfidenceItem] = Field(min_length=1)
    independent_agreeing_records: int = Field(default=0, ge=0)
    disagreeing_records: int = Field(default=0, ge=0)
    technical_uncertainty_flags: list[dict] = Field(default_factory=list)
    unresolved_conflict: bool = False
    has_t1_verification: bool = False
    has_unit_level_evidence: bool = False
    agent_failed: bool = False


class ConfidenceResult(BaseModel):
    gate_id: GateId
    score: float | None = Field(default=None, ge=0, le=1)
    band: str = Field(pattern="^(HIGH|MEDIUM|LOW|NOT_COMPUTED)$")
    components: dict = Field(default_factory=dict)
    caps_applied: list[str] = Field(default_factory=list)
    drivers: list[str] = Field(default_factory=list)
    calibration_status: str = "UNCALIBRATED"
    score_source: str = Field(pattern="^(SCORER_TOOL|QUALITATIVE_FALLBACK)$")


class ErrorObject(BaseModel):
    error_code: str = Field(pattern="^(VALIDATION_ERROR|UNKNOWN_ENTITY|EVIDENCE_UNRESOLVABLE|TOOL_FAILURE|TIMEOUT|AGENT_UNAVAILABLE|MODEL_OUTPUT_INVALID|CONFLICT|RATE_LIMITED|INTERNAL)$")
    message: str
    retryable: bool
    tool: str | None = None
    field_errors: list[dict] = Field(default_factory=list)
    what_could_not_be_determined: list[str] = Field(default_factory=list)


class CostScheduleResult(BaseModel):
    computation_id: RecordId
    option_id: str
    status: str = Field(pattern="^(COMPLETE|PARTIAL|FAILED)$")
    inputs: list[dict] = Field(default_factory=list)
    outputs: dict = Field(default_factory=dict)
    pending_items: list[str] = Field(default_factory=list)


class DimensionAssessment(BaseModel):
    status: GateStatus
    assessment_state: AssessmentState
    reason_code: str | None = None
    confidence: ConfidenceResult | None = None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    key_findings: list[str] = Field(default_factory=list)
    missing_items: list[str] = Field(default_factory=list)


class OptionAssessment(BaseModel):
    option_id: str
    option_type: OptionType
    equipment_id: EquipmentId | None = None
    project_id: ProjectId
    supplier_id: SupplierId | None = None
    tier: str = Field(pattern="^(CLEARED|CONDITIONAL|ELIMINATED)$")
    dimensions: dict
    cost_schedule: CostScheduleResult | None = None
    elimination_reasons: list[GateId] = Field(default_factory=list)


class WeakestDimension(BaseModel):
    option_id: str
    gate_id: GateId
    band: Band
    score: float | None = None


class DecisionConfidence(BaseModel):
    score: float | None = None
    band: Band
    bounded_by: str


class RequiredApproval(BaseModel):
    role: HandoffRole
    authority: str
    document_needed: str
    blocking_gate: GateId


class ParallelResolutionPlan(BaseModel):
    handoff_id: RecordId
    gate_id: GateId
    owner_role: HandoffRole
    question: str
    estimated_time_to_resolve_weeks: float | None = None


class UnresolvedContradiction(BaseModel):
    conflict_type: str = Field(pattern="^(VALUE|IDENTITY|STATUS|TEMPORAL|AUTHORITY)$")
    description: str
    evidence_ids: list[EvidenceId]
    handoff_id: RecordId


class ScheduleProtectionAdvisory(BaseModel):
    text: str
    computation_id: RecordId
    commits_nothing: bool = True


class Assumption(BaseModel):
    statement: str
    confirmation_needed: bool


class CostImplications(BaseModel):
    summary: str
    computation_ids: list[RecordId] = Field(default_factory=list)
    input_status_breakdown: dict = Field(default_factory=dict)


class ScheduleImplications(BaseModel):
    summary: str
    computation_ids: list[RecordId] = Field(default_factory=list)
    input_status_breakdown: dict = Field(default_factory=dict)


class FinalRecommendation(BaseModel):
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
    ranked_option_ids: list[str] = Field(default_factory=list)
    lowest_cost_option_id: str | None = None
    weakest_dimension: WeakestDimension
    decision_confidence: DecisionConfidence
    cost_implications: CostImplications
    schedule_implications: ScheduleImplications
    outstanding_risks: list[str] = Field(default_factory=list)
    unresolved_contradictions: list[UnresolvedContradiction] = Field(default_factory=list)
    required_approvals: list[RequiredApproval] = Field(default_factory=list)
    parallel_resolution_plan: list[ParallelResolutionPlan] = Field(default_factory=list)
    schedule_protection_advisory: ScheduleProtectionAdvisory | None = None
    assumptions: list[Assumption] = Field(default_factory=list)
    handoff_ids: list[RecordId] = Field(default_factory=list)
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    data_origins_present: list[DataOrigin] = Field(default_factory=list)
    synthetic_data_notice: str | None = None
    run_log_id: str
    no_action_authorised: bool = True
    # ---- Unified Construction Intelligence Engine fields (Stage 4) ----
    # Structured contributions from agents 6-8, translated into decision inputs.
    waste_intelligence_summary: dict | None = None
    construction_memory_summary: dict | None = None
    project_risk_summary: dict | None = None
    # Combined financial intelligence (procurement + reuse + waste, no double-counting).
    financial_intelligence: dict | None = None
    # Per-agent contribution summaries with evidence traceability.
    agent_contributions: list[dict] | None = None
    # Technical validation summary across G1-G4 gates.
    technical_validation_summary: dict | None = None

    @model_validator(mode="after")
    def _validate_option_assessments(self) -> "FinalRecommendation":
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
    model_config = {"extra": "forbid"}
