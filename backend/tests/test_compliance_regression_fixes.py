"""Targeted regression tests for Compliance Audit Fixes 1, 2, and 3."""

from __future__ import annotations

import copy

import pytest

from app.ingestion.fixtures import load_synthetic_fixtures
from app.models.enums import ErrorCode
from app.store.errors import BuildCycleError
from app.store.services import BuildCycleStore


def _base_meta() -> dict:
    return {
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": "2026-12-03T09:00:00Z",
        "updated_at": "2026-12-03T09:00:00Z",
    }


def _dim(status: str, ev_ids: list[str], gate_id: str, caps: list[str] | None = None) -> dict:
    return {
        "status": status,
        "assessment_state": "COMPLETED",
        "confidence": {
            "gate_id": gate_id,
            "score": 0.90,
            "band": "HIGH",
            "components": {"evidence_quality": 1.0, "completeness": 1.0, "agreement": 1.0, "uncertainty": 1.0},
            "caps_applied": caps if caps is not None else [],
            "drivers": ["Test"],
            "calibration_status": "UNCALIBRATED",
            "score_source": "SCORER_TOOL",
        },
        "evidence_ids": ev_ids,
        "key_findings": ["Finding"],
        "missing_items": [],
    }


def _build_option(eq_id: str | None, g1_ev: str, t2_ev: str, *, g2_ev: list[str] | None = None) -> dict:
    return {
        "option_id": "OPT-REG-1",
        "option_type": "TRANSFER_AND_REUSE",
        "equipment_id": eq_id,
        "project_id": "PRJ-SITE-A",
        "tier": "CLEARED",
        "elimination_reasons": [],
        "dimensions": {
            "G1_AVAILABILITY": _dim("PASS", [g1_ev], "G1_AVAILABILITY"),
            "G2_TECHNICAL": _dim("PASS", g2_ev if g2_ev is not None else [t2_ev], "G2_TECHNICAL"),
            "G3_CONDITION": _dim("PASS", [g1_ev], "G3_CONDITION"),
            "G4_AUTHORIZATION": _dim("PASS", [t2_ev], "G4_AUTHORIZATION"),
            "C_COMMERCIAL": _dim("PASS", [t2_ev], "C_COMMERCIAL"),
        },
    }


# ---------------- FIX 1 REGRESSION TESTS ----------------

def test_fix1_data_steward_and_agents_cannot_write_verified_directly():
    store = BuildCycleStore(":memory:")
    try:
        load_synthetic_fixtures(store.conn)
        t1_ev = store.search_passages(["DOC-S1-VERIF"], "yard store 2")["passages"][0]["evidence_id"]

        # Create a real VerificationEvent via verification.py on EQ-SB-MVSG-0001.recorded_location
        ve_out = store.record_verification(
            entity_type="Equipment",
            entity_id="EQ-SB-MVSG-0001",
            field="recorded_location",
            verified_value="Site B yard store 2",
            actor={"kind": "HUMAN", "name": "Priya Nair", "role": "SITE_ENGINEER"},
            basis_evidence_ids=[t1_ev],
        )
        ve_id = ve_out["verification_event"]["verification_event_id"]

        # 1a. data_steward cannot write a new VERIFIED Attr on a new or existing record
        with pytest.raises(BuildCycleError) as exc_ds:
            store.save_entity(
                "Equipment",
                {
                    **_base_meta(),
                    "equipment_id": "EQ-REG-0001",
                    "equipment_class": "MV_SWITCHGEAR",
                    "record_status": "ACTIVE",
                    "serial_number": {
                        "value": "SN-REG-1",
                        "epistemic_status": "OBSERVED",
                        "verification_status": "VERIFIED",
                        "evidence_ids": [t1_ev],
                        "verification_event_id": ve_id,
                    },
                },
                caller="data_steward",
            )
        assert exc_ds.value.error_code == ErrorCode.VALIDATION_ERROR

        # 1b. data_steward cannot mark OwnershipRecord.verification_status = VERIFIED directly
        own = store.get_record("OwnershipRecord", "OWN-S1-0001")["record"]
        own["verification_status"] = "VERIFIED"
        with pytest.raises(BuildCycleError) as exc_own:
            store.save_entity("OwnershipRecord", own, caller="data_steward")
        assert exc_own.value.error_code == ErrorCode.VALIDATION_ERROR

        # 1c. Agent callers cannot write VERIFIED via save_entity or record_verification
        with pytest.raises(BuildCycleError) as exc_ag1:
            store.save_entity("OwnershipRecord", own, caller="agent:assess_transfer_authorization")
        assert exc_ag1.value.error_code == ErrorCode.VALIDATION_ERROR

        with pytest.raises(BuildCycleError) as exc_ag2:
            store.record_verification(
                entity_type="Equipment",
                entity_id="EQ-SB-MVSG-0002",
                field="serial_number",
                verified_value="SN-SB-MVSG-0002",
                actor={"kind": "HUMAN", "name": "Spoof"},
                basis_evidence_ids=[t1_ev],
                caller="agent:discover_assets",
            )
        assert exc_ag2.value.error_code == ErrorCode.VALIDATION_ERROR
    finally:
        store.close()


