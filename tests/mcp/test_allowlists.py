"""Allow-list, role, timeout and idempotency tests for the MCP dispatcher."""
from __future__ import annotations

import pytest

from buildcycle.mcp_server.dispatcher import (
    AGENT_MAY_CALL,
    DEFAULT_ALLOWED_CALLERS,
    NEVER_CALLABLE_BY_AGENTS,
    Dispatcher,
    agent_call_denials,
)
from buildcycle.mcp_server.registry import register_dev2_tools
from tests.conftest import build_env, request


def test_every_registered_tool_has_an_allow_list(env):
    for tool in env.dispatcher.list_tools():
        assert tool.name in DEFAULT_ALLOWED_CALLERS, tool.name
        assert tool.allowed_callers == DEFAULT_ALLOWED_CALLERS[tool.name]


def test_agent_may_call_matrix_is_consistent():
    assert agent_call_denials() == []
    for agent, tools in AGENT_MAY_CALL.items():
        for tool in tools:
            assert env_may_call(agent, tool)


def env_may_call(agent: str, tool: str) -> bool:
    d = Dispatcher()
    register_dev2_tools(d, model_call=lambda *a, **k: {})
    return d.may_call(agent, tool)


@pytest.mark.parametrize("agent", sorted(AGENT_MAY_CALL))
def test_agents_cannot_reach_forbidden_tools(env, agent):
    for forbidden in NEVER_CALLABLE_BY_AGENTS | {"score_confidence"}:
        assert not env.dispatcher.may_call(agent, forbidden), f"{agent} -> {forbidden}"


@pytest.mark.asyncio
async def test_out_of_role_invocation_is_refused(env):
    res = await env.invoke("discover_assets", {"task_id": "t"}, caller="assess_interoperability")
    assert res["isError"] is True
    assert res["error"]["error_code"] == "VALIDATION_ERROR"

    res = await env.invoke("propose_update", {"updates": []}, caller="analyse_procurement")
    assert res["isError"] is True

    res = await env.invoke("create_handoff", {}, caller="discover_assets")
    assert res["isError"] is True


def test_agent_timeouts_are_bounded(env):
    for name in AGENT_MAY_CALL:
        assert env.dispatcher.get(name).timeout_ms >= 90_000
    assert env.dispatcher.get("compute_cost_schedule").timeout_ms == 15_000
    assert env.dispatcher.get("reconcile_inventory").timeout_ms == 20_000
    assert env.dispatcher.get("create_handoff").timeout_ms == 5_000


@pytest.mark.asyncio
async def test_idempotent_replay_returns_stored_result():
    env = build_env()
    req = request(
        "analyse_procurement",
        option_type="PROCURE_NEW",
        quotation_ids=["QUO-001"],
        equipment_ids=[],
        project_ids=[],
    )
    first = await env.invoke("analyse_procurement", req, caller="orchestrator")
    second = await env.invoke("analyse_procurement", dict(req), caller="orchestrator")
    assert first == second


@pytest.mark.asyncio
async def test_idempotency_key_reuse_with_different_args_fails():
    env = build_env()
    req = request(
        "analyse_procurement",
        option_type="PROCURE_NEW",
        quotation_ids=["QUO-001"],
        equipment_ids=[],
        project_ids=[],
    )
    first = await env.invoke("analyse_procurement", req, caller="orchestrator")
    assert first["status"] == "COMPLETE"

    changed = dict(req)
    changed["quotation_ids"] = []
    second = await env.invoke("analyse_procurement", changed, caller="orchestrator")
    assert second["status"] == "FAILED"
    assert second["errors"][0]["error_code"] == "VALIDATION_ERROR"
    assert second["errors"][0]["field_errors"][0]["problem"] == "IDEMPOTENCY_KEY_REUSED"


@pytest.mark.asyncio
async def test_orchestrator_can_create_handoff_through_dispatcher(env):
    res = await env.invoke(
        "create_handoff",
        {
            "created_by": "orchestrator",
            "reason_code": "UNRESOLVED_ENTITY",
            "required_role": "DATA_STEWARD",
            "blocking_gate": "G1_AVAILABILITY",
            "question": "Please reconcile the duplicate asset register entries.",
            "equipment_ids": ["EQ-001"],
        },
        caller="orchestrator",
    )
    assert res.get("isError") is not True
    assert res["status"] == "OPEN"
