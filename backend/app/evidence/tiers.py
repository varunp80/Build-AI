"""Evidence tier and source reliability classification (Part 7 H2 + Patch P7).

Only the store calls this module. Agents and LLMs can never set or upgrade tiers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.models.enums import DocumentType, EvidenceTier, SourceReliability, Specificity


@dataclass(frozen=True)
class TierClassification:
    effective_doc_type: str
    tier: EvidenceTier
    reliability: SourceReliability
    specificity: Specificity | None
    downgraded: bool
    downgrade_reason: str | None = None
    assumption_note: str | None = None


_BASE_H2_MAP: dict[str, tuple[EvidenceTier, SourceReliability, Specificity | None]] = {
    DocumentType.PHYSICAL_VERIFICATION_RECORD.value: (EvidenceTier.T1, SourceReliability.HIGH, Specificity.UNIT_LEVEL),
    DocumentType.INSPECTION_REPORT.value: (EvidenceTier.T1, SourceReliability.HIGH, Specificity.UNIT_LEVEL),
    DocumentType.FAT.value: (EvidenceTier.T2, SourceReliability.HIGH, Specificity.UNIT_LEVEL),
    DocumentType.SAT.value: (EvidenceTier.T2, SourceReliability.HIGH, Specificity.UNIT_LEVEL),
    DocumentType.ROUTINE_TEST.value: (EvidenceTier.T2, SourceReliability.HIGH, Specificity.UNIT_LEVEL),
    DocumentType.COMMISSIONING.value: (EvidenceTier.T2, SourceReliability.HIGH, Specificity.UNIT_LEVEL),
    DocumentType.MAINTENANCE_RECORD.value: (EvidenceTier.T2, SourceReliability.MEDIUM, Specificity.UNIT_LEVEL),
    DocumentType.STORAGE_LOG.value: (EvidenceTier.T2, SourceReliability.MEDIUM, Specificity.UNIT_LEVEL),
    DocumentType.DESIGN_SPECIFICATION.value: (EvidenceTier.T2, SourceReliability.HIGH, None),
    DocumentType.AS_BUILT_SLD.value: (EvidenceTier.T2, SourceReliability.HIGH, Specificity.UNIT_LEVEL),
    DocumentType.UNIT_DATASHEET.value: (EvidenceTier.T2, SourceReliability.HIGH, Specificity.UNIT_LEVEL),
    DocumentType.NAMEPLATE_RECORD.value: (EvidenceTier.T2, SourceReliability.HIGH, Specificity.UNIT_LEVEL),
    DocumentType.MANUFACTURER_DATASHEET.value: (EvidenceTier.T2, SourceReliability.HIGH, Specificity.MODEL_LEVEL),
    DocumentType.CONTRACT.value: (EvidenceTier.T2, SourceReliability.HIGH, None),
    DocumentType.OWNERSHIP_RECORD.value: (EvidenceTier.T2, SourceReliability.HIGH, None),
    DocumentType.WARRANTY_TERMS.value: (EvidenceTier.T2, SourceReliability.HIGH, None),
    DocumentType.HANDOVER_CERTIFICATE.value: (EvidenceTier.T2, SourceReliability.HIGH, Specificity.UNIT_LEVEL),
    DocumentType.CUSTODIAN_LETTER.value: (EvidenceTier.T2, SourceReliability.HIGH, None),
    DocumentType.AUTHORIZATION_OR_CONSENT.value: (EvidenceTier.T2, SourceReliability.HIGH, None),
    DocumentType.QUOTATION.value: (EvidenceTier.T2, SourceReliability.MEDIUM, None),
    DocumentType.CARRIER_QUOTATION.value: (EvidenceTier.T2, SourceReliability.MEDIUM, None),
    DocumentType.SERVICE_ESTIMATE.value: (EvidenceTier.T2, SourceReliability.MEDIUM, None),
    DocumentType.ASSET_REGISTER_EXPORT.value: (EvidenceTier.T3, SourceReliability.MEDIUM, None),
    DocumentType.INVENTORY.value: (EvidenceTier.T3, SourceReliability.MEDIUM, None),
    DocumentType.WAREHOUSE_LIST.value: (EvidenceTier.T3, SourceReliability.MEDIUM, None),
    DocumentType.SURPLUS_LIST.value: (EvidenceTier.T3, SourceReliability.MEDIUM, None),
    DocumentType.PURCHASE_ORDER.value: (EvidenceTier.T3, SourceReliability.MEDIUM, None),
    DocumentType.DELIVERY_NOTE.value: (EvidenceTier.T3, SourceReliability.MEDIUM, None),
    DocumentType.DRAFT_DOCUMENT.value: (EvidenceTier.T3, SourceReliability.LOW, None),
    DocumentType.EMAIL.value: (EvidenceTier.T3, SourceReliability.LOW, None),
    DocumentType.MEETING_NOTE.value: (EvidenceTier.T3, SourceReliability.LOW, None),
    DocumentType.USER_STATEMENT.value: (EvidenceTier.T4, SourceReliability.LOW, None),
    DocumentType.DERIVED_OR_ESTIMATED.value: (EvidenceTier.T4, SourceReliability.LOW, None),
}


def classify_document_tier(
    doc_type: str,
    *,
    signed: bool | None = None,
    observed_in_person: bool | None = None,
    verifier: dict[str, Any] | str | None = None,
    issued_at: str | None = None,
    location: str | None = None,
    observed_serial: str | None = None,
) -> TierClassification:
    """Assign EvidenceTier and SourceReliability deterministically from document metadata (Part 7 H2)."""
    normalized = (doc_type or "").strip().upper()

    if normalized not in _BASE_H2_MAP:
        return TierClassification(
            effective_doc_type=normalized or "UNKNOWN",
            tier=EvidenceTier.T4,
            reliability=SourceReliability.LOW,
            specificity=None,
            downgraded=True,
            downgrade_reason="UNKNOWN_DOC_TYPE_CONSERVATIVE_T4",
            assumption_note=f"Document type '{doc_type}' is not in H2 table; conservatively classified as T4/LOW pending steward confirmation.",
        )

    base_tier, base_rel, specificity = _BASE_H2_MAP[normalized]
    has_verifier = bool(
        verifier.get("name") if isinstance(verifier, dict) else (isinstance(verifier, str) and verifier.strip())
    )
    has_date = bool(issued_at and str(issued_at).strip())

    # H2 Rule 1: PHYSICAL_VERIFICATION_RECORD requires named verifier, date, location, observed serial; else T3
    if normalized == DocumentType.PHYSICAL_VERIFICATION_RECORD.value:
        has_loc = bool(location and str(location).strip())
        has_serial = bool(observed_serial and str(observed_serial).strip())
        if not (has_verifier and has_date and has_loc and has_serial):
            missing = [
                name
                for name, ok in (
                    ("verifier", has_verifier),
                    ("issued_at", has_date),
                    ("location", has_loc),
                    ("observed_serial", has_serial),
                )
                if not ok
            ]
            return TierClassification(
                effective_doc_type=normalized,
                tier=EvidenceTier.T3,
                reliability=SourceReliability.LOW,
                specificity=specificity,
                downgraded=True,
                downgrade_reason=f"PHYSICAL_VERIFICATION_INCOMPLETE_MISSING_{'_'.join(missing).upper()}",
            )
        return TierClassification(normalized, base_tier, base_rel, specificity, False)

    # H2 Rule 2: INSPECTION_REPORT requires observed_in_person=True, named inspector and date; else T2 (or T3 if unsigned)
    if normalized == DocumentType.INSPECTION_REPORT.value:
        if observed_in_person is True and has_verifier and has_date:
            return TierClassification(normalized, EvidenceTier.T1, SourceReliability.HIGH, specificity, False)
        if signed is False:
            return TierClassification(
                effective_doc_type=normalized,
                tier=EvidenceTier.T3,
                reliability=SourceReliability.LOW,
                specificity=specificity,
                downgraded=True,
                downgrade_reason="INSPECTION_REPORT_UNSIGNED_DOWNGRADED_TO_T3",
            )
        return TierClassification(
            effective_doc_type=normalized,
            tier=EvidenceTier.T2,
            reliability=SourceReliability.HIGH,
            specificity=specificity,
            downgraded=True,
            downgrade_reason="INSPECTION_REPORT_NOT_IN_PERSON_OR_MISSING_META_DOWNGRADED_TO_T2",
        )

    # H2 Rule 3: FAT, SAT, ROUTINE_TEST, COMMISSIONING unsigned -> T3
    if normalized in (
        DocumentType.FAT.value,
        DocumentType.SAT.value,
        DocumentType.ROUTINE_TEST.value,
        DocumentType.COMMISSIONING.value,
    ):
        if signed is False:
            return TierClassification(
                effective_doc_type=normalized,
                tier=EvidenceTier.T3,
                reliability=SourceReliability.LOW,
                specificity=specificity,
                downgraded=True,
                downgrade_reason="UNSIGNED_TEST_REPORT_DOWNGRADED_TO_T3",
            )
        return TierClassification(normalized, base_tier, base_rel, specificity, False)

    # H2 Rule 4: MAINTENANCE_RECORD unsigned -> T3
    if normalized == DocumentType.MAINTENANCE_RECORD.value:
        if signed is False:
            return TierClassification(
                effective_doc_type=normalized,
                tier=EvidenceTier.T3,
                reliability=SourceReliability.LOW,
                specificity=specificity,
                downgraded=True,
                downgrade_reason="UNSIGNED_MAINTENANCE_RECORD_DOWNGRADED_TO_T3",
            )
        return TierClassification(normalized, base_tier, base_rel, specificity, False)

    # H2 Rule 5: AUTHORIZATION_OR_CONSENT must be signed and issued; otherwise stored as DRAFT_DOCUMENT (T3, LOW)
    if normalized == DocumentType.AUTHORIZATION_OR_CONSENT.value:
        if not (signed is True and has_date):
            return TierClassification(
                effective_doc_type=DocumentType.DRAFT_DOCUMENT.value,
                tier=EvidenceTier.T3,
                reliability=SourceReliability.LOW,
                specificity=None,
                downgraded=True,
                downgrade_reason="UNSIGNED_OR_UNISSUED_CONSENT_STORED_AS_DRAFT_DOCUMENT",
            )
        return TierClassification(normalized, base_tier, base_rel, specificity, False)

    return TierClassification(normalized, base_tier, base_rel, specificity, False)
