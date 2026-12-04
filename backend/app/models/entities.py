"""Canonical entity models matching Part 4 E2 and E3."""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .enums import (
    AssetRecordType,
    AttributeKey,
    AuthorizationState,
    AvailabilityStatus,
    CurrencyCode,
    DocumentId,
    EquipmentClass,
    EquipmentId,
    EvidenceId,
    EvidenceTier,
    ExistenceStatus,
    IdentificationStatus,
    InclusionStatus,
    InspectionResult,
    InspectionType,
    MappingBasis,
    OwnershipClass,
    ProjectId,
    ProjectPhase,
    ProjectType,
    QualityFlag,
    ReadinessClass,
    RecordId,
    RecordStatus,
    RequirementOperator,
    Specificity,
    SubjectType,
    SupplierId,
    Tristate,
    VerificationStatus,
)
from .primitives import Attr, RecordMeta


class ProjectCoordinates(BaseModel):
    model_config = ConfigDict(extra="allow")

    lat: float | None = None
    lon: float | None = None


class ProjectLocation(BaseModel):
    model_config = ConfigDict(extra="allow")

    country: str | None = None
    region: str | None = None
    address: str | None = None
    coordinates: ProjectCoordinates | None = None


class Project(RecordMeta):
    project_id: ProjectId
    name: str
    project_type: ProjectType | None = None
    location: ProjectLocation | None = None
    owner_entity: Attr | None = None
    epc_contractor: Attr | None = None
    phase: ProjectPhase | None = None
    source_document_ids: list[DocumentId] = Field(default_factory=list)


class AlternateIdentifier(BaseModel):
    model_config = ConfigDict(extra="allow")

    scheme: str
    value: str
    source_document_id: DocumentId | None = None


class Equipment(RecordMeta):
    equipment_id: EquipmentId
    equipment_class: EquipmentClass
    equipment_subtype: str | None = None
    description: str | None = None
    manufacturer: Attr | None = None
    model: Attr | None = None
    serial_number: Attr | None = None
    tag_number: Attr | None = None
    recorded_location: Attr | None = None
    recorded_project_id: ProjectId | None = None
    specification_id: RecordId | None = None
    asset_record_ids: list[RecordId] = Field(default_factory=list)
    alternate_identifiers: list[AlternateIdentifier] = Field(default_factory=list)
    identification_status: IdentificationStatus | None = None
    existence_status: ExistenceStatus | None = None
    record_status: RecordStatus
    merged_into: EquipmentId | None = None


class SpecAttribute(BaseModel):
    model_config = ConfigDict(extra="allow")

    attribute_key: AttributeKey
    label: str | None = None
    attr: Attr


class EquipmentSpecification(RecordMeta):
    specification_id: RecordId
    subject_type: SubjectType
    subject_id: str
    specificity: Specificity
    attributes: list[SpecAttribute] = Field(default_factory=list)
    configuration_notes: list[str] = Field(default_factory=list)
    source_document_ids: list[DocumentId] = Field(default_factory=list)


class AssetRecord(RecordMeta):
    asset_record_id: RecordId
    record_type: AssetRecordType
    source_system: str | None = None
    source_document_id: DocumentId
    source_row_ref: str | None = None
    raw_fields: dict[str, Any] = Field(default_factory=dict)
    recorded_status: str | None = None
    recorded_location: str | None = None
    recorded_custodian: str | None = None
    recorded_project_id: ProjectId | None = None
    last_updated_in_source: dt.datetime | None = None
    equipment_id: EquipmentId | None = None
    mapping_basis: list[MappingBasis] = Field(default_factory=list)
    quality_flags: list[QualityFlag] = Field(default_factory=list)
    ingested_at: dt.datetime
    evidence_tier: Literal[EvidenceTier.T3] = EvidenceTier.T3


class IdentificationBasisItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    record_ref: str
    tier: EvidenceTier
    attributes_matched: list[str] = Field(default_factory=list)


class ExistenceInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: ExistenceStatus
    verification_inspection_id: RecordId | None = None
    verified_by: str | None = None
    verified_at: dt.datetime | None = None
    location_observed: str | None = None
    serial_observed: str | None = None
    age_days_at_as_of: int | None = None
    freshness_window_days: int | None = None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class AvailabilityInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: AvailabilityStatus
    reserved_elsewhere: Tristate | None = None
    installed: Tristate | None = None
    allocated_to_other_project: Tristate | None = None
    custodian_release_confirmed: Tristate | None = None
    custodian: str | None = None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class EquipmentAvailability(RecordMeta):
    availability_id: RecordId
    equipment_id: EquipmentId
    as_of: dt.datetime
    identification_status: IdentificationStatus
    identification_basis: list[IdentificationBasisItem] = Field(default_factory=list)
    existence: ExistenceInfo
    availability: AvailabilityInfo


