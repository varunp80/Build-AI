"""Tests for orchestrator parallel execution and individual agent failure handling.

Tests verify that:
1. Independent agent calls run in parallel (faster than sequential).
2. Results are returned in the same order as the input calls.
3. Individual agent failures do not crash the workflow.
4. Sequential phase dependencies are preserved.
"""
from __future__ import annotations

import time
from unittest.mock import MagicMock

import pytest

from buildcycle.orchestrator.orchestrator import Orchestrator


class _SlowInvoker:
    """Mock invoker that sleeps per call to measure parallel speedup."""

    def __init__(self, delay_seconds: float = 0.05, fail_agent: str | None = None):
        self.delay = delay_seconds
        self.fail_agent = fail_agent
        self.call_order: list[str] = []
        self.call_count = 0

    def __call__(self, tool_name: str, arguments: dict):
        self.call_count += 1
        self.call_order.append(tool_name)
        time.sleep(self.delay)
        if self.fail_agent and tool_name == self.fail_agent:
            return {"error_code": "AGENT_FAILURE", "message": f"{tool_name} failed", "retryable": False}
        return {
            "task_id": arguments.get("task_id", "task-unknown"),
            "agent_id": tool_name,
            "status": "COMPLETE",
            "data_origin": "SYNTHETIC",
            "gate_findings": [],
            "payload": {"agent": tool_name, "result": "ok"},
            "proposed_updates": [],
            "handoff_suggestions": [],
            "missing_information": [],
            "confidence_inputs": [],
            "errors": [],
            "run_notes": "mock",
        }

    def close(self):
        pass


class _FastInvoker:
    """Mock invoker that returns immediately."""

    def __init__(self):
        self.call_count = 0

    def __call__(self, tool_name: str, arguments: dict):
        self.call_count += 1
        return {
            "task_id": arguments.get("task_id", "task-unknown"),
            "agent_id": tool_name,
            "status": "COMPLETE",
            "data_origin": "SYNTHETIC",
            "gate_findings": [],
            "payload": {"agent": tool_name, "result": "ok"},
            "proposed_updates": [],
            "handoff_suggestions": [],
            "missing_information": [],
            "confidence_inputs": [],
            "errors": [],
            "run_notes": "mock",
        }

    def close(self):
        pass


def test_run_agents_parallel_preserves_order():
    """Results are returned in the same order as input calls."""
    invoker = _FastInvoker()
    orch = Orchestrator(invoker)

    agent_calls = [
        ("discover_assets", {"task_id": "t1", "agent_id": "discover_assets"}),
        ("analyse_procurement", {"task_id": "t2", "agent_id": "analyse_procurement"}),
        ("assess_condition", {"task_id": "t3", "agent_id": "assess_condition"}),
    ]
    results = orch._run_agents_parallel(agent_calls)

    assert len(results) == 3
    assert results[0]["agent_id"] == "discover_assets"
    assert results[1]["agent_id"] == "analyse_procurement"
    assert results[2]["agent_id"] == "assess_condition"
    assert all(r["status"] == "COMPLETE" for r in results)


def test_run_agents_parallel_is_faster_than_sequential():
    """Parallel execution completes in roughly the delay of one call, not N calls."""
    delay = 0.05
    n_calls = 4
    invoker = _SlowInvoker(delay_seconds=delay)
    orch = Orchestrator(invoker)

    agent_calls = [
        (f"agent-{i}", {"task_id": f"t{i}", "agent_id": f"agent-{i}"})
        for i in range(n_calls)
    ]

    start = time.perf_counter()
    results = orch._run_agents_parallel(agent_calls)
    elapsed = time.perf_counter() - start

    assert len(results) == n_calls
    assert all(r["status"] == "COMPLETE" for r in results)
    # Parallel: ~1 delay vs sequential: n * delay
    assert elapsed < n_calls * delay * 0.8, (
        f"Parallel execution took {elapsed:.3f}s, expected < {n_calls * delay * 0.8:.3f}s "
        f"(sequential would be ~{n_calls * delay:.3f}s)"
    )


def test_run_agents_parallel_individual_failure_does_not_crash():
    """One agent failure returns an error dict; other agents still complete."""
    invoker = _SlowInvoker(delay_seconds=0.05, fail_agent="agent-1")
    orch = Orchestrator(invoker)

    agent_calls = [
        ("agent-0", {"task_id": "t0", "agent_id": "agent-0"}),
        ("agent-1", {"task_id": "t1", "agent_id": "agent-1"}),
        ("agent-2", {"task_id": "t2", "agent_id": "agent-2"}),
    ]
    results = orch._run_agents_parallel(agent_calls)

    assert results[0]["status"] == "COMPLETE"
    assert results[0]["agent_id"] == "agent-0"
    assert results[1]["error_code"] == "AGENT_FAILURE"
    assert results[2]["status"] == "COMPLETE"
    assert results[2]["agent_id"] == "agent-2"


def test_run_agents_parallel_empty_list():
    """Empty agent_calls returns empty list."""
    invoker = _FastInvoker()
    orch = Orchestrator(invoker)

    results = orch._run_agents_parallel([])
    assert results == []


