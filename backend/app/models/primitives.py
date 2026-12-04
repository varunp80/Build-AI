"""Canonical primitive models: Quantity, AttrCore, Attr, RecordMeta (Part 4 E1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .enums import DataOrigin, EpistemicStatus, EvidenceId, VerificationStatus


class Quantity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: float
    unit: str


class AttrCore(BaseModel):
    model_config = ConfigDict(extra="allow")

    value: Any = None
    unit: str | None = None
    epistemic_status: EpistemicStatus
    verification_status: VerificationStatus
    evidence_ids: list[EvidenceId] = Field(default_factory=list)
    premises: list[str] | None = None
    method: str | None = None
    confirmation_needed: bool | None = None
    as_of: datetime | None = None
    recorded_at: datetime | None = None
    recorded_by: str | None = None
    verification_event_id: str | None = None

    @model_validator(mode="after")
    def _validate_epistemic_and_verification_rules(self) -> "AttrCore":
        if self.epistemic_status in (EpistemicStatus.OBSERVED, EpistemicStatus.EXTRACTED):
            if not self.evidence_ids:
                raise ValueError(
                    f"epistemic_status={self.epistemic_status.value} requires at least one evidence_id"
                )
        if self.epistemic_status == EpistemicStatus.INFERRED and self.premises is None:
            raise ValueError("epistemic_status=INFERRED requires premises")
        if self.epistemic_status == EpistemicStatus.ESTIMATED and self.method is None:
            raise ValueError("epistemic_status=ESTIMATED requires method")
        if self.epistemic_status == EpistemicStatus.ASSUMED and self.confirmation_needed is None:
            raise ValueError("epistemic_status=ASSUMED requires confirmation_needed")
        if self.verification_status == VerificationStatus.VERIFIED:
            if not self.verification_event_id:
                raise ValueError("verification_status=VERIFIED requires verification_event_id")
            if not self.evidence_ids:
                raise ValueError("verification_status=VERIFIED requires at least one evidence_id")
        return self


class Attr(AttrCore):
    alternates: list[AttrCore] = Field(default_factory=list)


class RecordMeta(BaseModel):
    model_config = ConfigDict(extra="allow")

    record_version: int = Field(ge=1)
    data_origin: DataOrigin
    created_at: datetime
    updated_at: datetime
    supersedes_version: int | None = None
