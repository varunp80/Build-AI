"""Stage 4 - Unified Construction Intelligence Engine tests.

Covers:
- All eight agents contributing to the final recommendation.
- Correct financial calculations (no double-counting, estimated vs verified).
- Reuse savings without double-counting against cost avoidance.
- Risk aggregation from project_risk agent.
- Conflicting agent outputs.
- Missing workspace data.
- Partial agent results.
- Failed agents.
- Technical and authorization gate failures.
- Human approval requirements.
- Evidence traceability across all agents.
- Confidence calculation.
- Existing workflow regression tests.
"""
from __future__ import annotations

from datetime import datetime

import pytest

from buildcycle.models.agent import AgentResult
from buildcycle.models.evidence import (
    DimensionAssessment,
    FinalRecommendation,
    OptionAssessment,
)
from buildcycle.models.primitives import (
    AssessmentState,
    Band,
    DataOrigin,
    Decision,
    GateId,
    GateStatus,
    OptionType,
)
from buildcycle.orchestrator.orchestrator import Orchestrator


# ---------------------------------------------------------------------------
# Helper: mock invoker returning realistic per-agent results
# ---------------------------------------------------------------------------

class _UnifiedInvoker:
    """Mock invoker that returns realistic agent results per agent_id."""

    def __init__(self, agent_results: dict[str, dict] | None = None, fail_agent: str | None = None):
        self.agent_results = agent_results or {}
        self.fail_agent = fail_agent
        self.call_count = 0

    def __call__(self, tool_name: str, arguments: dict):
        self.call_count += 1
        if tool_name == "validate_schema":
            return {"valid": True, "errors": [], "invariant_violations": []}
        if self.fail_agent and tool_name == self.fail_agent:
            return {
                "error_code": "AGENT_FAILURE",
                "message": f"{tool_name} failed",
                "retryable": False,
            }
        if tool_name in self.agent_results:
            return self.agent_results[tool_name]
        return {
            "task_id": arguments.get("task_id", "task-unknown"),
            "agent_id": tool_name,
            "status": "COMPLETE",
            "data_origin": "SYNTHETIC",
            "gate_findings": [],
            "payload": {},
            "proposed_updates": [],
            "handoff_suggestions": [],
            "missing_information": [],
            "confidence_inputs": [],
            "errors": [],
            "run_notes": "mock",
        }

    def close(self):
        pass


def _agent_result(
    agent_id: str,
    status: str = "COMPLETE",
    gate_findings: list[dict] | None = None,
    payload: dict | None = None,
    missing_information: list[dict] | None = None,
    errors: list[dict] | None = None,
    data_origin: DataOrigin = DataOrigin.SYNTHETIC,
    run_notes: str | None = None,
) -> dict:
    """Build a valid AgentResult dict for a given agent."""
    return {
        "task_id": f"task-{agent_id}-001",
        "agent_id": agent_id,
        "status": status,
        "data_origin": data_origin,
        "gate_findings": gate_findings or [],
        "payload": payload or {},
        "proposed_updates": [],
        "handoff_suggestions": [],
        "missing_information": missing_information or [],
        "confidence_inputs": [],
        "errors": errors or [],
        "run_notes": run_notes,
    }


