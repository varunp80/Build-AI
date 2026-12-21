"""Focused unit tests for the three new intelligence agents (Agents 6-8).

Tests cover: happy path with actual project data, empty/missing inputs,
edge cases in root-cause classification, risk scoring, and reuse matching.
"""
from __future__ import annotations

import asyncio
import json
import pytest

from buildcycle.agents.construction_memory import run_construction_memory
from buildcycle.agents.project_risk import run_project_risk
from buildcycle.agents.waste_intelligence import run_waste_intelligence
from buildcycle.contracts.models import AgentRequest


class _FakeCtx:
    """Minimal tool context; agents do not call tool_ctx.call() directly."""
    async def call(self, tool_name, arguments):
        return {"results": []}


BASE_REQUEST = {
    "task_id": "test-task",
    "correlation_id": "test-corr",
    "idempotency_key": "idem-test-0001",
    "option_type": "NONE",
    "equipment_ids": [],
    "project_ids": [],
    "requirement_refs": [],
    "supplier_ids": [],
    "quotation_ids": [],
    "specific_questions": [],
    "evidence_scope": [],
    "data_origin": "SYNTHETIC",
    "deadline_ms": 30000,
}


def _make_request(agent_id: str, project_ids: list[str], constraints: dict) -> dict:
    req = dict(BASE_REQUEST)
    req["agent_id"] = agent_id
    req["project_ids"] = project_ids
    req["constraints"] = constraints
    return req


# ---------------------------------------------------------------------------
# Agent 6: Waste Intelligence
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_waste_intelligence_happy_path():
    """With actual material data, returns classified waste records."""
    req = _make_request("waste_intelligence", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "materials": [
            {"id": "m1", "project_id": "prj-beta", "name": "Cement", "unit": "bags",
             "required_qty": 500, "consumed_qty": 40, "leftover_qty": 20, "rate": 350,
             "condition_status": "INSPECTION_REQUIRED", "physical_verified": False, "evidence_ids": []},
            {"id": "m2", "project_id": "prj-beta", "name": "Steel", "unit": "kg",
             "required_qty": 320, "consumed_qty": 150, "leftover_qty": 0, "rate": 64,
             "condition_status": "READY_FOR_REUSE", "physical_verified": True, "evidence_ids": []},
        ],
    })
    res = await run_waste_intelligence(req, _FakeCtx())
    assert res["status"] == "COMPLETE"
    records = res["payload"]["waste_records"]
    assert len(records) == 2
    assert res["payload"]["total_cost_impact"] >= 0
    assert "DAMAGE" in res["payload"]["root_cause_summary"] or "DELIVERY_ERROR" in res["payload"]["root_cause_summary"]
    for r in records:
        assert "root_cause" in r
        assert "severity" in r
        assert r["root_cause"] in {"OVER_ORDERING", "DAMAGE", "DELIVERY_ERROR", "THEFT", "MEASUREMENT_ERROR", "UNKNOWN"}
        assert r["severity"] in {"LOW", "MEDIUM", "HIGH"}
        assert 0 <= r["confidence"] <= 1
    assert res["gate_findings"][0]["gate_id"] == "C_COMMERCIAL"
    assert res["errors"] == []


@pytest.mark.asyncio
async def test_waste_intelligence_no_project_ids():
    """Missing project_ids returns COMPLETE with missing information and no records."""
    req = _make_request("waste_intelligence", [], {"as_of_date": "2026-12-20", "materials": []})
    res = await run_waste_intelligence(req, _FakeCtx())
    assert res["status"] == "COMPLETE"
    assert res["payload"]["waste_records"] == []
    assert res["missing_information"]
    assert res["gate_findings"][0]["not_checked"]


@pytest.mark.asyncio
async def test_waste_intelligence_no_materials_for_project():
    """Project with no material records returns not_checked entry."""
    req = _make_request("waste_intelligence", ["prj-gamma"], {
        "as_of_date": "2026-12-20",
        "materials": [],
    })
    res = await run_waste_intelligence(req, _FakeCtx())
    assert res["status"] == "PARTIAL"
    assert res["payload"]["waste_records"] == []
    assert any("prj-gamma" in nc["description"] for nc in res["gate_findings"][0]["not_checked"])


