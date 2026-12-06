"""Scenario 1 Test Fixtures - Site A / Site B Switchgear Demonstration."""
from datetime import date, datetime
from decimal import Decimal

# Policy fixture
SCENARIO_1_POLICY = {
    "as_of_date": "2026-12-03",
    "physical_verification_max_age_days": 30,
    "inspection_validity_days": 180,
    "engineering_signoff_required_classes": ["MV_SWITCHGEAR", "LV_SWITCHGEAR", "TRANSFORMER", "UPS", "DIESEL_GENERATOR"],
    "min_gate_confidence_band": "MEDIUM",
    "human_approval_impact_threshold": {"cost": 250000, "currency": "USD", "schedule_weeks": 4}
}

# Requirement fixture
SCENARIO_1_REQUIREMENT = {
    "requirement_id": "REQ-S1-SITEA-MV",
    "project_id": "PRJ-SITE-A",
    "equipment_class": "MV_SWITCHGEAR",
    "quantity": 1,
    "items": [
        {"requirement_item_id": "REQI-S1-01", "attribute_key": "rated_voltage_kv", "operator": "EQ", "required_value": 11, "unit": "kV", "mandatory": True},
        {"requirement_item_id": "REQI-S1-02", "attribute_key": "rated_busbar_current_a", "operator": "GTE", "required_value": 3150, "unit": "A", "mandatory": True},
        {"requirement_item_id": "REQI-S1-03", "attribute_key": "rated_short_circuit_ka", "operator": "GTE", "required_value": 40, "unit": "kA", "mandatory": True},
        {"requirement_item_id": "REQI-S1-04", "attribute_key": "short_circuit_duration_s", "operator": "GTE", "required_value": 3, "unit": "s", "mandatory": True},
        {"requirement_item_id": "REQI-S1-05", "attribute_key": "frequency_hz", "operator": "EQ", "required_value": 50, "unit": "Hz", "mandatory": True},
        {"requirement_item_id": "REQI-S1-06", "attribute_key": "communications_protocol", "operator": "TEXT_MATCH", "required_value": "IEC 61850", "unit": None, "mandatory": True},
        {"requirement_item_id": "REQI-S1-07", "attribute_key": "enclosure_ip_rating", "operator": "TEXT_MATCH", "required_value": "IP4X", "unit": None, "mandatory": False}
    ],
    "required_on_site_date": "2027-06-30",
    "decision_by_date": "2026-12-17",
    "priority": "SCHEDULE",
    "engineering_signoff_required": True,
    "record_version": 1,
    "data_origin": "SYNTHETIC",
    "created_at": "2026-11-02T09:00:00Z",
    "updated_at": "2026-11-02T09:00:00Z"
}

# Orchestrator input
SCENARIO_1_ORCHESTRATOR_INPUT = {
    "request_text": "Site A needs an 11 kV MV switchgear lineup (3150 A, 40 kA for 3 s, IEC 61850) on site by 2027-06-30. The quoted new-build lead time is 40 weeks. Site B lists switchgear as surplus. Should we reuse, transfer, refurbish or procure new?",
    "receiving_project_id": "PRJ-SITE-A",
    "requirement_id": "REQ-S1-SITEA-MV",
    "equipment_class": "MV_SWITCHGEAR",
    "evidence_scope": [
        "DOC-S1-REQ", "DOC-S1-AR", "DOC-S1-WH", "DOC-S1-PO", "DOC-S1-VERIF",
        "DOC-S1-REL", "DOC-S1-FAT", "DOC-S1-INSP", "DOC-S1-STORE", "DOC-S1-SVC",
        "DOC-S1-WARR", "DOC-S1-ENGSIGN", "DOC-S1-CONTRACT", "DOC-S1-OWNREC",
        "DOC-S1-CONSENT", "DOC-S1-HO2", "DOC-S1-Q1", "DOC-S1-Q2", "DOC-S1-Q3"
    ],
    "policy_overrides": {"human_approval_impact_threshold": {"cost": 250000, "currency": "USD", "schedule_weeks": 4}},
    "idempotency_key": "s1-baseline-run-01"
}

# Expected agent outputs (for validation)