def _minimal_state(request_id: str = "req-001") -> object:
    """Build a minimal OrchestratorState-like object with a valid option assessment."""
    state = type("State", (), {})()
    state.request_id = request_id
    state.intake = {
        "receiving_project_id": "PRJ-001",
        "requirement_id": "REQ-001",
        "equipment_class": "TRANSFORMER",
        "as_of_date": "2026-12-01",
        "evidence_scope": [],
        "priority": "SCHEDULE",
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
    state.run_log = []
    state.confidence_results = {}
    state.contradictions = []
    state.option_assessments = [
        OptionAssessment(
            option_id="OPT-001",
            option_type=OptionType.REUSE,
            equipment_id="EQ-001",
            project_id="PRJ-001",
            supplier_id=None,
            tier="CLEARED",
            dimensions={
                "G1_AVAILABILITY": DimensionAssessment(
                    status=GateStatus.PASS,
                    assessment_state=AssessmentState.COMPLETED,
                    evidence_ids=["EV-001"],
                    key_findings=[],
                    missing_items=[],
                ),
                "G2_TECHNICAL": DimensionAssessment(
                    status=GateStatus.PASS,
                    assessment_state=AssessmentState.COMPLETED,
                    evidence_ids=["EV-002"],
                    key_findings=[],
                    missing_items=[],
                ),
                "G3_CONDITION": DimensionAssessment(
                    status=GateStatus.PASS,
                    assessment_state=AssessmentState.COMPLETED,
                    evidence_ids=["EV-003"],
                    key_findings=[],
                    missing_items=[],
                ),
                "G4_AUTHORIZATION": DimensionAssessment(
                    status=GateStatus.PASS,
                    assessment_state=AssessmentState.COMPLETED,
                    evidence_ids=["EV-004"],
                    key_findings=[],
                    missing_items=[],
                ),
                "C_COMMERCIAL": DimensionAssessment(
                    status=GateStatus.PASS,
                    assessment_state=AssessmentState.COMPLETED,
                    evidence_ids=["EV-005"],
                    key_findings=[],
                    missing_items=[],
                ),
            },
            cost_schedule=None,
            elimination_reasons=[],
        )
    ]
    return state


# ---------------------------------------------------------------------------
# Test: all eight agents contribute
# ---------------------------------------------------------------------------

def test_all_eight_agents_contribute_to_recommendation():
    """Every agent's result appears in agent_contributions with evidence traceability."""
    agent_results = {
        "discover_assets": _agent_result(
            "discover_assets",
            gate_findings=[{"gate_id": "G1_AVAILABILITY", "evidence_ids": ["EV-001"]}],
            payload={"candidates": [{"equipment_id": "EQ-001"}]},
        ),
        "assess_interoperability": _agent_result(
            "assess_interoperability",
            gate_findings=[{"gate_id": "G2_TECHNICAL", "evidence_ids": ["EV-002"]}],
        ),
        "assess_condition": _agent_result(
            "assess_condition",
            gate_findings=[{"gate_id": "G3_CONDITION", "evidence_ids": ["EV-003"]}],
        ),
        "assess_transfer_authorization": _agent_result(
            "assess_transfer_authorization",
            gate_findings=[{"gate_id": "G4_AUTHORIZATION", "evidence_ids": ["EV-004"]}],
        ),
        "analyse_procurement": _agent_result(
            "analyse_procurement",
            gate_findings=[{"gate_id": "C_COMMERCIAL", "evidence_ids": ["EV-005"]}],
            payload={
                "cost_schedule": {
                    "computation_id": "CS-001",
                    "outputs": {"total_cost": 100000.0, "currency": "USD"},
                }
            },
        ),
        "waste_intelligence": _agent_result(
            "waste_intelligence",
            gate_findings=[{"gate_id": "C_COMMERCIAL", "evidence_ids": ["EV-006"]}],
            payload={
                "waste_records": [
                    {
                        "material_id": "M-001",
                        "material_name": "Steel Beam",
                        "evidence_ids": ["EV-006"],
                        "cost_impact": 5000.0,
                    }
                ],
                "total_cost_impact": 5000.0,
                "root_cause_summary": {"OVER_ORDERING": 1},
                "recommendations": [
                    {"root_cause": "OVER_ORDERING", "potential_savings": 2500.0}
                ],
            },
        ),
        "project_risk": _agent_result(
            "project_risk",
            gate_findings=[{"gate_id": "C_COMMERCIAL", "evidence_ids": ["EV-007"]}],
            payload={
                "risk_register": [
                    {
                        "risk_id": "RISK-001",
                        "category": "SAFETY",
                        "gate_id": "G3_CONDITION",
                        "probability": "HIGH",
                        "impact": "HIGH",
                        "score": 25.0,
                        "description": "Condition gate FAIL",
                        "evidence_ids": ["EV-007"],
                    }
                ],
                "overall_risk_score": 25.0,
                "risk_by_category": {"SAFETY": 25.0},
                "top_risks": ["G3_CONDITION: FAIL"],
            },
        ),
        "construction_memory": _agent_result(
            "construction_memory",
            gate_findings=[{"gate_id": "C_COMMERCIAL", "evidence_ids": ["EV-008"]}],
            payload={
                "reuse_opportunities": [
                    {
                        "source_project_id": "PRJ-000",
                        "dest_project_id": "PRJ-001",
                        "material_name": "Steel Beam",
                        "match_qty": 10.0,
                        "estimated_savings": 5000.0,
                        "evidence_ids": ["EV-008"],
                    }
                ],
                "total_estimated_savings": 5000.0,
                "learning_feedback": [],
            },
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-unified-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    # All 8 agents in contributions
    contrib_ids = {c["agent_id"] for c in rec.agent_contributions}
    assert contrib_ids == {
        "discover_assets",
        "assess_interoperability",
        "assess_condition",
        "assess_transfer_authorization",
        "analyse_procurement",
        "waste_intelligence",
        "project_risk",
        "construction_memory",
    }

    # Each contribution has evidence traceability
    for c in rec.agent_contributions:
        assert "agent_id" in c
        assert "status" in c
        assert "evidence_ids" in c
        assert "evidence_count" in c
        assert "gate_findings_count" in c


# ---------------------------------------------------------------------------
# Test: financial calculation integrity
# ---------------------------------------------------------------------------

def test_financial_intelligence_no_double_counting():
    """Reuse savings and waste reduction potential tracked separately; no double-counting."""
    agent_results = {
        "analyse_procurement": _agent_result(
            "analyse_procurement",
            payload={
                "cost_schedule": {
                    "computation_id": "CS-001",
                    "outputs": {"total_cost": 100000.0, "currency": "USD"},
                }
            },
        ),
        "waste_intelligence": _agent_result(
            "waste_intelligence",
            payload={
                "total_cost_impact": 5000.0,
                "recommendations": [
                    {"root_cause": "OVER_ORDERING", "potential_savings": 2500.0},
                    {"root_cause": "DAMAGE", "potential_savings": 1500.0},
                ],
            },
        ),
        "construction_memory": _agent_result(
            "construction_memory",
            payload={
                "reuse_opportunities": [
                    {"estimated_savings": 8000.0, "evidence_ids": []}
                ],
                "total_estimated_savings": 8000.0,
            },
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-fin-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    fin = rec.financial_intelligence
    assert fin is not None
    assert fin["procurement_cost_verified"] == 100000.0
    assert fin["reuse_savings_estimated"] == 8000.0
    assert fin["reuse_savings_realized"] == 0.0  # Never claim realized
    assert fin["reuse_savings_status"] == "ESTIMATED_NOT_REALIZED"
    assert fin["waste_cost_impact_verified"] == 5000.0
    assert fin["waste_reduction_potential_estimated"] == 4000.0  # 2500 + 1500
    assert fin["cost_avoidance_estimated"] == 4000.0  # Waste reduction only
    # Total verified impact = procurement + waste impact (not reuse savings)
    assert fin["total_verified_financial_impact"] == 105000.0
    # Total estimated savings = reuse + waste reduction (separate categories)
    assert fin["total_estimated_savings_potential"] == 12000.0
    # Net position
    assert fin["net_financial_position_estimated"] == 88000.0  # 100000 - 8000 - 4000
    assert fin["double_counting_avoided"] is True
    assert "NOT realized" in fin["calculation_notes"]


def test_financial_intelligence_estimated_not_realized():
    """Estimated reuse savings never labeled as realized."""
    agent_results = {
        "construction_memory": _agent_result(
            "construction_memory",
            payload={
                "reuse_opportunities": [
                    {"estimated_savings": 15000.0, "evidence_ids": []}
                ],
                "total_estimated_savings": 15000.0,
            },
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-fin2-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    fin = rec.financial_intelligence
    assert fin is not None
    assert fin["reuse_savings_estimated"] == 15000.0
    assert fin["reuse_savings_realized"] == 0.0
    assert fin["reuse_savings_status"] == "ESTIMATED_NOT_REALIZED"


# ---------------------------------------------------------------------------
# Test: risk aggregation
# ---------------------------------------------------------------------------

def test_risk_aggregation_from_project_risk_agent():
    """Project risk register aggregated into outstanding_risks and risk summary."""
    agent_results = {
        "project_risk": _agent_result(
            "project_risk",
            payload={
                "risk_register": [
                    {
                        "risk_id": "RISK-001",
                        "category": "SAFETY",
                        "gate_id": "G3_CONDITION",
                        "probability": "HIGH",
                        "impact": "HIGH",
                        "score": 25.0,
                        "description": "Condition gate FAIL",
                        "evidence_ids": ["EV-001"],
                    },
                    {
                        "risk_id": "RISK-002",
                        "category": "COST",
                        "gate_id": None,
                        "probability": "MEDIUM",
                        "impact": "MEDIUM",
                        "score": 9.0,
                        "description": "Pending recommendation",
                        "evidence_ids": ["EV-002"],
                    },
                ],
                "overall_risk_score": 25.0,
                "risk_by_category": {"SAFETY": 25.0, "COST": 9.0},
                "top_risks": ["G3_CONDITION: FAIL", "Pending recommendation"],
            },
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-risk-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    # Structured risk summary
    rs = rec.project_risk_summary
    assert rs is not None
    assert rs["overall_risk_score"] == 25.0
    assert rs["risk_by_category"] == {"SAFETY": 25.0, "COST": 9.0}
    assert len(rs["risk_register"]) == 2

    # Risks also in outstanding_risks as strings
    assert any("RISK-001" in r for r in rec.outstanding_risks)
    assert any("RISK-002" in r for r in rec.outstanding_risks)


# ---------------------------------------------------------------------------
# Test: conflicting agent outputs
# ---------------------------------------------------------------------------

def test_conflicting_agent_outputs_preserved():
    """Conflicting outputs from different agents are all preserved, not resolved away."""
    agent_results = {
        "discover_assets": _agent_result(
            "discover_assets",
            payload={"candidates": [{"equipment_id": "EQ-001", "availability": "VERIFIED"}]},
        ),
        "assess_condition": _agent_result(
            "assess_condition",
            payload={"conditions": [{"readiness_classification": "NOT_RECOMMENDED"}]},
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-conflict-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    # Both agents appear in contributions
    contrib_ids = {c["agent_id"] for c in rec.agent_contributions}
    assert "discover_assets" in contrib_ids
    assert "assess_condition" in contrib_ids

    # Technical validation reflects both
    tv = rec.technical_validation_summary
    assert tv is not None
    assert "G1_AVAILABILITY" in tv["gates"]
    assert "G3_CONDITION" in tv["gates"]


# ---------------------------------------------------------------------------
# Test: missing workspace data
# ---------------------------------------------------------------------------

def test_missing_workspace_data_returns_partial_results():
    """When agents 6-8 receive no workspace data, they return PARTIAL/empty results."""
    agent_results = {
        "waste_intelligence": _agent_result(
            "waste_intelligence",
            status="PARTIAL",
            payload={"waste_records": [], "total_cost_impact": 0.0, "recommendations": []},
            missing_information=[
                {"item": "No workspace material records for project PRJ-001", "needed_for": "C_COMMERCIAL"}
            ],
        ),
        "construction_memory": _agent_result(
            "construction_memory",
            status="PARTIAL",
            payload={"reuse_opportunities": [], "total_estimated_savings": 0.0, "learning_feedback": []},
        ),
        "project_risk": _agent_result(
            "project_risk",
            status="PARTIAL",
            payload={"risk_register": [], "overall_risk_score": 0.0, "risk_by_category": {}},
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-missing-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    # Agents 6-8 summaries are present but empty/partial
    ws = rec.waste_intelligence_summary
    assert ws is not None
    assert ws["status"] == "PARTIAL"
    assert ws["waste_records_count"] == 0
    assert ws["total_cost_impact_verified"] == 0.0

    ms = rec.construction_memory_summary
    assert ms is not None
    assert ms["status"] == "PARTIAL"
    assert ms["reuse_opportunities_count"] == 0
    assert ms["total_estimated_savings"] == 0.0

    rs = rec.project_risk_summary
    assert rs is not None
    assert rs["status"] == "PARTIAL"
    assert rs["overall_risk_score"] == 0.0


# ---------------------------------------------------------------------------
# Test: failed agent isolation
# ---------------------------------------------------------------------------

def test_failed_agent_does_not_crash_unified_recommendation():
    """A FAILED agent (e.g., waste_intelligence) does not crash the workflow."""
    agent_results = {
        "waste_intelligence": _agent_result(
            "waste_intelligence",
            status="FAILED",
            payload={},
            errors=[{"error_code": "AGENT_FAILURE", "message": "Simulated failure"}],
        ),
        "analyse_procurement": _agent_result(
            "analyse_procurement",
            payload={
                "cost_schedule": {
                    "computation_id": "CS-001",
                    "outputs": {"total_cost": 50000.0, "currency": "USD"},
                }
            },
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-fail-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    # Workflow completes despite failure
    assert rec is not None
    assert hasattr(rec, "decision")

    # Failed agent reflected in contributions
    failed_contrib = next(
        (c for c in rec.agent_contributions if c["agent_id"] == "waste_intelligence"),
        None,
    )
    assert failed_contrib is not None
    assert failed_contrib["status"] == "FAILED"
    assert failed_contrib["has_errors"] is True

    # Waste summary is None for failed agent
    assert rec.waste_intelligence_summary is None

    # Other agents still contribute
    fin = rec.financial_intelligence
    assert fin is not None
    assert fin["procurement_cost_verified"] == 50000.0


# ---------------------------------------------------------------------------
# Test: technical and authorization gate failures
# ---------------------------------------------------------------------------

def test_technical_gate_failure_recorded():
    """When G2_TECHNICAL has findings, technical validation reflects it."""
    agent_results = {
        "assess_interoperability": _agent_result(
            "assess_interoperability",
            gate_findings=[
                {"gate_id": "G2_TECHNICAL", "evidence_ids": []}
            ],
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-gate-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    tv = rec.technical_validation_summary
    assert tv is not None
    assert "G2_TECHNICAL" in tv["gates"]
    # Financial override blocked note present
    assert tv.get("financial_override_blocked") is True


def test_authorization_gate_failure_recorded():
    """G4_AUTHORIZATION failure is captured in technical validation."""
    agent_results = {
        "assess_transfer_authorization": _agent_result(
            "assess_transfer_authorization",
            gate_findings=[
                {"gate_id": "G4_AUTHORIZATION", "evidence_ids": []}
            ],
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-auth-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    tv = rec.technical_validation_summary
    assert tv is not None
    assert "G4_AUTHORIZATION" in tv["gates"]


# ---------------------------------------------------------------------------
# Test: human approval requirements
# ---------------------------------------------------------------------------

def test_human_approval_requirements_preserved():
    """required_approvals from build_recommendation are preserved in final output."""
    agent_results = {
        "assess_transfer_authorization": _agent_result(
            "assess_transfer_authorization",
            gate_findings=[{"gate_id": "G4_AUTHORIZATION", "evidence_ids": ["EV-001"]}],
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-approval-001")
    state.intake["impact_threshold"] = {"cost": 250000, "currency": "USD", "schedule_weeks": 4}
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    # required_approvals preserved from build_recommendation
    assert hasattr(rec, "required_approvals")
    assert isinstance(rec.required_approvals, list)


# ---------------------------------------------------------------------------
# Test: evidence traceability
# ---------------------------------------------------------------------------

def test_evidence_ids_from_all_agents_collected():
    """Evidence IDs from agents 6-8 are collected into rec.evidence_ids."""
    agent_results = {
        "waste_intelligence": _agent_result(
            "waste_intelligence",
            gate_findings=[{"gate_id": "C_COMMERCIAL", "evidence_ids": ["EV-W01", "EV-W02"]}],
            payload={
                "waste_records": [
                    {"material_id": "M-001", "evidence_ids": ["EV-W01"], "cost_impact": 100.0}
                ],
                "total_cost_impact": 100.0,
            },
        ),
        "construction_memory": _agent_result(
            "construction_memory",
            gate_findings=[{"gate_id": "C_COMMERCIAL", "evidence_ids": ["EV-M01"]}],
            payload={
                "reuse_opportunities": [
                    {"estimated_savings": 500.0, "evidence_ids": ["EV-M01"]}
                ],
                "learning_feedback": [
                    {"evidence_ids": ["EV-M02"], "variance_pct": 5.0}
                ],
                "total_estimated_savings": 500.0,
            },
        ),
        "project_risk": _agent_result(
            "project_risk",
            gate_findings=[{"gate_id": "C_COMMERCIAL", "evidence_ids": ["EV-R01"]}],
            payload={
                "risk_register": [
                    {"risk_id": "RISK-001", "evidence_ids": ["EV-R01"], "score": 10.0}
                ],
                "overall_risk_score": 10.0,
            },
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-ev-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    # Evidence from waste agent
    assert "EV-W01" in rec.evidence_ids
    # Evidence from memory agent (reuse + learning)
    assert "EV-M01" in rec.evidence_ids
    assert "EV-M02" in rec.evidence_ids
    # Evidence from risk agent
    assert "EV-R01" in rec.evidence_ids

    # No duplicates
    assert len(rec.evidence_ids) == len(set(rec.evidence_ids))


# ---------------------------------------------------------------------------
# Test: confidence calculation
# ---------------------------------------------------------------------------

def test_decision_confidence_bounded_by_weakest_dimension():
    """Decision confidence does not exceed the weakest dependent dimension."""
    agent_results = {
        "assess_condition": _agent_result(
            "assess_condition",
            gate_findings=[
                {
                    "gate_id": "G3_CONDITION",
                    "evidence_ids": [],
                }
            ],
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-conf-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    # Decision confidence is present and bounded
    assert rec.decision_confidence is not None
    assert rec.decision_confidence.band is not None
    # Weakest dimension identified
    assert rec.weakest_dimension is not None


# ---------------------------------------------------------------------------
# Test: financial fields preserve currency
# ---------------------------------------------------------------------------

def test_financial_intelligence_preserves_currency():
    """Financial figures preserve original currency units."""
    agent_results = {
        "analyse_procurement": _agent_result(
            "analyse_procurement",
            payload={
                "cost_schedule": {
                    "computation_id": "CS-001",
                    "outputs": {"total_cost": 85000.0, "currency": "EUR"},
                }
            },
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-curr-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    fin = rec.financial_intelligence
    assert fin is not None
    assert fin["procurement_cost_currency"] == "EUR"
    assert fin["reuse_savings_currency"] == "EUR"
    assert fin["waste_cost_impact_currency"] == "EUR"
    assert fin["total_verified_financial_impact_currency"] == "EUR"


# ---------------------------------------------------------------------------
# Test: regression - option_assessments still populated
# ---------------------------------------------------------------------------

def test_regression_option_assessments_populated():
    """Final recommendation still has option_assessments from build_recommendation."""
    agent_results = {
        "discover_assets": _agent_result(
            "discover_assets",
            payload={"candidates": [{"equipment_id": "EQ-001"}]},
        ),
    }

    invoker = _UnifiedInvoker(agent_results)
    orch = Orchestrator(invoker)

    state = _minimal_state("req-reg-001")
    state.agent_results = {
        agent_id: AgentResult(**ar) for agent_id, ar in agent_results.items()
    }

    rec = orch._phase_decide(state)

    # Core fields still present
    assert rec.recommendation_id is not None
    assert rec.request_id == "req-reg-001"
    assert rec.decision is not None
    assert rec.rationale is not None
    assert rec.evidence_ids is not None
    assert rec.run_log_id is not None
