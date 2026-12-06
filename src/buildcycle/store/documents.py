"""Deterministic evidence registration and tier assignment.

P7: the store, never an agent or the LLM, assigns ``evidence_tier`` and
``source_reliability`` from the registered document type.  ``DRAFT_DOCUMENT`` and
``EMAIL`` are T3 and can never support a gate PASS.  A document type that is not
in the table is classified conservatively as T3 and flagged as an explicit
assumption by :func:`resolve_document_tier`.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from buildcycle.contracts.models import (
    DataOrigin,
    EpistemicStatus,
    EvidenceTier,
    SourceReliability,
    VerificationStatus,
)

# Part 7 H2 document-type table.  Values are the *default* tier/reliability; the
# condition column is applied in resolve_document_tier().
DOCUMENT_TIER_TABLE: dict[str, tuple[EvidenceTier, SourceReliability]] = {
    "PHYSICAL_VERIFICATION_RECORD": (EvidenceTier.T1, SourceReliability.HIGH),
    "INSPECTION_REPORT": (EvidenceTier.T1, SourceReliability.HIGH),
    "FAT": (EvidenceTier.T2, SourceReliability.HIGH),
    "SAT": (EvidenceTier.T2, SourceReliability.HIGH),
    "ROUTINE_TEST": (EvidenceTier.T2, SourceReliability.HIGH),
    "COMMISSIONING": (EvidenceTier.T2, SourceReliability.HIGH),
    "MAINTENANCE_RECORD": (EvidenceTier.T2, SourceReliability.MEDIUM),
    "STORAGE_LOG": (EvidenceTier.T2, SourceReliability.MEDIUM),
    "DESIGN_SPECIFICATION": (EvidenceTier.T2, SourceReliability.HIGH),
    "AS_BUILT_SLD": (EvidenceTier.T2, SourceReliability.HIGH),
    "UNIT_DATASHEET": (EvidenceTier.T2, SourceReliability.HIGH),
    "NAMEPLATE_RECORD": (EvidenceTier.T2, SourceReliability.HIGH),
    "MANUFACTURER_DATASHEET": (EvidenceTier.T2, SourceReliability.HIGH),
    "CONTRACT": (EvidenceTier.T2, SourceReliability.HIGH),
    "OWNERSHIP_RECORD": (EvidenceTier.T2, SourceReliability.HIGH),
    "WARRANTY_TERMS": (EvidenceTier.T2, SourceReliability.HIGH),
    "HANDOVER_CERTIFICATE": (EvidenceTier.T2, SourceReliability.HIGH),
    "CUSTODIAN_LETTER": (EvidenceTier.T2, SourceReliability.HIGH),
    "AUTHORIZATION_OR_CONSENT": (EvidenceTier.T2, SourceReliability.HIGH),
    "QUOTATION": (EvidenceTier.T2, SourceReliability.MEDIUM),
    "CARRIER_QUOTATION": (EvidenceTier.T2, SourceReliability.MEDIUM),
    "SERVICE_ESTIMATE": (EvidenceTier.T2, SourceReliability.MEDIUM),
    "ASSET_REGISTER_EXPORT": (EvidenceTier.T3, SourceReliability.MEDIUM),
    "INVENTORY": (EvidenceTier.T3, SourceReliability.MEDIUM),
    "WAREHOUSE_LIST": (EvidenceTier.T3, SourceReliability.MEDIUM),
    "SURPLUS_LIST": (EvidenceTier.T3, SourceReliability.MEDIUM),
    "PURCHASE_ORDER": (EvidenceTier.T3, SourceReliability.MEDIUM),
    "DELIVERY_NOTE": (EvidenceTier.T3, SourceReliability.MEDIUM),
    "DRAFT_DOCUMENT": (EvidenceTier.T3, SourceReliability.LOW),
    "EMAIL": (EvidenceTier.T3, SourceReliability.LOW),
    "MEETING_NOTE": (EvidenceTier.T3, SourceReliability.LOW),
    "USER_STATEMENT": (EvidenceTier.T4, SourceReliability.LOW),
    "DERIVED_ESTIMATE": (EvidenceTier.T4, SourceReliability.LOW),
}

# Common aliases used by fixture manifests and MCP clients.
DOCUMENT_TYPE_ALIASES: dict[str, str] = {
    "FAT_REPORT": "FAT",
    "SAT_REPORT": "SAT",
    "COMMISSIONING_REPORT": "COMMISSIONING",
    "ROUTINE_TEST_REPORT": "ROUTINE_TEST",
    "PHYSICAL_VERIFICATION": "PHYSICAL_VERIFICATION_RECORD",
    "CONSENT": "AUTHORIZATION_OR_CONSENT",
    "AUTHORIZATION": "AUTHORIZATION_OR_CONSENT",
    "ASSET_REGISTER": "ASSET_REGISTER_EXPORT",
    "PURCHASE_ORDER": "PURCHASE_ORDER",
    "OWNERSHIP": "OWNERSHIP_RECORD",
    "WARRANTY": "WARRANTY_TERMS",
    "CARRIER_QUOTE": "CARRIER_QUOTATION",
    "SERVICE_QUOTE": "SERVICE_ESTIMATE",
}


def canonical_document_type(doc_type: str) -> str:
    key = (doc_type or "").strip().upper().replace("-", "_").replace(" ", "_")
    return DOCUMENT_TYPE_ALIASES.get(key, key)


def resolve_document_tier(
    doc_type: str,
    *,
    signed: bool | None = None,
    issued: bool | None = None,
    observed_in_person: bool | None = None,
    verifier: str | None = None,
    issued_at: str | None = None,
    location_observed: str | None = None,
    serial_observed: str | None = None,
) -> tuple[EvidenceTier, SourceReliability, list[str]]:
    """Return ``(tier, reliability, assumptions)`` for a registered document.

    Downgrade rules are conservative and deterministic.  Unknown types are not
    silently promoted: they become T3 and the caller records an assumption.
    """
    dtype = canonical_document_type(doc_type)
    assumptions: list[str] = []

    if dtype not in DOCUMENT_TIER_TABLE:
        assumptions.append(
            f"Document type {dtype!r} is not in the canonical tier table; classified conservatively as T3."
        )
        return EvidenceTier.T3, SourceReliability.MEDIUM, assumptions

    tier, reliability = DOCUMENT_TIER_TABLE[dtype]

    if dtype == "PHYSICAL_VERIFICATION_RECORD":
        complete = all([verifier, issued_at, location_observed, serial_observed])
        if not complete:
            assumptions.append(
                "PHYSICAL_VERIFICATION_RECORD lacks named verifier, date, location or observed serial; downgraded to T3."
            )
            return EvidenceTier.T3, SourceReliability.MEDIUM, assumptions
    elif dtype == "INSPECTION_REPORT":
        if not (observed_in_person and verifier and issued_at):
            assumptions.append(
                "INSPECTION_REPORT is not an in-person, named, dated inspection; downgraded to T2."
            )
            tier, reliability = EvidenceTier.T2, SourceReliability.HIGH
    elif dtype in {"FAT", "SAT", "ROUTINE_TEST", "COMMISSIONING"}:
        if signed is not True:
            assumptions.append(f"{dtype} is not signed; downgraded to T3.")
            tier, reliability = EvidenceTier.T3, SourceReliability.MEDIUM
    elif dtype == "MAINTENANCE_RECORD":
        if signed is not True:
            assumptions.append("MAINTENANCE_RECORD is not signed; downgraded to T3.")
            tier, reliability = EvidenceTier.T3, SourceReliability.MEDIUM
    elif dtype == "AUTHORIZATION_OR_CONSENT":
        if not (signed is True and (issued is True or issued_at)):
            assumptions.append(
                "AUTHORIZATION_OR_CONSENT is unsigned or unissued; must be stored as DRAFT_DOCUMENT/T3."
            )
            tier, reliability = EvidenceTier.T3, SourceReliability.LOW

    return tier, reliability, assumptions


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def canonical_location(location: dict[str, Any] | None) -> dict[str, Any]:
    return {k: v for k, v in sorted((location or {}).items()) if v is not None}


@dataclass
class Document:
    document_id: str
    doc_type: str
    content: str
    version: str = "1"
    data_origin: DataOrigin = DataOrigin.SYNTHETIC
    issuer: str | None = None
    issued_at: str | None = None
    signed: bool | None = None
    issued: bool | None = None
    observed_in_person: bool | None = None
    verifier: str | None = None
    location_observed: str | None = None
    serial_observed: str | None = None
    regions: dict[str, dict[str, Any]] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    stored_hash: str | None = None

    @property
    def effective_type(self) -> str:
        return canonical_document_type(self.doc_type)

    @property
    def hash(self) -> str:
        if not self.content and self.stored_hash:
            return self.stored_hash
        return content_hash(self.content)


def evidence_id_for(document_id: str, version: str, location: dict[str, Any]) -> str:
    payload = json.dumps(
        {"document_id": document_id, "version": version, "location": canonical_location(location)},
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12].upper()
    return f"EV-{digest}"


def build_evidence(
    document: Document,
    location: dict[str, Any],
    *,
    supports: list[dict[str, str]] | None = None,
    epistemic_status: EpistemicStatus = EpistemicStatus.EXTRACTED,
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED,
    supersedes_evidence_id: str | None = None,
) -> dict[str, Any]:
    tier, reliability, _assumptions = resolve_document_tier(
        document.doc_type,
        signed=document.signed,
        issued=document.issued,
        observed_in_person=document.observed_in_person,
        verifier=document.verifier,
        issued_at=document.issued_at,
        location_observed=document.location_observed,
        serial_observed=document.serial_observed,
    )
    loc = canonical_location(location)
    passage = _passage_for(document, loc)
    return {
        "evidence_id": evidence_id_for(document.document_id, document.version, loc),
        "source_document_id": document.document_id,
        "document_version": document.version,
        "source_timestamp": document.issued_at,
        "ingested_at": utc_now_iso(),
        "location": loc,
        "extracted_passage": passage[:1500] if passage else None,
        "content_hash": document.hash,
        "evidence_tier": tier.value,
        "epistemic_status": epistemic_status.value,
        "verification_status": verification_status.value,
        "source_reliability": reliability.value,
        "issuer": document.issuer,
        "verifier": ({"name": document.verifier} if document.verifier else None),
        "supports": supports or [],
        "supersedes_evidence_id": supersedes_evidence_id,
        "data_origin": document.data_origin.value,
    }


def _passage_for(document: Document, location: dict[str, Any]) -> str:
    content = document.content or ""
    if "char_start" in location or "char_end" in location:
        start = int(location.get("char_start") or 0)
        end = int(location.get("char_end") or len(content))
        return content[start:end]
    # A named region may carry an explicit character range.
    region_key = location.get("region") or location.get("field") or location.get("clause")
    if region_key and region_key in document.regions:
        region = document.regions[region_key]
        if "char_start" in region or "char_end" in region:
            return content[int(region.get("char_start", 0)) : int(region.get("char_end", len(content)))]
        if "text" in region:
            return str(region["text"])
    if region_key:
        for line in content.splitlines():
            if str(region_key).lower() in line.lower():
                return line
    return content[:1500]
