"""Tests for CSV/JSON/MD ingestion, H2 tier assignment, evidence registration, and validate_evidence."""

from __future__ import annotations

import pytest

from app.evidence.tiers import classify_document_tier
from app.models.enums import ErrorCode, EvidenceTier, SourceReliability
from app.store.errors import BuildCycleError
from app.store.services import BuildCycleStore


def test_h2_complete_document_tier_table_and_downgrades():
    # T1 Physical verification with all required fields
    t1 = classify_document_tier(
        "PHYSICAL_VERIFICATION_RECORD",
        verifier={"name": "Eng A"},
        issued_at="2026-11-24",
        location="Yard 2",
        observed_serial="SN-001",
    )
    assert t1.tier == EvidenceTier.T1 and t1.reliability == SourceReliability.HIGH

    # Missing serial -> downgraded to T3
    t1_down = classify_document_tier(
        "PHYSICAL_VERIFICATION_RECORD",
        verifier={"name": "Eng A"},
        issued_at="2026-11-24",
        location="Yard 2",
        observed_serial=None,
    )
    assert t1_down.tier == EvidenceTier.T3 and t1_down.downgraded

    # INSPECTION_REPORT in person vs not in person
    insp_t1 = classify_document_tier(
        "INSPECTION_REPORT", observed_in_person=True, verifier={"name": "Insp"}, issued_at="2026-11-25"
    )
    assert insp_t1.tier == EvidenceTier.T1
    insp_t2 = classify_document_tier(
        "INSPECTION_REPORT", observed_in_person=False, verifier={"name": "Insp"}, issued_at="2026-11-25"
    )
    assert insp_t2.tier == EvidenceTier.T2 and insp_t2.downgraded

    # Unsigned FAT -> T3
    fat_signed = classify_document_tier("FAT", signed=True)
    fat_unsigned = classify_document_tier("FAT", signed=False)
    assert fat_signed.tier == EvidenceTier.T2
    assert fat_unsigned.tier == EvidenceTier.T3 and fat_unsigned.downgraded

    # AUTHORIZATION_OR_CONSENT unsigned -> stored as DRAFT_DOCUMENT T3/LOW
    consent_ok = classify_document_tier("AUTHORIZATION_OR_CONSENT", signed=True, issued_at="2026-11-30")
    consent_draft = classify_document_tier("AUTHORIZATION_OR_CONSENT", signed=False, issued_at="2026-11-30")
    assert consent_ok.tier == EvidenceTier.T2
    assert consent_draft.effective_doc_type == "DRAFT_DOCUMENT"
    assert consent_draft.tier == EvidenceTier.T3
    assert consent_draft.reliability == SourceReliability.LOW

    # DRAFT_DOCUMENT & EMAIL -> T3 LOW (Patch P7)
    assert classify_document_tier("DRAFT_DOCUMENT").tier == EvidenceTier.T3
    assert classify_document_tier("EMAIL").tier == EvidenceTier.T3

    # USER_STATEMENT -> T4 LOW
    assert classify_document_tier("USER_STATEMENT").tier == EvidenceTier.T4

    # Unknown doc type -> conservative T4 LOW with assumption note
    unk = classify_document_tier("WEIRD_CUSTOM_DOC")
    assert unk.tier == EvidenceTier.T4 and unk.reliability == SourceReliability.LOW and unk.assumption_note is not None


