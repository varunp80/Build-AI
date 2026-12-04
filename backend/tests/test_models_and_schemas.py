"""Tests for canonical Pydantic models, JSON Schema v1.1 validation, and P1-P9 invariants."""

from __future__ import annotations

import copy
import uuid

import pytest
from pydantic import ValidationError

from app.models import (
    AgentRequest,
    AgentResult,
    ConfidenceItem,
    Equipment,
    FinalRecommendation,
    OptionAssessment,
    Quantity,
)
from app.schemas import SCHEMA_VERSION, get_schema_bundle, validate_schema
from app.store.services import BuildCycleStore


def _base_meta() -> dict:
    return {
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": "2026-12-03T09:00:00Z",
        "updated_at": "2026-12-03T09:00:00Z",
    }


def _valid_conf_result(gate_id: str, score: float | None = 0.90, band: str = "HIGH", caps: list[str] | None = None) -> dict:
    return {
        "gate_id": gate_id,
        "score": score,
        "band": band,
        "components": {"evidence_quality": 0.95, "completeness": 1.0, "agreement": 1.0, "uncertainty": 1.0},
        "caps_applied": caps or [],
        "drivers": ["Test driver"],
        "calibration_status": "UNCALIBRATED",
        "score_source": "SCORER_TOOL",
    }


def _valid_option(
    option_id: str = "OPT-S1-2",
    tier: str = "CLEARED",
    elim: list[str] | None = None,
    c_status: str = "PASS",
    g3_status: str = "PASS",
) -> dict:
    return {
        "option_id": option_id,
        "option_type": "REFURBISH_AND_REUSE",
        "equipment_id": "EQ-SB-MVSG-0001",
        "project_id": "PRJ-SITE-A",
        "supplier_id": None,
        "tier": tier,
        "elimination_reasons": elim if elim is not None else [],
        "dimensions": {
            "G1_AVAILABILITY": {
                "status": "PASS",
                "assessment_state": "COMPLETED",
                "confidence": _valid_conf_result("G1_AVAILABILITY", 0.97, "HIGH"),
                "evidence_ids": ["EV-000001"],
                "key_findings": ["Verified"],
                "missing_items": [],
            },
            "G2_TECHNICAL": {
                "status": "PASS",
                "assessment_state": "COMPLETED",
                "confidence": _valid_conf_result("G2_TECHNICAL", 0.97, "HIGH"),
                "evidence_ids": ["EV-000001"],
                "key_findings": ["Matches"],
                "missing_items": [],
            },
            "G3_CONDITION": {
                "status": g3_status,
                "assessment_state": "COMPLETED",
                "confidence": _valid_conf_result("G3_CONDITION", 0.93, "HIGH"),
                "evidence_ids": ["EV-000001"],
                "key_findings": ["Scoped"],
                "missing_items": [],
            },
            "G4_AUTHORIZATION": {
                "status": "PASS",
                "assessment_state": "COMPLETED",
                "confidence": _valid_conf_result("G4_AUTHORIZATION", 0.91, "HIGH"),
                "evidence_ids": ["EV-000001"],
                "key_findings": ["Consented"],
                "missing_items": [],
            },
            "C_COMMERCIAL": {
                "status": c_status,
                "assessment_state": "COMPLETED",
                "confidence": _valid_conf_result("C_COMMERCIAL", 0.54, "LOW"),
                "evidence_ids": ["EV-000001"],
                "key_findings": ["Estimated cost"],
                "missing_items": [],
            },
        },
        "cost_schedule": None,
    }


def _valid_recommendation(option: dict | None = None) -> dict:
    opt = option or _valid_option()
    return {
        "recommendation_id": "REC-S1-001",
        "request_id": "req-001",
        "generated_at": "2026-12-03T10:00:00Z",
        "decision": "REQUEST_HUMAN_APPROVAL",
        "proposed_action": "REFURBISH_AND_REUSE",
        "recommended_option_id": opt["option_id"] if opt["tier"] == "CLEARED" else None,
        "equipment_ids": ["EQ-SB-MVSG-0001"],
        "project_ids": ["PRJ-SITE-A", "PRJ-SITE-B"],
        "supplier_ids": [],
        "rationale": "Synthetic test rationale",
        "option_assessments": [opt],
        "ranked_option_ids": [opt["option_id"]],
        "lowest_cost_option_id": opt["option_id"],
        "weakest_dimension": {"option_id": opt["option_id"], "gate_id": "C_COMMERCIAL", "band": "LOW", "score": 0.54},
        "decision_confidence": {"score": 0.54, "band": "LOW", "bounded_by": "C_COMMERCIAL"},
        "outstanding_risks": [],
        "unresolved_contradictions": [],
        "required_approvals": [],
        "parallel_resolution_plan": [],
        "assumptions": [],
        "handoff_ids": [],
        "evidence_ids": ["EV-000001"],
        "data_origins_present": ["SYNTHETIC"],
        "synthetic_data_notice": "Synthetic demonstration data only.",
        "no_action_authorised": True,
    }


