"""Table-driven tests for the deterministic tool services.

These are the offline golden-number and invariant tests.  If a number here
disagrees with the shared-contract worked example it is a real bug (or a
document bug) and must be reported, not adjusted away.
"""
from __future__ import annotations

import pytest

from buildcycle.store.memory import InMemoryStore, StoreValidationError
from buildcycle.tools import deterministic as tools


def _cmp(operator, required, actual, *, required_unit=None, actual_unit=None, tier="T2", specificity="UNIT_LEVEL", tolerance=None, subject_type="EQUIPMENT"):
    return tools.compare_specifications(
        InMemoryStore(),
        {
            "subject_type": subject_type,
            "comparisons": [
                {
                    "requirement_item_id": "REQ-IT-001",
                    "attribute_key": "x",
                    "operator": operator,
                    "required_value": required,
                    "required_unit": required_unit,
                    "tolerance": tolerance,
                    "candidate_values": [
                        {
                            "value": actual,
                            "unit": actual_unit,
                            "evidence_id": "EV-001",
                            "tier": tier,
                            "specificity": specificity,
                            "verification_status": "UNVERIFIED",
                        }
                    ],
                }
            ],
        },
    )["results"][0]


@pytest.mark.parametrize(
    "operator,required,actual,expected",
    [
        ("EQ", 11, 11, "MATCH"),
        ("EQ", 11, 12, "MISMATCH"),
        ("GTE", 3000, 3150, "MATCH"),
        ("GTE", 3000, 2500, "MISMATCH"),
        ("LTE", 100, 90, "MATCH"),
        ("RANGE", {"min": 10, "max": 15}, 12, "MATCH"),
        ("IN", ["A", "B"], "B", "MATCH"),
        ("EXISTS", "anything", "present", "MATCH"),
    ],
)
def test_comparison_operators(operator, required, actual, expected):
    assert _cmp(operator, required, actual)["result"] == expected


@pytest.mark.parametrize(
    "required_unit,actual,actual_unit,expected_actual",
    [
        ("kV", 11000, "V", 11.0),
        ("kA", 2500, "A", 2.5),
        ("MVA", 1000, "kVA", 1.0),
        ("km", 640000, "m", 640.0),
        ("t", 16800, "kg", 16.8),
    ],
)
def test_unit_conversion_pairs(required_unit, actual, actual_unit, expected_actual):
    row = _cmp("EQ", 0, actual, required_unit=required_unit, actual_unit=actual_unit)
    assert row["normalised"]["actual"] == pytest.approx(expected_actual)


def test_unconvertible_units_are_unchecked():
    row = _cmp("EQ", 11, 11, required_unit="kV", actual_unit="kg")
    assert row["result"] == "UNCHECKED"
    assert row["reason"] == "UNIT_UNCONVERTIBLE"


def test_t3_only_is_unverifiable():
    row = _cmp("EQ", 11, 11, tier="T3")
    assert row["result"] == "UNVERIFIABLE"
    assert row["reason"] == "ONLY_T3_T4_EVIDENCE"


def test_model_level_only_is_unverifiable_for_equipment():
    row = _cmp("EQ", 11, 11, specificity="MODEL_LEVEL")
    assert row["result"] == "UNVERIFIABLE"
    assert row["reason"] == "MODEL_LEVEL_EVIDENCE_ONLY"


def test_free_text_never_produces_mismatch():
    row = _cmp("TEXT_MATCH", "ACME", "Other Corp", tier="T2")
    assert row["result"] == "UNCHECKED"
    assert row["reason"] == "TEXT_NOT_EQUAL_NEEDS_REVIEW"


def test_highest_tier_decides_and_lower_tier_is_alternate():
    store = InMemoryStore()
    result = tools.compare_specifications(
        store,
        {
            "subject_type": "EQUIPMENT",
            "comparisons": [
                {
                    "requirement_item_id": "REQ-IT-001",
                    "operator": "EQ",
                    "required_value": 11,
                    "required_unit": "kV",
                    "candidate_values": [
                        {"value": 11, "unit": "kV", "evidence_id": "EV-T3", "tier": "T3", "specificity": "UNIT_LEVEL"},
                        {"value": 11, "unit": "kV", "evidence_id": "EV-T2", "tier": "T2", "specificity": "UNIT_LEVEL"},
                    ],
                }
            ],
        },
    )["results"][0]
    assert result["result"] == "MATCH"
    assert result["tier_used"] == "T2"
    assert "EV-T2" in result["evidence_ids"]
    assert any(alt["evidence_id"] == "EV-T3" for alt in result["alternates"])


