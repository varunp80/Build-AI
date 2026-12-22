"""Primitive types and enumerations for BuildCycle."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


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
    NONE = "NONE"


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
    NOT_COMPUTED = "NOT_COMPUTED"


class Tristate(str, Enum):
    YES = "YES"
    NO = "NO"
    UNKNOWN = "UNKNOWN"


class RecordMeta(BaseModel):
    record_version: int = Field(ge=1)
    data_origin: DataOrigin
    created_at: datetime
    updated_at: datetime
    supersedes_version: int | None = None


class AttrCore(BaseModel):
    value: Any = None
    unit: str | None = None
    epistemic_status: EpistemicStatus
    verification_status: VerificationStatus
    evidence_ids: list[str] = Field(default_factory=list)
    premises: list[str] = Field(default_factory=list)
    method: str | None = None
    confirmation_needed: bool = False
    as_of: datetime | None = None
    recorded_at: datetime | None = None
    recorded_by: str | None = None
    verification_event_id: str | None = None

    @field_validator("evidence_ids")
    @classmethod
    def validate_evidence_ids(cls, v: list[str], info) -> list[str]:
        epistemic_status = info.data.get("epistemic_status")
        if epistemic_status in (EpistemicStatus.OBSERVED, EpistemicStatus.EXTRACTED):
            if not v:
                raise ValueError("OBSERVED and EXTRACTED require at least one evidence_id")
        return v

    @field_validator("verification_event_id")
    @classmethod
    def validate_verification_event_id(cls, v: str | None, info) -> str | None:
        verification_status = info.data.get("verification_status")
        if verification_status == VerificationStatus.VERIFIED:
            if not v:
                raise ValueError("VERIFIED requires verification_event_id")
            if not info.data.get("evidence_ids"):
                raise ValueError("VERIFIED requires at least one evidence_id")
        return v


class Attr(AttrCore):
    alternates: list[AttrCore] = Field(default_factory=list)


class Quantity(BaseModel):
    value: float
    unit: str


class HandoffReason(str, Enum):
    INCOMPLETE_SPEC = "INCOMPLETE_SPEC"
    UNVERIFIED_PHYSICAL_AVAILABILITY = "UNVERIFIED_PHYSICAL_AVAILABILITY"
    CONFLICTING_OWNERSHIP = "CONFLICTING_OWNERSHIP"
    MISSING_TRANSFER_AUTHORIZATION = "MISSING_TRANSFER_AUTHORIZATION"
    UNCLEAR_COMPATIBILITY = "UNCLEAR_COMPATIBILITY"
    MISSING_TEST_OR_INSPECTION_DOCS = "MISSING_TEST_OR_INSPECTION_DOCS"
    HIGH_IMPACT_DECISION = "HIGH_IMPACT_DECISION"
    UNRESOLVED_CONTRADICTION = "UNRESOLVED_CONTRADICTION"
    ENGINEERING_SIGNOFF_REQUIRED = "ENGINEERING_SIGNOFF_REQUIRED"
    LEGAL_OR_CONTRACT_INTERPRETATION = "LEGAL_OR_CONTRACT_INTERPRETATION"
    UNRESOLVED_ENTITY = "UNRESOLVED_ENTITY"
    REQUIREMENT_CONFIRMATION = "REQUIREMENT_CONFIRMATION"
    QUOTATION_GAP = "QUOTATION_GAP"
    AGENT_FAILURE = "AGENT_FAILURE"


class HandoffRole(str, Enum):
    CUSTODIAN = "CUSTODIAN"
    SITE_ENGINEER = "SITE_ENGINEER"
    ELECTRICAL_ENGINEER = "ELECTRICAL_ENGINEER"
    PROJECT_MANAGER = "PROJECT_MANAGER"
    PROCUREMENT_LEAD = "PROCUREMENT_LEAD"
    CONTRACTS_LEGAL = "CONTRACTS_LEGAL"
    OWNER_REPRESENTATIVE = "OWNER_REPRESENTATIVE"
    EPC_REPRESENTATIVE = "EPC_REPRESENTATIVE"
    INSURER_OR_WARRANTY = "INSURER_OR_WARRANTY"
    DATA_STEWARD = "DATA_STEWARD"


# ID types with pattern validation
from typing import Annotated

from pydantic.types import StringConstraints

EquipmentId = Annotated[str, StringConstraints(pattern=r"^EQ-[A-Z0-9-]{3,40}$")]
ProjectId = Annotated[str, StringConstraints(pattern=r"^(?:PRJ-[A-Z0-9-]{3,40}|prj-[a-z0-9-]{3,40})$")]
SupplierId = Annotated[str, StringConstraints(pattern=r"^SUP-[A-Z0-9-]{3,40}$")]
DocumentId = Annotated[str, StringConstraints(pattern=r"^DOC-[A-Z0-9-]{3,60}$")]
EvidenceId = Annotated[str, StringConstraints(pattern=r"^EV-[A-Z0-9-]{3,60}$")]
RecordId = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,6}-[A-Z0-9-]{3,60}$")]
