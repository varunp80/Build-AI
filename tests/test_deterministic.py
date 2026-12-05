"""Tests for deterministic tools against Scenario 1 expectations."""
import pytest
from decimal import Decimal
from buildcycle.deterministic import (
    compare_specifications_dict,
    compute_cost_schedule,
    score_confidence
)
from buildcycle.models.primitives import (
    EvidenceTier, VerificationStatus, EpistemicStatus, GateId, SourceReliability
)


class TestCompareSpecifications:
    """Test compare_specifications against Scenario 1 requirements."""

    def test_scenario_1_all_match(self):
        """All 7 requirements should MATCH for EQ-SB-MVSG-0001."""
        input_data = {
            "subject_type": "EQUIPMENT",
            "comparisons": [
                {
                    "requirement_item_id": "REQI-S1-01",
                    "attribute_key": "rated_voltage_kv",
                    "operator": "EQ",
                    "required_value": 11,
                    "required_unit": "kV",
                    "tolerance": None,
                    "mandatory": True,
                    "candidate_values": [{
                        "value": 11, "unit": "kV", "evidence_id": "EV-S1-021",
                        "tier": "T1", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                    }]
                },
                {
                    "requirement_item_id": "REQI-S1-02",
                    "attribute_key": "rated_busbar_current_a",
                    "operator": "GTE",
                    "required_value": 3150,
                    "required_unit": "A",
                    "tolerance": None,
                    "mandatory": True,
                    "candidate_values": [{
                        "value": 3150, "unit": "A", "evidence_id": "EV-S1-021",
                        "tier": "T1", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                    }]
                },
                {
                    "requirement_item_id": "REQI-S1-03",
                    "attribute_key": "rated_short_circuit_ka",
                    "operator": "GTE",
                    "required_value": 40,
                    "required_unit": "kA",
                    "tolerance": None,
                    "mandatory": True,
                    "candidate_values": [{
                        "value": 40, "unit": "kA", "evidence_id": "EV-S1-024",
                        "tier": "T2", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                    }]
                },
                {
                    "requirement_item_id": "REQI-S1-04",
                    "attribute_key": "short_circuit_duration_s",
                    "operator": "GTE",
                    "required_value": 3,
                    "required_unit": "s",
                    "tolerance": None,
                    "mandatory": True,
                    "candidate_values": [{
                        "value": 3, "unit": "s", "evidence_id": "EV-S1-024",
                        "tier": "T2", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                    }]
                },
                {
                    "requirement_item_id": "REQI-S1-05",
                    "attribute_key": "frequency_hz",
                    "operator": "EQ",
                    "required_value": 50,
                    "required_unit": "Hz",
                    "tolerance": None,
                    "mandatory": True,
                    "candidate_values": [{
                        "value": 50, "unit": "Hz", "evidence_id": "EV-S1-021",
                        "tier": "T1", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                    }]
                },
                {
                    "requirement_item_id": "REQI-S1-06",
                    "attribute_key": "communications_protocol",
                    "operator": "TEXT_MATCH",
                    "required_value": "IEC 61850",
                    "required_unit": None,
                    "tolerance": None,
                    "mandatory": True,
                    "candidate_values": [{
                        "value": "IEC 61850", "unit": None, "evidence_id": "EV-S1-025",
                        "tier": "T2", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                    }]
                },
                {
                    "requirement_item_id": "REQI-S1-07",
                    "attribute_key": "enclosure_ip_rating",
                    "operator": "TEXT_MATCH",
                    "required_value": "IP4X",
                    "required_unit": None,
                    "tolerance": None,
                    "mandatory": False,
                    "candidate_values": [{
                        "value": "IP4X", "unit": None, "evidence_id": "EV-S1-026",
                        "tier": "T2", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                    }]
                }
            ]
        }

        result = compare_specifications_dict(input_data)
        assert "results" in result
        assert len(result["results"]) == 7

        for r in result["results"]:
            assert r["result"] == "MATCH", f"Expected MATCH for {r['requirement_item_id']}, got {r['result']}"

    def test_no_candidate_values_returns_unchecked(self):
        """No candidate values should return UNCHECKED with NO_VALUE reason."""
        input_data = {
            "subject_type": "EQUIPMENT",
            "comparisons": [{
                "requirement_item_id": "REQI-TEST",
                "attribute_key": "test_attr",
                "operator": "EQ",
                "required_value": 100,
                "required_unit": "A",
                "tolerance": None,
                "mandatory": True,
                "candidate_values": []
            }]
        }

        result = compare_specifications_dict(input_data)
        assert result["results"][0]["result"] == "UNCHECKED"
        assert "NO_VALUE" in result["results"][0]["reason"]

    def test_t3_only_returns_unverifiable(self):
        """T3-only values should return UNVERIFIABLE."""
        input_data = {
            "subject_type": "EQUIPMENT",
            "comparisons": [{
                "requirement_item_id": "REQI-TEST",
                "attribute_key": "test_attr",
                "operator": "EQ",
                "required_value": 100,
                "required_unit": "A",
                "tolerance": None,
                "mandatory": True,
                "candidate_values": [{
                    "value": 100, "unit": "A", "evidence_id": "EV-T3-001",
                    "tier": "T3", "specificity": "UNIT_LEVEL", "verification_status": "UNVERIFIED"
                }]
            }]
        }

        result = compare_specifications_dict(input_data)
        assert result["results"][0]["result"] == "UNVERIFIABLE"

    def test_model_level_only_returns_unverifiable(self):
        """MODEL_LEVEL only should return UNVERIFIABLE for EQUIPMENT subject."""
        input_data = {
            "subject_type": "EQUIPMENT",
            "comparisons": [{
                "requirement_item_id": "REQI-TEST",
                "attribute_key": "test_attr",
                "operator": "EQ",
                "required_value": 100,
                "required_unit": "A",
                "tolerance": None,
                "mandatory": True,
                "candidate_values": [{
                    "value": 100, "unit": "A", "evidence_id": "EV-T2-001",
                    "tier": "T2", "specificity": "MODEL_LEVEL", "verification_status": "VERIFIED"
                }]
            }]
        }

        result = compare_specifications_dict(input_data)
        assert result["results"][0]["result"] == "UNVERIFIABLE"

    def test_conflicting_values_returns_conflicting(self):
        """Two T2 unit-level values that disagree should return CONFLICTING."""
        input_data = {
            "subject_type": "EQUIPMENT",
            "comparisons": [{
                "requirement_item_id": "REQI-TEST",
                "attribute_key": "test_attr",
                "operator": "GTE",
                "required_value": 3150,
                "required_unit": "A",
                "tolerance": None,
                "mandatory": True,
                "candidate_values": [
                    {"value": 2500, "unit": "A", "evidence_id": "EV-T2-001",
                     "tier": "T2", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"},
                    {"value": 3150, "unit": "A", "evidence_id": "EV-T2-002",
                     "tier": "T2", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"}
                ]
            }]
        }

        result = compare_specifications_dict(input_data)
        assert result["results"][0]["result"] == "CONFLICTING"

    def test_quoted_item_supplier_claim_basis(self):
        """QUOTED_ITEM should have basis SUPPLIER_CLAIM."""
        input_data = {
            "subject_type": "QUOTED_ITEM",
            "comparisons": [{
                "requirement_item_id": "REQI-TEST",
                "attribute_key": "test_attr",
                "operator": "EQ",
                "required_value": 100,
                "required_unit": "A",
                "tolerance": None,
                "mandatory": True,
                "candidate_values": [{
                    "value": 100, "unit": "A", "evidence_id": "EV-T2-001",
                    "tier": "T2", "specificity": "MODEL_LEVEL", "verification_status": "VERIFIED"
                }]
            }]
        }

        result = compare_specifications_dict(input_data)
        assert result["results"][0]["basis"] == "SUPPLIER_CLAIM"

    def test_unit_conversion(self):
        """kV to V conversion should work."""
        input_data = {
            "subject_type": "EQUIPMENT",
            "comparisons": [{
                "requirement_item_id": "REQI-TEST",
                "attribute_key": "test_attr",
                "operator": "EQ",
                "required_value": 11000,
                "required_unit": "V",
                "tolerance": None,
                "mandatory": True,
                "candidate_values": [{
                    "value": 11, "unit": "kV", "evidence_id": "EV-T1-001",
                    "tier": "T1", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                }]
            }]
        }

        result = compare_specifications_dict(input_data)
        assert result["results"][0]["result"] == "MATCH"
        assert any("Converted" in note for note in result["results"][0]["conversion_notes"])

    def test_unconvertible_units(self):
        """Unknown unit pairs should return UNCHECKED."""
        input_data = {
            "subject_type": "EQUIPMENT",
            "comparisons": [{
                "requirement_item_id": "REQI-TEST",
                "attribute_key": "test_attr",
                "operator": "EQ",
                "required_value": 100,
                "required_unit": "FOO",
                "tolerance": None,
                "mandatory": True,
                "candidate_values": [{
                    "value": 100, "unit": "BAR", "evidence_id": "EV-T1-001",
                    "tier": "T1", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                }]
            }]
        }

        result = compare_specifications_dict(input_data)
        assert result["results"][0]["result"] == "UNCHECKED"
        assert "UNIT_UNCONVERTIBLE" in result["results"][0]["reason"]

    def test_text_match_case_insensitive(self):
        """TEXT_MATCH should be case-insensitive."""
        input_data = {
            "subject_type": "EQUIPMENT",
            "comparisons": [{
                "requirement_item_id": "REQI-TEST",
                "attribute_key": "test_attr",
                "operator": "TEXT_MATCH",
                "required_value": "IEC 61850",
                "required_unit": None,
                "tolerance": None,
                "mandatory": True,
                "candidate_values": [{
                    "value": "iec 61850", "unit": None, "evidence_id": "EV-T2-001",
                    "tier": "T2", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                }]
            }]
        }

        result = compare_specifications_dict(input_data)
        assert result["results"][0]["result"] == "MATCH"

    def test_text_not_equal_needs_review(self):
        """Different text should return UNCHECKED with NEEDS_REVIEW."""
        input_data = {
            "subject_type": "EQUIPMENT",
            "comparisons": [{
                "requirement_item_id": "REQI-TEST",
                "attribute_key": "test_attr",
                "operator": "TEXT_MATCH",
                "required_value": "IEC 61850",
                "required_unit": None,
                "tolerance": None,
                "mandatory": True,
                "candidate_values": [{
                    "value": "Modbus", "unit": None, "evidence_id": "EV-T2-001",
                    "tier": "T2", "specificity": "UNIT_LEVEL", "verification_status": "VERIFIED"
                }]
            }]
        }

        result = compare_specifications_dict(input_data)
        assert result["results"][0]["result"] == "UNCHECKED"
        assert "TEXT_NOT_EQUAL_NEEDS_REVIEW" in result["results"][0]["reason"]


class TestComputeCostSchedule:
    """Test compute_cost_schedule against Scenario 1 expectations."""

    def test_scenario_1_opt2_complete(self):
        """OPT-S1-2 should compute to COMPLETE with expected totals."""
        input_data = {
            "mode": "OPTION_PLAN",
            "option_id": "OPT-S1-2",
            "option_type": "REFURBISH_AND_REUSE",
            "as_of_date": "2026-12-03",
            "currency": "USD",
            "cost_items": [
                {"name": "refurbishment", "category": "REFURBISHMENT", "amount": 38000, "currency": "USD", "epistemic_status": "EXTRACTED", "evidence_ids": ["EV-S1-040"], "required": True},
                {"name": "packing_rigging_handling", "category": "HANDLING", "amount": 12000, "currency": "USD", "epistemic_status": "ESTIMATED", "evidence_ids": [], "required": True},
                {"name": "retest_and_reinspection", "category": "TESTING", "amount": 6500, "currency": "USD", "epistemic_status": "ESTIMATED", "evidence_ids": [], "required": True},
                {"name": "freight", "category": "FREIGHT", "amount": 3763.2, "currency": "USD", "epistemic_status": "ESTIMATED", "evidence_ids": [], "required": True},
                {"name": "transit_insurance", "category": "INSURANCE", "amount": 2400, "currency": "USD", "epistemic_status": "ESTIMATED", "evidence_ids": [], "required": True}
            ],
            "schedule_steps": [
                {"step_id": "mobilise", "name": "Mobilise", "duration": {"value": 2, "unit": "WEEKS"}, "depends_on": [], "epistemic_status": "ESTIMATED", "evidence_ids": []},
                {"step_id": "refurbish", "name": "Refurbish", "duration": {"value": 3, "unit": "WEEKS"}, "depends_on": ["mobilise"], "epistemic_status": "EXTRACTED", "evidence_ids": ["EV-S1-040"]},
                {"step_id": "retest", "name": "Re-test", "duration": {"value": 1, "unit": "WEEKS"}, "depends_on": ["refurbish"], "epistemic_status": "ESTIMATED", "evidence_ids": []},
                {"step_id": "transport", "name": "Transport", "duration": {"value": 2, "unit": "WEEKS"}, "depends_on": ["retest"], "epistemic_status": "ESTIMATED", "evidence_ids": []}
            ],
            "required_on_site_date": "2027-06-30",
            "decision_by_date": "2026-12-17"
        }

        result = compute_cost_schedule(input_data)

        assert result["status"] == "COMPLETE"
        assert result["option_id"] == "OPT-S1-2"
        assert result["outputs"]["total_cost"] == 62663.2
        assert result["outputs"]["currency"] == "USD"
        assert result["outputs"]["earliest_on_site_date"] == "2027-01-28"
        assert abs(result["outputs"]["duration_weeks"] - 8.0) < 0.1
        assert abs(result["outputs"]["schedule_margin_weeks"] - 21.9) < 0.5
        assert result["outputs"]["output_status_basis"]["total_cost"] == "ESTIMATED"
        assert result["outputs"]["output_status_basis"]["earliest_on_site_date"] == "ESTIMATED"
        assert result["pending_items"] == []

    def test_missing_required_cost_returns_partial(self):
        """Missing required cost item should return PARTIAL."""
        input_data = {
            "mode": "OPTION_PLAN",
            "option_id": "OPT-TEST",
            "as_of_date": "2026-12-03",
            "currency": "USD",
            "cost_items": [
                {"name": "refurbishment", "category": "REFURBISHMENT", "amount": None, "currency": "USD", "epistemic_status": "ESTIMATED", "evidence_ids": [], "required": True}
            ],
            "schedule_steps": [],
            "required_on_site_date": "2027-06-30"
        }

        result = compute_cost_schedule(input_data)
        assert result["status"] == "PARTIAL"
        assert result["outputs"]["total_cost"] is None
        assert any("amount_missing" in p for p in result["pending_items"])

    def test_cycle_detection_returns_error(self):
        """Cyclic dependencies should return VALIDATION_ERROR."""
        input_data = {
            "mode": "OPTION_PLAN",
            "option_id": "OPT-TEST",
            "as_of_date": "2026-12-03",
            "currency": "USD",
            "cost_items": [],
            "schedule_steps": [
                {"step_id": "A", "name": "A", "duration": {"value": 1, "unit": "WEEKS"}, "depends_on": ["B"], "epistemic_status": "ESTIMATED", "evidence_ids": []},
                {"step_id": "B", "name": "B", "duration": {"value": 1, "unit": "WEEKS"}, "depends_on": ["A"], "epistemic_status": "ESTIMATED", "evidence_ids": []}
            ]
        }

        result = compute_cost_schedule(input_data)
        assert result["status"] == "FAILED"
        assert "Cycle" in result["pending_items"][0]


class TestScoreConfidence:
    """Test score_confidence against Scenario 1 expectations."""

    def test_scenario_1_g1_high_confidence(self):
        """G1 should score HIGH (0.97) with T1 verification."""
        input_data = {
            "mode": "GATE",
            "gate_inputs": [{
                "gate_id": "G1_AVAILABILITY",
                "determination_mode": "STATUS_PASS",
                "items": [
                    {"item_id": "identity_corroborated", "mandatory": True, "best_evidence": {"evidence_id": "EV-S1-020", "tier": "T1", "source_reliability": "HIGH"}, "checked": True},
                    {"item_id": "existence_verified", "mandatory": True, "best_evidence": {"evidence_id": "EV-S1-021", "tier": "T1", "source_reliability": "HIGH"}, "checked": True},
                    {"item_id": "availability_confirmed", "mandatory": True, "best_evidence": {"evidence_id": "EV-S1-022", "tier": "T2", "source_reliability": "HIGH"}, "checked": True}
                ],
                "independent_agreeing_records": 3,
                "disagreeing_records": 0,
                "technical_uncertainty_flags": [],
                "unresolved_conflict": False,
                "has_t1_verification": True,
                "has_unit_level_evidence": True,
                "agent_failed": False
            }]
        }

        result = score_confidence(input_data)
        assert result["results"][0]["gate_id"] == "G1_AVAILABILITY"
        assert result["results"][0]["band"] == "HIGH"
        assert abs(result["results"][0]["score"] - 0.97) < 0.02

    def test_scenario_1_c_commercial_low_confidence(self):
        """C_COMMERCIAL should score LOW with mostly ESTIMATED inputs."""
        input_data = {
            "mode": "GATE",
            "gate_inputs": [{
                "gate_id": "C_COMMERCIAL",
                "determination_mode": "STATUS_PASS",
                "items": [
                    {"item_id": "refurbishment_cost", "mandatory": True, "best_evidence": {"evidence_id": "EV-S1-040", "tier": "T2", "source_reliability": "MEDIUM"}, "checked": True},
                    {"item_id": "handling_cost", "mandatory": True, "best_evidence": None, "checked": False},
                    {"item_id": "retest_cost", "mandatory": True, "best_evidence": None, "checked": False},
                    {"item_id": "freight_cost", "mandatory": True, "best_evidence": None, "checked": False},
                    {"item_id": "insurance_cost", "mandatory": True, "best_evidence": None, "checked": False},
                    {"item_id": "mobilisation_duration", "mandatory": True, "best_evidence": None, "checked": False},
                    {"item_id": "refurbish_duration", "mandatory": True, "best_evidence": {"evidence_id": "EV-S1-040", "tier": "T2", "source_reliability": "MEDIUM"}, "checked": True},
                    {"item_id": "retest_duration", "mandatory": True, "best_evidence": None, "checked": False},
                    {"item_id": "transport_duration", "mandatory": True, "best_evidence": None, "checked": False}
                ],
                "independent_agreeing_records": 1,
                "disagreeing_records": 0,
                "technical_uncertainty_flags": [{"flag": "single_source_per_item", "severity": "MEDIUM"}],
                "unresolved_conflict": False,
                "has_t1_verification": False,
                "has_unit_level_evidence": False,
                "agent_failed": False
            }]
        }

        result = score_confidence(input_data)
        assert result["results"][0]["gate_id"] == "C_COMMERCIAL"
        assert result["results"][0]["band"] == "LOW"
        # Score will be low due to missing mandatory items and low evidence quality
        # Exact value depends on formula; verify it's in LOW band (< 0.55)
        assert result["results"][0]["score"] < 0.55
        assert "MISSING_MANDATORY_ITEM" in result["results"][0]["caps_applied"]

    def test_decision_confidence_bounded_by_minimum(self):
        """Decision confidence should be minimum of dependent dimensions."""
        input_data = {
            "mode": "DECISION",
            "dimension_results": [
                {"gate_id": "G1_AVAILABILITY", "score": 0.97, "band": "HIGH", "components": {}, "caps_applied": [], "drivers": [], "calibration_status": "UNCALIBRATED", "score_source": "SCORER_TOOL"},
                {"gate_id": "G2_TECHNICAL", "score": 0.97, "band": "HIGH", "components": {}, "caps_applied": [], "drivers": [], "calibration_status": "UNCALIBRATED", "score_source": "SCORER_TOOL"},
                {"gate_id": "G3_CONDITION", "score": 0.93, "band": "HIGH", "components": {}, "caps_applied": [], "drivers": [], "calibration_status": "UNCALIBRATED", "score_source": "SCORER_TOOL"},
                {"gate_id": "G4_AUTHORIZATION", "score": 0.91, "band": "HIGH", "components": {}, "caps_applied": [], "drivers": [], "calibration_status": "UNCALIBRATED", "score_source": "SCORER_TOOL"},
                {"gate_id": "C_COMMERCIAL", "score": 0.54, "band": "LOW", "components": {}, "caps_applied": ["MISSING_MANDATORY_ITEM"], "drivers": [], "calibration_status": "UNCALIBRATED", "score_source": "SCORER_TOOL"}
            ]
        }

        result = score_confidence(input_data)
        assert result["decision"]["score"] == 0.54
        assert result["decision"]["band"] == "LOW"
        assert result["decision"]["bounded_by"] == "C_COMMERCIAL"

    def test_missing_mandatory_item_cap(self):
        """MISSING_MANDATORY_ITEM cap should limit score to 0.49."""
        input_data = {
            "mode": "GATE",
            "gate_inputs": [{
                "gate_id": "G4_AUTHORIZATION",
                "determination_mode": "STATUS_UNRESOLVED",
                "items": [
                    {"item_id": "owner_consent", "mandatory": True, "best_evidence": None, "checked": False}
                ],
                "independent_agreeing_records": 2,
                "disagreeing_records": 0,
                "technical_uncertainty_flags": [],
                "unresolved_conflict": False,
                "has_t1_verification": False,
                "has_unit_level_evidence": False,
                "agent_failed": False
            }]
        }

        result = score_confidence(input_data)
        assert result["results"][0]["band"] == "LOW"
        assert result["results"][0]["score"] <= 0.49
        assert "MISSING_MANDATORY_ITEM" in result["results"][0]["caps_applied"]

    def test_no_t1_t2_evidence_cap(self):
        """NO_T1_T2_EVIDENCE cap should limit score to 0.30."""
        input_data = {
            "mode": "GATE",
            "gate_inputs": [{
                "gate_id": "G1_AVAILABILITY",
                "determination_mode": "STATUS_PASS",
                "items": [
                    {"item_id": "test", "mandatory": True, "best_evidence": {"evidence_id": "EV-T3-001", "tier": "T3", "source_reliability": "MEDIUM"}, "checked": True}
                ],
                "independent_agreeing_records": 0,
                "disagreeing_records": 0,
                "technical_uncertainty_flags": [],
                "unresolved_conflict": False,
                "has_t1_verification": False,
                "has_unit_level_evidence": False,
                "agent_failed": False
            }]
        }

        result = score_confidence(input_data)
        assert result["results"][0]["score"] <= 0.30
        assert "NO_T1_T2_EVIDENCE" in result["results"][0]["caps_applied"]

    def test_unresolved_conflict_cap(self):
        """UNRESOLVED_CONFLICT cap should limit score to 0.40."""
        input_data = {
            "mode": "GATE",
            "gate_inputs": [{
                "gate_id": "G2_TECHNICAL",
                "determination_mode": "STATUS_UNRESOLVED",
                "items": [
                    {"item_id": "test", "mandatory": True, "best_evidence": {"evidence_id": "EV-T2-001", "tier": "T2", "source_reliability": "HIGH"}, "checked": True}
                ],
                "independent_agreeing_records": 1,
                "disagreeing_records": 1,
                "technical_uncertainty_flags": [],
                "unresolved_conflict": True,
                "has_t1_verification": False,
                "has_unit_level_evidence": True,
                "agent_failed": False
            }]
        }

        result = score_confidence(input_data)
        assert result["results"][0]["score"] <= 0.40
        assert "UNRESOLVED_CONFLICT" in result["results"][0]["caps_applied"]

    def test_g1_no_t1_verification_cap(self):
        """G1 without T1 verification should be capped at 0.35."""
        input_data = {
            "mode": "GATE",
            "gate_inputs": [{
                "gate_id": "G1_AVAILABILITY",
                "determination_mode": "STATUS_PASS",
                "items": [
                    {"item_id": "test", "mandatory": True, "best_evidence": {"evidence_id": "EV-T2-001", "tier": "T2", "source_reliability": "HIGH"}, "checked": True}
                ],
                "independent_agreeing_records": 2,
                "disagreeing_records": 0,
                "technical_uncertainty_flags": [],
                "unresolved_conflict": False,
                "has_t1_verification": False,
                "has_unit_level_evidence": True,
                "agent_failed": False
            }]
        }

        result = score_confidence(input_data)
        assert result["results"][0]["score"] <= 0.35
        assert "G1_NO_T1_VERIFICATION" in result["results"][0]["caps_applied"]

    def test_g2_no_unit_level_evidence_cap(self):
        """G2 without unit-level evidence should be capped at 0.50."""
        input_data = {
            "mode": "GATE",
            "gate_inputs": [{
                "gate_id": "G2_TECHNICAL",
                "determination_mode": "STATUS_PASS",
                "items": [
                    {"item_id": "test", "mandatory": True, "best_evidence": {"evidence_id": "EV-T2-001", "tier": "T2", "source_reliability": "HIGH"}, "checked": True}
                ],
                "independent_agreeing_records": 1,
                "disagreeing_records": 0,
                "technical_uncertainty_flags": [],
                "unresolved_conflict": False,
                "has_t1_verification": True,
                "has_unit_level_evidence": False,
                "agent_failed": False
            }]
        }

        result = score_confidence(input_data)
        assert result["results"][0]["score"] <= 0.50
        assert "G2_NO_UNIT_LEVEL_EVIDENCE" in result["results"][0]["caps_applied"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])