def test_compute_cost_schedule_golden_numbers():
    store = InMemoryStore()
    result = tools.compute_cost_schedule(
        store,
        {
            "mode": "OPTION_PLAN",
            "option_id": "OPT-S1-2",
            "as_of_date": "2026-12-03",
            "currency": "USD",
            "cost_items": [
                {"name": "refurbishment", "amount": 38000, "currency": "USD", "epistemic_status": "EXTRACTED"},
                {"name": "packing_rigging_handling", "amount": 12000, "currency": "USD", "epistemic_status": "ESTIMATED"},
                {"name": "retest_and_reinspection", "amount": 6500, "currency": "USD", "epistemic_status": "ESTIMATED"},
                {"name": "transit_insurance", "amount": 2400, "currency": "USD", "epistemic_status": "ESTIMATED"},
            ],
            "freight_calc": {"weight_tonnes": 16.8, "distance_km": 640, "rate_per_tonne_km": 0.35},
            "schedule_steps": [
                {"step_id": "mobilise", "duration": {"value": 2, "unit": "WEEKS"}, "epistemic_status": "ESTIMATED"},
                {"step_id": "refurbish", "duration": {"value": 3, "unit": "WEEKS"}, "depends_on": ["mobilise"], "epistemic_status": "EXTRACTED"},
                {"step_id": "retest", "duration": {"value": 1, "unit": "WEEKS"}, "depends_on": ["refurbish"], "epistemic_status": "ESTIMATED"},
                {"step_id": "transport", "duration": {"value": 2, "unit": "WEEKS"}, "depends_on": ["retest"], "epistemic_status": "ESTIMATED"},
            ],
        },
    )
    assert result["status"] == "COMPLETE"
    assert result["outputs"]["cost_breakdown"]["freight"] == pytest.approx(3763.2)
    assert result["outputs"]["total_cost"] == pytest.approx(62663.2)
    assert result["outputs"]["duration_weeks"] == pytest.approx(8.0)
    assert result["outputs"]["earliest_on_site_date"] == "2027-01-28"


def test_compute_cost_schedule_delta_against_known_baseline():
    store = InMemoryStore()
    store.save_computation({"computation_id": "CS-S1-OPT4", "outputs": {"total_cost": 1_240_000.0, "duration_weeks": 42}})
    result = tools.compute_cost_schedule(
        store,
        {
            "mode": "OPTION_PLAN",
            "option_id": "OPT-S1-2",
            "as_of_date": "2026-12-03",
            "currency": "USD",
            "baseline_computation_id": "CS-S1-OPT4",
            "cost_items": [
                {"name": "refurbishment", "amount": 38000, "currency": "USD", "epistemic_status": "EXTRACTED"},
                {"name": "packing_rigging_handling", "amount": 12000, "currency": "USD", "epistemic_status": "ESTIMATED"},
                {"name": "retest_and_reinspection", "amount": 6500, "currency": "USD", "epistemic_status": "ESTIMATED"},
                {"name": "transit_insurance", "amount": 2400, "currency": "USD", "epistemic_status": "ESTIMATED"},
            ],
            "freight_calc": {"weight_tonnes": 16.8, "distance_km": 640, "rate_per_tonne_km": 0.35},
            "schedule_steps": [{"step_id": "x", "duration": {"value": 8, "unit": "WEEKS"}}],
        },
    )
    assert result["delta_vs_baseline"]["cost_delta"] == pytest.approx(-1_177_336.8)


def test_compute_cost_schedule_null_duration_is_partial_with_null_outputs():
    store = InMemoryStore()
    result = tools.compute_cost_schedule(
        store,
        {
            "mode": "OPTION_PLAN",
            "option_id": "OPT-NULL",
            "as_of_date": "2026-12-03",
            "currency": "USD",
            "cost_items": [{"name": "equipment", "amount": 1000, "currency": "USD", "epistemic_status": "EXTRACTED"}],
            "schedule_steps": [{"step_id": "delivery", "duration": {"value": None, "unit": "WEEKS"}}],
        },
    )
    assert result["status"] == "PARTIAL"
    assert result["outputs"]["duration_weeks"] is None
    assert result["outputs"]["earliest_on_site_date"] is None


def test_compute_cost_schedule_missing_required_amount_is_null_total():
    store = InMemoryStore()
    result = tools.compute_cost_schedule(
        store,
        {
            "mode": "NORMALISE_QUOTE",
            "option_id": "QUO-X",
            "as_of_date": "2026-12-03",
            "currency": "USD",
            "cost_items": [
                {"name": "equipment", "amount": 1000, "currency": "USD", "epistemic_status": "EXTRACTED"},
                {"name": "taxes", "amount": None, "currency": "USD", "required": True},
            ],
        },
    )
    assert result["status"] == "PARTIAL"
    assert result["outputs"]["total_cost"] is None
    assert result["pending_items"]


