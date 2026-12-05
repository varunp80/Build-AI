import pytest

from buildcycle.agents.prevalidate import prevalidate_assess_interoperability
from buildcycle.agents.wrapper import AgentSpec, SpecialistAgentWrapper
from buildcycle.contracts.models import AgentRequest


@pytest.mark.asyncio
async def test_wrapper_rejects_missing_comparison_subject():
    spec = AgentSpec("assess_interoperability", "prompts/agent2_interop.md", prevalidate_assess_interoperability)
    async def invoke(caller, name, args): return {}
    async def model(system, user, req): return {}
    w = SpecialistAgentWrapper(spec=spec, master_prompt_path="prompts/master_v1_1.md", scb_prompt_path="prompts/scb_v1_1.md", model_call=model, invoke_tool=invoke)
    res = await w.run({
        "task_id":"11111111-1111-1111-1111-111111111111","correlation_id":"22222222-2222-2222-2222-222222222222","idempotency_key":"idem-1",
        "agent_id":"assess_interoperability","option_type":"REUSE","equipment_ids":[],"project_ids":["PRJ-1"],
        "requirement_refs":[{"requirement_id":"REQ-1","mandatory_item_ids":["R1"]}],"quotation_ids":[],"constraints":{},"data_origin":"SYNTHETIC","deadline_ms":2000
    })
    assert res["status"] == "FAILED"
    assert res["errors"][0]["error_code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_wrapper_idempotency_key_reuse_conflict():
    spec = AgentSpec("assess_interoperability", "prompts/agent2_interop.md", prevalidate_assess_interoperability)
    async def invoke(caller, name, args):
        if name == "validate_evidence":
            return {"results":[{"evidence_id":"EV-1","resolves":True,"hash_ok":True}]}
        return {}
    async def model(system, user, req):
        return {
            "task_id": req["task_id"], "agent_id": req["agent_id"], "status":"COMPLETE","data_origin":req["data_origin"],
            "gate_findings":[{"gate_id":"G2_TECHNICAL","checked":[],"not_checked":[],"findings":[],"evidence_ids":[]}],
            "payload":{"requirement_results":[],"interoperability":[],"engineering_review_flags":[],"advisory_checks":[]},
            "proposed_updates":[],"handoff_suggestions":[],"missing_information":[],"confidence_inputs":[],"errors":[],"run_notes":"ok"
        }
    w = SpecialistAgentWrapper(spec=spec, master_prompt_path="prompts/master_v1_1.md", scb_prompt_path="prompts/scb_v1_1.md", model_call=model, invoke_tool=invoke)
    base = {
        "task_id":"11111111-1111-1111-1111-111111111111","correlation_id":"22222222-2222-2222-2222-222222222222","idempotency_key":"idem-same",
        "agent_id":"assess_interoperability","option_type":"REUSE","equipment_ids":["EQ-1"],"project_ids":["PRJ-1"],
        "requirement_refs":[{"requirement_id":"REQ-1","mandatory_item_ids":["R1"]}],"quotation_ids":[],"constraints":{},"data_origin":"SYNTHETIC","deadline_ms":2000
    }
    r1 = await w.run(base)
    base2 = dict(base); base2["equipment_ids"]=["EQ-2"]
    r2 = await w.run(base2)
    assert r1["status"] == "COMPLETE"
    assert r2["status"] == "FAILED"
    assert r2["errors"][0]["field_errors"][0]["problem"] == "IDEMPOTENCY_KEY_REUSED"
