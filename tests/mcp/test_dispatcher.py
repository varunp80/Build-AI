import pytest

from buildcycle.mcp_server.dispatcher import DEFAULT_ALLOWED_CALLERS, Dispatcher, ToolDef
from buildcycle.mcp_server.registry import register_dev2_tools


@pytest.mark.asyncio
async def test_agent_cannot_call_another_agent():
    d = Dispatcher()
    register_dev2_tools(d, model_call=lambda *a, **k: {})
    res = await d.invoke("discover_assets", {"task_id": "t"}, caller="assess_interoperability")
    assert res["isError"] is True
    assert res["error"]["error_code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_orchestrator_can_call_agent2():
    d = Dispatcher()
    register_dev2_tools(d, model_call=lambda *a, **k: {})

    async def compare_specs(args, ctx):
        return {"results": [{
            "requirement_item_id": "REQ-IT-001",
            "result": "MATCH",
            "reason": "equal",
            "normalised": {"required": 11, "actual": 11, "unit": "kV"},
            "conversion_notes": [],
            "evidence_ids": ["EV-001"],
            "tier_used": "T2",
            "specificity_used": "UNIT_LEVEL",
            "basis": "DOCUMENTED_UNIT",
        }]}

    async def validate_evidence(args, ctx):
        return {"results": [{"evidence_id": c["evidence_id"], "resolves": True, "hash_ok": True, "superseded": False, "value_check": "FOUND_IN_PASSAGE", "issues": []} for c in args.get("claims", [])]}

    d._tools["compare_specifications"] = ToolDef("compare_specifications", compare_specs, DEFAULT_ALLOWED_CALLERS["compare_specifications"])
    d._tools["validate_evidence"] = ToolDef("validate_evidence", validate_evidence, DEFAULT_ALLOWED_CALLERS["validate_evidence"])

    req = {
        "task_id": "11111111-1111-1111-1111-111111111111",
        "correlation_id": "22222222-2222-2222-2222-222222222222",
        "idempotency_key": "idem-0001",
        "agent_id": "assess_interoperability",
        "option_type": "REUSE",
        "equipment_ids": ["EQ-001"],
        "project_ids": ["PRJ-001"],
        "requirement_refs": [{"requirement_id": "REQ-001", "mandatory_item_ids": ["REQ-IT-001"]}],
        "quotation_ids": [],
        "constraints": {
            "comparison_bundle": {"subject_type": "EQUIPMENT", "comparisons": [{
                "requirement_item_id": "REQ-IT-001",
                "attribute_key": "rated_voltage_kv",
                "operator": "EQ",
                "mandatory": True,
                "candidate_values": [{"value": 11, "unit": "kV", "evidence_id": "EV-001", "tier": "T2", "specificity": "UNIT_LEVEL", "verification_status": "UNVERIFIED"}]
            }]},
        },
        "data_origin": "SYNTHETIC",
        "deadline_ms": 5000,
    }
    res = await d.invoke("assess_interoperability", req, caller="orchestrator")
    assert res.get("isError") is not True
    assert res["agent_id"] == "assess_interoperability"
    assert res["status"] in {"COMPLETE", "PARTIAL"}
    assert res["gate_findings"][0]["gate_id"] == "G2_TECHNICAL"
    assert "status" not in res["gate_findings"][0]
    assert res["payload"]["interoperability"][0]["interoperability_class"] in {"EXACT_MATCH", "POTENTIALLY_COMPATIBLE", "INCOMPATIBLE", "UNDETERMINED"}
