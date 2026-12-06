"""Orchestrator - main coordination flow per Part 2 Section 6 and Part 5 F8."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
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

            # Phase 8: Compute cost and schedule for surviving options
            self._log(state, "COMMERCIAL", "Computing cost and schedule")
            self._phase_commercial(state)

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
        project = self.invoke("get_record", {
            "entity_type": "Project",
            "entity_id": intake["receiving_project_id"]
        })
        if not project or "error_code" in project:
            raise ValueError(f"Project {intake['receiving_project_id']} not found")

        state.intake["project"] = project

    def _phase_requirement(self, state: OrchestratorState):
        """Phase 1: Get or create ProjectRequirement."""
        intake = state.intake
        req_id = intake.get("requirement_id")

        if req_id:
            req = self.invoke("get_record", {
                "entity_type": "ProjectRequirement",
                "entity_id": req_id
            })
            if req and "error_code" not in req:
                state.project_requirement = req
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
        req = state.project_requirement
        eq_class = req.get("equipment_class") or intake.get("equipment_class")

        # Discover assets
        discover_req = AgentRequest(
            task_id=f"task-discover-{state.request_id}",
            correlation_id=state.request_id,
            idempotency_key=f"discover-{state.request_id}",
            agent_id="discover_assets",
            option_type=OptionType.NONE,
            project_ids=[intake["receiving_project_id"]],
            requirement_refs=[{"requirement_id": req.get("requirement_id", ""), "mandatory_item_ids": []}],
            evidence_scope=intake.get("evidence_scope", []),
            constraints={
                "demand_filter": {"equipment_class": eq_class, "excluded_project_ids": [intake["receiving_project_id"]]},
                "physical_verification_max_age_days": 30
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
            requirement_refs=[{"requirement_id": req.get("requirement_id", ""), "mandatory_item_ids": []}],
            supplier_ids=[],
            evidence_scope=intake.get("evidence_scope", []),
            constraints={},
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

    def _phase_compare_specifications(self, state: OrchestratorState):
        """Phase 4: Build comparison bundles and run deterministic compare_specifications."""
        req = state.project_requirement
        req_items = req.get("items", [])
        candidates = state.candidates

        if not candidates or not req_items:
            return

        # Build comparison bundles for each candidate
        for candidate in candidates:
            eq_id = candidate.get("equipment_id")
            if not eq_id:
                continue

            # Check if short-circuited (G1 FAIL)
            existence = candidate.get("existence_status")
            if existence == "REFUTED":
                self._log(state, "SHORT_CIRCUIT", f"{eq_id} G1 FAIL - skipping comparison")
                continue

            # Fetch equipment specification
            spec_result = self.invoke("search_records", {
                "entity_type": "EquipmentSpecification",
                "filters": {"subject_id": eq_id, "subject_type": "EQUIPMENT"},
                "limit": 1
            })

            spec_records = spec_result.get("records", [])
            if not spec_records:
                self._log(state, "NO_SPEC", f"No specification found for {eq_id}")
                continue

            spec = spec_records[0]
            attributes = spec.get("attributes", [])

            # Build comparisons for each requirement item
            comparisons = []
            for req_item in req_items:
                attr_key = req_item.get("attribute_key")
                # Find matching attribute in specification
                spec_attr = next((a for a in attributes if a.get("attribute_key") == attr_key), None)

                if not spec_attr:
                    self._log(state, "MISSING_ATTR", f"No attribute {attr_key} in spec for {eq_id}")
                    continue

                attr_data = spec_attr.get("attr", {})
                candidate_values = [{
                    "value": attr_data.get("value"),
                    "unit": attr_data.get("unit"),
                    "evidence_id": attr_data.get("evidence_ids", [None])[0] if attr_data.get("evidence_ids") else None,
                    "tier": spec.get("evidence_tier", "T3"),
                    "specificity": spec.get("specificity", "MODEL_LEVEL"),
                    "verification_status": attr_data.get("verification_status", "UNVERIFIED"),
                }]

                # Filter out candidates without evidence
                candidate_values = [cv for cv in candidate_values if cv.get("evidence_id")]

                if not candidate_values:
                    self._log(state, "NO_EVIDENCE", f"No evidence for attribute {attr_key} in {eq_id}")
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

            if not comparisons:
                continue

            # Invoke deterministic compare_specifications
            compare_result = self.invoke("compare_specifications", {
                "subject_type": "EQUIPMENT",
                "comparisons": comparisons
            })

            # Store comparison results for the interoperability agent
            candidate["comparison_results"] = compare_result.get("results", [])
            self._log(state, "COMPARE_DONE", f"Comparison completed for {eq_id}: {len(candidate['comparison_results'])} results")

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
        # Get pre-computed comparison results
        comparison_results = []
        if not is_quotation:
            candidate = next((c for c in state.candidates if c.get("equipment_id") == eq_id), None)
            if candidate:
                comparison_results = candidate.get("comparison_results", [])

        constraints = {"engineering_signoff_required_classes": ["MV_SWITCHGEAR", "LV_SWITCHGEAR", "TRANSFORMER", "UPS", "DIESEL_GENERATOR"]}
        if comparison_results:
            # Build comparison_bundle in the format the interoperability agent expects
            comparisons = []
            for cr in comparison_results:
                comparisons.append({
                    "requirement_item_id": cr.get("requirement_item_id"),
                    "attribute_key": cr.get("attribute_key"),
                    "operator": cr.get("operator", "EQ"),
                    "required_value": cr.get("required_value"),
                    "required_unit": cr.get("required_unit"),
                    "tolerance": cr.get("tolerance"),
                    "mandatory": cr.get("mandatory", False),
                    # The agent will re-run compare_specifications, but we pass the results
                    # as pre-computed to avoid redundant computation
                })
            constraints["comparison_bundle"] = {
                "subject_type": "QUOTED_ITEM" if is_quotation else "EQUIPMENT",
                "comparisons": comparisons
            }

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
            constraints={"inspection_validity_days": 180},
            data_origin=DataOrigin.SYNTHETIC,
            deadline_ms=90000
        )

    def _build_auth_request(self, state: OrchestratorState, eq_id: str) -> AgentRequest:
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
            constraints={},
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
                "instance": result.model_dump(),
                "run_invariants": True
            })
            if not schema_result.get("valid", False):
                self._log(state, "VALIDATION_FAIL", f"{key}: {schema_result.get('errors')}")
                continue

            # 2. Evidence validation
            evidence_ids = []
            for gf in result.gate_findings:
                evidence_ids.extend(gf.evidence_ids)
            for finding in gf.findings:
                evidence_ids.extend(finding.evidence_ids)

            if evidence_ids:
                ev_result = self.invoke("validate_evidence", {
                    "claims": [{"evidence_id": eid, "attribute": "", "claimed_value": None} for eid in evidence_ids]
                })
                # Check results

            # 3. Tier/scope/coverage checks - simplified
            # Would implement full Section 7 checks here

    def _phase_contradictions(self, state: OrchestratorState):
        """Phase 6: Detect and classify contradictions."""
        # Value conflicts from compare_specifications CONFLICTING results
        # Identity conflicts from reconcile_inventory CONTRADICTORY clusters
        # Status conflicts from differing agent findings
        # For now, collect from reconciliation
        if state.reconciliation:
            for cluster in state.reconciliation.get("clusters", []):
                if cluster.get("relation") == "CONTRADICTORY":
                    for conflict in cluster.get("conflicts", []):
                        state.contradictions.append({
                            "conflict_type": "VALUE",
                            "description": f"Contradictory {conflict['field']}: {conflict['values']}",
                            "evidence_ids": [],
                            "handoff_id": f"HO-CONTRADICTION-{uuid4().hex[:8]}"
                        })

    def _phase_commercial(self, state: OrchestratorState):
        """Phase 7: Compute cost and schedule for surviving options."""
        # Build option assessments with current gate statuses
        self._build_option_assessments(state)

        # Compute cost for each option
        for opt in state.option_assessments:
            if opt.tier == "ELIMINATED":
                continue

            cost_input = self._build_cost_input(state, opt)
            cost_result = self.invoke("compute_cost_schedule", cost_input)
            opt.cost_schedule = CostScheduleResult(**cost_result) if isinstance(cost_result, dict) else cost_result

    def _build_option_assessments(self, state: OrchestratorState):
        """Build OptionAssessment objects from agent results."""
        candidates = state.candidates
        procurement = state.procurement_options
        intake = state.intake

        option_candidates = build_option_candidates(candidates, procurement, intake["receiving_project_id"])

        for oc in option_candidates:
            dims = create_empty_dimensions()

            # Get relevant agent results
            eq_id = oc.equipment_id
            interop_key = f"assess_interoperability-{eq_id}" if eq_id else f"assess_interoperability-QUO-{oc.supplier_id}"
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

            # Assign gate statuses
            availability_rec = candidate if candidate else {}

            # G1
            dims[GateId.G1_AVAILABILITY.value] = assign_gate_status(
                GateId.G1_AVAILABILITY, oc.option_type,
                availability_record=availability_rec,
                short_circuit=False
            )

            # G2
            comparison_results = []
            if interop_result:
                comparison_results = interop_result.payload.get("requirement_results", [])
            dims[GateId.G2_TECHNICAL.value] = assign_gate_status(
                GateId.G2_TECHNICAL, oc.option_type,
                comparison_results=comparison_results,
                requirement_items=state.project_requirement.get("items", []),
                engineering_signoff=False,  # Would check for DOC-S1-ENGSIGN
                signoff_required_classes=["MV_SWITCHGEAR", "LV_SWITCHGEAR", "TRANSFORMER", "UPS", "DIESEL_GENERATOR"],
                equipment_class=state.project_requirement.get("equipment_class", "")
            )

            # G3
            dims[GateId.G3_CONDITION.value] = assign_gate_status(
                GateId.G3_CONDITION, oc.option_type,
                condition_record=condition_rec
            )

            # G4
            ownership_no_change = (oc.option_type == OptionType.REUSE and
                                   candidate and candidate.get("recorded_project_id") == intake["receiving_project_id"])
            dims[GateId.G4_AUTHORIZATION.value] = assign_gate_status(
                GateId.G4_AUTHORIZATION, oc.option_type,
                authorization_record=auth_rec,
                ownership_no_change=ownership_no_change
            )

            # C_COMMERCIAL - will be assigned after cost computation
            dims[GateId.C_COMMERCIAL.value] = assign_gate_status(
                GateId.C_COMMERCIAL, oc.option_type,
                cost_schedule_result={"status": "PENDING"},
                required_on_site=state.intake.get("required_on_site_date"),
                budget_limit=None
            )

            # Check short-circuit
            short_circuit = any(d.status == GateStatus.FAIL for d in dims.values())
            if short_circuit:
                for gate_id, dim in dims.items():
                    if dim.status == GateStatus.UNRESOLVED:
                        dims[gate_id] = DimensionAssessment(
                            status=GateStatus.UNRESOLVED,
                            assessment_state="SKIPPED_AFTER_FAIL",
                            evidence_ids=[],
                            key_findings=[],
                            missing_items=["Skipped after verified FAIL on another gate"]
                        )

            # Compute tier
            from buildcycle.kernel.ranker import compute_tier
            tier = compute_tier(OptionAssessment(
                option_id=oc.option_id,
                option_type=oc.option_type,
                equipment_id=oc.equipment_id,
                project_id=oc.project_id,
                supplier_id=oc.supplier_id,
                tier="",
                dimensions=dims
            ))

            state.option_assessments.append(OptionAssessment(
                option_id=oc.option_id,
                option_type=oc.option_type,
                equipment_id=oc.equipment_id,
                project_id=oc.project_id,
                supplier_id=oc.supplier_id,
                tier=tier,
                dimensions=dims
            ))

    def _build_cost_input(self, state: OrchestratorState, opt: OptionAssessment) -> dict:
        """Build compute_cost_schedule input for an option."""
        # This would be populated from agent findings and evidence
        # For now, return minimal input
        return {
            "mode": "OPTION_PLAN",
            "option_id": opt.option_id,
            "option_type": opt.option_type.value,
            "as_of_date": state.intake.get("as_of_date", date.today().isoformat()),
            "currency": "USD",
            "cost_items": [],
            "schedule_steps": [],
            "required_on_site_date": state.intake.get("required_on_site_date"),
            "decision_by_date": state.intake.get("decision_by_date"),
        }

    def _phase_scoring(self, state: OrchestratorState):
        """Phase 8: Score confidence for each dimension."""
        # Build confidence inputs and call score_confidence
        gate_inputs = []

        for opt in state.option_assessments:
            for gate_id, dim in opt.dimensions.items():
                if dim.status == GateStatus.NOT_APPLICABLE:
                    continue

                # Build ConfidenceInputs from dimension findings
                items = []
                # This would be built from actual evidence
                # Simplified for now

                gate_inputs.append({
                    "gate_id": gate_id,
                    "determination_mode": f"STATUS_{dim.status.value}",
                    "items": items,
                    "independent_agreeing_records": 0,
                    "disagreeing_records": 0,
                    "technical_uncertainty_flags": [],
                    "unresolved_conflict": False,
                    "has_t1_verification": gate_id == GateId.G1_AVAILABILITY.value,
                    "has_unit_level_evidence": gate_id == GateId.G2_TECHNICAL.value,
                    "agent_failed": dim.assessment_state == "AGENT_FAILED"
                })

        if gate_inputs:
            score_result = self.invoke("score_confidence", {
                "mode": "GATE",
                "gate_inputs": gate_inputs
            })
            state.confidence_results = score_result

    def _phase_decide(self, state: OrchestratorState) -> FinalRecommendation:
        """Phase 9: Rank options, select decision, build recommendation."""
        # Rank options
        priority = state.intake.get("priority", "SCHEDULE")
        ranked = rank_options(state.option_assessments, priority)

        # Find lowest cost
        lowest = get_lowest_cost_option(ranked)

        # Select decision
        ctx = DecisionContext(
            ranked_options=ranked,
            lowest_cost_option=lowest,
            policy=state.intake.get("policy_overrides", {}),
            required_on_site=state.intake.get("required_on_site_date"),
            decision_by=state.intake.get("decision_by_date"),
            impact_threshold=state.intake.get("policy_overrides", {}).get("human_approval_impact_threshold", {})
        )

        decision, proposed_action, rec_id, approvals, parallel_plan, breach = select_decision(ctx)

        # Build recommendation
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

        # Validate schema
        schema_result = self.invoke("validate_schema", {
            "schema_ref": "FinalRecommendation",
            "instance": rec.model_dump(),
            "run_invariants": True
        })

        if not schema_result.get("valid", False):
            self._log(state, "SCHEMA_INVALID", schema_result.get("errors"))
            # Apply downgrade per Part 2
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