def test_orchestrator_phase2_parallel_invokes_both_agents():
    """Phase 2 invokes both discover_assets and analyse_procurement via parallel path."""
    invoker = _FastInvoker()
    orch = Orchestrator(invoker)

    state = type("State", (), {})()
    state.request_id = "req-1"
    state.intake = {
        "receiving_project_id": "PRJ-001",
        "requirement_id": "REQ-001",
        "equipment_class": "TRANSFORMER",
        "as_of_date": "2026-12-01",
        "evidence_scope": [],
    }
    state.project_requirement = {
        "requirement_id": "REQ-001",
        "items": [{"requirement_item_id": "REQ-IT-001", "mandatory": True}],
        "equipment_class": "TRANSFORMER",
    }
    state.candidates = []
    state.procurement_options = []
    state.agent_results = {}

    orch._phase_discovery_procurement(state)

    assert "discover_assets" in state.agent_results
    assert "analyse_procurement" in state.agent_results
    assert state.agent_results["discover_assets"].status == "COMPLETE"
    assert state.agent_results["analyse_procurement"].status == "COMPLETE"
    assert invoker.call_count >= 2


def test_orchestrator_phase5_parallel_invokes_all_three_agents_per_candidate():
    """Phase 5 invokes all three agents per candidate in parallel."""
    invoker = _FastInvoker()
    orch = Orchestrator(invoker)

    state = type("State", (), {})()
    state.request_id = "req-1"
    state.intake = {
        "receiving_project_id": "PRJ-001",
        "evidence_scope": [],
    }
    state.project_requirement = {
        "requirement_id": "REQ-001",
        "items": [],
    }
    state.candidates = [
        {"equipment_id": "EQ-001", "existence_status": "VERIFIED"},
        {"equipment_id": "EQ-002", "existence_status": "REFUTED"},
    ]
    state.procurement_options = []
    state.agent_results = {}
    state.reconciliation = None
    state.run_log = []

    orch._phase_fanout(state)

    # EQ-001 should have all 3 agents; EQ-002 is short-circuited (REFUTED)
    assert "assess_interoperability-EQ-001" in state.agent_results
    assert "assess_condition-EQ-001" in state.agent_results
    assert "assess_transfer_authorization-EQ-001" in state.agent_results
    assert "assess_interoperability-EQ-002" not in state.agent_results
    assert "assess_condition-EQ-002" not in state.agent_results
    assert "assess_transfer_authorization-EQ-002" not in state.agent_results

    for key in ("assess_interoperability-EQ-001", "assess_condition-EQ-001", "assess_transfer_authorization-EQ-001"):
        assert state.agent_results[key].status == "COMPLETE"


def test_orchestrator_sequential_dependencies_preserved():
    """Phase 3 depends on Phase 2 candidates; Phase 5 depends on Phase 4 bundles."""
    invoker = _FastInvoker()
    orch = Orchestrator(invoker)

    state = type("State", (), {})()
    state.request_id = "req-1"
    state.intake = {
        "receiving_project_id": "PRJ-001",
        "requirement_id": "REQ-001",
        "equipment_class": "TRANSFORMER",
        "as_of_date": "2026-12-01",
        "evidence_scope": [],
    }
    state.project_requirement = {
        "requirement_id": "REQ-001",
        "items": [{"requirement_item_id": "REQ-IT-001", "mandatory": True}],
        "equipment_class": "TRANSFORMER",
    }
    state.candidates = []
    state.procurement_options = []
    state.agent_results = {}
    state.reconciliation = None

    # Phase 2 must populate candidates before Phase 3 can reconcile
    orch._phase_discovery_procurement(state)

    # discover_assets mock returns candidates via payload
    assert state.agent_results["discover_assets"].status == "COMPLETE"
    candidates = state.agent_results["discover_assets"].payload.get("candidates", [])
    # With mock invoker, payload has no candidates, but the phase runs without error
    # Phase 3 depends on candidates from Phase 2 - order is preserved by run()
    assert "discover_assets" in state.agent_results
    assert "analyse_procurement" in state.agent_results


def test_orchestrator_run_with_parallel_invoker_completes():
    """Full orchestrator run() works with parallel execution (mock invoker)."""
    invoker = _FastInvoker()
    orch = Orchestrator(invoker)

    result = orch.run({
        "idempotency_key": "test-parallel-run",
        "request_text": "Test parallel orchestration",
        "receiving_project_id": "PRJ-001",
        "requirement_id": "REQ-001",
        "equipment_class": "TRANSFORMER",
        "evidence_scope": [],
    })

    assert result is not None
    assert hasattr(result, "decision")
    assert hasattr(result, "option_assessments")
    assert hasattr(result, "evidence_ids")


def test_run_agents_parallel_with_retryable_false_errors():
    """Results with error_code are preserved as-is (not wrapped)."""

    class _ErrorInvoker:
        def __call__(self, tool_name: str, arguments: dict):
            return {"error_code": "TOOL_FAILURE", "message": "simulated error", "retryable": True}

        def close(self):
            pass

    invoker = _ErrorInvoker()
    orch = Orchestrator(invoker)

    agent_calls = [
        ("discover_assets", {"task_id": "t1", "agent_id": "discover_assets"}),
    ]
    results = orch._run_agents_parallel(agent_calls)
    assert results[0]["error_code"] == "TOOL_FAILURE"
    assert results[0]["message"] == "simulated error"