def test_fix1_invalid_or_nonexistent_verification_event_rejected_even_for_verification_service():
    store = BuildCycleStore(":memory:")
    try:
        load_synthetic_fixtures(store.conn)
        t1_ev = store.search_passages(["DOC-S1-VERIF"], "yard store 2")["passages"][0]["evidence_id"]

        eq = store.get_record("Equipment", "EQ-SB-MVSG-0002")["record"]
        eq["serial_number"] = {
            "value": "SN-SB-MVSG-0002",
            "epistemic_status": "OBSERVED",
            "verification_status": "VERIFIED",
            "evidence_ids": [t1_ev],
            "verification_event_id": "VE-DOES-NOT-EXIST",
        }
        with pytest.raises(BuildCycleError) as exc_missing_ve:
            store.save_entity("Equipment", eq, caller="verification_service")
        assert exc_missing_ve.value.error_code == ErrorCode.VALIDATION_ERROR

        # Even if a valid VE exists on EQ-SB-MVSG-0001, it cannot be reused for EQ-SB-MVSG-0002
        ve_out = store.record_verification(
            entity_type="Equipment",
            entity_id="EQ-SB-MVSG-0001",
            field="recorded_location",
            verified_value="Site B yard store 2",
            actor={"kind": "HUMAN", "name": "Priya Nair"},
            basis_evidence_ids=[t1_ev],
        )
        eq["serial_number"]["verification_event_id"] = ve_out["verification_event"]["verification_event_id"]
        with pytest.raises(BuildCycleError) as exc_mismatch:
            store.save_entity("Equipment", eq, caller="verification_service")
        assert exc_mismatch.value.error_code == ErrorCode.VALIDATION_ERROR
    finally:
        store.close()


# ---------------- FIX 2 REGRESSION TESTS ----------------

def test_fix2_g1_pass_requires_stored_verified_and_release_confirmed_availability():
    store = BuildCycleStore(":memory:")
    try:
        load_synthetic_fixtures(store.conn)
        t1_ev = store.search_passages(["DOC-S1-VERIF"], "yard store 2")["passages"][0]["evidence_id"]
        t2_ev = store.search_passages(["DOC-S1-FAT"], "40 kA")["passages"][0]["evidence_id"]

        # 2a. Valid case: EQ-SB-MVSG-0001 has VERIFIED + RELEASE_CONFIRMED -> passes
        opt_ok = _build_option("EQ-SB-MVSG-0001", t1_ev, t2_ev)
        res_ok = store.validate_schema("OptionAssessment", opt_ok, check_store_refs=True)
        assert res_ok["valid"] is True, res_ok

        # 2b. Missing EquipmentAvailability record: create new Equipment without any EquipmentAvailability row
        store.save_entity(
            "Equipment",
            {
                **_base_meta(),
                "equipment_id": "EQ-NO-AVAIL-01",
                "equipment_class": "MV_SWITCHGEAR",
                "record_status": "ACTIVE",
            },
        )
        opt_missing_avail = _build_option("EQ-NO-AVAIL-01", t1_ev, t2_ev)
        res_missing = store.validate_schema("OptionAssessment", opt_missing_avail, check_store_refs=True)
        assert res_missing["valid"] is False
        assert any(v["rule_id"] == "P9_G1_PASS_REQUIRES_VERIFIED_RELEASE" for v in res_missing["invariant_violations"])

        # 2c. EquipmentAvailability exists, existence is VERIFIED, but availability is NOT_CONFIRMED -> rejected
        store.save_entity(
            "EquipmentAvailability",
            {
                **_base_meta(),
                "availability_id": "AVAIL-NOT-REL-01",
                "equipment_id": "EQ-NO-AVAIL-01",
                "as_of": "2026-12-03T00:00:00Z",
                "identification_status": "IDENTITY_CORROBORATED",
                "existence": {"status": "VERIFIED", "evidence_ids": [t1_ev]},
                "availability": {"status": "NOT_CONFIRMED", "evidence_ids": [t2_ev]},
            },
        )
        res_not_rel = store.validate_schema("OptionAssessment", opt_missing_avail, check_store_refs=True)
        assert res_not_rel["valid"] is False
        assert any(v["rule_id"] == "P9_G1_PASS_REQUIRES_VERIFIED_RELEASE" for v in res_not_rel["invariant_violations"])
    finally:
        store.close()


