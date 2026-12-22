"""Regression tests for Stage 5.9.3 ProjectId compatibility (PRJ-* and workspace prj-*)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError

from backend.app.models.enums import ProjectId as BackendProjectId
from backend.app.store.ids import validate_id_format
from buildcycle.api.main import app
from buildcycle.models.primitives import ProjectId as SrcProjectId


_SRC_ADAPTER = TypeAdapter(SrcProjectId)
_BACKEND_ADAPTER = TypeAdapter(BackendProjectId)


@pytest.mark.parametrize("pid", ["PRJ-TX-RECV", "PRJ-SITE-A", "PRJ-001", "prj-beta", "prj-alpha", "prj-a1b2c3d4"])
def test_valid_project_ids_accepted(pid: str):
    assert _SRC_ADAPTER.validate_python(pid) == pid
    assert _BACKEND_ADAPTER.validate_python(pid) == pid
    assert validate_id_format("Project", pid) is True


@pytest.mark.parametrize("pid", ["", "bad-id", "PRJ-12", "prj-12", "prj-Beta", "PRJ-beta", "prj_beta", "PROJECT-1"])
def test_invalid_project_ids_rejected(pid: str):
    with pytest.raises(ValidationError):
        _SRC_ADAPTER.validate_python(pid)
    with pytest.raises(ValidationError):
        _BACKEND_ADAPTER.validate_python(pid)
    assert validate_id_format("Project", pid) is False


def test_prj_beta_completes_full_eight_agent_pipeline_and_enforces_safety_gates(tmp_path, monkeypatch):
    """prj-beta must produce a full FinalRecommendation without OptionAssessment ValidationError."""
    db_path = tmp_path / "stage593_beta.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        res = client.post(
            "/api/v1/workflows/run",
            json={
                "requestText": "Project Beta (prj-beta) full 8-agent evaluation",
                "receivingProjectId": "prj-beta",
                "requirementId": "REQ-TX-RECV-01",
                "equipmentClass": "TRANSFORMER",
            },
        )
        assert res.status_code == 200
        body = res.json()
        rec = body["recommendation"]
        ws = body["workspaceRecommendation"]

        # No OptionAssessment ValidationError / ORCHESTRATION_FAILED
        assert rec["decision_confidence"]["bounded_by"] != "ORCHESTRATION_FAILED"
        assert len(rec["agent_contributions"]) == 8
        by_id = {c["agent_id"]: c for c in rec["agent_contributions"]}
        assert by_id["waste_intelligence"]["status"] == "COMPLETE"
        assert by_id["construction_memory"]["status"] == "COMPLETE"
        assert by_id["project_risk"]["status"] == "COMPLETE"
        assert by_id["analyse_procurement"]["status"] == "COMPLETE"
        assert len(rec["evidence_ids"]) > 0
        assert len(body["resolvedEvidence"]) == len(rec["evidence_ids"])
        assert rec["waste_intelligence_summary"] is not None
        assert rec["project_risk_summary"] is not None
        assert rec["construction_memory_summary"] is not None
        assert any(o["project_id"] == "prj-beta" for o in rec["option_assessments"])

        # Safety gate: G4_AUTHORIZATION is UNRESOLVED for prj-beta (AUTH-TX-001 targets PRJ-TX-RECV),
        # so approval MUST be blocked with HTTP 409, while review remains available.
        blocked = client.post(f"/api/v1/recommendations/{ws['id']}/decision", json={"decision": "approved"})
        assert blocked.status_code == 409

        reviewed = client.post(
            f"/api/v1/recommendations/{ws['id']}/decision",
            json={"decision": "review", "note": "Transfer authorization targets PRJ-TX-RECV"},
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["recommendation"]["status"] == "review"
