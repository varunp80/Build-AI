"""Regression tests for missing ProjectRequirement, missing equipment_class, and empty option_assessments."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import buildcycle.api.main as main_mod
from buildcycle.agents.prevalidate import prevalidate_discover_assets
from buildcycle.api.main import app
from buildcycle.contracts.models import AgentRequest
from buildcycle.models import (
    Band,
    CostImplications,
    DataOrigin,
    Decision,
    DecisionConfidence,
    FinalRecommendation,
    GateId,
    ScheduleImplications,
    WeakestDimension,
)


SHARED_SECRET = "test-shared-secret-value"


def _minimal_recommendation(**overrides) -> dict:
    payload = {
        "recommendation_id": "REC-TEST-001",
        "request_id": "req-test-001",
        "generated_at": "2026-12-22T12:00:00Z",
        "decision": Decision.INSUFFICIENT_INFORMATION,
        "proposed_action": None,
        "recommended_option_id": None,
        "rationale": "No options available.",
        "option_assessments": [],
        "ranked_option_ids": [],
        "weakest_dimension": WeakestDimension(
            option_id="", gate_id=GateId.G1_AVAILABILITY, band=Band.NOT_COMPUTED, score=None
        ),
        "decision_confidence": DecisionConfidence(
            score=None, band=Band.NOT_COMPUTED, bounded_by="NO_OPTIONS"
        ),
        "cost_implications": CostImplications(summary="N/A", computation_ids=[], input_status_breakdown={}),
        "schedule_implications": ScheduleImplications(summary="N/A", computation_ids=[], input_status_breakdown={}),
        "data_origins_present": [DataOrigin.SYNTHETIC],
        "synthetic_data_notice": "Synthetic test data.",
        "run_log_id": "req-test-001",
        "no_action_authorised": True,
    }
    payload.update(overrides)
    return payload


def test_final_recommendation_rejects_empty_options_for_non_insufficient_decisions():
    """Safety gate: empty option_assessments is rejected for any decision other than INSUFFICIENT_INFORMATION."""
    with pytest.raises(ValidationError):
        FinalRecommendation(**_minimal_recommendation(decision=Decision.PROCURE_NEW))

    with pytest.raises(ValidationError):
        FinalRecommendation(
            **_minimal_recommendation(
                decision=Decision.INSUFFICIENT_INFORMATION,
                recommended_option_id="OPT-FAKE",
            )
        )


def test_prevalidate_discover_assets_allows_none_equipment_class_but_rejects_invalid_inputs():
    base = {
        "task_id": "11111111-1111-1111-1111-111111111111",
        "correlation_id": "22222222-2222-2222-2222-222222222222",
        "idempotency_key": "idem-disc-1",
        "agent_id": "discover_assets",
        "option_type": "NONE",
        "project_ids": ["prj-beta"],
        "requirement_refs": [{"requirement_id": "REQ-prj-beta-DRAFT", "mandatory_item_ids": []}],
        "constraints": {"physical_verification_max_age_days": 30, "demand_filter": {"equipment_class": None}},
        "data_origin": "SYNTHETIC",
        "deadline_ms": 5000,
    }
    assert prevalidate_discover_assets(AgentRequest(**base)) == []

    # Existing validation for genuinely invalid inputs remains enforced
    bad_age = dict(base)
    bad_age["constraints"] = {"demand_filter": {"equipment_class": "TRANSFORMER"}}
    errs = prevalidate_discover_assets(AgentRequest(**bad_age))
    assert any(e["path"] == "constraints.physical_verification_max_age_days" for e in errs)


def test_orchestrator_missing_requirement_and_equipment_class_preserves_specialist_outputs(tmp_path, monkeypatch):
    """prj-beta with no ProjectRequirement, no equipment_class, no candidates, and no quotes preserves all 8-agent outputs."""
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(tmp_path / "missing_req.db"))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app):
        rec = main_mod.orchestrator.run(
            {
                "request_text": "Evaluate Project Beta cement and steel context",
                "receiving_project_id": "prj-beta",
                "requirement_id": None,
                "equipment_class": None,
                "idempotency_key": "req-missing-req-test",
            }
        )

    assert rec.decision == Decision.INSUFFICIENT_INFORMATION
    assert rec.no_action_authorised is True
    assert rec.proposed_action is None
    assert rec.recommended_option_id is None
    assert rec.option_assessments == []
    assert rec.decision_confidence.bounded_by != "ORCHESTRATION_FAILED"
    assert rec.agent_contributions is not None
    # Phase 2 runs the 5 project-level/discovery/procurement agents; fanout agents (2-4) do not run with 0 options
    assert len(rec.agent_contributions) == 5

    by_id = {c["agent_id"]: c for c in rec.agent_contributions}
    assert by_id["discover_assets"]["status"] == "PARTIAL"
    assert by_id["waste_intelligence"]["status"] == "COMPLETE"
    assert by_id["project_risk"]["status"] == "COMPLETE"
    assert by_id["construction_memory"]["status"] == "COMPLETE"
    assert rec.waste_intelligence_summary is not None
    assert rec.project_risk_summary is not None
    assert rec.construction_memory_summary is not None
    assert isinstance(rec.evidence_ids, list)
    assert any("equipment_class" in risk for risk in rec.outstanding_risks)


def test_jira_recommendation_mapped_to_prj_beta_without_requirement_preserves_agents(tmp_path, monkeypatch):
    """Live-shape Jira KAN -> prj-beta call preserves specialist outputs and enforces safety gates."""
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(tmp_path / "jira_beta.db"))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")
    monkeypatch.setenv("BACKEND_SHARED_SECRET", SHARED_SECRET)
    headers = {"Authorization": f"Bearer {SHARED_SECRET}"}

    with TestClient(app) as client:
        create_resp = client.post(
            "/api/v1/jira/mappings",
            json={
                "jiraSite": "https://patidarvarun465.atlassian.net",
                "jiraProjectId": "10000",
                "jiraProjectKey": "KAN",
                "nexusProjectId": "prj-beta",
            },
            headers=headers,
        )
        assert create_resp.status_code == 201

        resp = client.post(
            "/api/v1/jira/recommendation",
            json={
                "jiraSite": "https://patidarvarun465.atlassian.net",
                "jiraProject": {"id": "10000", "key": "KAN", "name": "My Kanban Space"},
                "issues": [
                    {
                        "id": "10001",
                        "key": "KAN-1",
                        "summary": "[SYNTHETIC] Project Beta Cement Requirement — 500 bags OPC 53",
                        "issueType": "Task",
                        "status": "To Do",
                        "priority": "Medium",
                        "updated": "2026-12-22T16:43:00.326+0530",
                    },
                    {
                        "id": "10002",
                        "key": "KAN-2",
                        "summary": "[SYNTHETIC] Project Alpha Surplus Cement — 40 bags READY_FOR_REUSE",
                        "issueType": "Task",
                        "status": "To Do",
                        "priority": "Medium",
                        "updated": "2026-12-22T16:43:12.291+0530",
                    },
                ],
            },
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        rec = resp.json()["recommendation"]
        assert rec["decision"] == "INSUFFICIENT_INFORMATION"
        assert rec["no_action_authorised"] is True
        assert rec["option_assessments"] == []
        assert rec["decision_confidence"]["bounded_by"] != "ORCHESTRATION_FAILED"
        assert len(rec["agent_contributions"]) == 5
        by_id = {c["agent_id"]: c for c in rec["agent_contributions"]}
        assert by_id["discover_assets"]["status"] == "PARTIAL"
        assert by_id["waste_intelligence"]["status"] == "COMPLETE"
        assert by_id["project_risk"]["status"] == "COMPLETE"
        assert by_id["construction_memory"]["status"] == "COMPLETE"
        assert rec["waste_intelligence_summary"] is not None
        assert rec["project_risk_summary"] is not None
        assert rec["construction_memory_summary"] is not None
        assert isinstance(rec["evidence_ids"], list)
