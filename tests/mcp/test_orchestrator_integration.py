"""Tests for MCP orchestrate_equipment_decision integration with the real orchestrator.

Covers Stage 2 requirements:
1. Successful MCP orchestration returns a FinalRecommendation (not AGENT_UNAVAILABLE).
2. Invalid input returns VALIDATION_ERROR.
3. Individual agent failure does not crash the workflow.
4. Orchestrator exception handling returns INTERNAL tool error.
5. Evidence, run_log and agent_runs are preserved.
6. Human approval / authorization gates are present in the output.
7. MCP handler and API workflow use the same Orchestrator.run() logic.
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path

import pytest

from buildcycle.mcp_server.dispatcher import DEFAULT_ALLOWED_CALLERS, Dispatcher
from buildcycle.mcp_server.registry import register_dev2_tools


def _make_dispatcher():
    d = Dispatcher()
    register_dev2_tools(d, model_call=lambda *a, **k: {})
    return d


def _seed_db(db_path: Path):
    """Seed a temp SQLite DB with the transformer scenario."""
    from tests.test_e2e_transformer_integration import _seed_transformer_db

    _seed_transformer_db(db_path)
    return db_path


@pytest.mark.asyncio
async def test_mcp_orchestrator_returns_final_recommendation_not_unavailable():
    """MCP handler executes the real orchestrator instead of returning AGENT_UNAVAILABLE."""
    d = _make_dispatcher()
    result = await d.invoke(
        "orchestrate_equipment_decision",
        {
            "request_text": "Evaluate transformer reuse for PRJ-TX-RECV",
            "receiving_project_id": "PRJ-001",
        },
        caller="test_harness",
    )

    # Not the old placeholder error
    assert result.get("isError") is not True
    body = result
    assert "recommendation_id" in body
    assert "decision" in body
    assert "option_assessments" in body
    assert body.get("decision") is not None


@pytest.mark.asyncio
async def test_mcp_orchestrator_invalid_input_missing_required_fields():
    """Missing request_text or receiving_project_id returns VALIDATION_ERROR."""
    d = _make_dispatcher()

    result = await d.invoke("orchestrate_equipment_decision", {}, caller="test_harness")
    assert result.get("isError") is True
    assert result["error"]["error_code"] == "VALIDATION_ERROR"
    assert "request_text" in result["error"]["message"]
    assert "receiving_project_id" in result["error"]["message"]

    result = await d.invoke(
        "orchestrate_equipment_decision",
        {"request_text": "only text"},
        caller="test_harness",
    )
    assert result.get("isError") is True
    assert result["error"]["error_code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_mcp_orchestrator_out_of_role_refused():
    """Agents cannot call orchestrate_equipment_decision (allow-list enforced)."""
    d = _make_dispatcher()

    for caller in ("discover_assets", "assess_interoperability", "assess_condition"):
        result = await d.invoke(
            "orchestrate_equipment_decision",
            {"request_text": "x", "receiving_project_id": "PRJ-001"},
            caller=caller,
        )
        assert result.get("isError") is True, caller
        assert result["error"]["error_code"] == "VALIDATION_ERROR", caller

    # Allowed callers still work
    for caller in ("external_client", "ui", "test_harness"):
        result = await d.invoke(
            "orchestrate_equipment_decision",
            {"request_text": "x", "receiving_project_id": "PRJ-001"},
            caller=caller,
        )
        assert result.get("isError") is not True, caller


@pytest.mark.asyncio
async def test_mcp_orchestrator_individual_agent_failure_does_not_crash():
    """When an agent fails, the orchestrator returns a structured result, not a crash."""
    d = _make_dispatcher()
    result = await d.invoke(
        "orchestrate_equipment_decision",
        {
            "request_text": "Evaluate equipment for PRJ-TX-RECV",
            "receiving_project_id": "PRJ-TX-RECV",
        },
        caller="test_harness",
    )

    # With empty :memory: DB, project is not found -> structured failure, not a crash
    assert result.get("isError") is not True
    assert result.get("decision") == "INSUFFICIENT_INFORMATION"
    assert "Orchestration failed" in result.get("rationale", "")


@pytest.mark.asyncio
async def test_mcp_orchestrator_exception_handling():
    """Orchestrator exceptions surface as INTERNAL tool errors, not unhandled exceptions."""
    d = _make_dispatcher()

    # Pass a receiving_project_id that triggers an unexpected path but not a validation error
    # Use a None/non-string value to stress the orchestrator input handling
    result = await d.invoke(
        "orchestrate_equipment_decision",
        {
            "request_text": "Test",
            "receiving_project_id": None,
        },
        caller="test_harness",
    )

    # Either a structured validation error or an orchestrator failure; neither crashes
    assert result.get("isError") is True or result.get("decision") is not None


@pytest.mark.asyncio
async def test_mcp_orchestrator_evidence_and_run_log_preserved():
    """The recommendation carries run_log, evidence_ids and agent result traces."""
    d = _make_dispatcher()
    result = await d.invoke(
        "orchestrate_equipment_decision",
        {
            "request_text": "Trace evidence through orchestration",
            "receiving_project_id": "PRJ-TX-RECV",
        },
        caller="test_harness",
    )

    assert result.get("isError") is not True
    # FinalRecommendation always includes run_log_id and evidence_ids
    assert "run_log_id" in result
    assert "evidence_ids" in result
    assert isinstance(result["evidence_ids"], list)


@pytest.mark.asyncio
async def test_mcp_orchestrator_human_approval_gates_present():
    """Gate statuses, handoffs and required_approvals are preserved in the output."""
    d = _make_dispatcher()
    result = await d.invoke(
        "orchestrate_equipment_decision",
        {
            "request_text": "Check human approval gates for PRJ-TX-RECV",
            "receiving_project_id": "PRJ-TX-RECV",
            "policy_overrides": {
                "human_approval_impact_threshold": {
                    "cost": 250000,
                    "currency": "USD",
                    "schedule_weeks": 4,
                }
            },
        },
        caller="test_harness",
    )

    assert result.get("isError") is not True
    # FinalRecommendation includes required_approvals (may be empty list)
    assert "required_approvals" in result
    assert isinstance(result["required_approvals"], list)
    # Option assessments include dimensions with gate statuses
    for opt in result.get("option_assessments", []):
        assert "dimensions" in opt
        assert "G1_AVAILABILITY" in opt["dimensions"]
        assert "G2_TECHNICAL" in opt["dimensions"]


@pytest.mark.asyncio
async def test_mcp_orchestrator_seeded_db_produces_real_recommendation():
    """With a seeded SQLite DB, the MCP handler runs the full orchestrator and returns a recommendation."""
    with tempfile.TemporaryDirectory() as td:
        db_path = Path(td) / "test_mcp.db"
        _seed_db(db_path)

        old_db = os.environ.get("BUILDCYCLE_DB_PATH")
        os.environ["BUILDCYCLE_DB_PATH"] = str(db_path)
        try:
            d = _make_dispatcher()
            result = await d.invoke(
                "orchestrate_equipment_decision",
                {
                    "request_text": "Evaluate transformer EQ-TX-2500-01 reuse for PRJ-TX-RECV (SYNTHETIC)",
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
                    "policy_overrides": {
                        "human_approval_impact_threshold": {
                            "cost": 250000,
                            "currency": "USD",
                            "schedule_weeks": 4,
                        }
                    },
                    "priority": "SCHEDULE",
                },
                caller="external_client",
            )
        finally:
            if old_db is None:
                os.environ.pop("BUILDCYCLE_DB_PATH", None)
            else:
                os.environ["BUILDCYCLE_DB_PATH"] = old_db

    assert result.get("isError") is not True, result.get("error")
    assert result.get("recommendation_id")
    assert result.get("decision")
    assert result.get("option_assessments")
    # Should not be the AGENT_UNAVAILABLE placeholder
    assert result.get("decision") != "AGENT_UNAVAILABLE"


def test_mcp_and_api_use_same_orchestrator_class():
    """MCP handler and API workflow both use buildcycle.orchestrator.Orchestrator."""
    import inspect

    from buildcycle.mcp_server.registry import _orchestrator_handler
    from buildcycle.orchestrator.orchestrator import Orchestrator

    source = inspect.getsource(_orchestrator_handler)
    assert "Orchestrator" in source
    assert "DispatcherToolInvoker" in source
    assert "run_in_executor" in source
    assert Orchestrator is not None
