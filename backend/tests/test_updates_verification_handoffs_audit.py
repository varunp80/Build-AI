"""Tests for propose_update, verification.py, create_handoff, audit boundary, and fixtures."""

from __future__ import annotations

import pytest

from app.ingestion.fixtures import load_synthetic_fixtures
from app.models.enums import ErrorCode
from app.store.errors import BuildCycleError
from app.store.services import BuildCycleStore


def test_propose_update_disposition_rules_and_rollback():
    store = BuildCycleStore(":memory:")
    try:
        load_synthetic_fixtures(store.conn)

        # Grab T1 evidence (DOC-S1-VERIF) and T3 evidence (DOC-S1-AR)
        t1_ev = store.search_passages(["DOC-S1-VERIF"], "yard store 2")["passages"][0]["evidence_id"]
        t3_ev = store.search_passages(["DOC-S1-AR"], "EQ-SB-MVSG-0001")["passages"][0]["evidence_id"]

        # 1. Higher-tier (T1) over UNVERIFIED (T3) -> REPLACED_LOWER_TIER + old value in alternates
        res1 = store.propose_update([
            {
                "update_id": "UPD-S1-001",
                "proposed_by_task_id": "task-orch-01",
                "entity_type": "Equipment",
                "entity_id": "EQ-SB-MVSG-0001",
                "field": "recorded_location",
                "proposed_value": "Site B yard store 2",
                "epistemic_status": "OBSERVED",
                "evidence_ids": [t1_ev],
                "existing_value": "Site B electrical warehouse",
                "existing_verification_status": "UNVERIFIED",
                "justification": "T1 physical verification observed unit in yard store 2",
            }
        ], caller="orchestrator")
        assert res1["results"][0]["disposition"] == "REPLACED_LOWER_TIER"
        eq_after = store.get_record("Equipment", "EQ-SB-MVSG-0001")["record"]
        assert eq_after["recorded_location"]["value"] == "Site B yard store 2"
        assert eq_after["recorded_location"]["alternates"][0]["value"] == "Site B electrical warehouse"

        # 2. Stale proposal (existing_value still claims old warehouse) -> REJECTED STALE_BASE
        res_stale = store.propose_update([
            {
                "update_id": "UPD-S1-STALE",
                "proposed_by_task_id": "task-orch-02",
                "entity_type": "Equipment",
                "entity_id": "EQ-SB-MVSG-0001",
                "field": "recorded_location",
                "proposed_value": "Some other place",
                "epistemic_status": "EXTRACTED",
                "evidence_ids": [t3_ev],
                "existing_value": "Site B electrical warehouse",
                "justification": "Attempt update using stale base value",
            }
        ], caller="orchestrator")
        assert res_stale["results"][0]["disposition"] == "REJECTED"
        assert res_stale["results"][0]["reason"] == "STALE_BASE"

        # 3. Empty field -> ACCEPTED_UNVERIFIED
        res_empty = store.propose_update([
            {
                "update_id": "UPD-S1-EMPTY",
                "proposed_by_task_id": "task-orch-03",
                "entity_type": "Equipment",
                "entity_id": "EQ-SB-MVSG-0002",
                "field": "tag_number",
                "proposed_value": "MV-SWG-B02",
                "epistemic_status": "EXTRACTED",
                "evidence_ids": [t3_ev],
                "justification": "Populate empty tag_number from asset register",
            }
        ], caller="orchestrator")
        assert res_empty["results"][0]["disposition"] == "ACCEPTED_UNVERIFIED"
        eq2 = store.get_record("Equipment", "EQ-SB-MVSG-0002")["record"]
        assert eq2["tag_number"]["value"] == "MV-SWG-B02"
        assert eq2["tag_number"]["verification_status"] == "UNVERIFIED"

        # 4. Target field VERIFIED (serial_number on EQ-SB-MVSG-0001) -> CONFLICT_RECORDED + handoff
        res_conflict = store.propose_update([
            {
                "update_id": "UPD-S1-CONF",
                "proposed_by_task_id": "task-orch-04",
                "entity_type": "Equipment",
                "entity_id": "EQ-SB-MVSG-0001",
                "field": "serial_number",
                "proposed_value": "SN-WRONG-999",
                "epistemic_status": "EXTRACTED",
                "evidence_ids": [t3_ev],
                "justification": "Conflicting serial reported in secondary export",
            }
        ], caller="orchestrator")
        r_conf = res_conflict["results"][0]
        assert r_conf["disposition"] == "CONFLICT_RECORDED"
        assert r_conf["conflict_handoff_id"].startswith("HO-")
        eq1_conf = store.get_record("Equipment", "EQ-SB-MVSG-0001")["record"]
        # Verified primary value MUST NOT be overwritten
        assert eq1_conf["serial_number"]["value"] == "SN-SB-MVSG-0001"
        assert eq1_conf["serial_number"]["verification_status"] == "VERIFIED"
        assert any(a["verification_status"] == "CONFLICTING" for a in eq1_conf["serial_number"]["alternates"])

        # 5. Agent caller cannot invoke propose_update
        with pytest.raises(BuildCycleError) as exc_ag:
            store.propose_update([
                {
                    "update_id": "UPD-S1-AG",
                    "proposed_by_task_id": "task-ag",
                    "entity_type": "Equipment",
                    "entity_id": "EQ-SB-MVSG-0002",
                    "field": "tag_number",
                    "proposed_value": "BAD",
                    "epistemic_status": "EXTRACTED",
                    "evidence_ids": [t3_ev],
                    "justification": "Agent attempting direct write",
                }
            ], caller="agent:discover_assets")
        assert exc_ag.value.error_code == ErrorCode.VALIDATION_ERROR

        # 6. Transaction rollback if second update in batch fails validation
        ver_before = store.get_record("Equipment", "EQ-SB-MVSG-0002")["record_version"]
        with pytest.raises(BuildCycleError):
            store.propose_update([
                {
                    "update_id": "UPD-BATCH-1",
                    "proposed_by_task_id": "task-batch",
                    "entity_type": "Equipment",
                    "entity_id": "EQ-SB-MVSG-0002",
                    "field": "recorded_location",
                    "proposed_value": "Should roll back",
                    "epistemic_status": "OBSERVED",
                    "evidence_ids": [t1_ev],
                    "justification": "First valid item in failing batch",
                },
                {
                    "update_id": "UPD-BATCH-2",
                    "proposed_by_task_id": "task-batch",
                    "entity_type": "Equipment",
                    "entity_id": "EQ-SB-MVSG-0002",
                    "field": "recorded_location",
                    "proposed_value": "Invalid short just",
                    "epistemic_status": "EXTRACTED",
                    "evidence_ids": [t3_ev],
                    "justification": "short",  # < 10 chars -> VALIDATION_ERROR
                },
            ], caller="orchestrator")
        ver_after = store.get_record("Equipment", "EQ-SB-MVSG-0002")["record_version"]
        assert ver_after == ver_before
    finally:
        store.close()


