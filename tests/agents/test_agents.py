"""Offline behavioural tests for the five specialist agents.

All agents are invoked through the dispatcher, so the tests also exercise the
role allow-lists, policy-default injection and the real deterministic tools.
"""
from __future__ import annotations

import pytest

from buildcycle.contracts.models import AgentResult, validate_agent_payload
from tests.conftest import request


async def _run(env, agent_id, req):
    res = await env.invoke(agent_id, req, caller="orchestrator")
    assert res.get("isError") is not True, res.get("error")
    assert res["status"] in {"COMPLETE", "PARTIAL"}
    AgentResult.model_validate(res)
    validate_agent_payload(agent_id, res["payload"])
    assert res["agent_id"] == agent_id
    for gate in res["gate_findings"]:
        assert "status" not in gate, "agents must never assign a gate status"
        for item in gate["checked"]:
            assert "check_id" in item
        for item in gate["not_checked"]:
            assert item.get("reason")
    for ci in res["confidence_inputs"]:
        for item in ci["items"]:
            assert isinstance(item["checked"], bool)
            if item["checked"]:
                assert item["best_evidence"]
            else:
                assert item["best_evidence"] is None
    return res


@pytest.mark.asyncio
async def test_agent1_discover(env):
    req = request(
        "discover_assets",
        constraints={
            "as_of_date": "2026-12-01",
            "demand_filter": {"equipment_class": "TRANSFORMER"},
        },
    )
    res = await _run(env, "discover_assets", req)
    assert res["gate_findings"][0]["gate_id"] == "G1_AVAILABILITY"
    candidate = res["payload"]["candidates"][0]
    assert candidate["equipment_id"] == "EQ-001"
    assert candidate["identification_status"] == "IDENTITY_CORROBORATED"
    assert candidate["existence_status"] == "VERIFIED"
    assert candidate["availability_status"] == "RELEASE_CONFIRMED"
    # Every extracted attribute carries resolvable evidence.
    for finding in candidate["extracted_attributes"]:
        assert finding["evidence_ids"]
        for eid in finding["evidence_ids"]:
            check = await env.invoke("validate_evidence", {"claims": [{"evidence_id": eid}]})
            assert check["results"][0]["resolves"] is True
            assert check["results"][0]["hash_ok"] is True


@pytest.mark.asyncio
async def test_agent1_missing_demand_filter_is_validation_error(env):
    req = request("discover_assets", constraints={"as_of_date": "2026-12-01"})
    res = await env.invoke("discover_assets", req, caller="orchestrator")
    assert res["status"] == "FAILED"
    assert res["errors"][0]["error_code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_agent2_interoperability_real_tool(env):
    req = request(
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
                        "mandatory": True,
                        "candidate_values": [
                            {
                                "value": "11000",
                                "unit": "V",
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
    )
    res = await _run(env, "assess_interoperability", req)
    assert res["gate_findings"][0]["gate_id"] == "G2_TECHNICAL"
    row = res["payload"]["requirement_results"][0]
    assert row["tool_result"] == "MATCH"
    assert row["actual"] == 11.0  # normalised to the required unit (kV)
    assert res["payload"]["interoperability"][0]["interoperability_class"] == "EXACT_MATCH"


@pytest.mark.asyncio
async def test_agent2_t3_only_is_unverifiable(env):
    req = request(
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
                                "evidence_id": env.ev["quote"],
                                "tier": "T3",
                                "specificity": "UNIT_LEVEL",
                                "verification_status": "UNVERIFIED",
                            }
                        ],
                    }
                ],
            },
        },
    )
    res = await _run(env, "assess_interoperability", req)
    assert res["payload"]["requirement_results"][0]["tool_result"] == "UNVERIFIABLE"
    assert res["status"] == "PARTIAL"
    assert res["gate_findings"][0]["not_checked"]


@pytest.mark.asyncio
async def test_agent3_condition(env):
    req = request("assess_condition", option_type="REFURBISH_AND_REUSE")
    res = await _run(env, "assess_condition", req)
    assert res["gate_findings"][0]["gate_id"] == "G3_CONDITION"
    condition = res["payload"]["conditions"][0]
    assert condition["equipment_id"] == "EQ-001"
    assert condition["readiness_classification"] == "READY_FOR_REUSE"
    inventory = {i["evidence_type"]: i for i in condition["evidence_inventory"]}
    assert inventory["INSPECTION_REPORT"]["present"] is True
    assert inventory["INSPECTION_REPORT"]["validity_status"] == "CURRENT"
    # All four evidence classes are present in the seeded store.
    assert not res["gate_findings"][0]["not_checked"]


