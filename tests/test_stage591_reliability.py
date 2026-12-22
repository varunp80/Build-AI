"""Regression tests for Stage 5.9.1 reliability fixes."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from buildcycle.api.main import app
from buildcycle.orchestrator.dispatcher_invoker import create_dispatcher_invoker
from buildcycle.orchestrator.orchestrator import Orchestrator
from tests.test_e2e_transformer_integration import _seed_transformer_db


def test_analyse_procurement_complete_in_workspace_workflow(tmp_path, monkeypatch):
    """Scenario A in workspace mode must seed SUP-TXNEW-SYN and avoid sp_nested races."""
    db_path = tmp_path / "ws_proc.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        res = client.post("/api/v1/workflows/run", json={})
        assert res.status_code == 200
        body = res.json()
        rec = body["recommendation"]
        by_id = {c["agent_id"]: c for c in rec["agent_contributions"]}

        assert by_id["analyse_procurement"]["status"] == "COMPLETE"
        assert by_id["analyse_procurement"]["errors_count"] == 0
        # Equipment-only PRJ-TX-RECV has no workspace materials/surplus, so these stay honestly PARTIAL with 0 errors.
        assert by_id["waste_intelligence"]["status"] == "PARTIAL"
        assert by_id["waste_intelligence"]["errors_count"] == 0
        assert by_id["construction_memory"]["status"] == "PARTIAL"
        assert by_id["construction_memory"]["errors_count"] == 0


def test_construction_memory_receives_workspace_materials(tmp_path, monkeypatch):
    """Workspace projects must pass workspace_materials into construction_memory."""
    from buildcycle.orchestrator.orchestrator import OrchestratorState

    db_path = tmp_path / "ws_memory.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        boot = client.get("/api/v1/workspace/bootstrap")
        assert boot.status_code == 200

    invoker = create_dispatcher_invoker(str(db_path))
    try:
        orch = Orchestrator(invoker)
        state = OrchestratorState(
            request_id="test-mem-beta",
            intake={"receiving_project_id": "prj-beta", "evidence_scope": []},
        )
        req = orch._build_construction_memory_request(state)
        assert len(req["constraints"]["projects"]) == 1
        assert len(req["constraints"]["projects"][0]["materials"]) > 0

        res = orch.invoke("construction_memory", req)
        assert res["status"] == "COMPLETE"
        assert res["errors"] == []
        assert len(res["payload"]["reuse_opportunities"]) >= 1
    finally:
        invoker.close()


def test_parallel_sqlite_concurrency_stress_scenario_g(tmp_path):
    """Repeated parallel Scenario G runs must never fail with sp_nested or missing option."""
    for idx in range(5):
        db_path = tmp_path / f"sc_g_{idx}.db"
        _seed_transformer_db(db_path, budget_limit_usd=10000.0)
        invoker = create_dispatcher_invoker(str(db_path))
        try:
            orch = Orchestrator(invoker)
            rec = orch.run({
                "request_text": "Scenario G stress test (SYNTHETIC)",
                "receiving_project_id": "PRJ-TX-RECV",
                "requirement_id": "REQ-TX-RECV-01",
                "equipment_class": "TRANSFORMER",
                "evidence_scope": [
                    "DOC-TX-REQ", "DOC-TX-AR", "DOC-TX-PO", "DOC-TX-VERIF",
                    "DOC-TX-REL", "DOC-TX-FAT", "DOC-TX-SLD", "DOC-TX-ENGSIGN",
                    "DOC-TX-INSP", "DOC-TX-MAINT", "DOC-TX-TEST", "DOC-TX-STOR",
                    "DOC-TX-OWN", "DOC-TX-CONTRACT", "DOC-TX-CONSENT",
                    "DOC-TX-FREIGHT", "DOC-TX-SVC", "DOC-TX-Q1",
                ],
                "policy_overrides": {"human_approval_impact_threshold": {"cost": 250000, "currency": "USD", "schedule_weeks": 4}},
                "idempotency_key": f"stress-g-{idx}",
                "required_on_site_date": "2027-06-01",
                "decision_by_date": "2026-12-20",
                "as_of_date": "2026-12-06",
            }).model_dump(mode="json")
            opt = next(o for o in rec["option_assessments"] if o["option_id"] == "OPT-EQ-TX-2500-01-TRANSFER")
            assert opt["tier"] == "ELIMINATED"
            assert all(c["errors_count"] == 0 for c in rec["agent_contributions"])
        finally:
            invoker.close()