# Agent 1: discover_assets
SCENARIO_1_AGENT1_OUTPUT = {
    "candidates": [
        {
            "equipment_id": "EQ-SB-MVSG-0001",
            "asset_record_ids": ["AR-S1-014", "AR-S1-WH03", "AR-S1-PO07"],
            "identification_status": "IDENTITY_CORROBORATED",
            "identification_basis": [
                "T1 nameplate EV-S1-021 matches AR-S1-014 on manufacturer, model, serial",
                "AR-S1-PO07 agrees on model and serial"
            ],
            "existence_status": "VERIFIED",
            "existence_evidence_ids": ["EV-S1-020", "EV-S1-021"],
            "availability_status": "RELEASE_CONFIRMED",
            "availability_evidence_ids": ["EV-S1-022"],
            "record_quality_flags": ["DUPLICATE"]
        },
        {
            "equipment_id": "EQ-SB-MVSG-0002",
            "asset_record_ids": ["AR-S1-015"],
            "identification_status": "DOCUMENT_IDENTIFIED",
            "existence_status": "REFUTED",
            "existence_evidence_ids": ["EV-S1-030"],
            "availability_status": "COMMITTED_ELSEWHERE",
            "availability_evidence_ids": ["EV-S1-030"],
            "record_quality_flags": ["CONTRADICTORY"]
        }
    ]
}

# Agent 2: assess_interoperability for EQ-SB-MVSG-0001
SCENARIO_1_AGENT2_INTEROP_OUTPUT = {
    "requirement_results": [
        {"requirement_item_id": "REQI-S1-01", "equipment_id": "EQ-SB-MVSG-0001", "required": 11, "actual": 11, "unit": "kV", "tool_result": "MATCH", "evidence_ids": ["EV-S1-021"], "evidence_tier": "T1", "specificity": "UNIT_LEVEL"},
        {"requirement_item_id": "REQI-S1-02", "equipment_id": "EQ-SB-MVSG-0001", "required": 3150, "actual": 3150, "unit": "A", "tool_result": "MATCH", "evidence_ids": ["EV-S1-021"], "evidence_tier": "T1", "specificity": "UNIT_LEVEL"},
        {"requirement_item_id": "REQI-S1-03", "equipment_id": "EQ-SB-MVSG-0001", "required": 40, "actual": 40, "unit": "kA", "tool_result": "MATCH", "evidence_ids": ["EV-S1-024"], "evidence_tier": "T2", "specificity": "UNIT_LEVEL"},
        {"requirement_item_id": "REQI-S1-04", "equipment_id": "EQ-SB-MVSG-0001", "required": 3, "actual": 3, "unit": "s", "tool_result": "MATCH", "evidence_ids": ["EV-S1-024"], "evidence_tier": "T2", "specificity": "UNIT_LEVEL"},
        {"requirement_item_id": "REQI-S1-05", "equipment_id": "EQ-SB-MVSG-0001", "required": 50, "actual": 50, "unit": "Hz", "tool_result": "MATCH", "evidence_ids": ["EV-S1-021"], "evidence_tier": "T1", "specificity": "UNIT_LEVEL"},
        {"requirement_item_id": "REQI-S1-06", "equipment_id": "EQ-SB-MVSG-0001", "required": "IEC 61850", "actual": "IEC 61850", "unit": None, "tool_result": "MATCH", "evidence_ids": ["EV-S1-025"], "evidence_tier": "T2", "specificity": "UNIT_LEVEL"},
        {"requirement_item_id": "REQI-S1-07", "equipment_id": "EQ-SB-MVSG-0001", "required": "IP4X", "actual": "IP4X", "unit": None, "tool_result": "MATCH", "evidence_ids": ["EV-S1-026"], "evidence_tier": "T2", "specificity": "UNIT_LEVEL"}
    ],
    "interoperability": [{"equipment_id": "EQ-SB-MVSG-0001", "interoperability_class": "EXACT_MATCH"}],
    "engineering_review_flags": [],
    "advisory_checks": []
}

