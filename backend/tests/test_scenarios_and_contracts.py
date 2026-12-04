"""Additional tests covering Scenario 1/2/3 fixtures, Agent1-5 payloads, agent_runs idempotency, and G1/G4 invariants."""

from __future__ import annotations

import uuid

import pytest

from app.ingestion.fixtures import load_synthetic_fixtures
from app.models import AgentResult
from app.models.enums import ErrorCode
from app.store.errors import BuildCycleError
from app.store.services import BuildCycleStore


def test_scenario_1_2_3_fixtures_and_store_invariants():
    store = BuildCycleStore(":memory:")
    try:
        summary = load_synthetic_fixtures(store.conn)
        assert summary["counts"]["documents"] == 42
        assert summary["counts"]["evidence"] == 160

        # Scenario 2: EQ-SC-MVSG-0007 has conflicting incomer_breaker_rating_a in SPEC-SC-0007
        spec2 = store.get_record("EquipmentSpecification", "SPEC-SC-0007")
        assert "attributes.incomer_breaker_rating_a" in spec2["verification_summary"]["conflicting_fields"]

        # Scenario 3: DOC-S3-CONSENT-DRAFT was downgraded/stored as DRAFT_DOCUMENT (T3, LOW)
        draft_doc = store.get_document("DOC-S3-CONSENT-DRAFT")
        assert draft_doc["doc_type"] == "DRAFT_DOCUMENT"
        assert draft_doc["tier"] == "T3"
        assert draft_doc["reliability"] == "LOW"

        # Scenario 3: EMAIL is T3 LOW
        email_doc = store.get_document("DOC-S3-EMAIL")
        assert email_doc["tier"] == "T3"
        assert email_doc["reliability"] == "LOW"

        # P9.11: TransferAuthorization citing DRAFT_DOCUMENT for GRANTED approval fails store-backed validation
        auth3 = store.get_record("TransferAuthorization", "AUTH-S3-0003")["record"]
        auth3["approvals"] = [{
            "party": "Synthetic Owner Ltd",
            "status": "GRANTED",
            "document_id": "DOC-S3-CONSENT-DRAFT",
            "issued_at": "2026-11-27T10:00:00Z",
        }]
        val_auth = store.validate_schema("TransferAuthorization", auth3, check_store_refs=True)
        assert val_auth["valid"] is False
        assert any(v["rule_id"] == "P9_NO_PASS_ON_T3_T4" for v in val_auth["invariant_violations"])

        # P9.2: G1 PASS on EQ-SB-MVSG-0002 (whose stored availability is REFUTED / COMMITTED_ELSEWHERE) fails
        ev_id = store.search_passages(["DOC-S1-HO2"], "Hall 2")["passages"][0]["evidence_id"]
        bad_opt = {
            "option_id": "OPT-S1-3",
            "option_type": "TRANSFER_AND_REUSE",
            "equipment_id": "EQ-SB-MVSG-0002",
            "project_id": "PRJ-SITE-A",
            "tier": "CLEARED",
            "elimination_reasons": [],
            "dimensions": {
                g: {
                    "status": "PASS",
                    "assessment_state": "COMPLETED",
                    "confidence": {
                        "gate_id": g,
                        "score": 0.90,
                        "band": "HIGH",
                        "components": {"evidence_quality": 1.0, "completeness": 1.0, "agreement": 1.0, "uncertainty": 1.0},
                        "caps_applied": [],
                        "drivers": ["test"],
                        "calibration_status": "UNCALIBRATED",
                    },
                    "evidence_ids": [ev_id],
                    "key_findings": ["test"],
                    "missing_items": [],
                }
                for g in ("G1_AVAILABILITY", "G2_TECHNICAL", "G3_CONDITION", "G4_AUTHORIZATION", "C_COMMERCIAL")
            },
        }
        val_g1 = store.validate_schema("OptionAssessment", bad_opt, check_store_refs=True)
        assert val_g1["valid"] is False
        assert any(v["rule_id"] == "P9_G1_PASS_REQUIRES_VERIFIED_RELEASE" for v in val_g1["invariant_violations"])
    finally:
        store.close()


def test_agent_runs_idempotency_and_agent_payload_models():
    store = BuildCycleStore(":memory:")
    try:
        load_synthetic_fixtures(store.conn)
        ev_id = store.search_passages(["DOC-S1-VERIF"], "yard store 2")["passages"][0]["evidence_id"]

        # Valid Agent1Result
        ag1 = AgentResult.model_validate({
            "task_id": str(uuid.uuid4()),
            "agent_id": "discover_assets",
            "status": "COMPLETE",
            "data_origin": "SYNTHETIC",
            "gate_findings": [{
                "gate_id": "G1_AVAILABILITY",
                "checked": [{"check_id": "existence", "description": "Physical verification check"}],
                "not_checked": [],
                "findings": [],
                "evidence_ids": [ev_id],
            }],
            "payload": {
                "candidates": [{
                    "equipment_id": "EQ-SB-MVSG-0001",
                    "asset_record_ids": ["AR-S1-014"],
                    "identification_status": "IDENTITY_CORROBORATED",
                    "existence_status": "VERIFIED",
                    "existence_evidence_ids": [ev_id],
                    "availability_status": "RELEASE_CONFIRMED",
                    "availability_evidence_ids": [ev_id],
                }],
                "reconciliation_report": {},
                "unmatched_leads": [],
            },
            "proposed_updates": [],
            "handoff_suggestions": [],
            "missing_information": [],
            "confidence_inputs": [],
            "errors": [],
            "run_notes": "Discovery complete",
        })
        dumped = ag1.model_dump(mode="json", exclude_unset=True)
        assert store.validate_schema("AgentResult", dumped, check_store_refs=True)["valid"] is True

        # Persist agent_run idempotently
        run1 = store.save_agent_run(
            task_id=dumped["task_id"],
            correlation_id=str(uuid.uuid4()),
            agent_id="discover_assets",
            idempotency_key="idem-test-0001",
            args_hash="hash-aaa",
            prompt_hash="prompt-111",
            model_id="test-model",
            request_obj={"agent_id": "discover_assets"},
            result_obj=dumped,
            status="COMPLETE",
        )
        run_same = store.save_agent_run(
            task_id=dumped["task_id"],
            correlation_id=str(uuid.uuid4()),
            agent_id="discover_assets",
            idempotency_key="idem-test-0001",
            args_hash="hash-aaa",
            prompt_hash="prompt-111",
            model_id="test-model",
            request_obj={"agent_id": "discover_assets"},
            result_obj=dumped,
            status="COMPLETE",
        )
        assert run_same == run1

        # Reusing idempotency key with different args_hash must fail
        with pytest.raises(BuildCycleError) as exc:
            store.save_agent_run(
                task_id=str(uuid.uuid4()),
                correlation_id=str(uuid.uuid4()),
                agent_id="discover_assets",
                idempotency_key="idem-test-0001",
                args_hash="hash-bbb",
                prompt_hash="prompt-111",
                model_id="test-model",
                request_obj={"agent_id": "discover_assets", "changed": True},
                result_obj=dumped,
                status="COMPLETE",
            )
        assert exc.value.error_code == ErrorCode.VALIDATION_ERROR
    finally:
        store.close()
