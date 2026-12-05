"""Core equipment and condition entities for BuildCycle."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from buildcycle.models.primitives import (
    Attr,
    AvailabilityStatus,
    DocumentId,
    EquipmentClass,
    EquipmentId,
    EvidenceId,
    EvidenceTier,
    ExistenceStatus,
    IdentificationStatus,
    ProjectId,
    ReadinessClass,
    RecordId,
    RecordMeta,
    Tristate,
)


class Project(RecordMeta):
    project_id: ProjectId
    name: str
    project_type: str | None = Field(default=None, pattern="^(DATA_CENTRE|OTHER_MISSION_CRITICAL|OTHER)$")
    location: dict | None = None
    owner_entity: Attr | None = None
    epc_contractor: Attr | None = None
    phase: str | None = Field(default=None, pattern="^(PLANNING|DESIGN|PROCUREMENT|CONSTRUCTION|COMMISSIONING|OPERATIONAL|CLOSED)$")
    source_document_ids: list[DocumentId] = Field(default_factory=list)


class SpecAttribute(BaseModel):
    attribute_key: str = Field(pattern="^[a-z][a-z0-9_]{2,60}$")
    label: str
    attr: Attr


class EquipmentSpecification(RecordMeta):
    specification_id: RecordId
    subject_type: str = Field(pattern="^(EQUIPMENT|QUOTED_ITEM|MODEL)$")
    subject_id: str
    specificity: str = Field(pattern="^(UNIT_LEVEL|MODEL_LEVEL)$")
    attributes: list[SpecAttribute] = Field(default_factory=list)
    configuration_notes: list[str] = Field(default_factory=list)
    source_document_ids: list[DocumentId] = Field(default_factory=list)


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
    alternate_identifiers: list[dict] = Field(default_factory=list)
    identification_status: IdentificationStatus
    existence_status: ExistenceStatus
    record_status: str = Field(pattern="^(ACTIVE|MERGED|RETIRED)$")
    merged_into: EquipmentId | None = None


class AssetRecord(RecordMeta):
    asset_record_id: RecordId
    record_type: str = Field(pattern="^(ASSET_REGISTER|INVENTORY|WAREHOUSE|PURCHASE_ORDER|DELIVERY_NOTE|SURPLUS_LIST|HANDOVER|OTHER)$")
    source_system: str | None = None
    source_document_id: DocumentId
    source_row_ref: str | None = None
    raw_fields: dict = Field(default_factory=dict)
    recorded_status: str | None = None
    recorded_location: str | None = None
    recorded_custodian: str | None = None
    recorded_project_id: ProjectId | None = None
    last_updated_in_source: datetime | None = None
    equipment_id: EquipmentId | None = None
    mapping_basis: list[str] = Field(default_factory=list)
    quality_flags: list[str] = Field(default_factory=list)
    ingested_at: datetime
    evidence_tier: EvidenceTier = EvidenceTier.T3


class ExistenceInfo(BaseModel):
    status: ExistenceStatus
    verification_inspection_id: RecordId | None = None
    verified_by: str | None = None
    verified_at: datetime | None = None
    location_observed: str | None = None
    serial_observed: str | None = None
    age_days_at_as_of: int | None = None
    freshness_window_days: int | None = None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class AvailabilityInfo(BaseModel):
    status: AvailabilityStatus
    reserved_elsewhere: Tristate = Tristate.UNKNOWN
    installed: Tristate = Tristate.UNKNOWN
    allocated_to_other_project: Tristate = Tristate.UNKNOWN
    custodian_release_confirmed: Tristate = Tristate.UNKNOWN
    custodian: str | None = None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class IdentificationBasis(BaseModel):
    record_ref: str
    tier: EvidenceTier
    attributes_matched: list[str] = Field(default_factory=list)


class EquipmentAvailability(RecordMeta):
    availability_id: RecordId
    equipment_id: EquipmentId
    as_of: datetime
    identification_status: IdentificationStatus
    identification_basis: list[IdentificationBasis] = Field(default_factory=list)
    existence: ExistenceInfo
    availability: AvailabilityInfo


class InspectionRecord(RecordMeta):
    inspection_record_id: RecordId
    equipment_id: EquipmentId
    inspection_type: str = Field(pattern="^(PHYSICAL_VERIFICATION|RECEIVING|STORAGE|PRE_REUSE|FAT|SAT|COMMISSIONING|MAINTENANCE|ROUTINE_TEST|THERMOGRAPHY|PARTIAL_DISCHARGE|OIL_ANALYSIS|BATTERY_TEST|LOAD_TEST|OTHER)$")
    performed_by: dict | None = None
    performed_at: datetime | None = None
    valid_until: date | None = None
    location: str | None = None
    serial_observed: str | None = None
    nameplate_observed: dict | None = None
    result: str = Field(pattern="^(PASS|FAIL|CONDITIONAL|NOT_STATED)$")
    findings: list[dict] = Field(default_factory=list)
    signed: bool | None = None
    source_document_id: DocumentId
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    evidence_tier: EvidenceTier = Field(pattern="^(T1|T2)$")


class Defect(BaseModel):
    description: str
    basis: str = Field(pattern="^(EVIDENCED|SUSPECTED)$")
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class RefurbishmentScope(BaseModel):
    defect_ref: str
    scope_description: str
    required_retest: list[str] = Field(default_factory=list)
    documented_cost: Attr | None = None
    documented_duration: Attr | None = None


class WarrantyReport(BaseModel):
    warranty_documented: Tristate = Tristate.UNKNOWN
    start: date | None = None
    expiry: date | None = None
    relocation_conditions_as_written: list[str] = Field(default_factory=list)
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class EvidenceInventoryItem(BaseModel):
    evidence_type: str
    present: bool
    inspection_record_id: RecordId | None = None
    issuer: str | None = None
    item_date: date | None = None
    covers_this_unit: Tristate = Tristate.UNKNOWN
    validity_status: str = Field(pattern="^(CURRENT|STALE|UNKNOWN)$")
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class EquipmentCondition(RecordMeta):
    condition_id: RecordId
    equipment_id: EquipmentId
    as_of: datetime
    lifecycle_state: str = Field(pattern="^(STORED_NEVER_INSTALLED|INSTALLED_UNENERGISED|ENERGISED_AND_REMOVED|UNKNOWN)$")
    readiness_classification: ReadinessClass
    evidence_inventory: list[EvidenceInventoryItem] = Field(default_factory=list)
    defects: list[Defect] = Field(default_factory=list)
    refurbishment_scope: list[RefurbishmentScope] = Field(default_factory=list)
    warranty_report: WarrantyReport | None = None
    records_missing: list[str] = Field(default_factory=list)
