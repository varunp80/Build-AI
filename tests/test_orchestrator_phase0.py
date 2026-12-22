"""Regression tests for Phase 0 project intake resolution.

Covers the canonical entity Project lookup first, the read-only
workspace_projects fallback (mapped project prj-beta), missing-project
behavior, and downstream compatibility with existing intake fields.
"""
from __future__ import annotations

import pytest

from buildcycle.api.workspace_service import ensure_workspace_seeded
from buildcycle.orchestrator.dispatcher_invoker import create_dispatcher_invoker
from buildcycle.orchestrator.orchestrator import Orchestrator, OrchestratorState


@pytest.fixture
def orchestrator(tmp_path):
    invoker = create_dispatcher_invoker(str(tmp_path / "phase0.db"))
    ensure_workspace_seeded(invoker.raw_store.conn, invoker.raw_store)
    orch = Orchestrator(invoker)
    yield orch
    invoker.close()


def _state(request_text: str = "Evaluate leftover cement reuse", **overrides) -> OrchestratorState:
    intake = {
        "request_text": request_text,
        "receiving_project_id": "prj-beta",
        "idempotency_key": "req-phase0-test",
        "priority": "SCHEDULE",
        "as_of_date": "2026-12-22",
    }
    intake.update(overrides)
    return OrchestratorState(request_id=intake["idempotency_key"], intake=intake)


def test_phase_intake_accepts_workspace_project(orchestrator):
    state = _state()
    original_intake = dict(state.intake)

    orchestrator._phase_intake(state)

    assert state.intake["project"] == {
        "id": "prj-beta",
        "name": "Project Beta",
        "materials": [],
    }
    for key, value in original_intake.items():
        assert state.intake[key] == value


def test_phase_intake_entity_project_unchanged(orchestrator):
    state = _state(receiving_project_id="PRJ-TX-RECV")

    orchestrator._phase_intake(state)

    project = state.intake["project"]
    assert isinstance(project, dict)
    assert "record_version" in project
    assert project["project_id"] == "PRJ-TX-RECV"
    assert project["name"] == "Receiving Substation Project (SYNTHETIC)"


def test_phase_intake_prefers_entity_lookup_over_workspace_project(orchestrator):
    conn = orchestrator._get_workspace_conn()
    conn.execute(
        "INSERT INTO workspace_projects (id, code, name, location, last_updated, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("PRJ-TX-RECV", "BC-9999", "Workspace Shadow", "Synthetic Location", "2026-12-22", "2026-12-22"),
    )
    conn.commit()

    state = _state(receiving_project_id="PRJ-TX-RECV")
    orchestrator._phase_intake(state)

    project = state.intake["project"]
    assert "record_version" in project
    assert project["project_id"] == "PRJ-TX-RECV"
    assert project["name"] != "Workspace Shadow"


def test_phase_intake_missing_project_preserves_value_error(orchestrator):
    state = _state(receiving_project_id="prj-does-not-exist")

    with pytest.raises(ValueError, match="Project prj-does-not-exist not found"):
        orchestrator._phase_intake(state)


def test_phase_intake_required_fields_preserved(orchestrator):
    state = OrchestratorState(request_id="req-missing", intake={"receiving_project_id": "prj-beta"})
    with pytest.raises(ValueError, match="Missing required field: request_text"):
        orchestrator._phase_intake(state)

    state.intake = {"request_text": "Evaluate"}
    with pytest.raises(ValueError, match="Missing required field: receiving_project_id"):
        orchestrator._phase_intake(state)


def test_phase_intake_is_read_only(orchestrator):
    conn = orchestrator._get_workspace_conn()
    before = {
        "tool_calls": conn.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0],
        "agent_runs": conn.execute("SELECT COUNT(*) FROM agent_runs").fetchone()[0],
        "computations": conn.execute("SELECT COUNT(*) FROM computations").fetchone()[0],
    }

    orchestrator._phase_intake(_state())

    after = {
        "tool_calls": conn.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0],
        "agent_runs": conn.execute("SELECT COUNT(*) FROM agent_runs").fetchone()[0],
        "computations": conn.execute("SELECT COUNT(*) FROM computations").fetchone()[0],
    }
    assert after == before


def test_phase_intake_with_mock_invoker_without_workspace_conn():
    class _EntityOnlyInvoker:
        def __call__(self, tool_name, arguments):
            if tool_name == "get_record" and arguments.get("entity_id") == "PRJ-001":
                return {"record_version": 1, "record": {"entity_id": "PRJ-001", "name": "Entity Only"}}
            return {"error_code": "UNKNOWN_ENTITY", "message": "not found", "retryable": False}

    orch = Orchestrator(_EntityOnlyInvoker())

    state = _state(receiving_project_id="PRJ-001")
    orch._phase_intake(state)
    assert state.intake["project"]["entity_id"] == "PRJ-001"

    with pytest.raises(ValueError, match="Project prj-beta not found"):
        orch._phase_intake(_state())


def test_run_with_workspace_project_continues_past_intake(orchestrator):
    captured = {}
    original_decide = orchestrator._phase_decide

    def capture_phases(state):
        captured["phases"] = [entry["phase"] for entry in state.run_log]
        return original_decide(state)

    orchestrator._phase_decide = capture_phases
    recommendation = orchestrator.run({
        "request_text": "Evaluate leftover cement reuse",
        "receiving_project_id": "prj-beta",
        "idempotency_key": "req-workspace-intake",
    })

    phases = captured["phases"]
    assert "INTAKE" in phases
    assert "REQUIREMENT" in phases
    assert "DISCOVERY" in phases
    assert "DECIDE" in phases
    assert "Orchestration failed" not in recommendation.rationale
    assert recommendation.request_id == "req-workspace-intake"
    assert recommendation.decision.value == "INSUFFICIENT_INFORMATION"
    assert recommendation.option_assessments == []
    assert recommendation.no_action_authorised is True


def test_run_missing_project_still_returns_failure_recommendation(orchestrator):
    recommendation = orchestrator.run({
        "request_text": "Evaluate leftover cement reuse",
        "receiving_project_id": "prj-does-not-exist",
        "idempotency_key": "req-missing-intake",
    })

    assert recommendation.decision == "INSUFFICIENT_INFORMATION"
    assert "Orchestration failed: Project prj-does-not-exist not found" in recommendation.rationale
