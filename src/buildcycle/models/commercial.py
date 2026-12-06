"""Ownership, requirements, and commercial entities for BuildCycle."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from buildcycle.models.primitives import (
    Attr,
    AuthorizationState,
    DocumentId,
    EquipmentClass,
    EquipmentId,
    EvidenceId,
    OwnershipClass,
    ProjectId,
    RecordId,
    RecordMeta,
    SupplierId,
    VerificationStatus,
)


class ThirdPartyInterest(BaseModel):
    party: str
    interest_type: str = Field(pattern="^(LESSOR|LENDER|SUPPLIER_TITLE_RETENTION|INSURER|OTHER)$")
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class TransferCondition(BaseModel):
    condition_text: str
    citation: dict
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class OwnershipRecord(RecordMeta):
    ownership_record_id: RecordId
    equipment_id: EquipmentId
    ownership_class: OwnershipClass
    title_holder: Attr | None = None
    custodian: Attr | None = None
    third_party_interests: list[ThirdPartyInterest] = Field(default_factory=list)
    transfer_conditions: list[TransferCondition] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus


class RequiredApprover(BaseModel):
    party: str
    role: str = Field(pattern="^(OWNER|EPC_CONTRACTOR|LESSOR|LENDER|INSURER|MANUFACTURER_WARRANTY|OTHER)$")
    basis: str = Field(pattern="^(DOCUMENTED_REQUIREMENT|QUESTION_FOR_REVIEW)$")
    basis_document_id: DocumentId | None = None
    clause: str | None = None


class Approval(BaseModel):
    party: str
    status: str = Field(pattern="^(REQUESTED|GRANTED|REFUSED|CONDITIONAL|EXPIRED)$")
    document_id: DocumentId | None = None
    issued_at: datetime | None = None
    covers_equipment_id: EquipmentId
    covers_project_id: ProjectId
    conditions: list[str] = Field(default_factory=list)


class NextApprovalStep(BaseModel):
    human_role: str
    document_needed: str
    note: str


class TransferAuthorization(RecordMeta):
    authorization_id: RecordId
    equipment_id: EquipmentId
    from_project_id: ProjectId | None = None
    to_project_id: ProjectId
    scope: str | None = None
    required_approvers: list[RequiredApprover] = Field(default_factory=list)
    approvals: list[Approval] = Field(default_factory=list)
    authorization_state: AuthorizationState
    next_approval_step: NextApprovalStep | None = None
    missing_documents: list[str] = Field(default_factory=list)


class RequirementItem(BaseModel):
    requirement_item_id: RecordId
    attribute_key: str = Field(pattern="^[a-z][a-z0-9_]{2,60}$")
    operator: str = Field(pattern="^(EQ|GTE|LTE|RANGE|IN|EXISTS|TEXT_MATCH)$")
    required_value: Any
    unit: str | None = None
    tolerance: dict | None = None
    mandatory: bool
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    source_document_id: DocumentId | None = None


class ProjectRequirement(RecordMeta):
    requirement_id: RecordId
    project_id: ProjectId
    package_ref: str | None = None
    equipment_class: EquipmentClass
    quantity: int | None = Field(default=None, ge=1)
    items: list[RequirementItem] = Field(min_length=1)
    required_on_site_date: date | None = None
    decision_by_date: date | None = None
    budget_limit: Attr | None = None
    priority: str = Field(pattern="^(SCHEDULE|COST)$")
    engineering_signoff_required: bool = False
    requirement_confirmed_by: str | None = None
    requirement_confirmed_at: datetime | None = None


class Supplier(RecordMeta):
    supplier_id: SupplierId
    name: str
    country: str | None = None
    certifications: list[Attr] = Field(default_factory=list)
    references_provided: list[Attr] = Field(default_factory=list)
    documented_delivery_history: list[Attr] = Field(default_factory=list)


class CommercialTerm(BaseModel):
    inclusion_status: str = Field(pattern="^(INCLUDED|EXCLUDED|PARTIAL|NOT_STATED)$")
    amount: Attr | None = None
    text: str | None = None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class QuotationLineItem(BaseModel):
    description: str
    quantity: float | None = None
    unit_price: Attr | None = None
    line_total: Attr | None = None


class OfferedEquipment(BaseModel):
    manufacturer: Attr | None = None
    model: Attr | None = None
    specification_id: RecordId | None = None


class QuotationTerms(BaseModel):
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
    issued_date: date | None = None
    valid_until: date | None = None
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    line_items: list[QuotationLineItem] = Field(default_factory=list)
    offered_equipment: OfferedEquipment | None = None
    terms: QuotationTerms | None = None
    exclusions: list[str] = Field(default_factory=list)
    delivery_schedule_id: RecordId | None = None
    source_document_id: DocumentId


class DeliverySchedule(RecordMeta):
    delivery_schedule_id: RecordId
    quotation_id: RecordId
    quoted_delivery: dict | None = None
    milestones: list[dict] = Field(default_factory=list)
    dependencies_flagged: list[str] = Field(default_factory=list)
    predicted_lead_time: dict | None = None