def test_schema_version_and_bundle():
    bundle = get_schema_bundle()
    assert SCHEMA_VERSION == "1.1"
    assert bundle["$id"] == "https://buildcycle.example/schema/v1.1/bundle.json"
    assert "AgentRequest" in bundle["$defs"]
    assert "quotation_ids" in bundle["$defs"]["AgentRequest"]["properties"]
    assert "elimination_reasons" in bundle["$defs"]["OptionAssessment"]["properties"]


def test_p1_agent_request_quotation_ids_and_additional_properties():
    req_data = {
        "task_id": str(uuid.uuid4()),
        "correlation_id": str(uuid.uuid4()),
        "idempotency_key": "run-key-0001",
        "agent_id": "assess_interoperability",
        "option_type": "PROCURE_NEW",
        "quotation_ids": ["QUO-S1-1"],
        "data_origin": "SYNTHETIC",
        "deadline_ms": 30000,
    }
    model = AgentRequest.model_validate(req_data)
    dumped = model.model_dump(mode="json", exclude_unset=True)
    assert dumped["quotation_ids"] == ["QUO-S1-1"]
    res = validate_schema("AgentRequest", dumped)
    assert res["valid"] is True

    bad = dict(dumped)
    bad["unexpected_field"] = "nope"
    assert validate_schema("AgentRequest", bad)["valid"] is False
    with pytest.raises(ValidationError):
        AgentRequest.model_validate(bad)


def test_null_vs_omitted_semantics_and_invalid_ids():
    eq_data = {
        **_base_meta(),
        "equipment_id": "EQ-SB-MVSG-0001",
        "equipment_class": "MV_SWITCHGEAR",
        "record_status": "ACTIVE",
        "recorded_project_id": None,
    }
    eq = Equipment.model_validate(eq_data)
    dumped = eq.model_dump(mode="json", exclude_unset=True)
    assert "recorded_project_id" in dumped and dumped["recorded_project_id"] is None
    assert "equipment_subtype" not in dumped
    assert validate_schema("Equipment", dumped)["valid"] is True

    bad_id = dict(dumped)
    bad_id["equipment_id"] = "INVALID-1"
    res = validate_schema("Equipment", bad_id)
    assert res["valid"] is False


def test_attr_epistemic_and_verification_rules():
    # EXTRACTED without evidence_ids fails
    bad_attr = {"value": 11, "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": []}
    assert validate_schema("Attr", bad_attr)["valid"] is False

    # INFERRED requires premises
    bad_inf = {"value": 11, "epistemic_status": "INFERRED", "verification_status": "UNVERIFIED", "evidence_ids": ["EV-000001"]}
    assert validate_schema("Attr", bad_inf)["valid"] is False

    # VERIFIED requires verification_event_id and >=1 evidence_id
    bad_ver = {"value": 11, "epistemic_status": "OBSERVED", "verification_status": "VERIFIED", "evidence_ids": ["EV-000001"]}
    res = validate_schema("Attr", bad_ver)
    assert res["valid"] is False


def test_p2_p3_option_tiers_and_elimination_reasons():
    cleared = _valid_option(tier="CLEARED", elim=[])
    assert validate_schema("OptionAssessment", cleared)["valid"] is True

    # P3: commercial FAIL must eliminate; cannot be CONDITIONAL
    bad_cond = _valid_option(tier="CONDITIONAL", elim=[], c_status="FAIL")
    res = validate_schema("OptionAssessment", bad_cond)
    assert res["valid"] is False
    assert any(v["rule_id"] == "P3_OPTION_TIER_CONDITIONAL" for v in res["invariant_violations"])

    # P2: ELIMINATED must list every failing dimension
    elim_ok = _valid_option(tier="ELIMINATED", elim=["G3_CONDITION", "C_COMMERCIAL"], g3_status="FAIL", c_status="FAIL")
    assert validate_schema("OptionAssessment", elim_ok)["valid"] is True

    elim_missing = _valid_option(tier="ELIMINATED", elim=["G3_CONDITION"], g3_status="FAIL", c_status="FAIL")
    res2 = validate_schema("OptionAssessment", elim_missing)
    assert res2["valid"] is False
    assert any(v["rule_id"] == "P2_ELIMINATION_REASONS" for v in res2["invariant_violations"])