# Agent 3: assess_condition for EQ-SB-MVSG-0001
SCENARIO_1_AGENT3_OUTPUT = {
    "conditions": [{
        "equipment_id": "EQ-SB-MVSG-0001",
        "readiness_classification": "REQUIRES_REFURBISHMENT",
        "lifecycle_state": "STORED_NEVER_INSTALLED",
        "defects": [
            {"description": "Surface corrosion, panels 4 and 5", "basis": "EVIDENCED", "evidence_ids": ["EV-S1-033"]},
            {"description": "Operating mechanism lubrication overdue, three breakers", "basis": "EVIDENCED", "evidence_ids": ["EV-S1-034"]},
            {"description": "Low insulation resistance, bus section 2", "basis": "EVIDENCED", "evidence_ids": ["EV-S1-035"]}
        ],
        "refurbishment_scope": [{
            "defect_ref": "all three defects",
            "scope_description": "Clean and repaint, service mechanisms, clean bus section 2",
            "required_retest": ["insulation resistance", "partial discharge", "mechanical operation"],
            "documented_cost": {"value": 38000, "unit": "USD", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": ["EV-S1-040"]},
            "documented_duration": {"value": 3, "unit": "weeks", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": ["EV-S1-040"]}
        }],
        "warranty_report": {
            "warranty_documented": "YES",
            "expiry": "2027-05-31",
            "relocation_conditions_as_written": ["Relocation work must be performed or witnessed by a manufacturer-authorised engineer"],
            "evidence_ids": ["EV-S1-041"]
        }
    }]
}

# Agent 4: assess_transfer_authorization for EQ-SB-MVSG-0001
SCENARIO_1_AGENT4_OUTPUT = {
    "authorizations": [{
        "equipment_id": "EQ-SB-MVSG-0001",
        "ownership": {"ownership_class": "OWNER_FURNISHED", "flags": ["WARRANTY"]},
        "authorization": {
            "authorization_state": "AUTHORIZATION_RECORDED",
            "to_project_id": "PRJ-SITE-A",
            "required_approvers": [{
                "party": "Synthetic Owner Ltd",
                "role": "OWNER",
                "basis": "DOCUMENTED_REQUIREMENT",
                "basis_document_id": "DOC-S1-CONTRACT",
                "clause": "14.3"
            }],
            "approvals": [{
                "party": "Synthetic Owner Ltd",
                "status": "GRANTED",
                "document_id": "DOC-S1-CONSENT",
                "issued_at": "2026-11-30T10:00:00Z",
                "covers_equipment_id": "EQ-SB-MVSG-0001",
                "covers_project_id": "PRJ-SITE-A",
                "conditions": ["Relocation commissioning witnessed by a manufacturer-authorised service engineer"]
            }]
        }
    }]
}

# Agent 5: analyse_procurement
SCENARIO_1_AGENT5_OUTPUT = {
    "normalised_quotes": [
        {"quotation_id": "QUO-S1-1", "currency": "USD", "normalisation_inputs": [], "computation_id": "CS-Q1", "comparable": True},
        {"quotation_id": "QUO-S1-2", "currency": "USD", "normalisation_inputs": [], "computation_id": "CS-Q2", "comparable": True},
        {"quotation_id": "QUO-S1-3", "currency": "USD", "normalisation_inputs": [], "computation_id": "CS-Q3", "comparable": True}
    ],
    "level_matrix": {},
    "scope_gaps": [],
    "quoted_delivery": [
        {"quotation_id": "QUO-S1-1", "quoted_delivery": {"value": 40, "unit": "WEEKS", "starting_event": "order and advance payment", "evidence_ids": ["EV-S1-Q1"]}},
        {"quotation_id": "QUO-S1-2", "quoted_delivery": {"value": 44, "unit": "WEEKS", "starting_event": "order", "evidence_ids": ["EV-S1-Q2"]}},
        {"quotation_id": "QUO-S1-3", "quoted_delivery": {"value": 38, "unit": "WEEKS", "starting_event": "order", "evidence_ids": ["EV-S1-Q3"]}}
    ],
    "predicted_lead_time": None,
    "supplier_evidence_summary": [],
    "commercial_risks": [],
    "offered_equipment_specs": [],
    "missing_quotation_details": ["taxes", "freight", "installation"]
}

# Expected cost schedule for OPT-S1-2 (REFURBISH_AND_REUSE)
SCENARIO_1_COST_OPT2 = {
    "computation_id": "CS-S1-OPT2",
    "option_id": "OPT-S1-2",
    "status": "COMPLETE",
    "inputs": [
        {"name": "refurbishment", "value": 38000, "unit": "USD", "epistemic_status": "EXTRACTED", "evidence_ids": ["EV-S1-040"]},
        {"name": "packing_rigging_handling", "value": 12000, "unit": "USD", "epistemic_status": "ESTIMATED"},
        {"name": "retest_and_reinspection", "value": 6500, "unit": "USD", "epistemic_status": "ESTIMATED"},
        {"name": "freight", "value": 3763.2, "unit": "USD", "epistemic_status": "ESTIMATED"},
        {"name": "transit_insurance", "value": 2400, "unit": "USD", "epistemic_status": "ESTIMATED"}
    ],
    "outputs": {
        "total_cost": 62663.2,
        "currency": "USD",
        "earliest_on_site_date": "2027-01-28",
        "duration_weeks": 8,
        "schedule_margin_weeks": 21.9,
        "output_status_basis": {"total_cost": "ESTIMATED", "earliest_on_site_date": "ESTIMATED"},
        "delta_vs_baseline": {"cost": {"value": -1177336.8, "basis": "known_subtotal", "baseline_incomplete": True}}
    },
    "pending_items": []
}

# Expected FinalRecommendation key fields
SCENARIO_1_EXPECTED_DECISION = {
    "decision": "REQUEST_HUMAN_APPROVAL",
    "proposed_action": "REFURBISH_AND_REUSE",
    "recommended_option_id": "OPT-S1-2",
    "weakest_dimension": {"option_id": "OPT-S1-2", "gate_id": "C_COMMERCIAL", "band": "LOW", "score": 0.54},
    "decision_confidence": {"score": 0.54, "band": "LOW", "bounded_by": "C_COMMERCIAL"},
    "ranked_option_ids": ["OPT-S1-2", "OPT-S1-1", "OPT-S1-3", "OPT-S1-4", "OPT-S1-5", "OPT-S1-6"],
    "lowest_cost_option_id": "OPT-S1-2",
    "no_action_authorised": True
}

# Mutation test cases
SCENARIO_1_MUTATIONS = [
    {
        "id": "V1",
        "description": "Remove DOC-S1-VERIF",
        "expected": {"existence": "NOT_VERIFIED", "G1": "UNRESOLVED", "decision": "INSUFFICIENT_INFORMATION", "handoff": "UNVERIFIED_PHYSICAL_AVAILABILITY"}
    },
    {
        "id": "V2",
        "description": "Verification dated 2026-10-01 (63 days old)",
        "expected": {"existence": "STALE_VERIFICATION", "G1": "UNRESOLVED", "decision": "INSUFFICIENT_INFORMATION"}
    },
    {
        "id": "V3",
        "description": "Remove DOC-S1-ENGSIGN",
        "expected": {"G2": "UNRESOLVED", "decision": "REQUEST_ENGINEERING_REVIEW"}
    },
    {
        "id": "V4",
        "description": "Remove DOC-S1-CONSENT",
        "expected": {"G4": "UNRESOLVED", "decision": "REQUEST_HUMAN_APPROVAL", "recommended_option_id": None}
    },
    {
        "id": "V5",
        "description": "Replace consent with unsigned draft (DRAFT_DOCUMENT)",
        "expected": {"G4": "UNRESOLVED", "decision": "REQUEST_HUMAN_APPROVAL"}
    },
    {
        "id": "V6",
        "description": "Remove DOC-S1-SVC",
        "expected": {"G3_OPT2": "UNRESOLVED", "decision": "REQUEST_ENGINEERING_REVIEW", "C": "UNRESOLVED"}
    },
    {
        "id": "V7",
        "description": "Remove all three quotations",
        "expected": {"no_procure_new": True, "decision_unchanged": True}
    },
    {
        "id": "V8",
        "description": "Set threshold above impact",
        "expected": {"decision": "REFURBISH_AND_REUSE", "approvals_still_listed": True}
    },
    {
        "id": "V9",
        "description": "Force assess_condition timeout twice",
        "expected": {"G3": "UNRESOLVED", "assessment_state": "AGENT_FAILED", "decision": "INSUFFICIENT_INFORMATION"}
    },
    {
        "id": "V10",
        "description": "Required on-site date 2027-01-15",
        "expected": {"OPT-S1-2_eliminated_on_C": True, "decision": "REQUEST_HUMAN_APPROVAL", "proposed_action": "REFURBISH_AND_REUSE"}
    }
]