@pytest.mark.asyncio
async def test_agent3_rejects_procure_new(env):
    req = request("assess_condition", option_type="PROCURE_NEW")
    res = await env.invoke("assess_condition", req, caller="orchestrator")
    assert res["status"] == "FAILED"
    assert res["errors"][0]["error_code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_agent4_authorization(env):
    req = request("assess_transfer_authorization", option_type="TRANSFER_AND_REUSE")
    res = await _run(env, "assess_transfer_authorization", req)
    assert res["gate_findings"][0]["gate_id"] == "G4_AUTHORIZATION"
    entry = res["payload"]["authorizations"][0]
    assert entry["ownership"]["ownership_class"] == "OWNER_FURNISHED"
    assert entry["authorization"]["authorization_state"] == "AUTHORIZATION_RECORDED"
    assert entry["authorization"]["to_project_id"] == "PRJ-001"
    # It reports state only, never executes an approval or gives legal advice.
    assert "never approves" in res["run_notes"].lower()
    assert not res["gate_findings"][0]["not_checked"]


@pytest.mark.asyncio
async def test_agent4_missing_authorization_is_reported(env):
    env.store.put_record(
        "Equipment",
        "EQ-002",
        {
            "equipment_id": "EQ-002",
            "equipment_class": "TRANSFORMER",
            "ownership_record_ids": [],
            "authorization_record_ids": [],
        },
    )
    req = request(
        "assess_transfer_authorization",
        equipment_ids=["EQ-002"],
        option_type="TRANSFER_AND_REUSE",
    )
    res = await _run(env, "assess_transfer_authorization", req)
    assert res["payload"]["authorizations"][0]["authorization"]["authorization_state"] == "UNDETERMINED"
    reasons = {h["reason_code"] for h in res["handoff_suggestions"]}
    assert "CONFLICTING_OWNERSHIP" in reasons
    assert res["status"] == "PARTIAL"


@pytest.mark.asyncio
async def test_agent5_procurement(env):
    req = request(
        "analyse_procurement",
        option_type="PROCURE_NEW",
        quotation_ids=["QUO-001"],
        supplier_ids=["SUP-001"],
        equipment_ids=[],
        project_ids=[],
    )
    res = await _run(env, "analyse_procurement", req)
    assert res["gate_findings"][0]["gate_id"] == "C_COMMERCIAL"
    assert res["payload"]["normalised_quotes"][0]["quotation_id"] == "QUO-001"
    # 100,000 equipment + 5,000 freight + 8,000 taxes.
    comp = env.store.computations[res["payload"]["normalised_quotes"][0]["computation_id"]]
    assert comp["outputs"]["total_cost"] == 113000.0
    assert comp["status"] == "COMPLETE"
    # Quoted delivery is kept separate from the evidence-based lead time.
    assert res["payload"]["quoted_delivery"][0]["quoted_delivery"]["value"] == 6
    assert res["payload"]["predicted_lead_time"]["value"] is None
    assert res["payload"]["predicted_lead_time"]["null_reason"]


@pytest.mark.asyncio
async def test_every_agent_run_is_appended_to_agent_runs(env):
    calls = [
        (
            "discover_assets",
            request(
                "discover_assets",
                constraints={
                    "as_of_date": "2026-12-01",
                    "demand_filter": {"equipment_class": "TRANSFORMER"},
                },
            ),
        ),
        (
            "assess_interoperability",
            request("assess_interoperability"),
        ),
        ("assess_condition", request("assess_condition", option_type="REFURBISH_AND_REUSE")),
        (
            "assess_transfer_authorization",
            request("assess_transfer_authorization", option_type="TRANSFER_AND_REUSE"),
        ),
        (
            "analyse_procurement",
            request(
                "analyse_procurement",
                option_type="PROCURE_NEW",
                quotation_ids=["QUO-001"],
                equipment_ids=[],
                project_ids=[],
            ),
        ),
    ]
    for agent_id, req in calls:
        await _run(env, agent_id, req)

    runs = env.store.get_agent_runs()
    assert [r["agent_id"] for r in runs] == [agent_id for agent_id, _ in calls]
    for run in runs:
        assert run["result"]["status"] in {"COMPLETE", "PARTIAL"}
        assert run["request_hash"]
        assert run["prompt_hash"]
        assert isinstance(run["started_at"], float)
        assert run["finished_at"] >= run["started_at"]


@pytest.mark.asyncio
async def test_agent5_without_quotes_is_complete_with_missing_info(env):
    req = request(
        "analyse_procurement",
        option_type="PROCURE_NEW",
        quotation_ids=[],
        supplier_ids=[],
        equipment_ids=[],
        project_ids=[],
    )
    res = await _run(env, "analyse_procurement", req)
    assert res["status"] == "COMPLETE"
    assert res["payload"]["normalised_quotes"] == []
    assert res["missing_information"]
    assert res["handoff_suggestions"][0]["reason_code"] == "QUOTATION_GAP"