def test_verification_restrictions_and_audit_trail():
    store = BuildCycleStore(":memory:")
    try:
        load_synthetic_fixtures(store.conn)
        t2_ev = store.search_passages(["DOC-S1-FAT"], "40 kA")["passages"][0]["evidence_id"]
        t1_ev = store.search_passages(["DOC-S1-VERIF"], "yard store 2")["passages"][0]["evidence_id"]

        # Agent cannot verify
        with pytest.raises(BuildCycleError):
            store.record_verification(
                entity_type="Equipment",
                entity_id="EQ-SB-MVSG-0001",
                field="recorded_location",
                verified_value="Site B yard store 2",
                actor={"kind": "AGENT", "name": "discover_assets"},
                basis_evidence_ids=[t1_ev],
                caller="agent:discover_assets",
            )

        # T1_RECORD actor rejected if only T2 evidence provided
        with pytest.raises(BuildCycleError):
            store.record_verification(
                entity_type="Equipment",
                entity_id="EQ-SB-MVSG-0001",
                field="recorded_location",
                verified_value="Site B yard store 2",
                actor={"kind": "T1_RECORD", "name": "Eng B"},
                basis_evidence_ids=[t2_ev],
            )

        # Valid HUMAN verification succeeds and leaves audit trail
        ver_out = store.record_verification(
            entity_type="Equipment",
            entity_id="EQ-SB-MVSG-0001",
            field="recorded_location",
            verified_value="Site B yard store 2",
            actor={"kind": "HUMAN", "name": "Priya Nair", "role": "SITE_ENGINEER"},
            basis_evidence_ids=[t1_ev],
            note="Confirmed on site inspection",
        )
        ve_id = ver_out["verification_event"]["verification_event_id"]
        assert store.get_verification_event(ve_id) is not None
        eq_rec = store.get_record("Equipment", "EQ-SB-MVSG-0001")
        assert eq_rec["record"]["recorded_location"]["verification_status"] == "VERIFIED"
        assert eq_rec["record"]["recorded_location"]["verification_event_id"] == ve_id
        assert store.validate_schema("Equipment", eq_rec["record"], check_store_refs=True)["valid"] is True
    finally:
        store.close()


def test_handoff_deduplication_and_audit_no_agent_to_agent():
    store = BuildCycleStore(":memory:")
    try:
        load_synthetic_fixtures(store.conn)

        h1 = store.create_handoff(
            created_by="orchestrator",
            reason_code="MISSING_TRANSFER_AUTHORIZATION",
            required_role="OWNER_REPRESENTATIVE",
            blocking_gate="G4_AUTHORIZATION",
            equipment_ids=["EQ-SE-GEN-0003"],
            question="Will the owner consent in writing to reassign EQ-SE-GEN-0003 to PRJ-SITE-D?",
            caller="orchestrator",
        )
        assert h1["deduplicated_of"] is None

        h2 = store.create_handoff(
            created_by="orchestrator",
            reason_code="MISSING_TRANSFER_AUTHORIZATION",
            required_role="OWNER_REPRESENTATIVE",
            blocking_gate="G4_AUTHORIZATION",
            equipment_ids=["EQ-SE-GEN-0003"],
            question="Duplicate handoff request should deduplicate",
            caller="orchestrator",
        )
        assert h2["handoff_id"] == h1["handoff_id"]
        assert h2["deduplicated_of"] == h1["handoff_id"]

        # Agent calling specialist tool or orchestrator-only tool blocked by audit boundary
        from app.audit import record_tool_call
        with pytest.raises(BuildCycleError):
            record_tool_call(
                store.conn,
                caller="agent:discover_assets",
                tool="assess_interoperability",
                args={},
                status="OK",
            )
        # SQL invariant must return True (zero agent-to-agent rows)
        assert store.verify_no_agent_to_agent_calls() is True

        # Idempotent fixture loading check
        summary = load_synthetic_fixtures(store.conn)
        assert summary["counts"]["documents"] == 42
        assert summary["counts"]["Project"] == 0  # already seeded
    finally:
        store.close()