class InspectionActor(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str | None = None
    role: str | None = None
    organisation: str | None = None


class InspectionFinding(BaseModel):
    model_config = ConfigDict(extra="allow")

    description: str
    severity: Literal["INFO", "MINOR", "MAJOR", "CRITICAL"] | None = None
    status: Literal["OPEN", "CLOSED", "UNKNOWN"] | None = None


class InspectionRecord(RecordMeta):
    inspection_record_id: RecordId
    equipment_id: EquipmentId
    inspection_type: InspectionType
    performed_by: InspectionActor | None = None
    performed_at: dt.datetime | None = None
    valid_until: dt.date | None = None
    location: str | None = None
    serial_observed: str | None = None
    nameplate_observed: dict[str, Any] | None = None
    result: InspectionResult | None = None
    findings: list[InspectionFinding] = Field(default_factory=list)
    signed: bool | None = None
    source_document_id: DocumentId
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    evidence_tier: Literal[EvidenceTier.T1, EvidenceTier.T2] | None = None


class ConditionEvidenceInventoryItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    evidence_type: str
    present: bool
    inspection_record_id: RecordId | None = None
    issuer: str | None = None
    date: dt.date | None = None
    covers_this_unit: Tristate | None = None
    validity_status: Literal["CURRENT", "STALE", "UNKNOWN"] | None = None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class DefectItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    description: str
    basis: Literal["EVIDENCED", "SUSPECTED"]
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class RefurbishmentScopeItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    defect_ref: str
    scope_description: str
    required_retest: list[str] = Field(default_factory=list)
    documented_cost: Attr | None = None
    documented_duration: Attr | None = None


class WarrantyReport(BaseModel):
    model_config = ConfigDict(extra="allow")

    warranty_documented: Tristate | None = None
    start: dt.date | None = None
    expiry: dt.date | None = None
    relocation_conditions_as_written: list[str] = Field(default_factory=list)
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class EquipmentCondition(RecordMeta):
    condition_id: RecordId
    equipment_id: EquipmentId
    as_of: dt.datetime
    lifecycle_state: Literal[
        "STORED_NEVER_INSTALLED",
        "INSTALLED_UNENERGISED",
        "ENERGISED_AND_REMOVED",
        "UNKNOWN",
    ] | None = None
    readiness_classification: ReadinessClass
    evidence_inventory: list[ConditionEvidenceInventoryItem] = Field(default_factory=list)
    defects: list[DefectItem] = Field(default_factory=list)
    refurbishment_scope: list[RefurbishmentScopeItem] = Field(default_factory=list)
    warranty_report: WarrantyReport | None = None
    records_missing: list[str] = Field(default_factory=list)


class ThirdPartyInterest(BaseModel):
    model_config = ConfigDict(extra="allow")

    party: str
    interest_type: Literal["LESSOR", "LENDER", "SUPPLIER_TITLE_RETENTION", "INSURER", "OTHER"]
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class TransferCitation(BaseModel):
    model_config = ConfigDict(extra="allow")

    source_document_id: DocumentId
    clause: str | None = None
    page: int | None = None


class TransferCondition(BaseModel):
    model_config = ConfigDict(extra="allow")

    condition_text: str
    citation: TransferCitation
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class OwnershipRecord(RecordMeta):
    ownership_record_id: RecordId
    equipment_id: EquipmentId
    ownership_class: OwnershipClass
    title_holder: Attr | None = None
    custodian: Attr | None = None
    third_party_interests: list[ThirdPartyInterest] = Field(default_factory=list)
    transfer_conditions: list[TransferCondition] = Field(default_factory=list)
    flags: list[Literal["WARRANTY", "INSURANCE", "RESPONSIBILITY", "LIEN_OR_ENCUMBRANCE"]] = Field(
        default_factory=list
    )
    verification_status: VerificationStatus | None = None


class RequiredApprover(BaseModel):
    model_config = ConfigDict(extra="allow")

    party: str
    role: Literal[
        "OWNER",
        "EPC_CONTRACTOR",
        "LESSOR",
        "LENDER",
        "INSURER",
        "MANUFACTURER_WARRANTY",
        "OTHER",
    ]
    basis: Literal["DOCUMENTED_REQUIREMENT", "QUESTION_FOR_REVIEW"]
    basis_document_id: DocumentId | None = None
    clause: str | None = None


class ApprovalEntry(BaseModel):
    model_config = ConfigDict(extra="allow")

    party: str
    status: Literal["REQUESTED", "GRANTED", "REFUSED", "CONDITIONAL", "EXPIRED"]
    document_id: DocumentId | None = None
    issued_at: dt.datetime | None = None
    covers_equipment_id: EquipmentId | None = None
    covers_project_id: ProjectId | None = None
    conditions: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_granted_requires_document_and_issued_at(self) -> "ApprovalEntry":
        if self.status in ("GRANTED", "CONDITIONAL"):
            if not self.document_id or not isinstance(self.document_id, str):
                raise ValueError(f"approval status={self.status} requires non-null document_id")
            if self.issued_at is None:
                raise ValueError(f"approval status={self.status} requires issued_at")
        return self


class NextApprovalStep(BaseModel):
    model_config = ConfigDict(extra="allow")

    human_role: str | None = None
    document_needed: str | None = None
    note: str | None = None


class TransferAuthorization(RecordMeta):
    authorization_id: RecordId
    equipment_id: EquipmentId
    from_project_id: ProjectId | None = None
    to_project_id: ProjectId
    scope: str | None = None
    required_approvers: list[RequiredApprover] = Field(default_factory=list)
    approvals: list[ApprovalEntry] = Field(default_factory=list)
    authorization_state: AuthorizationState
    next_approval_step: NextApprovalStep | None = None
    missing_documents: list[str] = Field(default_factory=list)


class Tolerance(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["ABS", "REL"]
    value: float


class RequirementItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    requirement_item_id: RecordId
    attribute_key: AttributeKey
    operator: RequirementOperator
    required_value: Any = None
    unit: str | None = None
    tolerance: Tolerance | None = None
    mandatory: bool
    verification_status: VerificationStatus | None = None
    source_document_id: DocumentId | None = None


class ProjectRequirement(RecordMeta):
    requirement_id: RecordId
    project_id: ProjectId
    package_ref: str | None = None
    equipment_class: EquipmentClass
    quantity: int | None = Field(default=None, ge=1)
    items: list[RequirementItem] = Field(min_length=1)
    required_on_site_date: dt.date | None = None
    decision_by_date: dt.date | None = None
    budget_limit: Attr | None = None
    priority: Literal["SCHEDULE", "COST"] | None = None
    engineering_signoff_required: bool | None = None
    requirement_confirmed_by: str | None = None
    requirement_confirmed_at: dt.datetime | None = None


class Supplier(RecordMeta):
    supplier_id: SupplierId
    name: str
    country: str | None = None
    certifications: list[Attr] = Field(default_factory=list)
    references_provided: list[Attr] = Field(default_factory=list)
    documented_delivery_history: list[Attr] = Field(default_factory=list)


class CommercialTerm(BaseModel):
    model_config = ConfigDict(extra="allow")

    inclusion_status: InclusionStatus
    amount: Attr | None = None
    text: str | None = None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class QuotationLineItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    description: str
    quantity: float | None = None
    unit_price: Attr | None = None
    line_total: Attr | None = None


class OfferedEquipment(BaseModel):
    model_config = ConfigDict(extra="allow")

    manufacturer: Attr | None = None
    model: Attr | None = None
    specification_id: RecordId | None = None


class QuotationTerms(BaseModel):
    model_config = ConfigDict(extra="allow")

    taxes_duties: CommercialTerm | None = None
    freight: CommercialTerm | None = None
    incoterms: str | None = None
    insurance: CommercialTerm | None = None
    installation: CommercialTerm | None = None
    commissioning: CommercialTerm | None = None
    spares: CommercialTerm | None = None
    documentation: CommercialTerm | None = None
    warranty: CommercialTerm | None = None
    payment_terms: CommercialTerm | None = None
    price_adjustment: CommercialTerm | None = None
    liquidated_damages: CommercialTerm | None = None


class SupplierQuotation(RecordMeta):
    quotation_id: RecordId
    supplier_id: SupplierId
    project_id: ProjectId | None = None
    requirement_id: RecordId | None = None
    issued_date: dt.date | None = None
    valid_until: dt.date | None = None
    currency: CurrencyCode | None = None
    line_items: list[QuotationLineItem] = Field(default_factory=list)
    offered_equipment: OfferedEquipment | None = None
    terms: QuotationTerms | None = None
    exclusions: list[str] = Field(default_factory=list)
    delivery_schedule_id: RecordId | None = None
    source_document_id: DocumentId


class QuotedDelivery(BaseModel):
    model_config = ConfigDict(extra="allow")

    value: float | str
    unit: Literal["WEEKS", "DAYS", "DATE"]
    starting_event: str
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class DeliveryMilestone(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    offset_weeks: float | None = None
    depends_on: list[str] = Field(default_factory=list)


class PredictedLeadTime(BaseModel):
    model_config = ConfigDict(extra="allow")

    value: float
    unit: Literal["WEEKS"] = "WEEKS"
    basis_evidence_ids: list[EvidenceId] = Field(min_length=1)
    method: str


class DeliverySchedule(RecordMeta):
    delivery_schedule_id: RecordId
    quotation_id: RecordId
    quoted_delivery: QuotedDelivery | None = None
    milestones: list[DeliveryMilestone] = Field(default_factory=list)
    dependencies_flagged: list[str] = Field(default_factory=list)
    predicted_lead_time: PredictedLeadTime | None = None
