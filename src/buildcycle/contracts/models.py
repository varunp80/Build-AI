"""BuildCycle contract models used by the Developer 2 execution layer.

Developer 1 remains the canonical schema owner.  This module is a *working
adapter* over the canonical Part 4 JSON Schema bundle, including the mandatory
shared-contract patches:

* P1 - ``AgentRequest.quotation_ids``
* P2 - ``OptionAssessment.elimination_reasons`` (not owned here, kept in schema)
* P5 - evidence precedence is implemented by the reference comparison service
* P6 - ``ConfidenceItem.checked`` is required and boolean
* P7 - evidence tiers are assigned by the store from document type

The public shapes (field names, enumerations and required fields) intentionally
follow the shared contracts.  If Developer 1 publishes a generated model
package, this module should be replaced by an import shim while keeping the
names exported from ``buildcycle.contracts``.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


# ---------------------------------------------------------------------------
# Enumerations (kept in sync with the canonical schema; a test asserts this)
# ---------------------------------------------------------------------------
class DataOrigin(str, Enum):
    SYNTHETIC = "SYNTHETIC"
    PUBLIC = "PUBLIC"
    CLIENT = "CLIENT"


class EpistemicStatus(str, Enum):
    OBSERVED = "OBSERVED"
    EXTRACTED = "EXTRACTED"
    INFERRED = "INFERRED"
    ESTIMATED = "ESTIMATED"
    ASSUMED = "ASSUMED"


class VerificationStatus(str, Enum):
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    CONFLICTING = "CONFLICTING"
    SUPERSEDED = "SUPERSEDED"


class EvidenceTier(str, Enum):
    T1 = "T1"
    T2 = "T2"
    T3 = "T3"
    T4 = "T4"


class SourceReliability(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class GateId(str, Enum):
    G1_AVAILABILITY = "G1_AVAILABILITY"
    G2_TECHNICAL = "G2_TECHNICAL"
    G3_CONDITION = "G3_CONDITION"
    G4_AUTHORIZATION = "G4_AUTHORIZATION"
    C_COMMERCIAL = "C_COMMERCIAL"


class GateStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNRESOLVED = "UNRESOLVED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class AssessmentState(str, Enum):
    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    SKIPPED_AFTER_FAIL = "SKIPPED_AFTER_FAIL"
    AGENT_FAILED = "AGENT_FAILED"


class OptionType(str, Enum):
    REUSE = "REUSE"
    TRANSFER_AND_REUSE = "TRANSFER_AND_REUSE"
    REFURBISH_AND_REUSE = "REFURBISH_AND_REUSE"
    PROCURE_NEW = "PROCURE_NEW"


class Decision(str, Enum):
    REUSE = "REUSE"
    TRANSFER_AND_REUSE = "TRANSFER_AND_REUSE"
    REFURBISH_AND_REUSE = "REFURBISH_AND_REUSE"
    PROCURE_NEW = "PROCURE_NEW"
    REQUEST_ENGINEERING_REVIEW = "REQUEST_ENGINEERING_REVIEW"
    REQUEST_HUMAN_APPROVAL = "REQUEST_HUMAN_APPROVAL"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"


class ReadinessClass(str, Enum):
    READY_FOR_REUSE = "READY_FOR_REUSE"
    REQUIRES_INSPECTION = "REQUIRES_INSPECTION"
    REQUIRES_REFURBISHMENT = "REQUIRES_REFURBISHMENT"
    NOT_RECOMMENDED = "NOT_RECOMMENDED"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"


class InteroperabilityClass(str, Enum):
    EXACT_MATCH = "EXACT_MATCH"
    POTENTIALLY_COMPATIBLE = "POTENTIALLY_COMPATIBLE"
    INCOMPATIBLE = "INCOMPATIBLE"
    UNDETERMINED = "UNDETERMINED"


class IdentificationStatus(str, Enum):
    DOCUMENT_IDENTIFIED = "DOCUMENT_IDENTIFIED"
    IDENTITY_CORROBORATED = "IDENTITY_CORROBORATED"
    IDENTITY_CONFLICTED = "IDENTITY_CONFLICTED"


class ExistenceStatus(str, Enum):
    VERIFIED = "VERIFIED"
    STALE_VERIFICATION = "STALE_VERIFICATION"
    NOT_VERIFIED = "NOT_VERIFIED"
    REFUTED = "REFUTED"


class AvailabilityStatus(str, Enum):
    RELEASE_CONFIRMED = "RELEASE_CONFIRMED"
    NOT_CONFIRMED = "NOT_CONFIRMED"
    COMMITTED_ELSEWHERE = "COMMITTED_ELSEWHERE"
    UNKNOWN = "UNKNOWN"


class OwnershipClass(str, Enum):
    OWNER_FURNISHED = "OWNER_FURNISHED"
    CONTRACTOR_OWNED = "CONTRACTOR_OWNED"
    LEASED = "LEASED"
    RENTED = "RENTED"
    CONSIGNED = "CONSIGNED"
    SUPPLIER_TITLE_RETAINED = "SUPPLIER_TITLE_RETAINED"
    OTHER_RESTRICTED = "OTHER_RESTRICTED"
    UNKNOWN = "UNKNOWN"


class AuthorizationState(str, Enum):
    AUTHORIZATION_RECORDED = "AUTHORIZATION_RECORDED"
    APPROVAL_REQUIRED_NOT_OBTAINED = "APPROVAL_REQUIRED_NOT_OBTAINED"
    PROHIBITED_BY_RECORD = "PROHIBITED_BY_RECORD"
    UNDETERMINED = "UNDETERMINED"


class EquipmentClass(str, Enum):
    MV_SWITCHGEAR = "MV_SWITCHGEAR"
    LV_SWITCHGEAR = "LV_SWITCHGEAR"
    TRANSFORMER = "TRANSFORMER"
    UPS = "UPS"
    DIESEL_GENERATOR = "DIESEL_GENERATOR"
    POWER_DISTRIBUTION = "POWER_DISTRIBUTION"
    ELECTRICAL_CABLE = "ELECTRICAL_CABLE"
    BUSWAY_BUSDUCT = "BUSWAY_BUSDUCT"
    COOLING_MECHANICAL = "COOLING_MECHANICAL"
    OTHER = "OTHER"


class Band(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class Tristate(str, Enum):
    YES = "YES"
    NO = "NO"
    UNKNOWN = "UNKNOWN"


AgentId = Literal[
    "discover_assets",
    "assess_interoperability",
    "assess_condition",
    "assess_transfer_authorization",
    "analyse_procurement",
    "waste_intelligence",
    "project_risk",
    "construction_memory",
]

AGENT_IDS: tuple[str, ...] = (
    "discover_assets",
    "assess_interoperability",
    "assess_condition",
    "assess_transfer_authorization",
    "analyse_procurement",
    "waste_intelligence",
    "project_risk",
    "construction_memory",
)

HandoffReason = Literal[
    "INCOMPLETE_SPEC",
    "UNVERIFIED_PHYSICAL_AVAILABILITY",
    "CONFLICTING_OWNERSHIP",
    "MISSING_TRANSFER_AUTHORIZATION",
    "UNCLEAR_COMPATIBILITY",
    "MISSING_TEST_OR_INSPECTION_DOCS",
    "HIGH_IMPACT_DECISION",
    "UNRESOLVED_CONTRADICTION",
    "ENGINEERING_SIGNOFF_REQUIRED",
    "LEGAL_OR_CONTRACT_INTERPRETATION",
    "UNRESOLVED_ENTITY",
    "REQUIREMENT_CONFIRMATION",
    "QUOTATION_GAP",
    "AGENT_FAILURE",
]

HandoffRole = Literal[
    "CUSTODIAN",
    "SITE_ENGINEER",
    "ELECTRICAL_ENGINEER",
    "PROJECT_MANAGER",
    "PROCUREMENT_LEAD",
    "CONTRACTS_LEGAL",
    "OWNER_REPRESENTATIVE",
    "EPC_REPRESENTATIVE",
    "INSURER_OR_WARRANTY",
    "DATA_STEWARD",
]

ErrorCode = Literal[
    "VALIDATION_ERROR",
    "UNKNOWN_ENTITY",
    "EVIDENCE_UNRESOLVABLE",
    "TOOL_FAILURE",
    "TIMEOUT",
    "AGENT_UNAVAILABLE",
    "MODEL_OUTPUT_INVALID",
    "CONFLICT",
    "RATE_LIMITED",
    "INTERNAL",
]


# ---------------------------------------------------------------------------
# Shared request/response primitives
# ---------------------------------------------------------------------------
class EvidenceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_id: str
    tier: EvidenceTier
    source_reliability: SourceReliability


class ConfidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: str
    mandatory: bool
    best_evidence: EvidenceRef | None
    checked: bool  # P6/A4: required boolean, true only if determined from stored evidence


class ConfidenceInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gate_id: GateId
    determination_mode: Literal["STATUS_PASS", "STATUS_FAIL", "STATUS_UNRESOLVED"]
    items: list[ConfidenceItem] = Field(min_length=1)
    independent_agreeing_records: int = Field(default=0, ge=0)
    disagreeing_records: int = Field(default=0, ge=0)
    technical_uncertainty_flags: list[dict[str, Any]] = Field(default_factory=list)
    unresolved_conflict: bool = False
    has_t1_verification: bool = False
    has_unit_level_evidence: bool = False
    agent_failed: bool = False


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    finding_id: str
    subject_id: str
    attribute: str
    value: Any = None
    unit: str | None = None
    epistemic_status: EpistemicStatus
    evidence_ids: list[str] = Field(min_length=1)
    evidence_tier: EvidenceTier
    verification_status: VerificationStatus
    premises: list[str] = Field(default_factory=list)
    method: str | None = None

    @model_validator(mode="after")
    def _inference_and_estimate_requirements(self) -> "Finding":
        if self.epistemic_status == EpistemicStatus.INFERRED and not self.premises:
            raise ValueError("INFERRED findings require premises")
        if self.epistemic_status == EpistemicStatus.ESTIMATED and not self.method:
            raise ValueError("ESTIMATED findings require method")
        return self


class CheckItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check_id: str
    description: str
    mandatory: bool = False
    result_ref: str | None = None


NotCheckedReason = Literal[
    "MISSING_ATTRIBUTE",
    "MISSING_DOCUMENT",
    "ONLY_T3_T4_EVIDENCE",
    "CONFLICTING_SOURCES",
    "OUT_OF_SCOPE",
    "TOOL_FAILURE",
    "NOT_PROVIDED_IN_REQUEST",
]


class NotCheckedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check_id: str
    description: str
    mandatory: bool
    reason: NotCheckedReason
    missing_item: str | None = None


class GateFinding(BaseModel):
    """Deliberately has no status field; gate status belongs to the orchestrator."""

    model_config = ConfigDict(extra="forbid")
    gate_id: GateId
    checked: list[CheckItem] = Field(default_factory=list)
    not_checked: list[NotCheckedItem] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class ProposedUpdate(BaseModel):
    # The canonical schema does not forbid extra properties on ProposedUpdate.
    model_config = ConfigDict(extra="allow")
    update_id: str | None = None
    proposed_by_task_id: str | None = None
    entity_type: str
    entity_id: str
    field: str
    proposed_value: Any = None
    unit: str | None = None
    epistemic_status: EpistemicStatus
    evidence_ids: list[str] = Field(default_factory=list)
    existing_value: Any = None
    existing_verification_status: VerificationStatus | None = None
    justification: str = Field(min_length=10)
    disposition: str | None = None


class HandoffSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason_code: HandoffReason
    suggested_role: HandoffRole
    suggested_agent: AgentId | None = None
    question: str
    evidence_ids: list[str] = Field(default_factory=list)


class MissingInformation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item: str
    needed_for: GateId
    suggested_source: str | None = None


class FieldError(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    problem: str
    received: Any = None


class ErrorObject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error_code: ErrorCode
    message: str
    retryable: bool
    tool: str | None = None
    field_errors: list[FieldError] = Field(default_factory=list)
    what_could_not_be_determined: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Agent request
# ---------------------------------------------------------------------------
class DemandFilter(BaseModel):
    model_config = ConfigDict(extra="allow")
    equipment_class: EquipmentClass | None = None
    rating_band: dict[str, Any] | None = None
    excluded_project_ids: list[str] = Field(default_factory=list)


class AgentConstraints(BaseModel):
    # Extra keys are tolerated so Dev 3 can pass deterministic fixtures and
    # operational settings without changing the shared request schema.
    model_config = ConfigDict(extra="allow")
    physical_verification_max_age_days: int | None = None
    inspection_validity_days: int | None = None
    minimum_evidence_tier: EvidenceTier | None = None
    demand_filter: DemandFilter | None = None
    engineering_signoff_required_classes: list[EquipmentClass] = Field(default_factory=list)
    fx_rates: list[dict[str, Any]] = Field(default_factory=list)
    as_of_date: str | None = None  # deterministic test/run anchor; extension


class RequirementRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirement_id: str
    mandatory_item_ids: list[str] = Field(default_factory=list)


class AgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    correlation_id: str
    idempotency_key: str = Field(min_length=8)
    agent_id: AgentId
    option_type: OptionType | Literal["NONE"]
    equipment_ids: list[str] = Field(default_factory=list)
    project_ids: list[str] = Field(default_factory=list)
    requirement_refs: list[RequirementRef] = Field(default_factory=list)
    supplier_ids: list[str] = Field(default_factory=list)
    quotation_ids: list[str] = Field(default_factory=list)  # P1
    specific_questions: list[str] = Field(default_factory=list)
    evidence_scope: list[str] = Field(default_factory=list)
    constraints: AgentConstraints = Field(default_factory=AgentConstraints)
    data_origin: DataOrigin
    deadline_ms: int = Field(ge=1000, le=300000)


# ---------------------------------------------------------------------------
# Record primitives used inside agent-specific payloads
# ---------------------------------------------------------------------------
class RecordMeta(BaseModel):
    model_config = ConfigDict(extra="allow")
    record_version: int = Field(default=1, ge=1)
    data_origin: DataOrigin = DataOrigin.SYNTHETIC
    created_at: str = "2026-12-03T00:00:00Z"
    updated_at: str = "2026-12-03T00:00:00Z"
    supersedes_version: int | None = None


class AttrCore(BaseModel):
    model_config = ConfigDict(extra="allow")
    value: Any = None
    unit: str | None = None
    epistemic_status: EpistemicStatus
    verification_status: VerificationStatus
    evidence_ids: list[str] = Field(default_factory=list)
    premises: list[str] = Field(default_factory=list)
    method: str | None = None
    confirmation_needed: bool | None = None
    as_of: str | None = None
    recorded_at: str | None = None
    recorded_by: str | None = None
    verification_event_id: str | None = None


class Attr(AttrCore):
    alternates: list[AttrCore] = Field(default_factory=list)


class SpecAttribute(BaseModel):
    model_config = ConfigDict(extra="allow")
    attribute_key: str
    label: str | None = None
    attr: Attr


class EquipmentSpecification(RecordMeta):
    specification_id: str
    subject_type: Literal["EQUIPMENT", "QUOTED_ITEM", "MODEL"]
    subject_id: str
    specificity: Literal["UNIT_LEVEL", "MODEL_LEVEL"]
    attributes: list[SpecAttribute] = Field(default_factory=list)
    configuration_notes: list[str] = Field(default_factory=list)
    source_document_ids: list[str] = Field(default_factory=list)


class InspectionFinding(BaseModel):
    model_config = ConfigDict(extra="allow")
    description: str
    severity: Literal["INFO", "MINOR", "MAJOR", "CRITICAL", "UNKNOWN"] | None = None
    status: Literal["OPEN", "CLOSED", "UNKNOWN"] = "UNKNOWN"


class InspectionRecord(RecordMeta):
    inspection_record_id: str
    equipment_id: str
    inspection_type: str
    performed_by: dict[str, Any] | None = None
    performed_at: str | None = None
    valid_until: str | None = None
    location: str | None = None
    serial_observed: str | None = None
    nameplate_observed: dict[str, Any] | None = None
    result: Literal["PASS", "FAIL", "CONDITIONAL", "NOT_STATED"] = "NOT_STATED"
    findings: list[InspectionFinding] = Field(default_factory=list)
    signed: bool | None = None
    source_document_id: str
    evidence_ids: list[str] = Field(default_factory=list)
    evidence_tier: Literal["T1", "T2"] | None = None


class EquipmentCondition(RecordMeta):
    condition_id: str
    equipment_id: str
    as_of: str
    lifecycle_state: Literal[
        "STORED_NEVER_INSTALLED",
        "INSTALLED_UNENERGISED",
        "ENERGISED_AND_REMOVED",
        "UNKNOWN",
    ] = "UNKNOWN"
    readiness_classification: ReadinessClass
    evidence_inventory: list[dict[str, Any]] = Field(default_factory=list)
    defects: list[dict[str, Any]] = Field(default_factory=list)
    refurbishment_scope: list[dict[str, Any]] = Field(default_factory=list)
    warranty_report: dict[str, Any] = Field(default_factory=dict)
    records_missing: list[str] = Field(default_factory=list)


class OwnershipRecord(RecordMeta):
    ownership_record_id: str
    equipment_id: str
    ownership_class: OwnershipClass = OwnershipClass.UNKNOWN
    title_holder: Attr | None = None
    custodian: Attr | None = None
    third_party_interests: list[dict[str, Any]] = Field(default_factory=list)
    transfer_conditions: list[dict[str, Any]] = Field(default_factory=list)
    flags: list[Literal["WARRANTY", "INSURANCE", "RESPONSIBILITY", "LIEN_OR_ENCUMBRANCE"]] = Field(default_factory=list)
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED


class TransferAuthorization(RecordMeta):
    authorization_id: str
    equipment_id: str
    from_project_id: str | None = None
    to_project_id: str
    scope: str | None = None
    required_approvers: list[dict[str, Any]] = Field(default_factory=list)
    approvals: list[dict[str, Any]] = Field(default_factory=list)
    authorization_state: AuthorizationState = AuthorizationState.UNDETERMINED
    next_approval_step: dict[str, Any] | None = None
    missing_documents: list[str] = Field(default_factory=list)


class DeliverySchedule(RecordMeta):
    delivery_schedule_id: str
    quotation_id: str
    quoted_delivery: dict[str, Any] | None = None
    milestones: list[dict[str, Any]] = Field(default_factory=list)
    dependencies_flagged: list[str] = Field(default_factory=list)
    predicted_lead_time: dict[str, Any] | None = None


class ProjectRequirement(RecordMeta):
    requirement_id: str
    project_id: str
    equipment_class: EquipmentClass | None = None
    mandatory_items: list[dict[str, Any]] = Field(default_factory=list)
    attributes: list[SpecAttribute] = Field(default_factory=list)
    source_document_ids: list[str] = Field(default_factory=list)


class SupplierQuotation(RecordMeta):
    quotation_id: str
    supplier_id: str | None = None
    requirement_id: str | None = None
    currency: str | None = None
    line_items: list[dict[str, Any]] = Field(default_factory=list)
    commercial_terms: dict[str, Any] = Field(default_factory=dict)
    delivery: dict[str, Any] | None = None
    quoted_delivery: dict[str, Any] | None = None
    validity_until: str | None = None
    offered_equipment: dict[str, Any] | None = None
    documented_delivery_history: list[Any] = Field(default_factory=list)
    source_document_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Agent-specific payloads
# ---------------------------------------------------------------------------
class Agent1Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    equipment_id: str | None = None
    unresolved_entity_ref: str | None = None
    asset_record_ids: list[str] = Field(default_factory=list)
    extracted_attributes: list[Finding] = Field(default_factory=list)
    identification_status: IdentificationStatus
    identification_basis: list[str] = Field(default_factory=list)
    existence_status: ExistenceStatus
    existence_evidence_ids: list[str] = Field(default_factory=list)
    availability_status: AvailabilityStatus
    availability_evidence_ids: list[str] = Field(default_factory=list)
    record_quality_flags: list[Literal["DUPLICATE", "INCOMPLETE", "CONTRADICTORY", "STALE_RECORD"]] = Field(default_factory=list)
    demand_filter_applied: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _one_identity(self) -> "Agent1Candidate":
        if bool(self.equipment_id) == bool(self.unresolved_entity_ref):
            raise ValueError("exactly one of equipment_id or unresolved_entity_ref is required")
        return self


class Agent1Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidates: list[Agent1Candidate]
    reconciliation_report: dict[str, Any]
    unmatched_leads: list[str] = Field(default_factory=list)


class RequirementResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirement_item_id: str
    equipment_id: str | None = None
    quotation_id: str | None = None
    required: Any = None
    actual: Any = None
    unit: str | None = None
    tool_result: Literal[
        "MATCH",
        "MISMATCH",
        "WITHIN_TOLERANCE",
        "UNCHECKED",
        "UNVERIFIABLE",
        "CONFLICTING",
    ]
    evidence_ids: list[str] = Field(default_factory=list)
    evidence_tier: EvidenceTier | None = None
    specificity: Literal["UNIT_LEVEL", "MODEL_LEVEL"] | None = None
    notes: str | None = None


class InteroperabilityEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    equipment_id: str | None = None
    quotation_id: str | None = None
    interoperability_class: InteroperabilityClass


class EngineeringReviewFlag(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str
    question: str
    equipment_id: str | None = None


class AdvisoryCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attribute: str
    why_relevant: str


class Agent2Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirement_results: list[RequirementResult]
    interoperability: list[InteroperabilityEntry]
    engineering_review_flags: list[EngineeringReviewFlag] = Field(default_factory=list)
    advisory_checks: list[AdvisoryCheck] = Field(default_factory=list)


class Agent3Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conditions: list[EquipmentCondition]


class AuthorizationEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    equipment_id: str
    ownership: OwnershipRecord
    authorization: TransferAuthorization


class Agent4Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    authorizations: list[AuthorizationEntry]


class NormalisedQuote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quotation_id: str
    currency: str
    normalisation_inputs: list[dict[str, Any]] = Field(default_factory=list)
    computation_id: str | None = None
    comparable: bool | None = None


class ScopeGap(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quotation_id: str
    scope_item: str
    status: Literal["EXCLUDED", "PARTIAL", "UNCLEAR"]
    adjustment_input_needed: str | None = None


class PredictedLeadTime(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float | None = None
    unit: Literal["WEEKS"] = "WEEKS"
    basis_evidence_ids: list[str] = Field(default_factory=list)
    null_reason: str | None = None


class Agent5Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    normalised_quotes: list[NormalisedQuote]
    level_matrix: dict[str, Any]
    scope_gaps: list[ScopeGap]
    quoted_delivery: list[DeliverySchedule]
    predicted_lead_time: PredictedLeadTime | None
    supplier_evidence_summary: list[dict[str, Any]] = Field(default_factory=list)
    commercial_risks: list[str]
    offered_equipment_specs: list[EquipmentSpecification]
    missing_quotation_details: list[str]


class WasteRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    material_id: str
    project_id: str
    material_name: str
    unit: str
    planned_qty: float
    actual_qty: float
    leftover_qty: float
    variance_pct: float
    unexplained_qty: float
    cost_impact: float
    root_cause: Literal["OVER_ORDERING", "DAMAGE", "DELIVERY_ERROR", "THEFT", "MEASUREMENT_ERROR", "UNKNOWN"]
    severity: Literal["LOW", "MEDIUM", "HIGH"]
    evidence_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0, le=1)


class WasteIntelligencePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    waste_records: list[WasteRecord] = Field(default_factory=list)
    root_cause_summary: dict[str, int] = Field(default_factory=dict)
    total_cost_impact: float = Field(default=0.0)
    recommendations: list[dict[str, Any]] = Field(default_factory=list)


class RiskEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    risk_id: str
    project_id: str
    category: Literal["SCHEDULE", "COST", "SAFETY", "COMPLIANCE", "TECHNICAL"]
    gate_id: GateId | None = None
    probability: Literal["LOW", "MEDIUM", "HIGH"]
    impact: Literal["LOW", "MEDIUM", "HIGH"]
    score: float = Field(default=0.0, ge=0, le=1)
    description: str
    mitigation: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class ProjectRiskPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    risk_register: list[RiskEntry] = Field(default_factory=list)
    overall_risk_score: float = Field(default=0.0, ge=0, le=1)
    risk_by_category: dict[str, float] = Field(default_factory=dict)
    top_risks: list[str] = Field(default_factory=list)


class ReuseOpportunity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_project_id: str
    dest_project_id: str
    source_project_name: str = ""
    dest_project_name: str = ""
    material_name: str
    unit: str
    available_qty: float
    needed_qty: float
    match_qty: float
    estimated_savings: float
    confidence: float = Field(default=0.0, ge=0, le=1)
    evidence_ids: list[str] = Field(default_factory=list)


class ConsumptionFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str
    material_name: str
    estimated_rate: float
    actual_rate: float
    variance_pct: float
    evidence_ids: list[str] = Field(default_factory=list)


class ConstructionMemoryPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reuse_opportunities: list[ReuseOpportunity] = Field(default_factory=list)
    learning_feedback: list[ConsumptionFeedback] = Field(default_factory=list)
    total_estimated_savings: float = Field(default=0.0)


AGENT_PAYLOAD_MODELS: dict[str, type[BaseModel]] = {
    "discover_assets": Agent1Payload,
    "assess_interoperability": Agent2Payload,
    "assess_condition": Agent3Payload,
    "assess_transfer_authorization": Agent4Payload,
    "analyse_procurement": Agent5Payload,
    "waste_intelligence": WasteIntelligencePayload,
    "project_risk": ProjectRiskPayload,
    "construction_memory": ConstructionMemoryPayload,
}


class AgentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    agent_id: AgentId
    status: Literal["COMPLETE", "PARTIAL", "FAILED"]
    data_origin: DataOrigin
    gate_findings: list[GateFinding] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)
    proposed_updates: list[ProposedUpdate] = Field(default_factory=list)
    handoff_suggestions: list[HandoffSuggestion] = Field(default_factory=list)
    missing_information: list[MissingInformation] = Field(default_factory=list)
    confidence_inputs: list[ConfidenceInputs] = Field(default_factory=list)
    errors: list[ErrorObject] = Field(default_factory=list)
    run_notes: str = Field(default="", max_length=900)


def validate_agent_payload(agent_id: str, payload: dict[str, Any]) -> BaseModel:
    """Validate an agent-specific payload against its canonical Part 4 shape."""
    model = AGENT_PAYLOAD_MODELS.get(agent_id)
    if model is None:
        raise ValueError(f"No payload contract registered for agent_id={agent_id!r}")
    return model.model_validate(payload)


__all__ = [name for name in dir() if not name.startswith("_")]