# ---------------- FIX 3 REGRESSION TESTS ----------------

def test_fix3_t3_t4_evidence_cannot_establish_pass_and_missing_evidence_rejected():
    store = BuildCycleStore(":memory:")
    try:
        load_synthetic_fixtures(store.conn)
        t1_ev = store.search_passages(["DOC-S1-VERIF"], "yard store 2")["passages"][0]["evidence_id"]
        t2_ev = store.search_passages(["DOC-S1-FAT"], "40 kA")["passages"][0]["evidence_id"]
        t3_ev = store.search_passages(["DOC-S1-AR"], "EQ-SB-MVSG-0001")["passages"][0]["evidence_id"]

        # Ingest a T4 USER_STATEMENT document and register an Evidence record for it
        store.ingest_document(
            document_id="DOC-T4-USER",
            doc_type="USER_STATEMENT",
            content="# Statement\n\n## Claim\nUnit is compliant.\n",
            file_format="md",
            data_origin="SYNTHETIC",
        )
        t4_ev = store.search_passages(["DOC-T4-USER"], "compliant")["passages"][0]["evidence_id"]

        # 3a. T3 evidence ONLY on G2 PASS, even when confidence.caps_applied is [] (omits NO_T1_T2_EVIDENCE) -> FAIL
        opt_t3 = _build_option("EQ-SB-MVSG-0001", t1_ev, t2_ev, g2_ev=[t3_ev])
        res_t3 = store.validate_schema("OptionAssessment", opt_t3, check_store_refs=True)
        assert res_t3["valid"] is False
        assert any(v["rule_id"] == "P9_NO_PASS_ON_T3_T4" for v in res_t3["invariant_violations"])

        # 3b. T4 evidence ONLY on G2 PASS, even with empty caps_applied -> FAIL
        opt_t4 = _build_option("EQ-SB-MVSG-0001", t1_ev, t2_ev, g2_ev=[t4_ev])
        res_t4 = store.validate_schema("OptionAssessment", opt_t4, check_store_refs=True)
        assert res_t4["valid"] is False
        assert any(v["rule_id"] == "P9_NO_PASS_ON_T3_T4" for v in res_t4["invariant_violations"])

        # 3c. Missing evidence reference on PASS dimension -> FAIL with P9_EVIDENCE_IDS_RESOLVE
        opt_missing_ev = _build_option("EQ-SB-MVSG-0001", t1_ev, t2_ev, g2_ev=["EV-NONEXISTENT-999"])
        res_missing_ev = store.validate_schema("OptionAssessment", opt_missing_ev, check_store_refs=True)
        assert res_missing_ev["valid"] is False
        assert any(v["rule_id"] == "P9_EVIDENCE_IDS_RESOLVE" for v in res_missing_ev["invariant_violations"])

        # 3d. Valid T1/T2 evidence alongside T3 corroborating evidence continues to PASS
        opt_mixed_valid = _build_option("EQ-SB-MVSG-0001", t1_ev, t2_ev, g2_ev=[t2_ev, t3_ev])
        res_mixed = store.validate_schema("OptionAssessment", opt_mixed_valid, check_store_refs=True)
        assert res_mixed["valid"] is True, res_mixed
    finally:
        store.close()