@pytest.mark.asyncio
async def test_waste_intelligence_root_cause_over_ordering():
    """Actual consumption > 110% of planned classifies as OVER_ORDERING."""
    req = _make_request("waste_intelligence", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "materials": [
            {"id": "m1", "project_id": "prj-beta", "name": "Cement", "unit": "bags",
             "required_qty": 100, "consumed_qty": 150, "leftover_qty": 0, "rate": 350,
             "condition_status": "READY_FOR_REUSE", "physical_verified": True, "evidence_ids": []},
        ],
    })
    res = await run_waste_intelligence(req, _FakeCtx())
    assert res["payload"]["waste_records"][0]["root_cause"] == "OVER_ORDERING"


@pytest.mark.asyncio
async def test_waste_intelligence_root_cause_damage():
    """Condition NOT_RECOMMENDED classifies as DAMAGE."""
    req = _make_request("waste_intelligence", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "materials": [
            {"id": "m1", "project_id": "prj-beta", "name": "Cement", "unit": "bags",
             "required_qty": 100, "consumed_qty": 50, "leftover_qty": 10, "rate": 350,
             "condition_status": "NOT_RECOMMENDED", "physical_verified": False, "evidence_ids": []},
        ],
    })
    res = await run_waste_intelligence(req, _FakeCtx())
    assert res["payload"]["waste_records"][0]["root_cause"] == "DAMAGE"


@pytest.mark.asyncio
async def test_waste_intelligence_confidence_with_evidence():
    """Records with evidence_ids get confidence 0.9, without get 0.5."""
    req = _make_request("waste_intelligence", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "materials": [
            {"id": "m1", "project_id": "prj-beta", "name": "Cement", "unit": "bags",
             "required_qty": 100, "consumed_qty": 110, "leftover_qty": 0, "rate": 350,
             "condition_status": "READY_FOR_REUSE", "physical_verified": True, "evidence_ids": ["EV-001"]},
            {"id": "m2", "project_id": "prj-beta", "name": "Steel", "unit": "kg",
             "required_qty": 100, "consumed_qty": 110, "leftover_qty": 0, "rate": 64,
             "condition_status": "READY_FOR_REUSE", "physical_verified": True, "evidence_ids": []},
        ],
    })
    res = await run_waste_intelligence(req, _FakeCtx())
    records = {r["material_id"]: r for r in res["payload"]["waste_records"]}
    assert records["m1"]["confidence"] == 0.9
    assert records["m2"]["confidence"] == 0.5


# ---------------------------------------------------------------------------
# Agent 7: Project Risk
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_project_risk_happy_path():
    """With gate statuses and recovery items, returns scored risk register."""
    req = _make_request("project_risk", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "gate_statuses": {"G1_AVAILABILITY": "UNRESOLVED", "G3_CONDITION": "FAIL"},
        "recovery_items": [
            {"id": "rec-1", "kind": "AVAILABLE", "project_id": "prj-beta", "material_name": "Cement",
             "unit": "bags", "quantity": 40, "rate": 350, "condition_status": "NOT_RECOMMENDED",
             "physical_verified": False, "authorization_granted": False, "evidence_ids": []},
        ],
        "recommendations": [
            {"id": "REC-1", "project_id": "prj-beta", "status": "pending", "confidence": 80,
             "risk": "High", "option_tier": "CONDITIONAL", "evidence_ids": []},
        ],
        "equipment_conditions": [],
    })
    res = await run_project_risk(req, _FakeCtx())
    assert res["status"] == "COMPLETE"
    register = res["payload"]["risk_register"]
    assert len(register) >= 2  # gate risks + recovery risks + recommendation risks
    assert res["payload"]["overall_risk_score"] > 0
    assert "SAFETY" in res["payload"]["risk_by_category"] or "COMPLIANCE" in res["payload"]["risk_by_category"]
    for r in register:
        assert r["risk_id"]
        assert r["category"] in {"SCHEDULE", "COST", "SAFETY", "COMPLIANCE", "TECHNICAL"}
        assert r["probability"] in {"LOW", "MEDIUM", "HIGH"}
        assert r["impact"] in {"LOW", "MEDIUM", "HIGH"}
        assert 0 <= r["score"] <= 1
        assert r["description"]
        assert r["mitigation"]
    assert res["gate_findings"][0]["gate_id"] == "C_COMMERCIAL"
    assert res["errors"] == []