def _gate(**overrides):
    item = {"item_id": "REQ-1", "mandatory": True, "checked": True, "best_evidence": {"evidence_id": "EV-1", "tier": "T1", "source_reliability": "HIGH"}}
    base = {
        "gate_id": "G1_AVAILABILITY",
        "determination_mode": "STATUS_PASS",
        "items": [item],
        "independent_agreeing_records": 2,
        "disagreeing_records": 0,
        "technical_uncertainty_flags": [],
        "unresolved_conflict": False,
        "has_t1_verification": True,
        "has_unit_level_evidence": True,
        "agent_failed": False,
    }
    base.update(overrides)
    return base


def test_score_confidence_happy_path_is_high():
    result = tools.score_confidence(InMemoryStore(), {"mode": "GATE", "gate_inputs": [_gate()]})
    assert result["results"][0]["score"] >= 0.80
    assert result["results"][0]["band"] == "HIGH"


def test_score_confidence_caps():
    store = InMemoryStore()
    missing = _gate(items=[{"item_id": "REQ-1", "mandatory": True, "checked": False, "best_evidence": None}])
    assert tools.score_confidence(store, {"mode": "GATE", "gate_inputs": [missing]})["results"][0]["score"] <= 0.49

    no_t12 = _gate(items=[{"item_id": "REQ-1", "mandatory": True, "checked": True, "best_evidence": {"evidence_id": "EV-1", "tier": "T3", "source_reliability": "MEDIUM"}}])
    assert tools.score_confidence(store, {"mode": "GATE", "gate_inputs": [no_t12]})["results"][0]["score"] <= 0.30

    conflict = _gate(unresolved_conflict=True)
    assert tools.score_confidence(store, {"mode": "GATE", "gate_inputs": [conflict]})["results"][0]["score"] <= 0.40

    g1 = _gate(has_t1_verification=False)
    assert tools.score_confidence(store, {"mode": "GATE", "gate_inputs": [g1]})["results"][0]["score"] <= 0.35

    g2 = _gate(gate_id="G2_TECHNICAL", has_unit_level_evidence=False)
    assert tools.score_confidence(store, {"mode": "GATE", "gate_inputs": [g2]})["results"][0]["score"] <= 0.50

    failed = _gate(agent_failed=True)
    assert tools.score_confidence(store, {"mode": "GATE", "gate_inputs": [failed]})["results"][0]["score"] is None


def test_score_confidence_decision_is_minimum():
    store = InMemoryStore()
    result = tools.score_confidence(
        store,
        {
            "mode": "DECISION",
            "dimension_results": [
                {"gate_id": "G1_AVAILABILITY", "score": 0.97, "band": "HIGH"},
                {"gate_id": "C_COMMERCIAL", "score": 0.54, "band": "LOW"},
            ],
        },
    )
    assert result["decision"]["score"] == pytest.approx(0.54)
    assert result["decision"]["bounded_by"] == "C_COMMERCIAL"


def test_propose_update_never_overwrites_verified():
    store = InMemoryStore()
    store.put_record(
        "Equipment",
        "EQ-001",
        {
            "equipment_id": "EQ-001",
            "serial_number": {
                "value": "SN-12345",
                "epistemic_status": "OBSERVED",
                "verification_status": "VERIFIED",
                "evidence_ids": [],
            },
        },
    )
    result = tools.propose_update(
        store,
        {
            "updates": [
                {
                    "entity_type": "Equipment",
                    "entity_id": "EQ-001",
                    "field": "serial_number",
                    "proposed_value": {"value": "SN-99999"},
                }
            ]
        },
    )
    assert result["results"][0]["disposition"] == "CONFLICT_RECORDED"
    assert store.get_record("Equipment", "EQ-001")["record"]["serial_number"]["value"] == "SN-12345"
    assert store.handoffs


def test_create_handoff_deduplicates_open_handoff():
    store = InMemoryStore()
    args = {
        "created_by": "orchestrator",
        "reason_code": "MISSING_TEST_OR_INSPECTION_DOCS",
        "required_role": "SITE_ENGINEER",
        "blocking_gate": "G3_CONDITION",
        "question": "Please provide the missing inspection records.",
        "equipment_ids": ["EQ-001"],
    }
    first = tools.create_handoff(store, args)
    second = tools.create_handoff(store, args)
    assert first["handoff_id"] == second["handoff_id"]
    assert second["deduplicated_of"] == first["handoff_id"]
    with pytest.raises(StoreValidationError):
        tools.create_handoff(store, {**args, "created_by": "discover_assets"})
