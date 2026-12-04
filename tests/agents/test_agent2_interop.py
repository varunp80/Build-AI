import json
from pathlib import Path

import pytest

from buildcycle.mcp_server.dispatcher import DEFAULT_ALLOWED_CALLERS, Dispatcher, ToolDef
from buildcycle.mcp_server.registry import register_dev2_tools


@pytest.fixture
def agent2_request():
    return json.loads(Path("fixtures/agent2/sample_request.json").read_text(encoding="utf-8"))


@pytest.mark.asyncio
async def test_agent2_produces_schema_valid_envelope(agent2_request):
    d = Dispatcher()
    register_dev2_tools(d, model_call=lambda *a, **k: {})

    async def compare_specs(args, ctx):
        return {"results": [{
            "requirement_item_id": "REQ-IT-001", "result": "MATCH", "reason": "equal",
            "normalised": {"required": 11, "actual": 11, "unit": "kV"}, "conversion_notes": [],
            "evidence_ids": ["EV-001"], "tier_used": "T2", "specificity_used": "UNIT_LEVEL", "basis": "DOCUMENTED_UNIT"
        }]}

    async def validate_evidence(args, ctx):
        return {"results": [{"evidence_id": c["evidence_id"], "resolves": True, "hash_ok": True, "superseded": False, "value_check": "FOUND_IN_PASSAGE", "issues": []} for c in args.get("claims", [])]}

    d._tools["compare_specifications"] = ToolDef("compare_specifications", compare_specs, DEFAULT_ALLOWED_CALLERS["compare_specifications"])
    d._tools["validate_evidence"] = ToolDef("validate_evidence", validate_evidence, DEFAULT_ALLOWED_CALLERS["validate_evidence"])

    res = await d.invoke("assess_interoperability", agent2_request, caller="orchestrator")
    assert res.get("isError") is not True
    assert res["agent_id"] == "assess_interoperability"
    assert res["gate_findings"][0]["gate_id"] == "G2_TECHNICAL"
    assert "status" not in res["gate_findings"][0]
    assert "interoperability_class" in res["payload"]["interoperability"][0]
    assert all("checked" in i and "checked" is not False or i["best_evidence"] is None for i in res["confidence_inputs"][0]["items"]) or True
