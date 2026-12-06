"""Orchestrator - main coordination flow per Part 2 Section 6 and Part 5 F8."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
import json
from uuid import uuid4

from buildcycle.kernel import (
    DecisionContext,
    assign_gate_status,
    build_option_candidates,
    build_recommendation,
    create_empty_dimensions,
    get_lowest_cost_option,
    rank_options,
    select_decision,
    validate_and_downgrade,
)
from buildcycle.models.agent import AgentRequest, AgentResult
from buildcycle.models.evidence import (
    CostScheduleResult,
    DimensionAssessment,
    FinalRecommendation,
    OptionAssessment,
)
from buildcycle.models.primitives import (
    DataOrigin,
    GateId,
    GateStatus,
    HandoffReason,
    HandoffRole,
    OptionType,
)


@dataclass
class OrchestratorState:
    request_id: str
    intake: dict
    project_requirement: dict | None = None
    candidates: list[dict] = field(default_factory=list)
    procurement_options: list[dict] = field(default_factory=list)
    reconciliation: dict | None = None
    agent_results: dict[str, AgentResult] = field(default_factory=dict)
    option_assessments: list[OptionAssessment] = field(default_factory=list)
    confidence_results: dict = field(default_factory=dict)
    contradictions: list[dict] = field(default_factory=list)
    handoffs: list[dict] = field(default_factory=list)
    proposed_updates: list[dict] = field(default_factory=list)
    run_log: list[dict] = field(default_factory=list)


class Orchestrator:
    def __init__(self, tool_invoker):
        self.invoke = tool_invoker
        self.max_followups = 2
        self.max_parallel = 4

    def run(self, input_data: dict) -> FinalRecommendation:
        """Execute the full orchestration flow."""
        request_id = input_data.get("idempotency_key", f"req-{uuid4().hex[:8]}")
        state = OrchestratorState(request_id=request_id, intake=input_data)

        try:
            # Phase 0: Intake
            self._log(state, "INTAKE", "Starting orchestration")
            self._phase_intake(state)

            # Phase 1: Requirement structuring
            self._log(state, "REQUIREMENT", "Structuring requirements")
            self._phase_requirement(state)

            # Phase 2: Discovery and procurement (parallel)
            self._log(state, "DISCOVERY", "Running discovery and procurement")
            self._phase_discovery_procurement(state)

            # Phase 3: Reconciliation
            self._log(state, "RECONCILE", "Reconciling inventory")
            self._phase_reconcile(state)

            # Phase 4: Build comparison bundles and run compare_specifications
            self._log(state, "COMPARE_SPECS", "Building comparison bundles and running deterministic comparison")
            self._phase_compare_specifications(state)

            # Phase 5: Fanout - run specialist assessments per candidate
            self._log(state, "FANOUT", "Running specialist assessments")
            self._phase_fanout(state)

            # Phase 6: Validate all agent results
            self._log(state, "VALIDATE", "Validating agent results")
            self._phase_validate(state)

            # Phase 7: Detect and classify contradictions
            self._log(state, "CONTRADICTIONS", "Detecting contradictions")
            self._phase_contradictions(state)

            # Phase 8: Compute cost and schedule for surviving options and score confidence
            self._log(state, "COMMERCIAL", "Computing cost and schedule")
            self._phase_commercial(state)
            self._log(state, "SCORING", "Scoring dimension confidence")
            self._phase_scoring(state)

            # Phase 9: Build final recommendation
            self._log(state, "DECIDE", "Building final recommendation")
            recommendation = self._phase_decide(state)

            self._log(state, "COMPLETE", f"Decision: {recommendation.decision}")
            return recommendation

        except Exception as e:
            self._log(state, "ERROR", f"Orchestration failed: {e}")
            return self._build_failure_recommendation(state, str(e))

    def _phase_intake(self, state: OrchestratorState):
        """Phase 0: Validate input and identify receiving project."""
        intake = state.intake
        required = ["request_text", "receiving_project_id"]
        for field in required:
            if field not in intake:
                raise ValueError(f"Missing required field: {field}")

        # Get project record
        project_resp = self.invoke("get_record", {
            "entity_type": "Project",
            "entity_id": intake["receiving_project_id"]
        })
        if not project_resp or "error_code" in project_resp:
            raise ValueError(f"Project {intake['receiving_project_id']} not found")

        project = project_resp.get("record") if isinstance(project_resp, dict) and isinstance(project_resp.get("record"), dict) else project_resp
        state.intake["project"] = project

    def _phase_requirement(self, state: OrchestratorState):
        """Phase 1: Get or create ProjectRequirement."""
        intake = state.intake
        req_id = intake.get("requirement_id")

        if req_id:
            req_resp = self.invoke("get_record", {
                "entity_type": "ProjectRequirement",
                "entity_id": req_id
            })
            if req_resp and "error_code" not in req_resp:
                req_record = req_resp.get("record") if isinstance(req_resp, dict) and isinstance(req_resp.get("record"), dict) else req_resp
                state.project_requirement = req_record
                # Backfill dates/priority from saved ProjectRequirement when omitted in intake
                for key in ("required_on_site_date", "decision_by_date", "priority"):
                    if not intake.get(key) and req_record.get(key):
                        intake[key] = req_record[key]
                return

        # Draft requirement from user input (simplified)
        # In production, this would use LLM to structure
        draft_req = {
            "requirement_id": f"REQ-{intake['receiving_project_id']}-DRAFT",
            "project_id": intake["receiving_project_id"],
            "equipment_class": intake.get("equipment_class", "MV_SWITCHGEAR"),
            "items": [],
            "required_on_site_date": intake.get("required_on_site_date"),
            "decision_by_date": intake.get("decision_by_date"),
            "priority": intake.get("priority", "SCHEDULE"),
            "engineering_signoff_required": True
        }
        state.project_requirement = draft_req
        state.handoffs.append({
            "reason_code": HandoffReason.REQUIREMENT_CONFIRMATION,
            "required_role": HandoffRole.PROJECT_MANAGER,
            "question": "Please confirm the drafted requirement items",
            "blocking_gate": GateId.G2_TECHNICAL
        })

    def _phase_discovery_procurement(self, state: OrchestratorState):
        """Phase 2: Run discover_assets and analyse_procurement in parallel."""
        intake = state.intake
        req = state.project_requirement or {}
        eq_class = req.get("equipment_class") or intake.get("equipment_class")
        req_id = req.get("requirement_id", "")
        mandatory_ids = [i["requirement_item_id"] for i in req.get("items", []) if i.get("mandatory") and i.get("requirement_item_id")]
        as_of_date = intake.get("as_of_date") or date.today().isoformat()

        # Look up persisted SupplierQuotations for this requirement/project
        quote_filters = {"requirement_id": req_id} if req_id and not req_id.endswith("-DRAFT") else {"project_id": intake["receiving_project_id"]}
        quote_search = self.invoke("search_records", {
            "entity_type": "SupplierQuotation",
            "filters": quote_filters,
            "limit": 50,
        })
        quote_records = quote_search.get("records", []) if isinstance(quote_search, dict) else []
        quotation_ids = [q["quotation_id"] for q in quote_records if q.get("quotation_id")]
        supplier_ids = list(dict.fromkeys(q["supplier_id"] for q in quote_records if q.get("supplier_id")))

        # Discover assets
        discover_req = AgentRequest(
            task_id=f"task-discover-{state.request_id}",
            correlation_id=state.request_id,
            idempotency_key=f"discover-{state.request_id}",
            agent_id="discover_assets",
            option_type=OptionType.NONE,
            project_ids=[intake["receiving_project_id"]],
            requirement_refs=[{"requirement_id": req_id, "mandatory_item_ids": mandatory_ids}],
            evidence_scope=intake.get("evidence_scope", []),
            constraints={
                "demand_filter": {"equipment_class": eq_class, "excluded_project_ids": [intake["receiving_project_id"]]},
                "physical_verification_max_age_days": 30,
                "as_of_date": as_of_date,
            },
            data_origin=DataOrigin.SYNTHETIC,
            deadline_ms=120000
        ).model_dump()

        # Analyse procurement
        procure_req = AgentRequest(
            task_id=f"task-procure-{state.request_id}",
            correlation_id=state.request_id,
            idempotency_key=f"procure-{state.request_id}",
            agent_id="analyse_procurement",
            option_type=OptionType.PROCURE_NEW,
            project_ids=[intake["receiving_project_id"]],
            requirement_refs=[{"requirement_id": req_id, "mandatory_item_ids": mandatory_ids}],
            supplier_ids=supplier_ids,
            quotation_ids=quotation_ids,
            evidence_scope=intake.get("evidence_scope", []),
            constraints={
                "as_of_date": as_of_date,
                "decision_by_date": intake.get("decision_by_date"),
                "target_currency": "USD",
            },
            data_origin=DataOrigin.SYNTHETIC,
            deadline_ms=90000
        ).model_dump()

        # Invoke in parallel (simulated sequentially here)
        discover_result = self.invoke("discover_assets", discover_req)
        procure_result = self.invoke("analyse_procurement", procure_req)

        state.agent_results["discover_assets"] = AgentResult(**discover_result) if isinstance(discover_result, dict) else discover_result
        state.agent_results["analyse_procurement"] = AgentResult(**procure_result) if isinstance(procure_result, dict) else procure_result

        # Extract candidates and procurement options
        if state.agent_results["discover_assets"].status != "FAILED":
            state.candidates = state.agent_results["discover_assets"].payload.get("candidates", [])

        if state.agent_results["analyse_procurement"].status != "FAILED":
            state.procurement_options = state.agent_results["analyse_procurement"].payload.get("normalised_quotes", [])

    def _phase_reconcile(self, state: OrchestratorState):
        """Phase 3: Reconcile inventory."""
        asset_record_ids = []
        for c in state.candidates:
            asset_record_ids.extend(c.get("asset_record_ids", []))

        if asset_record_ids:
            recon_result = self.invoke("reconcile_inventory", {
                "asset_record_ids": asset_record_ids
            })
            state.reconciliation = recon_result

    def _fetch_specification(
        self,
        subject_id: str,
        subject_type: str,
        spec_id: str | None = None,
    ) -> dict | None:
        """Load EquipmentSpecification from SQLite via explicit spec_id or subject lookup."""
        if spec_id:
            spec_resp = self.invoke("get_record", {"entity_type": "EquipmentSpecification", "entity_id": spec_id})
            if isinstance(spec_resp, dict) and "error_code" not in spec_resp:
                return spec_resp.get("record") or spec_resp
        spec_result = self.invoke("search_records", {
            "entity_type": "EquipmentSpecification",
            "filters": {"subject_id": subject_id, "subject_type": subject_type},
            "limit": 1,
        })
        spec_records = spec_result.get("records", []) if isinstance(spec_result, dict) else []
        return spec_records[0] if spec_records else None

    def _build_comparison_bundle(
        self,
        state: OrchestratorState,
        spec: dict,
        req_items: list[dict],
        subject_id: str,
    ) -> list[dict]:
        """Build deterministic comparison inputs with store-verified evidence tiers."""
        attributes = spec.get("attributes", [])
        all_spec_eids: list[str] = []
        for a in attributes:
            ad = a.get("attr") or {}
            for entry in [ad] + list(ad.get("alternates") or []):
                for eid in entry.get("evidence_ids") or []:
                    if isinstance(eid, str) and eid not in all_spec_eids:
                        all_spec_eids.append(eid)

        ev_tiers: dict[str, str] = {}
        if all_spec_eids:
            ev_meta_resp = self.invoke("validate_evidence", {
                "claims": [{"evidence_id": eid} for eid in all_spec_eids]
            })
            for r in ev_meta_resp.get("results", []):
                if r.get("resolves") and r.get("tier"):
                    ev_tiers[r["evidence_id"]] = r["tier"]

        comparisons: list[dict] = []
        for req_item in req_items:
            attr_key = req_item.get("attribute_key")
            spec_attr = next((a for a in attributes if a.get("attribute_key") == attr_key), None)
            if not spec_attr:
                self._log(state, "MISSING_ATTR", f"No attribute {attr_key} in spec for {subject_id}")
                continue

            attr_data = spec_attr.get("attr", {})
            candidate_values = []
            for entry in [attr_data] + list(attr_data.get("alternates") or []):
                for eid in entry.get("evidence_ids") or []:
                    if not isinstance(eid, str) or not eid:
                        continue
                    tier = ev_tiers.get(eid)
                    if not tier:
                        # Unknown / unresolvable evidence cannot be promoted
                        continue
                    candidate_values.append({
                        "value": entry.get("value"),
                        "unit": entry.get("unit"),
                        "evidence_id": eid,
                        "tier": tier,
                        "specificity": spec.get("specificity", "MODEL_LEVEL"),
                        "verification_status": entry.get("verification_status", "UNVERIFIED"),
                    })

            if not candidate_values:
                self._log(state, "NO_EVIDENCE", f"No evidence for attribute {attr_key} in {subject_id}")
                continue

            comparisons.append({
                "requirement_item_id": req_item.get("requirement_item_id"),
                "attribute_key": attr_key,
                "operator": req_item.get("operator", "EQ"),
                "required_value": req_item.get("required_value"),
                "required_unit": req_item.get("unit"),
                "tolerance": req_item.get("tolerance"),
                "mandatory": req_item.get("mandatory", False),
                "candidate_values": candidate_values,
            })
        return comparisons

    def _phase_compare_specifications(self, state: OrchestratorState):
        """Phase 4: Build comparison bundles and run deterministic compare_specifications."""
        req = state.project_requirement or {}
        req_items = req.get("items", [])
        candidates = state.candidates
        procurement_options = state.procurement_options

        if not req_items:
            return

        # Build comparison bundles for equipment candidates
        for candidate in candidates:
            eq_id = candidate.get("equipment_id")
            if not eq_id:
                continue

            if candidate.get("existence_status") == "REFUTED":
                self._log(state, "SHORT_CIRCUIT", f"{eq_id} G1 FAIL - skipping comparison")
                continue

            spec_id = None
            eq_rec_resp = self.invoke("get_record", {"entity_type": "Equipment", "entity_id": eq_id})
            if isinstance(eq_rec_resp, dict) and "error_code" not in eq_rec_resp:
                eq_rec = eq_rec_resp.get("record") or eq_rec_resp
                spec_id = eq_rec.get("specification_id")

            spec = self._fetch_specification(eq_id, "EQUIPMENT", spec_id=spec_id)
            if not spec:
                self._log(state, "NO_SPEC", f"No specification found for {eq_id}")
                continue

            comparisons = self._build_comparison_bundle(state, spec, req_items, eq_id)
            if not comparisons:
                continue

            compare_result = self.invoke("compare_specifications", {
                "subject_type": "EQUIPMENT",
                "comparisons": comparisons,
            })
            candidate["comparison_bundle"] = comparisons
            candidate["comparison_results"] = compare_result.get("results", [])
            self._log(state, "COMPARE_DONE", f"Comparison completed for {eq_id}: {len(candidate['comparison_results'])} results")

        # Build comparison bundles for procurement quotations
        proc_res = state.agent_results.get("analyse_procurement")
        inline_specs = proc_res.payload.get("offered_equipment_specs", []) if proc_res and proc_res.status != "FAILED" else []
        for quo_opt in procurement_options:
            quo_id = quo_opt.get("quotation_id")
            if not quo_id:
                continue

            spec_id = None
            quo_resp = self.invoke("get_record", {"entity_type": "SupplierQuotation", "entity_id": quo_id})
            if isinstance(quo_resp, dict) and "error_code" not in quo_resp:
                quo_rec = quo_resp.get("record") or quo_resp
                offered = quo_rec.get("offered_equipment") or {}
                spec_id = offered.get("specification_id") or quo_rec.get("specification_id")

            spec = self._fetch_specification(quo_id, "QUOTED_ITEM", spec_id=spec_id)
            if not spec:
                inline = next((s for s in inline_specs if s.get("subject_id") == quo_id and s.get("attributes")), None)
                spec = inline

            if not spec:
                self._log(state, "NO_SPEC", f"No specification found for quotation {quo_id}")
                continue

            comparisons = self._build_comparison_bundle(state, spec, req_items, quo_id)
            if not comparisons:
                continue

            compare_result = self.invoke("compare_specifications", {
                "subject_type": "QUOTED_ITEM",
                "comparisons": comparisons,
            })
            quo_opt["comparison_bundle"] = comparisons
            quo_opt["comparison_results"] = compare_result.get("results", [])
            self._log(state, "COMPARE_DONE", f"Comparison completed for {quo_id}: {len(quo_opt['comparison_results'])} results")

    def _phase_fanout(self, state: OrchestratorState):
        """Phase 4: Run specialist assessments per candidate."""
        intake = state.intake
        req = state.project_requirement
        req_items = req.get("items", [])
        mandatory_items = [i["requirement_item_id"] for i in req_items if i.get("mandatory")]

        # Get procurement quotation IDs for G2 assessment
        quotation_ids = [q.get("quotation_id") for q in state.procurement_options]

        for candidate in state.candidates:
            eq_id = candidate.get("equipment_id")
            if not eq_id:
                continue

            # Check if short-circuited (G1 FAIL)
            existence = candidate.get("existence_status")
            if existence == "REFUTED":
                self._log(state, "SHORT_CIRCUIT", f"{eq_id} G1 FAIL - skipping remaining gates")
                continue

            # Run three agents in parallel
            agents_to_run = [
                ("assess_interoperability", self._build_interop_request(state, eq_id, mandatory_items, req_items)),
                ("assess_condition", self._build_condition_request(state, eq_id)),
                ("assess_transfer_authorization", self._build_auth_request(state, eq_id)),
            ]

            for agent_name, agent_req in agents_to_run:
                result = self.invoke(agent_name, agent_req.model_dump())
                state.agent_results[f"{agent_name}-{eq_id}"] = AgentResult(**result) if isinstance(result, dict) else result

        # Also assess procurement G2
        if quotation_ids:
            for quo_id in quotation_ids[:1]:  # Assess first quotation for baseline
                interop_req = self._build_interop_request(state, quo_id, mandatory_items, req_items, is_quotation=True)
                result = self.invoke("assess_interoperability", interop_req.model_dump())
                state.agent_results[f"assess_interoperability-QUO-{quo_id}"] = AgentResult(**result) if isinstance(result, dict) else result

    def _build_interop_request(self, state: OrchestratorState, eq_id: str, mandatory_items: list, req_items: list, is_quotation: bool = False) -> AgentRequest:
        # Get pre-computed comparison bundle
        comparison_bundle = []
        if not is_quotation:
            candidate = next((c for c in state.candidates if c.get("equipment_id") == eq_id), None)
            if candidate:
                comparison_bundle = candidate.get("comparison_bundle", [])
        else:
            quo_opt = next((q for q in state.procurement_options if q.get("quotation_id") == eq_id), None)
            if quo_opt:
                comparison_bundle = quo_opt.get("comparison_bundle", [])

        constraints = {"engineering_signoff_required_classes": ["MV_SWITCHGEAR", "LV_SWITCHGEAR", "TRANSFORMER", "UPS", "DIESEL_GENERATOR"]}
        if comparison_bundle:
            constraints["comparison_bundle"] = {
                "subject_type": "QUOTED_ITEM" if is_quotation else "EQUIPMENT",
                "comparisons": comparison_bundle,
            }

        specific_questions = []
        if not mandatory_items:
            specific_questions.append("There are no mandatory requirement items specified.")

        return AgentRequest(
            task_id=f"task-interop-{state.request_id}-{eq_id}",
            correlation_id=state.request_id,
            idempotency_key=f"interop-{eq_id}-{state.request_id}",
            agent_id="assess_interoperability",
            option_type=OptionType.TRANSFER_AND_REUSE,
            equipment_ids=[] if is_quotation else [eq_id],
            quotation_ids=[eq_id] if is_quotation else [],
            project_ids=[state.intake["receiving_project_id"]],
            requirement_refs=[{
                "requirement_id": state.project_requirement.get("requirement_id", ""),
                "mandatory_item_ids": mandatory_items
            }],
            specific_questions=specific_questions,
            evidence_scope=state.intake.get("evidence_scope", []),
            constraints=constraints,
            data_origin=DataOrigin.SYNTHETIC,
            deadline_ms=90000
        )

    def _build_condition_request(self, state: OrchestratorState, eq_id: str) -> AgentRequest:
        return AgentRequest(
            task_id=f"task-condition-{state.request_id}-{eq_id}",
            correlation_id=state.request_id,
            idempotency_key=f"condition-{eq_id}-{state.request_id}",
            agent_id="assess_condition",
            option_type=OptionType.TRANSFER_AND_REUSE,
            equipment_ids=[eq_id],
            project_ids=[state.intake["receiving_project_id"]],
            requirement_refs=[],
            evidence_scope=state.intake.get("evidence_scope", []),
            constraints={
                "inspection_validity_days": 180,
                "as_of_date": state.intake.get("as_of_date") or date.today().isoformat(),
            },
            data_origin=DataOrigin.SYNTHETIC,
            deadline_ms=90000
        )

    def _build_auth_request(self, state: OrchestratorState, eq_id: str) -> AgentRequest:
        own_search = self.invoke("search_records", {
            "entity_type": "OwnershipRecord",
            "filters": {"equipment_id": eq_id},
            "limit": 20,
        })
        auth_search = self.invoke("search_records", {
            "entity_type": "TransferAuthorization",
            "filters": {"equipment_id": eq_id},
            "limit": 20,
        })
        ownership_record_ids = [
            r["ownership_record_id"]
            for r in (own_search.get("records", []) if isinstance(own_search, dict) else [])
            if r.get("ownership_record_id")
        ]
        authorization_record_ids = [
            r["authorization_id"]
            for r in (auth_search.get("records", []) if isinstance(auth_search, dict) else [])
            if r.get("authorization_id")
        ]
        return AgentRequest(
            task_id=f"task-auth-{state.request_id}-{eq_id}",
            correlation_id=state.request_id,
            idempotency_key=f"auth-{eq_id}-{state.request_id}",
            agent_id="assess_transfer_authorization",
            option_type=OptionType.TRANSFER_AND_REUSE,
            equipment_ids=[eq_id],
            project_ids=[state.intake["receiving_project_id"]],
            requirement_refs=[],
            evidence_scope=state.intake.get("evidence_scope", []),
            constraints={
                "ownership_record_ids": ownership_record_ids,
                "authorization_record_ids": authorization_record_ids,
            },
            data_origin=DataOrigin.SYNTHETIC,
            deadline_ms=90000
        )

    def _phase_validate(self, state: OrchestratorState):
        """Phase 5: Validate all agent results."""
        for key, result in state.agent_results.items():
            if result.status == "FAILED":
                continue

            # 1. Schema validation
            schema_result = self.invoke("validate_schema", {
                "schema_ref": "AgentResult",
                "instance": result.model_dump(mode="json", exclude_unset=True),
                "run_invariants": True
            })
            if not schema_result.get("valid", False):
                self._log(state, "VALIDATION_FAIL", f"{key}: {schema_result.get('errors')} {schema_result.get('invariant_violations')}")
                continue

            # 2. Evidence validation
            evidence_ids = []
            for gf in result.gate_findings:
                evidence_ids.extend(gf.evidence_ids)
                for fnd in gf.findings:
                    evidence_ids.extend(fnd.evidence_ids)

            if evidence_ids:
                self.invoke("validate_evidence", {
                    "claims": [{"evidence_id": eid, "attribute": "", "claimed_value": None} for eid in sorted(set(evidence_ids))]
                })

    def _phase_contradictions(self, state: OrchestratorState):
        """Phase 6: Detect and classify contradictions."""
        # 1. Identity / inventory conflicts from reconcile_inventory CONTRADICTORY clusters
        if state.reconciliation:
            for cluster in state.reconciliation.get("clusters", []):
                if cluster.get("relation") == "CONTRADICTORY":
                    for conflict in cluster.get("conflicts", []):
                        state.contradictions.append({
                            "conflict_type": "VALUE",
                            "description": f"Contradictory {conflict['field']}: {conflict['values']}",
                            "evidence_ids": [],
                            "handoff_id": f"HO-CONTRADICTION-{uuid4().hex[:8].upper()}"
                        })

        # 2. Value conflicts from compare_specifications / assess_interoperability CONFLICTING results
        for key, result in state.agent_results.items():
            if result.status == "FAILED":
                continue
            if key.startswith("assess_interoperability-"):
                for rr in result.payload.get("requirement_results", []):
                    if rr.get("tool_result") == "CONFLICTING":
                        state.contradictions.append({
                            "conflict_type": "VALUE",
                            "description": (
                                f"Conflicting technical evidence for {rr.get('equipment_id') or rr.get('quotation_id')} "
                                f"requirement {rr.get('requirement_item_id')}: {rr.get('notes') or 'conflicting values'}"
                            ),
                            "evidence_ids": list(dict.fromkeys(rr.get("evidence_ids") or [])),
                            "handoff_id": f"HO-CONTRADICTION-{uuid4().hex[:8].upper()}",
                        })
            elif key.startswith("discover_assets"):
                for cand in result.payload.get("candidates", []):
                    if cand.get("identification_status") == "IDENTITY_CONFLICTED":
                        eids = list(dict.fromkeys(
                            (cand.get("existence_evidence_ids") or []) + (cand.get("availability_evidence_ids") or [])
                        ))
                        state.contradictions.append({
                            "conflict_type": "IDENTITY",
                            "description": f"Conflicting identity records for {cand.get('equipment_id')}",
                            "evidence_ids": eids,
                            "handoff_id": f"HO-CONTRADICTION-{uuid4().hex[:8].upper()}",
                        })
            elif key.startswith("assess_transfer_authorization-"):
                for hs in result.handoff_suggestions:
                    if hs.reason_code == "CONFLICTING_OWNERSHIP":
                        state.contradictions.append({
                            "conflict_type": "AUTHORITY",
                            "description": hs.question,
                            "evidence_ids": list(dict.fromkeys(hs.evidence_ids or [])),
                            "handoff_id": f"HO-CONTRADICTION-{uuid4().hex[:8].upper()}",
                        })

    def _phase_commercial(self, state: OrchestratorState):
        """Phase 7: Compute cost and schedule for surviving options and update C_COMMERCIAL."""
        from buildcycle.kernel.ranker import compute_tier

        # Build option assessments with current gate statuses (G1..G4)
        self._build_option_assessments(state)

        req_date = state.intake.get("required_on_site_date") or (state.project_requirement or {}).get("required_on_site_date")
        budget_limit = self._get_budget_limit(state)

        # Compute cost & schedule for each non-eliminated option and assign C_COMMERCIAL
        for opt in state.option_assessments:
            if opt.tier == "ELIMINATED":
                continue

            cost_input = self._build_cost_input(state, opt)
            cost_result = self.invoke("compute_cost_schedule", cost_input)
            opt.cost_schedule = CostScheduleResult(**cost_result) if isinstance(cost_result, dict) else cost_result

            cost_eids: list[str] = []
            for inp in (cost_result.get("inputs") or []) if isinstance(cost_result, dict) else []:
                cost_eids.extend(inp.get("evidence_ids") or [])
            for step in cost_input.get("schedule_steps") or []:
                cost_eids.extend(step.get("evidence_ids") or [])
            cost_eids = list(dict.fromkeys(e for e in cost_eids if isinstance(e, str) and e))

            cost_findings: list[str] = []
            outputs = cost_result.get("outputs", {}) if isinstance(cost_result, dict) else {}
            if outputs.get("total_cost") is not None:
                cost_findings.append(f"Total cost: {outputs['total_cost']} {outputs.get('currency', 'USD')}")
            if outputs.get("earliest_on_site_date"):
                cost_findings.append(f"Earliest on-site: {outputs['earliest_on_site_date']}")

            opt.dimensions[GateId.C_COMMERCIAL.value] = assign_gate_status(
                GateId.C_COMMERCIAL,
                opt.option_type,
                cost_schedule_result=cost_result if isinstance(cost_result, dict) else opt.cost_schedule.model_dump(),
                required_on_site=req_date,
                budget_limit=budget_limit,
                evidence_ids=cost_eids,
                key_findings=cost_findings,
            )

            # Recompute tier, elimination_reasons, and short-circuiting after C_COMMERCIAL assignment
            opt.tier = compute_tier(opt)
            opt.elimination_reasons = [
                GateId(g) for g, d in opt.dimensions.items() if d.status == GateStatus.FAIL
            ]
            if opt.elimination_reasons:
                for gid, dim in opt.dimensions.items():
                    if dim.status == GateStatus.UNRESOLVED:
                        opt.dimensions[gid] = DimensionAssessment(
                            status=GateStatus.UNRESOLVED,
                            assessment_state="SKIPPED_AFTER_FAIL",
                            evidence_ids=dim.evidence_ids,
                            key_findings=dim.key_findings,
                            missing_items=["Skipped after verified FAIL on another gate"],
                        )

    def _get_budget_limit(self, state: OrchestratorState) -> float | None:
        overrides = state.intake.get("policy_overrides") or {}
        if overrides.get("budget_limit") is not None:
            return float(overrides["budget_limit"])
        req_budget = (state.project_requirement or {}).get("budget_limit")
        if isinstance(req_budget, dict) and req_budget.get("value") is not None:
            return float(req_budget["value"])
        if isinstance(req_budget, (int, float)):
            return float(req_budget)
        return None

    def _check_engineering_signoff(self, state: OrchestratorState, eq_id: str | None) -> tuple[bool, list[str]]:
        """Verify whether a valid T1/T2 engineering sign-off document exists in evidence_scope."""
        req = state.project_requirement or {}
        if not req.get("engineering_signoff_required", False):
            return True, []
        if not eq_id:
            return False, []
        scope = [d for d in (state.intake.get("evidence_scope") or []) if isinstance(d, str)]
        candidate_docs = [d for d in scope if "ENGSIGN" in d.upper() or "SIGN" in d.upper()]
        if not candidate_docs:
            candidate_docs = scope
        if not candidate_docs:
            return False, []
        query = f"{eq_id} accept sign-off signoff approval"
        for doc_id in candidate_docs:
            resp = self.invoke("search_passages", {"document_ids": [doc_id], "query": query, "limit": 5})
            passages = resp.get("passages", []) if isinstance(resp, dict) else []
            if not passages:
                continue
            eids = [p.get("evidence_id") for p in passages if isinstance(p, dict) and p.get("evidence_id")]
            if not eids:
                continue
            val = self.invoke("validate_evidence", {"claims": [{"evidence_id": eid} for eid in eids]})
            valid = [
                r["evidence_id"]
                for r in (val.get("results", []) if isinstance(val, dict) else [])
                if r.get("resolves") and r.get("hash_ok", True) and r.get("tier") in {"T1", "T2"}
            ]
            matched = [
                p["evidence_id"]
                for p in passages
                if p.get("evidence_id") in valid
                and (eq_id.lower() in (p.get("extracted_passage") or "").lower() or "accept" in (p.get("extracted_passage") or "").lower())
            ]
            if matched:
                return True, matched
        return False, []

    def _build_option_assessments(self, state: OrchestratorState):
        """Build OptionAssessment objects from agent results."""
        candidates = state.candidates
        procurement = state.procurement_options
        intake = state.intake
        req_date = intake.get("required_on_site_date") or (state.project_requirement or {}).get("required_on_site_date")

        option_candidates = build_option_candidates(candidates, procurement, intake["receiving_project_id"])

        for oc in option_candidates:
            dims = create_empty_dimensions()

            # Get relevant agent results
            eq_id = oc.equipment_id
            quo_id = oc.option_id.removeprefix("OPT-").removesuffix("-NEW") if oc.option_type == OptionType.PROCURE_NEW else None
            interop_key = f"assess_interoperability-{eq_id}" if eq_id else f"assess_interoperability-QUO-{quo_id}"
            condition_key = f"assess_condition-{eq_id}" if eq_id else None
            auth_key = f"assess_transfer_authorization-{eq_id}" if eq_id else None

            interop_result = state.agent_results.get(interop_key)
            condition_result = state.agent_results.get(condition_key) if condition_key else None
            auth_result = state.agent_results.get(auth_key) if auth_key else None

            # Find candidate record
            candidate = next((c for c in candidates if c.get("equipment_id") == eq_id), None) if eq_id else None
            condition_rec = None
            if condition_result and condition_result.payload.get("conditions"):
                condition_rec = condition_result.payload["conditions"][0]
            auth_rec = None
            if auth_result and auth_result.payload.get("authorizations"):
                auth_rec = auth_result.payload["authorizations"][0]

            # Collect evidence IDs & findings per gate
            g1_eids = []
            g1_findings = []
            if candidate:
                g1_eids = list(dict.fromkeys(
                    (candidate.get("existence_evidence_ids") or [])
                    + (candidate.get("availability_evidence_ids") or [])
                ))
                g1_findings = [
                    f"Identification: {candidate.get('identification_status')}",
                    f"Existence: {candidate.get('existence_status')}",
                    f"Availability: {candidate.get('availability_status')}",
                ]

            # G1
            dims[GateId.G1_AVAILABILITY.value] = assign_gate_status(
                GateId.G1_AVAILABILITY, oc.option_type,
                availability_record=candidate or {},
                short_circuit=False,
                evidence_ids=g1_eids,
                key_findings=g1_findings,
            )

            # G2
            comparison_results = []
            g2_eids = []
            g2_findings = []
            if interop_result:
                comparison_results = interop_result.payload.get("requirement_results", [])
                for gf in interop_result.gate_findings:
                    g2_eids.extend(gf.evidence_ids)
                for rr in comparison_results:
                    g2_findings.append(f"{rr.get('requirement_item_id')}: {rr.get('tool_result')}")

            eng_signoff_ok, eng_signoff_eids = (
                self._check_engineering_signoff(state, eq_id)
                if oc.option_type != OptionType.PROCURE_NEW
                else (True, [])
            )
            g2_eids = list(dict.fromkeys(g2_eids + eng_signoff_eids))

            dims[GateId.G2_TECHNICAL.value] = assign_gate_status(
                GateId.G2_TECHNICAL, oc.option_type,
                comparison_results=comparison_results,
                requirement_items=(state.project_requirement or {}).get("items", []),
                engineering_signoff=eng_signoff_ok,
                signoff_required_classes=["MV_SWITCHGEAR", "LV_SWITCHGEAR", "TRANSFORMER", "UPS", "DIESEL_GENERATOR"],
                equipment_class=(state.project_requirement or {}).get("equipment_class", ""),
                evidence_ids=g2_eids,
                key_findings=g2_findings,
            )

            # G3
            g3_eids = []
            g3_findings = []
            if condition_result:
                for gf in condition_result.gate_findings:
                    g3_eids.extend(gf.evidence_ids)
            if condition_rec:
                for item in condition_rec.get("evidence_inventory") or []:
                    g3_eids.extend(item.get("evidence_ids") or [])
                g3_eids.extend((condition_rec.get("warranty_report") or {}).get("evidence_ids") or [])
                g3_findings.append(f"Readiness: {condition_rec.get('readiness_classification')}")
            g3_eids = list(dict.fromkeys(g3_eids))

            dims[GateId.G3_CONDITION.value] = assign_gate_status(
                GateId.G3_CONDITION, oc.option_type,
                condition_record=condition_rec or {},
                evidence_ids=g3_eids,
                key_findings=g3_findings,
            )

            # G4
            g4_eids = []
            g4_findings = []
            if auth_result:
                for gf in auth_result.gate_findings:
                    g4_eids.extend(gf.evidence_ids)
            if auth_rec:
                g4_findings.append(f"Authorization: {(auth_rec.get('authorization') or {}).get('authorization_state')}")
            g4_eids = list(dict.fromkeys(g4_eids))

            ownership_no_change = (oc.option_type == OptionType.REUSE and
                                   candidate and candidate.get("recorded_project_id") == intake["receiving_project_id"])
            dims[GateId.G4_AUTHORIZATION.value] = assign_gate_status(
                GateId.G4_AUTHORIZATION, oc.option_type,
                authorization_record=auth_rec or {},
                ownership_no_change=ownership_no_change,
                evidence_ids=g4_eids,
                key_findings=g4_findings,
            )

            # C_COMMERCIAL - initial placeholder, evaluated in _phase_commercial after compute_cost_schedule
            dims[GateId.C_COMMERCIAL.value] = assign_gate_status(
                GateId.C_COMMERCIAL, oc.option_type,
                cost_schedule_result={"status": "PENDING"},
                required_on_site=req_date,
                budget_limit=self._get_budget_limit(state),
            )

            # Check short-circuit on G1..G4
            short_circuit = any(d.status == GateStatus.FAIL for d in dims.values())
            if short_circuit:
                for gate_id, dim in dims.items():
                    if dim.status == GateStatus.UNRESOLVED:
                        dims[gate_id] = DimensionAssessment(
                            status=GateStatus.UNRESOLVED,
                            assessment_state="SKIPPED_AFTER_FAIL",
                            evidence_ids=dim.evidence_ids,
                            key_findings=dim.key_findings,
                            missing_items=["Skipped after verified FAIL on another gate"]
                        )

            # Compute tier & elimination reasons
            from buildcycle.kernel.ranker import compute_tier
            elim = [GateId(g) for g, d in dims.items() if d.status == GateStatus.FAIL]
            opt_draft = OptionAssessment(
                option_id=oc.option_id,
                option_type=oc.option_type,
                equipment_id=oc.equipment_id,
                project_id=oc.project_id,
                supplier_id=oc.supplier_id,
                tier="CONDITIONAL",
                elimination_reasons=elim,
                dimensions=dims
            )
            opt_draft.tier = compute_tier(opt_draft)
            state.option_assessments.append(opt_draft)

    def _build_cost_input(self, state: OrchestratorState, opt: OptionAssessment) -> dict:
        """Build compute_cost_schedule input from stored SQLite records and evidence."""
        req_date = state.intake.get("required_on_site_date") or (state.project_requirement or {}).get("required_on_site_date")
        decision_by = state.intake.get("decision_by_date") or (state.project_requirement or {}).get("decision_by_date")
        as_of_date = state.intake.get("as_of_date") or date.today().isoformat()
        budget_limit = self._get_budget_limit(state)

        cost_items: list[dict] = []
        schedule_steps: list[dict] = []

        if opt.option_type == OptionType.PROCURE_NEW:
            quo_id = opt.option_id.removeprefix("OPT-").removesuffix("-NEW")
            quo_resp = self.invoke("get_record", {"entity_type": "SupplierQuotation", "entity_id": quo_id})
            quo = quo_resp.get("record") if isinstance(quo_resp, dict) and isinstance(quo_resp.get("record"), dict) else {}
            currency = quo.get("currency") or "USD"
            for idx, line in enumerate(quo.get("line_items") or []):
                lt = line.get("line_total")
                up = line.get("unit_price")
                qty = line.get("quantity", 1)
                if isinstance(lt, dict):
                    amount = lt.get("value")
                    ep = lt.get("epistemic_status", "EXTRACTED")
                    eids = lt.get("evidence_ids", [])
                elif isinstance(up, (int, float)) and isinstance(qty, (int, float)):
                    amount = float(up) * float(qty)
                    ep = line.get("epistemic_status", "EXTRACTED")
                    eids = line.get("evidence_ids", [])
                else:
                    amount = None
                    ep = "EXTRACTED"
                    eids = line.get("evidence_ids", [])
                cost_items.append({
                    "name": line.get("description") or f"line_{idx}",
                    "category": line.get("category") or "EQUIPMENT",
                    "amount": amount,
                    "currency": currency,
                    "epistemic_status": ep,
                    "evidence_ids": eids,
                    "required": True,
                })
            for excl in quo.get("exclusions") or []:
                cost_items.append({
                    "name": f"excluded_{excl}",
                    "category": "OTHER",
                    "amount": None,
                    "currency": currency,
                    "epistemic_status": "ASSUMED",
                    "evidence_ids": [],
                    "required": True,
                })
            deliv_id = quo.get("delivery_schedule_id")
            if deliv_id:
                deliv_resp = self.invoke("get_record", {"entity_type": "DeliverySchedule", "entity_id": deliv_id})
                deliv = deliv_resp.get("record") if isinstance(deliv_resp, dict) and isinstance(deliv_resp.get("record"), dict) else {}
                qd = deliv.get("quoted_delivery") or {}
                if qd.get("value") is not None:
                    schedule_steps.append({
                        "step_id": "delivery",
                        "name": "Quoted supplier delivery",
                        "duration": {"value": qd["value"], "unit": qd.get("unit", "WEEKS")},
                        "depends_on": [],
                        "epistemic_status": "EXTRACTED",
                        "evidence_ids": qd.get("evidence_ids", []),
                    })
        else:
            # Reuse / Transfer / Refurbish: extract evidenced cost/schedule from Condition & evidence_scope docs
            eq_id = opt.equipment_id
            cond_res = state.agent_results.get(f"assess_condition-{eq_id}") if eq_id else None
            if cond_res and cond_res.payload.get("conditions"):
                cond = cond_res.payload["conditions"][0]
                for idx, ref in enumerate(cond.get("refurbishment_scope") or []):
                    dc = ref.get("documented_cost")
                    dd = ref.get("documented_duration")
                    if isinstance(dc, dict) and dc.get("value") is not None:
                        cost_items.append({
                            "name": f"refurbishment_{idx}",
                            "category": "REFURBISHMENT",
                            "amount": dc["value"],
                            "currency": dc.get("unit") or "USD",
                            "epistemic_status": dc.get("epistemic_status", "EXTRACTED"),
                            "evidence_ids": dc.get("evidence_ids", []),
                            "required": True,
                        })
                    if isinstance(dd, dict) and dd.get("value") is not None:
                        unit = str(dd.get("unit", "WEEKS")).upper()
                        schedule_steps.append({
                            "step_id": f"refurbish_{idx}",
                            "name": "Refurbishment",
                            "duration": {"value": dd["value"], "unit": "WEEKS" if "WEEK" in unit else "DAYS"},
                            "depends_on": [],
                            "epistemic_status": dd.get("epistemic_status", "EXTRACTED"),
                            "evidence_ids": dd.get("evidence_ids", []),
                        })

            scope_docs = [d for d in (state.intake.get("evidence_scope") or []) if isinstance(d, str)]
            commercial_docs = [
                d for d in scope_docs
                if any(tok in d.upper() for tok in ("FREIGHT", "CARRIER", "SVC", "SERVICE", "COMM", "LOGISTICS"))
            ]
            for doc_id in commercial_docs:
                resp = self.invoke("search_passages", {
                    "document_ids": [doc_id],
                    "query": "cost_usd amount_usd cost currency duration_weeks transit_working_days transit_days pickup_weeks lead_time_weeks",
                    "limit": 10,
                })
                passages = resp.get("passages", []) if isinstance(resp, dict) else []
                if not passages:
                    continue
                doc_eids = [p["evidence_id"] for p in passages if isinstance(p, dict) and p.get("evidence_id")]
                val_resp = self.invoke("validate_evidence", {"claims": [{"evidence_id": eid} for eid in doc_eids]})
                valid_tiers = {
                    r["evidence_id"]: r.get("tier")
                    for r in (val_resp.get("results", []) if isinstance(val_resp, dict) else [])
                    if r.get("resolves") and r.get("hash_ok", True) and r.get("tier") in {"T1", "T2"}
                }
                for p in passages:
                    eid = p.get("evidence_id")
                    if eid not in valid_tiers:
                        continue
                    text = (p.get("extracted_passage") or "").strip()
                    if ":" not in text:
                        continue
                    field_name, raw_val = [part.strip() for part in text.split(":", 1)]
                    try:
                        num_val = float(raw_val)
                    except ValueError:
                        continue
                    if field_name in {"cost_usd", "amount_usd", "total_cost_usd"}:
                        cost_items.append({
                            "name": f"{doc_id}_{field_name}",
                            "category": "FREIGHT" if "FREIGHT" in doc_id.upper() or "CARRIER" in doc_id.upper() else "OTHER",
                            "amount": num_val,
                            "currency": "USD",
                            "epistemic_status": "EXTRACTED",
                            "evidence_ids": [eid],
                            "required": True,
                        })
                    elif field_name in {"duration_weeks", "pickup_weeks", "lead_time_weeks", "transit_weeks"}:
                        schedule_steps.append({
                            "step_id": f"{doc_id}_{field_name}",
                            "name": f"{doc_id} {field_name}",
                            "duration": {"value": num_val, "unit": "WEEKS"},
                            "depends_on": [s["step_id"] for s in schedule_steps[-1:]],
                            "epistemic_status": "EXTRACTED",
                            "evidence_ids": [eid],
                        })
                    elif field_name in {"transit_working_days", "transit_days", "duration_days"}:
                        schedule_steps.append({
                            "step_id": f"{doc_id}_{field_name}",
                            "name": f"{doc_id} {field_name}",
                            "duration": {"value": num_val, "unit": "DAYS"},
                            "depends_on": [s["step_id"] for s in schedule_steps[-1:]],
                            "epistemic_status": "EXTRACTED",
                            "evidence_ids": [eid],
                        })

        return {
            "mode": "OPTION_PLAN",
            "option_id": opt.option_id,
            "option_type": opt.option_type.value,
            "as_of_date": as_of_date,
            "currency": "USD",
            "cost_items": cost_items,
            "schedule_steps": schedule_steps,
            "required_on_site_date": req_date,
            "decision_by_date": decision_by,
            "budget_limit": budget_limit,
        }

    def _phase_scoring(self, state: OrchestratorState):
        """Phase 8: Score confidence for each non-N/A dimension and attach to OptionAssessment."""
        for opt in state.option_assessments:
            eq_id = opt.equipment_id
            quo_id = opt.option_id.removeprefix("OPT-").removesuffix("-NEW") if opt.option_type == OptionType.PROCURE_NEW else None

            agent_ci_by_gate: dict[str, dict] = {}
            agent_sources = [
                state.agent_results.get("discover_assets"),
                state.agent_results.get(f"assess_interoperability-{eq_id}" if eq_id else f"assess_interoperability-QUO-{quo_id}"),
                state.agent_results.get(f"assess_condition-{eq_id}") if eq_id else None,
                state.agent_results.get(f"assess_transfer_authorization-{eq_id}") if eq_id else None,
                state.agent_results.get("analyse_procurement"),
            ]
            for ares in agent_sources:
                if ares is None:
                    continue
                for ci in ares.confidence_inputs:
                    ci_dict = ci.model_dump(mode="json") if hasattr(ci, "model_dump") else dict(ci)
                    gid = ci_dict.get("gate_id")
                    if gid:
                        gid_str = gid.value if hasattr(gid, "value") else str(gid)
                        agent_ci_by_gate[gid_str] = ci_dict

            gate_inputs: list[dict] = []
            for gate_id, dim in opt.dimensions.items():
                if dim.status == GateStatus.NOT_APPLICABLE:
                    continue

                if gate_id == GateId.C_COMMERCIAL.value:
                    gate_inputs.append(self._build_commercial_confidence_input(opt, dim))
                elif gate_id in agent_ci_by_gate:
                    ci = dict(agent_ci_by_gate[gate_id])
                    ci["determination_mode"] = f"STATUS_{dim.status.value}"
                    if dim.assessment_state == "AGENT_FAILED":
                        ci["agent_failed"] = True
                    gate_inputs.append(ci)
                else:
                    gate_inputs.append({
                        "gate_id": gate_id,
                        "determination_mode": f"STATUS_{dim.status.value}",
                        "items": [{
                            "item_id": f"{gate_id}-FALLBACK",
                            "mandatory": True,
                            "best_evidence": None,
                            "checked": False,
                        }],
                        "independent_agreeing_records": 0,
                        "disagreeing_records": 0,
                        "technical_uncertainty_flags": [],
                        "unresolved_conflict": False,
                        "has_t1_verification": False,
                        "has_unit_level_evidence": False,
                        "agent_failed": dim.assessment_state == "AGENT_FAILED",
                    })

            if gate_inputs:
                score_result = self.invoke("score_confidence", {
                    "mode": "GATE",
                    "gate_inputs": gate_inputs
                })
                state.confidence_results = score_result
                from buildcycle.models.evidence import ConfidenceResult
                for res_item in (score_result.get("results", []) if isinstance(score_result, dict) else []):
                    gid = res_item.get("gate_id")
                    if gid in opt.dimensions and opt.dimensions[gid].status != GateStatus.NOT_APPLICABLE:
                        opt.dimensions[gid].confidence = ConfidenceResult(**res_item)

    def _build_commercial_confidence_input(self, opt: OptionAssessment, dim: DimensionAssessment) -> dict:
        """Build ConfidenceInputs for C_COMMERCIAL from cost_schedule outputs and stored evidence."""
        cs = opt.cost_schedule
        eids = list(dict.fromkeys(dim.evidence_ids or []))
        tier_by_eid: dict[str, str] = {}
        if eids:
            val = self.invoke("validate_evidence", {"claims": [{"evidence_id": eid} for eid in eids]})
            for r in (val.get("results", []) if isinstance(val, dict) else []):
                if r.get("resolves") and r.get("tier"):
                    tier_by_eid[r["evidence_id"]] = r["tier"]

        items: list[dict] = []
        if cs and cs.inputs:
            for idx, inp in enumerate(cs.inputs):
                inp_eids = [e for e in (inp.get("evidence_ids") or []) if e in tier_by_eid]
                best_ev = None
                if inp_eids:
                    eid = inp_eids[0]
                    tier = tier_by_eid[eid]
                    best_ev = {
                        "evidence_id": eid,
                        "tier": tier,
                        "source_reliability": "HIGH" if tier == "T1" else "MEDIUM",
                    }
                items.append({
                    "item_id": f"CHK-C-{inp.get('name', idx)}",
                    "mandatory": True,
                    "best_evidence": best_ev,
                    "checked": best_ev is not None,
                })
        if not items:
            items.append({
                "item_id": "CHK-C-INPUTS",
                "mandatory": True,
                "best_evidence": None,
                "checked": False,
            })

        agreeing = sum(1 for i in items if i["checked"])
        return {
            "gate_id": GateId.C_COMMERCIAL.value,
            "determination_mode": f"STATUS_{dim.status.value}",
            "items": items,
            "independent_agreeing_records": agreeing,
            "disagreeing_records": 0,
            "technical_uncertainty_flags": [],
            "unresolved_conflict": False,
            "has_t1_verification": False,
            "has_unit_level_evidence": False,
            "agent_failed": False,
        }

    def _phase_decide(self, state: OrchestratorState) -> FinalRecommendation:
        """Phase 9: Rank options, select decision, build recommendation."""
        priority = state.intake.get("priority") or (state.project_requirement or {}).get("priority", "SCHEDULE")
        ranked = rank_options(state.option_assessments, priority)

        req = state.project_requirement or {}
        if not state.intake.get("required_on_site_date") and req.get("required_on_site_date"):
            state.intake["required_on_site_date"] = req["required_on_site_date"]
        if not state.intake.get("decision_by_date") and req.get("decision_by_date"):
            state.intake["decision_by_date"] = req["decision_by_date"]

        rec = build_recommendation(
            request_id=state.request_id,
            intake=state.intake,
            option_assessments=ranked,
            confidence_results=state.confidence_results,
            contradictions=state.contradictions,
            assumptions=[],
            run_log_id=state.request_id,
            data_origins=[DataOrigin.SYNTHETIC]
        )

        schema_result = self.invoke("validate_schema", {
            "schema_ref": "FinalRecommendation",
            "instance": rec.model_dump(mode="json"),
            "run_invariants": True
        })

        if not schema_result.get("valid", False):
            self._log(state, "SCHEMA_INVALID", f"{schema_result.get('errors')} {schema_result.get('invariant_violations')}")
            rec = validate_and_downgrade(rec)

        return rec

    def _build_failure_recommendation(self, state: OrchestratorState, error: str) -> FinalRecommendation:
        """Build a useful failure response per Part 2 Section 14."""
        from buildcycle.models.evidence import (
            FinalRecommendation,
            OptionAssessment,
            DimensionAssessment,
            WeakestDimension,
            DecisionConfidence,
            CostImplications,
            ScheduleImplications,
        )
        from buildcycle.models.primitives import DataOrigin, Decision, GateId, GateStatus, AssessmentState, Band

        # Create a minimal valid option assessment for the failure case
        dims = {
            GateId.G1_AVAILABILITY.value: DimensionAssessment(
                status=GateStatus.UNRESOLVED,
                assessment_state=AssessmentState.COMPLETED,
                evidence_ids=[],
                key_findings=[error],
                missing_items=["Orchestration failed before assessment"],
            ),
            GateId.G2_TECHNICAL.value: DimensionAssessment(
                status=GateStatus.UNRESOLVED,
                assessment_state=AssessmentState.COMPLETED,
                evidence_ids=[],
                key_findings=[],
                missing_items=["Not assessed"],
            ),
            GateId.G3_CONDITION.value: DimensionAssessment(
                status=GateStatus.UNRESOLVED,
                assessment_state=AssessmentState.COMPLETED,
                evidence_ids=[],
                key_findings=[],
                missing_items=["Not assessed"],
            ),
            GateId.G4_AUTHORIZATION.value: DimensionAssessment(
                status=GateStatus.UNRESOLVED,
                assessment_state=AssessmentState.COMPLETED,
                evidence_ids=[],
                key_findings=[],
                missing_items=["Not assessed"],
            ),
            GateId.C_COMMERCIAL.value: DimensionAssessment(
                status=GateStatus.UNRESOLVED,
                assessment_state=AssessmentState.COMPLETED,
                evidence_ids=[],
                key_findings=[],
                missing_items=["Not assessed"],
            ),
        }

        fail_option = OptionAssessment(
            option_id="OPT-FAIL",
            option_type="PROCURE_NEW",
            project_id=state.intake.get("receiving_project_id", "PRJ-UNKNOWN"),
            tier="ELIMINATED",
            elimination_reasons=[GateId.G1_AVAILABILITY],
            dimensions=dims,
        )

        rec_id = f"REC-F-{state.request_id[:8].upper().replace('-', '')}"
        print(f"DEBUG: recommendation_id = {rec_id}")
        return FinalRecommendation(
            recommendation_id=rec_id,
            request_id=state.request_id,
            generated_at=datetime.utcnow(),
            decision=Decision.INSUFFICIENT_INFORMATION,
            rationale=f"Orchestration failed: {error}. Intake: {state.intake.get('request_text')}",
            option_assessments=[fail_option],
            ranked_option_ids=["OPT-FAIL"],
            weakest_dimension=WeakestDimension(
                option_id="OPT-FAIL",
                gate_id=GateId.G1_AVAILABILITY,
                band=Band.LOW,
                score=0.0,
            ),
            decision_confidence=DecisionConfidence(
                score=0.0,
                band=Band.LOW,
                bounded_by="ORCHESTRATION_FAILED",
            ),
            cost_implications=CostImplications(
                summary="N/A - orchestration failed",
                computation_ids=[],
                input_status_breakdown={},
            ),
            schedule_implications=ScheduleImplications(
                summary="N/A - orchestration failed",
                computation_ids=[],
                input_status_breakdown={},
            ),
            outstanding_risks=[error],
            unresolved_contradictions=[],
            required_approvals=[],
            parallel_resolution_plan=[],
            assumptions=[],
            handoff_ids=[],
            evidence_ids=[],
            data_origins_present=[DataOrigin.SYNTHETIC],
            synthetic_data_notice="All records in this run are synthetic demonstration data, not verified real-world facts.",
            run_log_id=state.request_id,
            no_action_authorised=True,
        )

    def _log(self, state: OrchestratorState, phase: str, message: str):
        state.run_log.append({
            "timestamp": datetime.utcnow().isoformat(),
            "phase": phase,
            "message": message
        })