@pytest.mark.asyncio
async def test_project_risk_no_scope():
    """No project_ids or equipment_ids returns COMPLETE with missing information."""
    req = _make_request("project_risk", [], {"as_of_date": "2026-12-20", "gate_statuses": {}, "recovery_items": [], "recommendations": [], "equipment_conditions": []})
    res = await run_project_risk(req, _FakeCtx())
    assert res["status"] == "COMPLETE"
    assert res["payload"]["risk_register"] == []
    assert res["missing_information"]


@pytest.mark.asyncio
async def test_project_risk_pass_gates_skipped():
    """PASS gates are not added to the risk register."""
    req = _make_request("project_risk", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "gate_statuses": {"G1_AVAILABILITY": "PASS", "G3_CONDITION": "PASS"},
        "recovery_items": [],
        "recommendations": [],
        "equipment_conditions": [],
    })
    res = await run_project_risk(req, _FakeCtx())
    gate_ids = {r["gate_id"] for r in res["payload"]["risk_register"] if r["gate_id"]}
    assert "G1_AVAILABILITY" not in gate_ids
    assert "G3_CONDITION" not in gate_ids


@pytest.mark.asyncio
async def test_project_risk_equipment_not_recommended():
    """Equipment with NOT_RECOMMENDED readiness creates a SAFETY risk."""
    req = _make_request("project_risk", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "gate_statuses": {},
        "recovery_items": [],
        "recommendations": [],
        "equipment_conditions": [
            {"equipment_id": "EQ-001", "readiness_classification": "NOT_RECOMMENDED"},
        ],
    })
    res = await run_project_risk(req, _FakeCtx())
    eq_risks = [r for r in res["payload"]["risk_register"] if "EQ-001" in r["risk_id"]]
    assert len(eq_risks) == 1
    assert eq_risks[0]["category"] == "SAFETY"
    assert eq_risks[0]["probability"] == "HIGH"
    assert eq_risks[0]["impact"] == "HIGH"


# ---------------------------------------------------------------------------
# Agent 8: Construction Memory
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_construction_memory_happy_path():
    """With verified surplus and project needs, returns reuse opportunities."""
    req = _make_request("construction_memory", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "recovery_items": [
            {"id": "rec-1", "kind": "AVAILABLE", "project_id": "prj-alpha", "project_name": "Project Alpha",
             "material_name": "Cement", "unit": "bags", "quantity": 40, "rate": 350,
             "condition_status": "READY_FOR_REUSE", "physical_verified": True, "authorization_granted": True,
             "evidence_ids": ["EV-001"]},
        ],
        "projects": [
            {"id": "prj-beta", "name": "Project Beta", "materials": [
                {"name": "Cement", "unit": "bags", "required_qty": 500},
            ]},
        ],
        "consumption_feedback": [],
    })
    res = await run_construction_memory(req, _FakeCtx())
    assert res["status"] == "COMPLETE"
    opps = res["payload"]["reuse_opportunities"]
    assert len(opps) == 1
    assert opps[0]["source_project_id"] == "prj-alpha"
    assert opps[0]["dest_project_id"] == "prj-beta"
    assert opps[0]["match_qty"] == 40.0
    assert opps[0]["estimated_savings"] == 14000.0
    assert opps[0]["confidence"] == 0.9
    assert res["payload"]["total_estimated_savings"] == 14000.0
    assert res["errors"] == []


@pytest.mark.asyncio
async def test_construction_memory_no_project_ids():
    """Missing project_ids returns COMPLETE with missing information."""
    req = _make_request("construction_memory", [], {"as_of_date": "2026-12-20", "recovery_items": [], "projects": [], "consumption_feedback": []})
    res = await run_construction_memory(req, _FakeCtx())
    assert res["status"] == "COMPLETE"
    assert res["payload"]["reuse_opportunities"] == []
    assert res["missing_information"]


