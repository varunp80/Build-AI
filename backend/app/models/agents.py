"""Canonical AgentRequest, AgentResult, Findings, and Payload models (Part 4 E5 + P1)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .entities import (
    DeliverySchedule,
    EquipmentCondition,
    EquipmentSpecification,
    OwnershipRecord,
    TransferAuthorization,
)
from .enums import (
    AgentExecutionStatus,
    AgentId,
    AvailabilityStatus,
    ComparisonResultCode,
    DataOrigin,
    DocumentId,
    EpistemicStatus,
    EquipmentClass,
    EquipmentId,
    ErrorCode,
    EvidenceId,
    EvidenceTier,
    ExistenceStatus,
    GateId,
    HandoffReason,
    HandoffRole,
    IdentificationStatus,
    InteroperabilityClass,
    NotCheckedReason,
    OptionType,
    ProjectId,
    QualityFlag,
    RecordId,
    Specificity,
    SupplierId,
    VerificationStatus,
)
from .evidence import ConfidenceInputs, ProposedUpdate


class FieldError(BaseModel):
    model_config = ConfigDict(extra="allow")

    path: str
    problem: str
    received: Any = None


class ErrorObject(BaseModel):
    model_config = ConfigDict(extra="allow")

    error_code: ErrorCode
    message: str
    retryable: bool
    tool: str | None = None
    field_errors: list[FieldError] = Field(default_factory=list)
    what_could_not_be_determined: list[str] = Field(default_factory=list)


class RequirementRef(BaseModel):
    model_config = ConfigDict(extra="allow")

    requirement_id: RecordId
    mandatory_item_ids: list[RecordId] = Field(default_factory=list)


class DemandFilter(BaseModel):
    model_config = ConfigDict(extra="allow")

    equipment_class: EquipmentClass | None = None
    rating_band: dict[str, Any] | None = None
    excluded_project_ids: list[ProjectId] = Field(default_factory=list)


class FxRate(BaseModel):
    model_config = ConfigDict(extra="allow")

    from_currency: str = Field(alias="from")
    to: str
    rate: float
    source: str
    as_of: date


class AgentConstraints(BaseModel):
    model_config = ConfigDict(extra="allow")

    physical_verification_max_age_days: int | None = None
    inspection_validity_days: int | None = None
    minimum_evidence_tier: EvidenceTier | None = None
    demand_filter: DemandFilter | None = None
    engineering_signoff_required_classes: list[EquipmentClass] = Field(default_factory=list)
    fx_rates: list[FxRate] = Field(default_factory=list)


class AgentRequest(BaseModel):
    """Part 4 E5 + Patch P1: includes quotation_ids and forbids additional properties."""

    model_config = ConfigDict(extra="forbid")

    task_id: str
    correlation_id: str
    idempotency_key: str = Field(min_length=8)
    agent_id: AgentId
    option_type: OptionType | Literal["NONE"]
    equipment_ids: list[EquipmentId] = Field(default_factory=list)
    quotation_ids: list[RecordId] = Field(default_factory=list)
    project_ids: list[ProjectId] = Field(default_factory=list)
    requirement_refs: list[RequirementRef] = Field(default_factory=list)
    supplier_ids: list[SupplierId] = Field(default_factory=list)
    specific_questions: list[str] = Field(default_factory=list)
    evidence_scope: list[DocumentId] = Field(default_factory=list)
    constraints: AgentConstraints | None = None
    data_origin: DataOrigin
    deadline_ms: int = Field(ge=1000, le=300000)


class CheckItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    check_id: str
    description: str
    mandatory: bool | None = None
    result_ref: str | None = None


class NotCheckedItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    check_id: str
    description: str
    mandatory: bool
    reason: NotCheckedReason
    missing_item: str | None = None


class Finding(BaseModel):
    model_config = ConfigDict(extra="allow")

    finding_id: str
    subject_id: str
    attribute: str
    value: Any = None
    unit: str | None = None
    epistemic_status: EpistemicStatus
    evidence_ids: list[EvidenceId] = Field(min_length=1)
    evidence_tier: EvidenceTier
    verification_status: VerificationStatus
    premises: list[str] | None = None
    method: str | None = None


class GateFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gate_id: GateId
    checked: list[CheckItem] = Field(default_factory=list)
    not_checked: list[NotCheckedItem] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class HandoffSuggestion(BaseModel):
    model_config = ConfigDict(extra="allow")

    reason_code: HandoffReason
    suggested_role: HandoffRole
    suggested_agent: AgentId | None = None
    question: str
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class MissingInformationItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    item: str
    needed_for: GateId
    suggested_source: str | None = None


class Agent1Candidate(BaseModel):
    model_config = ConfigDict(extra="allow")

    equipment_id: EquipmentId | None = None
    unresolved_entity_ref: str | None = None
    asset_record_ids: list[RecordId] = Field(default_factory=list)
    extracted_attributes: list[Finding] = Field(default_factory=list)
    identification_status: IdentificationStatus
    identification_basis: list[str] = Field(default_factory=list)
    existence_status: ExistenceStatus
    existence_evidence_ids: list[EvidenceId] = Field(default_factory=list)
    availability_status: AvailabilityStatus
    availability_evidence_ids: list[EvidenceId] = Field(default_factory=list)
    record_quality_flags: list[QualityFlag] = Field(default_factory=list)
    demand_filter_applied: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _validate_candidate_identity(self) -> "Agent1Candidate":
        has_eq = self.equipment_id is not None
        has_unres = self.unresolved_entity_ref is not None
        if not (has_eq or has_unres):
            raise ValueError("Agent1Candidate requires either equipment_id or unresolved_entity_ref")
        return self


class Agent1Payload(BaseModel):
    model_config = ConfigDict(extra="allow")

    candidates: list[Agent1Candidate]
    reconciliation_report: dict[str, Any]
    unmatched_leads: list[str]


class Agent2RequirementResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    requirement_item_id: RecordId
    equipment_id: EquipmentId | None = None
    quotation_id: RecordId | None = None
    required: Any = None
    actual: Any = None
    unit: str | None = None
    tool_result: ComparisonResultCode
    evidence_ids: list[EvidenceId]
    evidence_tier: EvidenceTier | None = None
    specificity: Specificity | None = None
    notes: str | None = None


class Agent2InteroperabilityEntry(BaseModel):
    model_config = ConfigDict(extra="allow")

    equipment_id: EquipmentId | None = None
    quotation_id: RecordId | None = None
    interoperability_class: InteroperabilityClass


class EngineeringReviewFlag(BaseModel):
    model_config = ConfigDict(extra="allow")

    reason: str
    question: str
    equipment_id: EquipmentId | None = None


class AdvisoryCheck(BaseModel):
    model_config = ConfigDict(extra="allow")

    attribute: str
    why_relevant: str


class Agent2Payload(BaseModel):
    model_config = ConfigDict(extra="allow")

    requirement_results: list[Agent2RequirementResult]
    interoperability: list[Agent2InteroperabilityEntry]
    engineering_review_flags: list[EngineeringReviewFlag]
    advisory_checks: list[AdvisoryCheck]


class Agent3Payload(BaseModel):
    model_config = ConfigDict(extra="allow")

    conditions: list[EquipmentCondition]


class Agent4AuthorizationItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    equipment_id: EquipmentId
    ownership: OwnershipRecord
    authorization: TransferAuthorization


class Agent4Payload(BaseModel):
    model_config = ConfigDict(extra="allow")

    authorizations: list[Agent4AuthorizationItem]


class NormalisedQuoteSummary(BaseModel):
    model_config = ConfigDict(extra="allow")

    quotation_id: RecordId
    currency: str
    normalisation_inputs: list[dict[str, Any]]
    computation_id: str | None = None
    comparable: bool | None = None


class ScopeGap(BaseModel):
    model_config = ConfigDict(extra="allow")

    quotation_id: RecordId
    scope_item: str
    status: Literal["EXCLUDED", "PARTIAL", "UNCLEAR"]
    adjustment_input_needed: str | None = None


class Agent5PredictedLeadTime(BaseModel):
    model_config = ConfigDict(extra="allow")

    value: float | None = None
    unit: Literal["WEEKS"] = "WEEKS"
    basis_evidence_ids: list[EvidenceId] = Field(default_factory=list)
    null_reason: str | None = None


class Agent5Payload(BaseModel):
    model_config = ConfigDict(extra="allow")

    normalised_quotes: list[NormalisedQuoteSummary]
    level_matrix: dict[str, Any]
    scope_gaps: list[ScopeGap]
    quoted_delivery: list[DeliverySchedule]
    predicted_lead_time: Agent5PredictedLeadTime | None = None
    supplier_evidence_summary: list[dict[str, Any]] = Field(default_factory=list)
    commercial_risks: list[str]
    offered_equipment_specs: list[EquipmentSpecification]
    missing_quotation_details: list[str]


class AgentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    agent_id: AgentId
    status: AgentExecutionStatus
    data_origin: DataOrigin
    gate_findings: list[GateFinding]
    payload: dict[str, Any] | Agent1Payload | Agent2Payload | Agent3Payload | Agent4Payload | Agent5Payload
    proposed_updates: list[ProposedUpdate]
    handoff_suggestions: list[HandoffSuggestion]
    missing_information: list[MissingInformationItem]
    confidence_inputs: list[ConfidenceInputs]
    errors: list[ErrorObject]
    run_notes: str = Field(max_length=900)

    @model_validator(mode="after")
    def _validate_agent_payload(self) -> "AgentResult":
        payload_models = {
            AgentId.DISCOVER_ASSETS: Agent1Payload,
            AgentId.ASSESS_INTEROPERABILITY: Agent2Payload,
            AgentId.ASSESS_CONDITION: Agent3Payload,
            AgentId.ASSESS_TRANSFER_AUTHORIZATION: Agent4Payload,
            AgentId.ANALYSE_PROCUREMENT: Agent5Payload,
        }
        expected = payload_models[self.agent_id]
        if isinstance(self.payload, dict):
            self.payload = expected.model_validate(self.payload)
        elif not isinstance(self.payload, expected):
            raise ValueError(f"payload must match {expected.__name__} for agent_id={self.agent_id.value}")
        return self
