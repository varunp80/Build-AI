"""Canonical Evidence, VerificationEvent, ProposedUpdate, Confidence models (Part 4 E4 + P6)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .enums import (
    ConfidenceBand,
    DataOrigin,
    DocumentId,
    EpistemicStatus,
    EvidenceId,
    EvidenceTier,
    GateId,
    ProposedUpdateDisposition,
    RecordId,
    SourceReliability,
    VerificationActorKind,
    VerificationStatus,
)


class EvidenceLocation(BaseModel):
    model_config = ConfigDict(extra="allow")

    page: int | None = None
    sheet: str | None = None
    row: int | None = None
    cell: str | None = None
    field: str | None = None
    clause: str | None = None
    char_start: int | None = None
    char_end: int | None = None


class EvidenceVerifier(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str | None = None
    role: str | None = None


class EvidenceSupportRef(BaseModel):
    model_config = ConfigDict(extra="allow")

    entity_id: str
    attribute: str


class Evidence(BaseModel):
    model_config = ConfigDict(extra="allow")

    evidence_id: EvidenceId
    source_document_id: DocumentId
    document_version: str
    source_timestamp: datetime | None = None
    ingested_at: datetime
    location: EvidenceLocation
    extracted_passage: str | None = Field(default=None, max_length=1500)
    content_hash: str
    evidence_tier: EvidenceTier
    epistemic_status: EpistemicStatus
    verification_status: VerificationStatus
    source_reliability: SourceReliability
    issuer: str | None = None
    verifier: EvidenceVerifier | None = None
    supports: list[EvidenceSupportRef] = Field(default_factory=list)
    supersedes_evidence_id: EvidenceId | None = None
    data_origin: DataOrigin

    @model_validator(mode="after")
    def _validate_t1_requirements(self) -> "Evidence":
        if self.evidence_tier == EvidenceTier.T1:
            if self.verifier is None:
                raise ValueError("evidence_tier=T1 requires verifier")
            if self.source_timestamp is None:
                raise ValueError("evidence_tier=T1 requires source_timestamp")
        return self


class VerificationActor(BaseModel):
    model_config = ConfigDict(extra="allow")

    kind: VerificationActorKind
    name: str
    role: str | None = None


class VerificationEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    verification_event_id: RecordId
    entity_type: str
    entity_id: str
    field: str
    verified_value: Any
    unit: str | None = None
    actor: VerificationActor
    occurred_at: datetime
    basis_evidence_ids: list[EvidenceId] = Field(min_length=1)
    note: str | None = None


class ProposedUpdate(BaseModel):
    model_config = ConfigDict(extra="allow")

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
    disposition: ProposedUpdateDisposition | None = None


class BestEvidenceRef(BaseModel):
    model_config = ConfigDict(extra="allow")

    evidence_id: EvidenceId
    tier: EvidenceTier
    source_reliability: SourceReliability


class ConfidenceItem(BaseModel):
    """P6: checked is required boolean; searched-but-not-found => checked=False, best_evidence=None."""

    model_config = ConfigDict(extra="allow")

    item_id: str
    mandatory: bool
    best_evidence: BestEvidenceRef | None
    checked: bool

    @model_validator(mode="after")
    def _validate_p6_checked_semantics(self) -> "ConfidenceItem":
        if self.checked and self.best_evidence is None:
            raise ValueError("P6: ConfidenceItem.checked=True requires best_evidence to be non-null")
        if not self.checked and self.best_evidence is not None:
            raise ValueError("P6: ConfidenceItem.checked=False requires best_evidence to be null")
        return self


class TechnicalUncertaintyFlag(BaseModel):
    model_config = ConfigDict(extra="allow")

    flag: str
    severity: Literal["LOW", "MEDIUM", "HIGH"]


class ConfidenceInputs(BaseModel):
    model_config = ConfigDict(extra="allow")

    gate_id: GateId
    determination_mode: Literal["STATUS_PASS", "STATUS_FAIL", "STATUS_UNRESOLVED"]
    items: list[ConfidenceItem] = Field(min_length=1)
    independent_agreeing_records: int = Field(default=0, ge=0)
    disagreeing_records: int = Field(default=0, ge=0)
    technical_uncertainty_flags: list[TechnicalUncertaintyFlag] = Field(default_factory=list)
    unresolved_conflict: bool = False
    has_t1_verification: bool = False
    has_unit_level_evidence: bool = False
    agent_failed: bool = False


class ConfidenceComponents(BaseModel):
    model_config = ConfigDict(extra="allow")

    evidence_quality: float | None = None
    completeness: float | None = None
    agreement: float | None = None
    uncertainty: float | None = None


class ConfidenceResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    gate_id: GateId
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    band: ConfidenceBand
    components: ConfidenceComponents
    caps_applied: list[str]
    drivers: list[str]
    calibration_status: Literal["UNCALIBRATED"] = "UNCALIBRATED"
    score_source: Literal["SCORER_TOOL", "QUALITATIVE_FALLBACK"] | None = None