def test_csv_json_markdown_ingestion_idempotency_and_versioning():
    store = BuildCycleStore(":memory:")
    try:
        # CSV
        csv_res = store.ingest_document(
            document_id="DOC-CSV-001",
            doc_type="ASSET_REGISTER_EXPORT",
            content="serial,voltage\nSN-1,11 kV\nSN-2,33 kV\n",
            file_format="csv",
            data_origin="SYNTHETIC",
        )
        assert csv_res["tier"] == "T3"
        assert csv_res["passage_count"] == 2

        # Idempotent re-ingestion with identical content
        csv_again = store.ingest_document(
            document_id="DOC-CSV-001",
            doc_type="ASSET_REGISTER_EXPORT",
            content="serial,voltage\nSN-1,11 kV\nSN-2,33 kV\n",
            file_format="csv",
            data_origin="SYNTHETIC",
        )
        assert csv_again["idempotent_hit"] is True

        # Same version, different content -> CONFLICT
        with pytest.raises(BuildCycleError) as exc:
            store.ingest_document(
                document_id="DOC-CSV-001",
                doc_type="ASSET_REGISTER_EXPORT",
                content="serial,voltage\nSN-1,99 kV\n",
                file_format="csv",
                data_origin="SYNTHETIC",
            )
        assert exc.value.error_code == ErrorCode.CONFLICT

        # Version 2 succeeds and preserves v1 in document_versions
        v2_res = store.ingest_document(
            document_id="DOC-CSV-001",
            doc_type="ASSET_REGISTER_EXPORT",
            document_version="2",
            content="serial,voltage\nSN-1,11 kV\nSN-3,11 kV\n",
            file_format="csv",
            data_origin="SYNTHETIC",
        )
        assert v2_res["document_version"] == "2"
        vers = store.conn.execute(
            "SELECT document_version FROM document_versions WHERE document_id = ? ORDER BY document_version",
            ("DOC-CSV-001",),
        ).fetchall()
        assert [r["document_version"] for r in vers] == ["1", "2"]

        # JSON & Markdown
        json_res = store.ingest_document(
            document_id="DOC-JSON-001",
            doc_type="PHYSICAL_VERIFICATION_RECORD",
            content='{"rated_voltage_kv": 11, "serial": "SN-1"}',
            file_format="json",
            verifier={"name": "Eng B"},
            issued_at="2026-11-24",
            location="Yard 2",
            observed_serial="SN-1",
            data_origin="SYNTHETIC",
        )
        assert json_res["tier"] == "T1"

        md_res = store.ingest_document(
            document_id="DOC-MD-001",
            doc_type="CONTRACT",
            content="# Agreement\n\n## Clause 14.3\nOwner consent required.\n",
            file_format="md",
            data_origin="SYNTHETIC",
        )
        assert md_res["tier"] == "T2"
        assert md_res["passage_count"] >= 2
    finally:
        store.close()


def test_evidence_registration_idempotency_security_and_validation():
    store = BuildCycleStore(":memory:")
    try:
        store.ingest_document(
            document_id="DOC-TEST-FAT",
            doc_type="FAT",
            signed=True,
            content="# FAT\n\n## Ratings\nVoltage 11 kV, Busbar 3,150 A, Protocol IEC 61850.\n",
            file_format="md",
            data_origin="SYNTHETIC",
        )

        # Agent-supplied passage text or tier must be rejected
        with pytest.raises(BuildCycleError) as exc1:
            store.register_evidence(
                document_id="DOC-TEST-FAT",
                location={"clause": "Ratings", "char_start": 7, "char_end": 69},
                supplied_passage_text="Fabricated 999 kV",
            )
        assert exc1.value.error_code == ErrorCode.VALIDATION_ERROR

        with pytest.raises(BuildCycleError) as exc2:
            store.register_evidence(
                document_id="DOC-TEST-FAT",
                location={"clause": "Ratings", "char_start": 7, "char_end": 69},
                supplied_tier="T1",
            )
        assert exc2.value.error_code == ErrorCode.VALIDATION_ERROR

        # Unknown document rejected
        with pytest.raises(BuildCycleError) as exc3:
            store.register_evidence(document_id="DOC-MISSING", location={"page": 1})
        assert exc3.value.error_code == ErrorCode.UNKNOWN_ENTITY

        # Register via search_passages -> idempotent evidence ID
        sp1 = store.search_passages(["DOC-TEST-FAT"], "3150", caller="agent:assess_interoperability")
        assert len(sp1["passages"]) >= 1
        ev1 = sp1["passages"][0]
        assert ev1["evidence_tier"] == "T2"
        assert "3,150 A" in ev1["extracted_passage"]

        # Repeated read_document_region returns exact same Evidence ID
        reg_again = store.read_document_region("DOC-TEST-FAT", ev1["location"])
        assert reg_again["evidence"]["evidence_id"] == ev1["evidence_id"]

        # validate_evidence: unit conversion (11000 V == 11 kV), 3150 A, missing value, missing ID
        val_res = store.validate_evidence([
            {"evidence_id": ev1["evidence_id"], "attribute": "voltage", "claimed_value": 11000, "unit": "V"},
            {"evidence_id": ev1["evidence_id"], "attribute": "current", "claimed_value": 3150, "unit": "A"},
            {"evidence_id": ev1["evidence_id"], "attribute": "wrong", "claimed_value": 9999, "unit": "A"},
            {"evidence_id": ev1["evidence_id"], "attribute": "semantic", "claimed_value": "compliant with IEEE"},
            {"evidence_id": "EV-NONEXISTENT"},
        ])
        r0, r1, r2, r3, r4 = val_res["results"]
        assert r0["resolves"] is True and r0["hash_ok"] is True and r0["value_check"] == "FOUND_IN_PASSAGE"
        assert r1["value_check"] == "FOUND_IN_PASSAGE"
        assert r2["value_check"] == "NOT_FOUND"
        assert r3["value_check"] == "NEEDS_REVIEW"
        assert r4["resolves"] is False
    finally:
        store.close()