@pytest.mark.asyncio
async def test_construction_memory_unverified_surplus_excluded():
    """Surplus without physical verification or authorization is not eligible."""
    req = _make_request("construction_memory", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "recovery_items": [
            {"id": "rec-1", "kind": "AVAILABLE", "project_id": "prj-alpha", "project_name": "Project Alpha",
             "material_name": "Cement", "unit": "bags", "quantity": 40, "rate": 350,
             "condition_status": "READY_FOR_REUSE", "physical_verified": False, "authorization_granted": True,
             "evidence_ids": []},
            {"id": "rec-2", "kind": "AVAILABLE", "project_id": "prj-alpha", "project_name": "Project Alpha",
             "material_name": "Cement", "unit": "bags", "quantity": 40, "rate": 350,
             "condition_status": "READY_FOR_REUSE", "physical_verified": True, "authorization_granted": False,
             "evidence_ids": []},
            {"id": "rec-3", "kind": "AVAILABLE", "project_id": "prj-alpha", "project_name": "Project Alpha",
             "material_name": "Cement", "unit": "bags", "quantity": 40, "rate": 350,
             "condition_status": "INSPECTION_REQUIRED", "physical_verified": True, "authorization_granted": True,
             "evidence_ids": []},
        ],
        "projects": [
            {"id": "prj-beta", "name": "Project Beta", "materials": [
                {"name": "Cement", "unit": "bags", "required_qty": 500},
            ]},
        ],
        "consumption_feedback": [],
    })
    res = await run_construction_memory(req, _FakeCtx())
    assert res["payload"]["reuse_opportunities"] == []
    assert res["payload"]["total_estimated_savings"] == 0.0


@pytest.mark.asyncio
async def test_construction_memory_same_project_excluded():
    """Cannot reuse surplus from the same project."""
    req = _make_request("construction_memory", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "recovery_items": [
            {"id": "rec-1", "kind": "AVAILABLE", "project_id": "prj-beta", "project_name": "Project Beta",
             "material_name": "Cement", "unit": "bags", "quantity": 40, "rate": 350,
             "condition_status": "READY_FOR_REUSE", "physical_verified": True, "authorization_granted": True,
             "evidence_ids": []},
        ],
        "projects": [
            {"id": "prj-beta", "name": "Project Beta", "materials": [
                {"name": "Cement", "unit": "bags", "required_qty": 500},
            ]},
        ],
        "consumption_feedback": [],
    })
    res = await run_construction_memory(req, _FakeCtx())
    assert res["payload"]["reuse_opportunities"] == []


@pytest.mark.asyncio
async def test_construction_memory_consumption_feedback():
    """Consumption feedback records are returned with variance."""
    req = _make_request("construction_memory", ["prj-beta"], {
        "as_of_date": "2026-12-20",
        "recovery_items": [],
        "projects": [],
        "consumption_feedback": [
            {"project_id": "prj-beta", "material_name": "Cement", "estimated_rate": 0.24, "actual_rate": 0.26, "evidence_ids": []},
        ],
    })
    res = await run_construction_memory(req, _FakeCtx())
    fb = res["payload"]["learning_feedback"]
    assert len(fb) == 1
    assert fb[0]["variance_pct"] == 8.3  # (0.26-0.24)/0.24*100 = 8.33


# ---------------------------------------------------------------------------
# Contract validation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_all_agents_produce_contract_valid_results():
    """All three agents produce results that validate against AgentResult and payload schemas."""
    from buildcycle.contracts.models import validate_agent_payload

    waste_req = _make_request("waste_intelligence", ["prj-beta"], {
        "as_of_date": "2026-12-20", "materials": [],
    })
    risk_req = _make_request("project_risk", ["prj-beta"], {
        "as_of_date": "2026-12-20", "gate_statuses": {}, "recovery_items": [], "recommendations": [], "equipment_conditions": [],
    })
    mem_req = _make_request("construction_memory", ["prj-beta"], {
        "as_of_date": "2026-12-20", "recovery_items": [], "projects": [], "consumption_feedback": [],
    })

    for agent_id, req in [("waste_intelligence", waste_req), ("project_risk", risk_req), ("construction_memory", mem_req)]:
        if agent_id == "waste_intelligence":
            res = await run_waste_intelligence(req, _FakeCtx())
        elif agent_id == "project_risk":
            res = await run_project_risk(req, _FakeCtx())
        else:
            res = await run_construction_memory(req, _FakeCtx())
        assert res["status"] in {"COMPLETE", "PARTIAL"}
        from buildcycle.contracts.models import AgentResult
        AgentResult.model_validate(res)
        validate_agent_payload(agent_id, res["payload"])
        assert res["agent_id"] == agent_id
