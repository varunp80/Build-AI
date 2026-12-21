"""MCP protocol conformance over JSON-RPC and real stdio.

The protocol handler is exercised against a seeded dispatcher so every
specialist returns a real result.  A separate subprocess test proves the actual
stdio transport and the role allow-list at the protocol boundary.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from buildcycle.mcp_server.dispatcher import AGENT_IDS
from buildcycle.mcp_server.server import handle_message
from tests.conftest import Env, request

REPO = Path(__file__).resolve().parents[2]


async def _call(env: Env, name: str, arguments: dict, *, caller: str = "orchestrator", msg_id: int = 10):
    return await handle_message(
        env.dispatcher,
        {
            "jsonrpc": "2.0",
            "id": msg_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments, "_meta": {"caller": caller}},
        },
    )


def _body(response: dict) -> dict:
    assert "result" in response, response
    content = response["result"]["content"][0]
    assert content["type"] == "text"
    return json.loads(content["text"])


@pytest.mark.asyncio
async def test_initialize_tools_and_resources(env):
    init = await handle_message(env.dispatcher, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["protocolVersion"]
    assert init["result"]["serverInfo"]["name"] == "buildcycle-dev2"
    assert "tools" in init["result"]["capabilities"]

    listed = await handle_message(env.dispatcher, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    names = {tool["name"] for tool in listed["result"]["tools"]}
    assert set(AGENT_IDS) <= names
    assert {
        "validate_schema",
        "get_record",
        "search_records",
        "search_passages",
        "read_document_region",
        "validate_evidence",
        "compare_specifications",
        "reconcile_inventory",
        "compute_cost_schedule",
        "score_confidence",
        "propose_update",
        "create_handoff",
    } <= names
    assert all("inputSchema" in tool for tool in listed["result"]["tools"])

    resources = await handle_message(env.dispatcher, {"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}})
    uris = {r["uri"] for r in resources["result"]["resources"]}
    assert "buildcycle://policy/project-defaults" in uris

    read = await handle_message(
        env.dispatcher,
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "resources/read",
            "params": {"uri": "buildcycle://policy/project-defaults"},
        },
    )
    payload = json.loads(read["result"]["contents"][0]["text"])
    assert payload["min_gate_confidence_band"] == "MEDIUM"


@pytest.mark.asyncio
async def test_every_specialist_is_independently_callable_over_mcp(env):
    requests = {
        "discover_assets": request(
            "discover_assets",
            constraints={
                "as_of_date": "2026-12-01",
                "demand_filter": {"equipment_class": "TRANSFORMER"},
            },
        ),
        "assess_interoperability": request(
            "assess_interoperability",
            constraints={
                "as_of_date": "2026-12-01",
                "comparison_bundle": {
                    "subject_type": "EQUIPMENT",
                    "comparisons": [
                        {
                            "requirement_item_id": "REQ-IT-001",
                            "attribute_key": "rated_voltage_kv",
                            "operator": "EQ",
                            "required_value": 11,
                            "required_unit": "kV",
                            "candidate_values": [
                                {
                                    "value": 11,
                                    "unit": "kV",
                                    "evidence_id": env.ev["physical"],
                                    "tier": "T1",
                                    "specificity": "UNIT_LEVEL",
                                    "verification_status": "VERIFIED",
                                }
                            ],
                        }
                    ],
                },
            },
        ),
        "assess_condition": request("assess_condition", option_type="REFURBISH_AND_REUSE"),
        "assess_transfer_authorization": request(
            "assess_transfer_authorization", option_type="TRANSFER_AND_REUSE"
        ),
        "analyse_procurement": request(
            "analyse_procurement",
            option_type="PROCURE_NEW",
            quotation_ids=["QUO-001"],
            supplier_ids=["SUP-001"],
            equipment_ids=[],
            project_ids=[],
        ),
        "waste_intelligence": request(
            "waste_intelligence",
            project_ids=["PRJ-001"],
        ),
        "project_risk": request(
            "project_risk",
            project_ids=["PRJ-001"],
        ),
        "construction_memory": request(
            "construction_memory",
            project_ids=["PRJ-001"],
        ),
    }
    for idx, agent_id in enumerate(AGENT_IDS, start=100):
        response = await _call(env, agent_id, requests[agent_id], msg_id=idx)
        assert "error" not in response, response
        body = _body(response)
        assert response["result"]["isError"] is False
        assert body["agent_id"] == agent_id
        assert body["status"] in {"COMPLETE", "PARTIAL"}, body.get("errors")
        assert body["data_origin"] == "SYNTHETIC"


@pytest.mark.asyncio
async def test_role_refusals_are_enforced_at_the_protocol_boundary(env):
    # An agent cannot call another agent.
    response = await _call(
        env, "discover_assets", {"task_id": "t"}, caller="assess_interoperability", msg_id=200
    )
    assert response["result"]["isError"] is True
    assert _body(response)["error"]["error_code"] == "VALIDATION_ERROR"

    # Nor the orchestrator, propose_update, create_handoff or score_confidence.
    for idx, name in enumerate(
        ["orchestrate_equipment_decision", "propose_update", "create_handoff", "score_confidence"], start=201
    ):
        response = await _call(env, name, {}, caller="analyse_procurement", msg_id=idx)
        assert response["result"]["isError"] is True, name
        assert _body(response)["error"]["error_code"] == "VALIDATION_ERROR"

    # The orchestrator still can.
    allowed = await _call(
        env,
        "create_handoff",
        {
            "created_by": "orchestrator",
            "reason_code": "UNRESOLVED_ENTITY",
            "required_role": "DATA_STEWARD",
            "blocking_gate": "G1_AVAILABILITY",
            "question": "Please reconcile duplicate register entries.",
            "equipment_ids": ["EQ-001"],
        },
        caller="orchestrator",
        msg_id=300,
    )
    assert allowed["result"]["isError"] is False
    assert _body(allowed)["status"] == "OPEN"


@pytest.mark.asyncio
async def test_unknown_method_and_unknown_tool_are_structured_errors(env):
    unknown = await handle_message(env.dispatcher, {"jsonrpc": "2.0", "id": 1, "method": "nope"})
    assert unknown["error"]["code"] == -32601
    missing = await _call(env, "not_a_tool", {}, msg_id=2)
    assert missing["result"]["isError"] is True
    assert _body(missing)["error"]["error_code"] == "VALIDATION_ERROR"


def test_real_stdio_transport_and_role_refusal():
    env_vars = dict(os.environ)
    env_vars["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env_vars.get("PYTHONPATH", "")
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "discover_assets",
                "arguments": {"task_id": "t"},
                "_meta": {"caller": "assess_interoperability"},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "discover_assets",
                "arguments": {"task_id": "t"},
                "_meta": {"caller": "test_harness"},
            },
        },
    ]
    stdin = "\n".join(json.dumps(m) for m in messages) + "\n"
    proc = subprocess.run(
        [sys.executable, "-m", "buildcycle.mcp_server.server"],
        input=stdin,
        capture_output=True,
        text=True,
        cwd=str(REPO),
        env=env_vars,
        timeout=90,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    assert len(lines) == 4, proc.stdout
    assert lines[0]["result"]["serverInfo"]["name"] == "buildcycle-dev2"
    names = {tool["name"] for tool in lines[1]["result"]["tools"]}
    assert set(AGENT_IDS) <= names
    # Out-of-role call is refused by the dispatcher.
    assert lines[2]["result"]["isError"] is True
    refused = json.loads(lines[2]["result"]["content"][0]["text"])
    assert refused["error"]["error_code"] == "VALIDATION_ERROR"
    # In-role call reaches the agent and returns a structured envelope.
    assert lines[3]["result"]["isError"] is False
    envelope = json.loads(lines[3]["result"]["content"][0]["text"])
    assert envelope["agent_id"] == "discover_assets"
    assert envelope["status"] == "FAILED"  # empty store, but a structured result
    assert envelope["errors"][0]["error_code"] == "VALIDATION_ERROR"