def test_p6_confidence_item_checked_semantics():
    bad_checked = {
        "item_id": "owner_consent_record",
        "mandatory": True,
        "best_evidence": None,
        "checked": True,
    }
    res = validate_schema("ConfidenceItem", bad_checked)
    assert res["valid"] is False
    assert any(v["rule_id"] == "P6_CONFIDENCE_ITEM_CHECKED" for v in res["invariant_violations"])
    with pytest.raises(ValidationError):
        ConfidenceItem.model_validate(bad_checked)

    ok_unchecked = {
        "item_id": "owner_consent_record",
        "mandatory": True,
        "best_evidence": None,
        "checked": False,
    }
    assert validate_schema("ConfidenceItem", ok_unchecked)["valid"] is True


def test_p4_and_p9_final_recommendation_invariants():
    # Valid recommendation
    rec = _valid_recommendation()
    assert validate_schema("FinalRecommendation", rec)["valid"] is True

    # P4: recommended_option_id non-null when option is CONDITIONAL -> fails
    cond_opt = copy.deepcopy(_valid_option(tier="CONDITIONAL", elim=[], c_status="UNRESOLVED"))
    bad_rec = _valid_recommendation(cond_opt)
    bad_rec["recommended_option_id"] = cond_opt["option_id"]
    res = validate_schema("FinalRecommendation", bad_rec)
    assert res["valid"] is False
    assert any(v["rule_id"] == "P4_RECOMMENDED_OPTION_TIER" for v in res["invariant_violations"])

    # P9.6: decision_confidence.score exceeds min dimension score -> fails
    bad_conf = _valid_recommendation()
    bad_conf["decision_confidence"]["score"] = 0.90
    res2 = validate_schema("FinalRecommendation", bad_conf)
    assert res2["valid"] is False
    assert any(v["rule_id"] == "P9_DECISION_CONFIDENCE_BOUNDED" for v in res2["invariant_violations"])

    # P9.1: REUSE decision with LOW confidence on C_COMMERCIAL -> fails
    bad_reuse = _valid_recommendation()
    bad_reuse["decision"] = "REFURBISH_AND_REUSE"
    res3 = validate_schema("FinalRecommendation", bad_reuse)
    assert res3["valid"] is False
    assert any(v["rule_id"] == "P9_REUSE_REQUIRES_CONFIDENCE_BAND" for v in res3["invariant_violations"])

    # P9.3: PASS with NO_T1_T2_EVIDENCE cap -> fails
    bad_cap = _valid_recommendation()
    bad_cap["option_assessments"][0]["dimensions"]["G4_AUTHORIZATION"]["confidence"]["caps_applied"] = ["NO_T1_T2_EVIDENCE"]
    res4 = validate_schema("FinalRecommendation", bad_cap)
    assert res4["valid"] is False
    assert any(v["rule_id"] == "P9_NO_PASS_ON_T3_T4" for v in res4["invariant_violations"])

    # P9.9: SYNTHETIC without synthetic_data_notice -> fails
    bad_syn = _valid_recommendation()
    bad_syn["synthetic_data_notice"] = None
    assert validate_schema("FinalRecommendation", bad_syn)["valid"] is False

    # P9.8: composite score rejected by additionalProperties=false
    bad_comp = _valid_recommendation()
    bad_comp["composite_reuse_score"] = 0.85
    assert validate_schema("FinalRecommendation", bad_comp)["valid"] is False


def test_p9_store_backed_evidence_and_agent_result_invariants():
    store = BuildCycleStore(":memory:")
    try:
        rec = _valid_recommendation()
        # EV-000001 is not registered in this empty store -> store-backed check must flag P9_EVIDENCE_IDS_RESOLVE
        res = store.validate_schema("FinalRecommendation", rec, run_invariants=True, check_store_refs=True)
        assert res["valid"] is False
        assert any(v["rule_id"] == "P9_EVIDENCE_IDS_RESOLVE" for v in res["invariant_violations"])

        # AgentResult with status inside gate_findings is rejected
        bad_agent_res = {
            "task_id": str(uuid.uuid4()),
            "agent_id": "assess_condition",
            "status": "COMPLETE",
            "data_origin": "SYNTHETIC",
            "gate_findings": [{
                "gate_id": "G3_CONDITION",
                "status": "PASS",
                "checked": [],
                "not_checked": [],
                "findings": [],
                "evidence_ids": [],
            }],
            "payload": {"conditions": []},
            "proposed_updates": [],
            "handoff_suggestions": [],
            "missing_information": [],
            "confidence_inputs": [],
            "errors": [],
            "run_notes": "test",
        }
        res_ag = validate_schema("AgentResult", bad_agent_res)
        assert res_ag["valid"] is False
        assert any(v["rule_id"] == "P9_NO_GATE_STATUS_IN_AGENT_RESULT" for v in res_ag["invariant_violations"])
    finally:
        store.close()
