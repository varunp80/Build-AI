"""Agent request, response, and payload contracts for BuildCycle."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from buildcycle.models.primitives import (
    DataOrigin,
    DocumentId,
    EpistemicStatus,
    EquipmentId,
    EvidenceId,
    EvidenceTier,
    GateId,
    HandoffReason,
    HandoffRole,
    OptionType,
    ProjectId,
    RecordId,
    SupplierId,
    VerificationStatus,
)


class AgentRequest(BaseModel):
    task_id: str
    correlation_id: str
    idempotency_key: str = Field(min_length=8)
    agent_id: str = Field(pattern="^(discover_assets|assess_interoperability|assess_condition|assess_transfer_authorization|analyse_procurement|waste_intelligence|project_risk|construction_memory)$")
    option_type: OptionType | None = None
    equipment_ids: list[EquipmentId] = Field(default_factory=list)
    project_ids: list[str] = Field(default_factory=list)
    requirement_refs: list[dict] = Field(default_factory=list)
    supplier_ids: list[SupplierId] = Field(default_factory=list)
    quotation_ids: list[RecordId] = Field(default_factory=list)
    specific_questions: list[str] = Field(default_factory=list)
    evidence_scope: list[DocumentId] = Field(default_factory=list)
    constraints: dict = Field(default_factory=dict)
    data_origin: DataOrigin
    deadline_ms: int = Field(ge=1000, le=300000)

    model_config = {"extra": "forbid"}


class CheckItem(BaseModel):
    check_id: str
    description: str
    mandatory: bool = False
    result_ref: str | None = None


class NotCheckedItem(BaseModel):
    check_id: str
    description: str
    reason: str = Field(pattern="^(MISSING_ATTRIBUTE|MISSING_DOCUMENT|ONLY_T3_T4_EVIDENCE|CONFLICTING_SOURCES|OUT_OF_SCOPE|TOOL_FAILURE|NOT_PROVIDED_IN_REQUEST)$")
    mandatory: bool
    missing_item: str | None = None


class Finding(BaseModel):
    finding_id: str
    subject_id: str
    attribute: str
    value: Any = None
    unit: str | None = None
    epistemic_status: EpistemicStatus
    evidence_ids: list[EvidenceId] = Field(min_length=1)
    evidence_tier: EvidenceTier
    verification_status: VerificationStatus
    premises: list[str] = Field(default_factory=list)
    method: str | None = None


class GateFinding(BaseModel):
    gate_id: GateId
    checked: list[CheckItem] = Field(default_factory=list)
    not_checked: list[NotCheckedItem] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    evidence_ids: list[EvidenceId] = Field(default_factory=list)

    model_config = {"extra": "forbid"}


class HandoffSuggestion(BaseModel):
    reason_code: HandoffReason
    suggested_role: HandoffRole
    suggested_agent: str | None = None
    question: str
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class Agent1Payload(BaseModel):
    candidates: list[dict] = Field(default_factory=list)
    reconciliation_report: dict = Field(default_factory=dict)
    unmatched_leads: list[str] = Field(default_factory=list)


class RequirementResult(BaseModel):
    requirement_item_id: RecordId
    equipment_id: EquipmentId | None = None
    quotation_id: RecordId | None = None
    required: Any = None
    actual: Any = None
    unit: str | None = None
    tool_result: str = Field(pattern="^(MATCH|MISMATCH|WITHIN_TOLERANCE|UNCHECKED|UNVERIFIABLE|CONFLICTING)$")
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    evidence_tier: EvidenceTier | None = None
    specificity: str | None = Field(default=None, pattern="^(UNIT_LEVEL|MODEL_LEVEL)$")
    notes: str | None = None


class InteroperabilityResult(BaseModel):
    equipment_id: EquipmentId | None = None
    quotation_id: RecordId | None = None
    interoperability_class: str = Field(pattern="^(EXACT_MATCH|POTENTIALLY_COMPATIBLE|INCOMPATIBLE|UNDETERMINED)$")


class EngineeringReviewFlag(BaseModel):
    reason: str
    question: str
    equipment_id: EquipmentId | None = None


class AdvisoryCheck(BaseModel):
    attribute: str
    why_relevant: str


class Agent2Payload(BaseModel):
    requirement_results: list[RequirementResult] = Field(default_factory=list)
    interoperability: list[InteroperabilityResult] = Field(default_factory=list)
    engineering_review_flags: list[EngineeringReviewFlag] = Field(default_factory=list)
    advisory_checks: list[AdvisoryCheck] = Field(default_factory=list)


class Agent3Payload(BaseModel):
    conditions: list[dict] = Field(default_factory=list)


class Agent4Payload(BaseModel):
    authorizations: list[dict] = Field(default_factory=list)


class NormalisedQuote(BaseModel):
    quotation_id: RecordId
    currency: str
    normalisation_inputs: list[dict] = Field(default_factory=list)
    computation_id: RecordId | None = None
    comparable: bool = False


class Agent5Payload(BaseModel):
    normalised_quotes: list[NormalisedQuote] = Field(default_factory=list)
    level_matrix: dict = Field(default_factory=dict)
    scope_gaps: list[dict] = Field(default_factory=list)
    quoted_delivery: list[dict] = Field(default_factory=list)
    predicted_lead_time: dict | None = None
    supplier_evidence_summary: list[dict] = Field(default_factory=list)
    commercial_risks: list[str] = Field(default_factory=list)
    offered_equipment_specs: list[dict] = Field(default_factory=list)
    missing_quotation_details: list[str] = Field(default_factory=list)


class AgentResult(BaseModel):
    task_id: str
    agent_id: str
    status: str = Field(pattern="^(COMPLETE|PARTIAL|FAILED)$")
    data_origin: DataOrigin
    gate_findings: list[GateFinding] = Field(default_factory=list)
    payload: dict = Field(default_factory=dict)
    proposed_updates: list[dict] = Field(default_factory=list)
    handoff_suggestions: list[HandoffSuggestion] = Field(default_factory=list)
    missing_information: list[dict] = Field(default_factory=list)
    confidence_inputs: list[dict] = Field(default_factory=list)
    errors: list[dict] = Field(default_factory=list)
    run_notes: str | None = Field(default=None, max_length=900)

    model_config = {"extra": "forbid"}
