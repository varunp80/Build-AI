"""Orchestrator - main coordination flow per Part 2 Section 6 and Part 5 F8."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
import concurrent.futures
import json
import sqlite3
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

    def _run_agents_parallel(self, agent_calls: list[tuple[str, dict]]) -> list[dict]:
        """Run independent agent calls in parallel using ThreadPoolExecutor.

        Each call executes in its own thread via self.invoke(), which internally
        manages its own event loop for async agent dispatch. Individual failures
        are captured as error dicts rather than raising, so a single agent
        failure does not crash the workflow.

        Args:
            agent_calls: List of (agent_id, arguments_dict) tuples.

        Returns:
            List of result dicts in the same order as agent_calls.
        """
        if not agent_calls:
            return []

        results: list[dict | None] = [None] * len(agent_calls)

        def _call(index: int, agent_id: str, args: dict) -> None:
            try:
                result = self.invoke(agent_id, args)
                if isinstance(result, dict):
                    results[index] = result
                else:
                    results[index] = {
                        "error_code": "INVALID_RESULT",
                        "message": str(result),
                        "retryable": False,
                    }
            except Exception as exc:  # noqa: BLE001 - capture and continue
                results[index] = {
                    "error_code": "AGENT_FAILURE",
                    "message": str(exc),
                    "retryable": False,
                }

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(agent_calls)) as pool:
            futures = [
                pool.submit(_call, i, agent_id, args)
                for i, (agent_id, args) in enumerate(agent_calls)
            ]
            concurrent.futures.wait(futures)

        return [
            r if r is not None else {"error_code": "AGENT_FAILURE", "message": "Unknown error", "retryable": False}
            for r in results
        ]

    def _record_skip(self, state: OrchestratorState, agent_id: str, reason: str) -> None:
        """Persist an explicit SKIPPED agent run so conditional skips are never shown as success."""
        raw_store = getattr(self.invoke, "raw_store", None)
        if raw_store is None:
            return
        try:
            from backend.app.audit.service import save_agent_run
            import hashlib

            idem = f"SKIP-{state.request_id}-{agent_id}-{hashlib.sha256(reason.encode()).hexdigest()[:8]}"
            save_agent_run(
                raw_store.conn,
                task_id=state.request_id,
                correlation_id=state.request_id,
                agent_id=agent_id,
                idempotency_key=idem,
                args_hash=hashlib.sha256(reason.encode()).hexdigest(),
                prompt_hash="",
                model_id="deterministic",
                request_obj={"agent_id": agent_id, "conditional_skip": True},
                result_obj={"status": "SKIPPED", "reason": reason},
                status="SKIPPED",
                error_obj=None,
                orchestration_run_id=state.request_id,
            )
        except Exception:  # pragma: no cover - audit must never break orchestration
            pass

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

        # Get project record: canonical entity store first, then workspace projects.
        project_id = intake["receiving_project_id"]
        project = None
        project_resp = self.invoke("get_record", {
            "entity_type": "Project",
            "entity_id": project_id
        })
        if project_resp and "error_code" not in project_resp:
            project = project_resp.get("record") if isinstance(project_resp, dict) and isinstance(project_resp.get("record"), dict) else project_resp
        else:
            rows = self._workspace_query(
                "SELECT * FROM workspace_projects WHERE id = ?",
                (project_id,),
            )
            if rows:
                project = self._row_to_project_dict(rows[0])

        if project is None:
            raise ValueError(f"Project {project_id} not found")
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
            "equipment_class": intake.get("equipment_class"),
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

        # Invoke independent agents in parallel (Phase 2 initial group: all 5 agents)
        waste_req = self._build_waste_intelligence_request(state)
        risk_req = self._build_project_risk_request(state)
        memory_req = self._build_construction_memory_request(state)

        agent_calls = [
            ("discover_assets", discover_req),
            ("analyse_procurement", procure_req),
            ("waste_intelligence", waste_req),
            ("project_risk", risk_req),
            ("construction_memory", memory_req),
        ]
        results = self._run_agents_parallel(agent_calls)
        for (agent_id, _), result in zip(agent_calls, results):
            state.agent_results[agent_id] = AgentResult(**result) if isinstance(result, dict) else result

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
                for skipped_agent in ("assess_interoperability", "assess_condition", "assess_transfer_authorization"):
                    self._record_skip(
                        state,
                        skipped_agent,
                        f"Candidate {eq_id} short-circuited: existence_status=REFUTED (G1 FAIL)",
                    )
                continue

            # Run three agents in parallel
            agents_to_run = [
                ("assess_interoperability", self._build_interop_request(state, eq_id, mandatory_items, req_items).model_dump()),
                ("assess_condition", self._build_condition_request(state, eq_id).model_dump()),
                ("assess_transfer_authorization", self._build_auth_request(state, eq_id).model_dump()),
            ]
            results = self._run_agents_parallel(agents_to_run)
            for (agent_name, _), result in zip(agents_to_run, results):
                state.agent_results[f"{agent_name}-{eq_id}"] = AgentResult(**result) if isinstance(result, dict) else result

        if not state.candidates:
            for skipped_agent in ("assess_interoperability", "assess_condition", "assess_transfer_authorization"):
                self._record_skip(state, skipped_agent, "No qualifying discovered candidate with equipment_id")

        # Also assess procurement G2
        if quotation_ids:
            for quo_id in quotation_ids[:1]:  # Assess first quotation for baseline
                interop_req = self._build_interop_request(state, quo_id, mandatory_items, req_items, is_quotation=True)
                result = self.invoke("assess_interoperability", interop_req.model_dump())
                state.agent_results[f"assess_interoperability-QUO-{quo_id}"] = AgentResult(**result) if isinstance(result, dict) else result
        else:
            self._record_skip(state, "assess_interoperability", "No supplier quotations available for quotation interop assessment")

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

    # ------------------------------------------------------------------
    # Workspace data access for agents 6-8 (waste, risk, memory)
    # ------------------------------------------------------------------

    def _get_workspace_conn(self) -> sqlite3.Connection | None:
        """Get the workspace SQLite connection from the invoker, if available.

        The DispatcherToolInvoker shares a BuildCycleStore (raw_store) whose
        connection also holds the workspace tables (workspace_materials,
        workspace_recovery_items, workspace_projects, consumption_feedback,
        agent_runs).  Guarded so the orchestrator works with mock invokers in
        tests where raw_store is absent.
        """
        raw_store = getattr(self.invoke, "raw_store", None)
        if raw_store is not None:
            return getattr(raw_store, "conn", None)
        return None

    def _workspace_query(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        """Execute a read-only SQL query against the workspace DB and return rows as dicts."""
        conn = self._get_workspace_conn()
        if conn is None:
            return []
        try:
            from backend.app.database.connection import connection_lock
            with connection_lock(conn):
                rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]
        except sqlite3.Error:
            return []

    def _material_to_agent_dict(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row.get("id"),
            "project_id": row.get("project_id"),
            "name": row.get("name"),
            "unit": row.get("unit"),
            "required_qty": float(row.get("required_qty") or 0),
            "planned_qty": float(row.get("required_qty") or 0),
            "consumed_qty": float(row.get("consumed_qty") or 0),
            "actual_qty": float(row.get("actual_qty") or 0),
            "leftover_qty": float(row.get("leftover_qty") or 0),
            "rate": float(row.get("rate") or 0),
            "condition_status": "INSPECTION_REQUIRED",
            "physical_verified": False,
            "evidence_ids": [],
        }

    def _recovery_to_agent_dict(self, row: dict[str, Any]) -> dict[str, Any]:
        evidence_ids: list[str] = []
        raw = row.get("evidence_ids_json") or row.get("evidence_ids") or "[]"
        if isinstance(raw, str):
            try:
                evidence_ids = json.loads(raw)
            except json.JSONDecodeError:
                evidence_ids = []
        elif isinstance(raw, list):
            evidence_ids = [str(e) for e in raw]
        return {
            "id": row.get("id"),
            "kind": row.get("kind"),
            "project_id": row.get("project_id"),
            "material_name": row.get("material_name"),
            "unit": row.get("unit"),
            "quantity": float(row.get("quantity") or 0),
            "rate": float(row.get("rate") or 0),
            "condition_status": row.get("condition_status") or "INSPECTION_REQUIRED",
            "physical_verified": bool(row.get("physical_verified")),
            "authorization_granted": bool(row.get("authorization_granted")),
            "evidence_ids": evidence_ids,
        }

    def _row_to_project_dict(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row.get("id"),
            "name": row.get("name"),
            "materials": [],  # populated by caller from workspace_materials
        }

    def _build_waste_intelligence_request(self, state: OrchestratorState) -> dict[str, Any]:
        """Build a waste_intelligence AgentRequest backed by real workspace material data."""
        project_ids = [state.intake["receiving_project_id"]]
        materials: list[dict[str, Any]] = []
        for row in self._workspace_query(
            "SELECT * FROM workspace_materials WHERE project_id IN (%s)" % ",".join("?" for _ in project_ids),
            tuple(project_ids),
        ):
            materials.append(self._material_to_agent_dict(row))

        return {
            "task_id": f"task-waste-{state.request_id}",
            "correlation_id": state.request_id,
            "idempotency_key": f"waste-{state.request_id}",
            "agent_id": "waste_intelligence",
            "option_type": OptionType.NONE,
            "equipment_ids": [],
            "project_ids": project_ids,
            "requirement_refs": [],
            "supplier_ids": [],
            "quotation_ids": [],
            "specific_questions": [],
            "evidence_scope": state.intake.get("evidence_scope", []),
            "constraints": {"as_of_date": state.intake.get("as_of_date") or date.today().isoformat(), "materials": materials},
            "data_origin": DataOrigin.SYNTHETIC,
            "deadline_ms": 90000,
        }

    def _build_project_risk_request(self, state: OrchestratorState) -> dict[str, Any]:
        """Build a project_risk AgentRequest backed by real workspace recovery/recommendation data."""
        project_ids = [state.intake["receiving_project_id"]]
        recovery_rows = self._workspace_query("SELECT * FROM workspace_recovery_items")
        recovery_items = [self._recovery_to_agent_dict(r) for r in recovery_rows]
        rec_rows = self._workspace_query("SELECT * FROM workspace_recommendations")
        recommendations = [dict(r) for r in rec_rows]

        gate_statuses: dict[str, str] = {}
        for item in recovery_items:
            g1 = "PASS" if item.get("physical_verified") else "UNRESOLVED"
            cs = item.get("condition_status", "")
            g3 = "PASS" if cs == "READY_FOR_REUSE" else ("FAIL" if cs == "NOT_RECOMMENDED" else "UNRESOLVED")
            g4 = "PASS" if item.get("authorization_granted") else "UNRESOLVED"
            for gid, val in (("G1_AVAILABILITY", g1), ("G3_CONDITION", g3), ("G4_AUTHORIZATION", g4)):
                prev = gate_statuses.get(gid)
                if prev is None or val in ("FAIL", "UNRESOLVED"):
                    gate_statuses[gid] = val

        return {
            "task_id": f"task-risk-{state.request_id}",
            "correlation_id": state.request_id,
            "idempotency_key": f"risk-{state.request_id}",
            "agent_id": "project_risk",
            "option_type": OptionType.NONE,
            "equipment_ids": [],
            "project_ids": project_ids,
            "requirement_refs": [],
            "supplier_ids": [],
            "quotation_ids": [],
            "specific_questions": [],
            "evidence_scope": state.intake.get("evidence_scope", []),
            "constraints": {
                "as_of_date": state.intake.get("as_of_date") or date.today().isoformat(),
                "recovery_items": recovery_items,
                "recommendations": recommendations,
                "gate_statuses": gate_statuses,
                "equipment_conditions": [],
            },
            "data_origin": DataOrigin.SYNTHETIC,
            "deadline_ms": 90000,
        }

    def _build_construction_memory_request(self, state: OrchestratorState) -> dict[str, Any]:
        """Build a construction_memory AgentRequest backed by real workspace surplus/feedback data."""
        project_ids = [state.intake["receiving_project_id"]]
        avail_rows = self._workspace_query(
            "SELECT * FROM workspace_recovery_items WHERE kind = 'AVAILABLE' AND quantity > 0"
        )
        recovery_items = [self._recovery_to_agent_dict(r) for r in avail_rows]

        proj_rows = self._workspace_query(
            "SELECT * FROM workspace_projects WHERE id IN (%s)" % ",".join("?" for _ in project_ids),
            tuple(project_ids),
        )
        projects = []
        for r in proj_rows:
            proj = self._row_to_project_dict(r)
            mat_rows = self._workspace_query(
                "SELECT * FROM workspace_materials WHERE project_id = ?",
                (proj["id"],),
            )
            proj["materials"] = [self._material_to_agent_dict(m) for m in mat_rows]
            projects.append(proj)

        fb_rows = self._workspace_query("SELECT * FROM consumption_feedback")
        consumption_feedback = [dict(r) for r in fb_rows]

        return {
            "task_id": f"task-memory-{state.request_id}",
            "correlation_id": state.request_id,
            "idempotency_key": f"memory-{state.request_id}",
            "agent_id": "construction_memory",
            "option_type": OptionType.NONE,
            "equipment_ids": [],
            "project_ids": project_ids,
            "requirement_refs": [],
            "supplier_ids": [],
            "quotation_ids": [],
            "specific_questions": [],
            "evidence_scope": state.intake.get("evidence_scope", []),
            "constraints": {
                "as_of_date": state.intake.get("as_of_date") or date.today().isoformat(),
                "recovery_items": recovery_items,
                "projects": projects,
                "consumption_feedback": consumption_feedback,
            },
            "data_origin": DataOrigin.SYNTHETIC,
            "deadline_ms": 90000,
        }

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

        if not ranked:
            if not req.get("equipment_class"):
                missing_eq_msg = "Missing equipment_class in project requirement; cross-site asset discovery could not be scoped."
                if missing_eq_msg not in rec.outstanding_risks:
                    rec.outstanding_risks.append(missing_eq_msg)
            no_opts_msg = "No candidate equipment or supplier quotations were available for option assessment; no action is authorised."
            if no_opts_msg not in rec.outstanding_risks:
                rec.outstanding_risks.append(no_opts_msg)

        # ---- Unified Construction Intelligence Engine (Stage 4) ----
        # Integrate all 8 agents into a structured final recommendation.
        rec = self._build_unified_recommendation(state, rec)

        schema_result = self.invoke("validate_schema", {
            "schema_ref": "FinalRecommendation",
            "instance": rec.model_dump(mode="json"),
            "run_invariants": True
        })

        if not schema_result.get("valid", False):
            self._log(state, "SCHEMA_INVALID", f"{schema_result.get('errors')} {schema_result.get('invariant_violations')}")
            rec = validate_and_downgrade(rec)

        return rec

    # ------------------------------------------------------------------
    # Unified Construction Intelligence Engine - Stage 4
    # ------------------------------------------------------------------

    def _find_agent_result(self, state: OrchestratorState, agent_id: str) -> Any:
        """Find an agent result by agent_id, trying plain key first then prefixed keys.

        Agents 2-4 (interoperability, condition, authorization) are stored under
        suffixed keys like ``assess_interoperability-EQ-TX-2500-01`` in Phase 5,
        so we must fall back to a prefix match when the plain key is absent.
        """
        result = state.agent_results.get(agent_id)
        if result is not None:
            return result
        for key, value in state.agent_results.items():
            if key.startswith(agent_id + "-"):
                return value
        return None

    def _build_unified_recommendation(self, state: OrchestratorState, rec: FinalRecommendation) -> FinalRecommendation:
        """Integrate all 8 agent results into a structured final recommendation.

        Translates raw agent outputs into meaningful decision inputs with
        financial calculation integrity, risk aggregation, and evidence
        traceability.  Never double-counts reuse savings and cost avoidance;
        never treats estimated savings as realized.
        """
        agents: dict[str, Any] = {
            agent_id: self._find_agent_result(state, agent_id)
            for agent_id in (
                "discover_assets",
                "assess_interoperability",
                "assess_condition",
                "assess_transfer_authorization",
                "analyse_procurement",
                "waste_intelligence",
                "project_risk",
                "construction_memory",
            )
        }

        # Build structured summaries per agent group.
        waste_summary = self._build_waste_summary(agents)
        memory_summary = self._build_memory_summary(agents)
        risk_summary = self._build_risk_summary(agents)
        financial = self._build_financial_intelligence(state, agents, rec)
        tech_validation = self._build_technical_validation(agents)

        # Assign to recommendation fields.
        rec.waste_intelligence_summary = waste_summary
        rec.construction_memory_summary = memory_summary
        rec.project_risk_summary = risk_summary
        rec.financial_intelligence = financial
        rec.technical_validation_summary = tech_validation

        # Agent contribution summaries with evidence traceability.
        rec.agent_contributions = self._build_agent_contributions(agents)

        # Aggregate structured risks into outstanding_risks (strings).
        if risk_summary and risk_summary.get("risk_register"):
            for entry in risk_summary["risk_register"]:
                risk_str = (
                    f"{entry.get('risk_id', 'RISK')}: {entry.get('description', '')} "
                    f"(score={entry.get('score', 0)}, category={entry.get('category', 'n/a')})"
                )
                if risk_str not in rec.outstanding_risks:
                    rec.outstanding_risks.append(risk_str)

        # Collect evidence IDs from all non-failed agents.
        rec.evidence_ids = self._collect_evidence_from_agents(agents, rec.evidence_ids)

        return rec

    def _build_waste_summary(self, agents: dict[str, Any]) -> dict | None:
        """Build structured waste intelligence summary from agent 6."""
        result = agents.get("waste_intelligence")
        if not result or result.status == "FAILED":
            return None
        payload = result.payload if isinstance(result.payload, dict) else {}
        waste_records = payload.get("waste_records", [])
        total_impact = payload.get("total_cost_impact", 0.0)
        root_cause_summary = payload.get("root_cause_summary", {})
        recommendations = payload.get("recommendations", [])

        # Sum potential savings from recommendations (estimated, not realized).
        reduction_potential = 0.0
        for rec_item in recommendations:
            if isinstance(rec_item, dict):
                reduction_potential += float(rec_item.get("potential_savings", 0) or 0)

        return {
            "agent_id": "waste_intelligence",
            "status": result.status,
            "waste_records_count": len(waste_records),
            "total_cost_impact_verified": round(float(total_impact or 0), 2),
            "cost_impact_currency": "USD",
            "root_cause_summary": root_cause_summary,
            "recommendations": recommendations,
            "waste_reduction_potential_estimated": round(reduction_potential, 2),
            "evidence_ids": sorted({eid for wr in waste_records for eid in wr.get("evidence_ids", [])}),
            "missing_information": result.missing_information,
            "errors": result.errors,
            "run_notes": result.run_notes,
        }

    def _build_memory_summary(self, agents: dict[str, Any]) -> dict | None:
        """Build structured construction memory summary from agent 8."""
        result = agents.get("construction_memory")
        if not result or result.status == "FAILED":
            return None
        payload = result.payload if isinstance(result.payload, dict) else {}
        reuse_opportunities = payload.get("reuse_opportunities", [])
        learning_feedback = payload.get("learning_feedback", [])
        total_estimated_savings = payload.get("total_estimated_savings", 0.0)

        return {
            "agent_id": "construction_memory",
            "status": result.status,
            "reuse_opportunities_count": len(reuse_opportunities),
            "reuse_opportunities": reuse_opportunities,
            "total_estimated_savings": round(float(total_estimated_savings or 0), 2),
            "savings_status": "ESTIMATED_NOT_REALIZED",
            "learning_feedback": learning_feedback,
            "evidence_ids": sorted({
                eid
                for opp in reuse_opportunities
                for eid in opp.get("evidence_ids", [])
            } | {
                eid
                for fb in learning_feedback
                for eid in fb.get("evidence_ids", [])
            }),
            "missing_information": result.missing_information,
            "errors": result.errors,
            "run_notes": result.run_notes,
        }

    def _build_risk_summary(self, agents: dict[str, Any]) -> dict | None:
        """Build structured project risk summary from agent 7."""
        result = agents.get("project_risk")
        if not result or result.status == "FAILED":
            return None
        payload = result.payload if isinstance(result.payload, dict) else {}
        risk_register = payload.get("risk_register", [])

        return {
            "agent_id": "project_risk",
            "status": result.status,
            "risk_register": risk_register,
            "overall_risk_score": payload.get("overall_risk_score", 0.0),
            "risk_by_category": payload.get("risk_by_category", {}),
            "top_risks": payload.get("top_risks", []),
            "evidence_ids": sorted({eid for entry in risk_register for eid in entry.get("evidence_ids", [])}),
            "missing_information": result.missing_information,
            "errors": result.errors,
            "run_notes": result.run_notes,
        }

    def _build_financial_intelligence(
        self, state: OrchestratorState, agents: dict[str, Any], rec: FinalRecommendation
    ) -> dict | None:
        """Build combined financial intelligence with calculation integrity.

        Rules:
        - Never treat estimated savings as realized savings.
        - Never double-count reuse savings and cost avoidance.
        - Never mix procurement cost with waste-related financial impact.
        - Distinguish verified financial values from agent estimates.
        - Preserve original financial units and currencies.
        """
        procurement = agents.get("analyse_procurement")
        waste = agents.get("waste_intelligence")
        memory = agents.get("construction_memory")

        # --- Verified procurement cost (from agent 5) ---
        procurement_cost = 0.0
        currency = "USD"
        if procurement and procurement.status != "FAILED":
            payload = procurement.payload if isinstance(procurement.payload, dict) else {}
            cost_schedule = payload.get("cost_schedule")
            if isinstance(cost_schedule, dict):
                total_cost = cost_schedule.get("outputs", {}).get("total_cost")
                if total_cost is not None:
                    procurement_cost = float(total_cost)
                    currency = cost_schedule.get("outputs", {}).get("currency", currency)

        # --- Estimated reuse savings (from agent 8) - ESTIMATED ONLY ---
        reuse_savings_estimated = 0.0
        if memory and memory.status != "FAILED":
            payload = memory.payload if isinstance(memory.payload, dict) else {}
            reuse_savings_estimated = float(payload.get("total_estimated_savings", 0) or 0)

        # --- Verified waste impact (from agent 6) ---
        waste_cost_impact_verified = 0.0
        if waste and waste.status != "FAILED":
            payload = waste.payload if isinstance(waste.payload, dict) else {}
            waste_cost_impact_verified = float(payload.get("total_cost_impact", 0) or 0)

        # --- Estimated waste reduction potential (from agent 6 recommendations) ---
        waste_reduction_potential_estimated = 0.0
        if waste and waste.status != "FAILED":
            payload = waste.payload if isinstance(waste.payload, dict) else {}
            for rec_item in payload.get("recommendations", []):
                if isinstance(rec_item, dict):
                    waste_reduction_potential_estimated += float(rec_item.get("potential_savings", 0) or 0)

        # --- Cost avoidance: waste reduction only (NOT reuse savings, to avoid double-counting) ---
        cost_avoidance_estimated = round(waste_reduction_potential_estimated, 2)

        # --- Totals ---
        total_verified_impact = round(procurement_cost + waste_cost_impact_verified, 2)
        total_estimated_savings = round(reuse_savings_estimated + waste_reduction_potential_estimated, 2)
        net_position_estimated = round(procurement_cost - reuse_savings_estimated - waste_reduction_potential_estimated, 2)

        # --- Build calculation notes ---
        notes = (
            f"Procurement cost {procurement_cost:.2f} {currency} from supplier quotations (verified). "
            f"Reuse savings {reuse_savings_estimated:.2f} {currency} estimated from construction memory (NOT realized). "
            f"Waste cost impact {waste_cost_impact_verified:.2f} {currency} verified from material variance records. "
            f"Waste reduction potential {waste_reduction_potential_estimated:.2f} {currency} estimated from recommendations. "
            "Reuse savings and waste reduction potential are tracked separately to avoid double-counting."
        )

        return {
            "agent_contributors": ["analyse_procurement", "waste_intelligence", "construction_memory"],
            "procurement_cost_verified": round(procurement_cost, 2),
            "procurement_cost_currency": currency,
            "reuse_savings_estimated": round(reuse_savings_estimated, 2),
            "reuse_savings_currency": currency,
            "reuse_savings_realized": 0.0,
            "reuse_savings_status": "ESTIMATED_NOT_REALIZED",
            "waste_cost_impact_verified": round(waste_cost_impact_verified, 2),
            "waste_cost_impact_currency": currency,
            "waste_reduction_potential_estimated": round(waste_reduction_potential_estimated, 2),
            "waste_reduction_potential_currency": currency,
            "cost_avoidance_estimated": cost_avoidance_estimated,
            "cost_avoidance_currency": currency,
            "cost_avoidance_note": "Derived from waste reduction recommendations only; reuse savings tracked separately.",
            "total_verified_financial_impact": total_verified_impact,
            "total_verified_financial_impact_currency": currency,
            "total_estimated_savings_potential": total_estimated_savings,
            "total_estimated_savings_potential_currency": currency,
            "net_financial_position_estimated": net_position_estimated,
            "net_financial_position_currency": currency,
            "double_counting_avoided": True,
            "calculation_notes": notes,
        }

    def _build_technical_validation(self, agents: dict[str, Any]) -> dict | None:
        """Build technical validation summary across G1-G4 gates from agents 1-5."""
        dims: dict[str, dict[str, Any]] = {}

        # Agent 1: discover_assets → G1 availability evidence
        discover = agents.get("discover_assets")
        if discover and discover.status != "FAILED":
            dims["G1_AVAILABILITY"] = {
                "source_agent": "discover_assets",
                "status": "ASSESSED",
                "evidence_ids": sorted({eid for gf in discover.gate_findings for eid in getattr(gf, "evidence_ids", [])}),
                "missing_items": [mi.get("item", "") for mi in discover.missing_information],
            }

        # Agent 2: assess_interoperability → G2 technical
        interop = agents.get("assess_interoperability")
        if interop and interop.status != "FAILED":
            dims["G2_TECHNICAL"] = {
                "source_agent": "assess_interoperability",
                "status": "ASSESSED",
                "evidence_ids": sorted({eid for gf in interop.gate_findings for eid in getattr(gf, "evidence_ids", [])}),
                "missing_items": [mi.get("item", "") for mi in interop.missing_information],
            }

        # Agent 3: assess_condition → G3 condition
        condition = agents.get("assess_condition")
        if condition and condition.status != "FAILED":
            dims["G3_CONDITION"] = {
                "source_agent": "assess_condition",
                "status": "ASSESSED",
                "evidence_ids": sorted({eid for gf in condition.gate_findings for eid in getattr(gf, "evidence_ids", [])}),
                "missing_items": [mi.get("item", "") for mi in condition.missing_information],
            }

        # Agent 4: assess_transfer_authorization → G4 authorization
        auth = agents.get("assess_transfer_authorization")
        if auth and auth.status != "FAILED":
            dims["G4_AUTHORIZATION"] = {
                "source_agent": "assess_transfer_authorization",
                "status": "ASSESSED",
                "evidence_ids": sorted({eid for gf in auth.gate_findings for eid in getattr(gf, "evidence_ids", [])}),
                "missing_items": [mi.get("item", "") for mi in auth.missing_information],
            }

        # Agent 5: analyse_procurement → C_COMMERCIAL
        procure = agents.get("analyse_procurement")
        if procure and procure.status != "FAILED":
            dims["C_COMMERCIAL"] = {
                "source_agent": "analyse_procurement",
                "status": "ASSESSED",
                "evidence_ids": sorted({eid for gf in procure.gate_findings for eid in getattr(gf, "evidence_ids", [])}),
                "missing_items": [mi.get("item", "") for mi in procure.missing_information],
            }

        # Also add agents 6-8 as C_COMMERCIAL contributors
        for agent_id in ("waste_intelligence", "project_risk", "construction_memory"):
            result = agents.get(agent_id)
            if result and result.status != "FAILED":
                if "C_COMMERCIAL" not in dims:
                    dims["C_COMMERCIAL"] = {
                        "source_agent": "multiple",
                        "status": "ASSESSED",
                        "evidence_ids": [],
                        "missing_items": [],
                    }
                dims["C_COMMERCIAL"]["evidence_ids"] = sorted(
                    set(dims["C_COMMERCIAL"]["evidence_ids"])
                    | {eid for gf in result.gate_findings for eid in getattr(gf, "evidence_ids", [])}
                )
                dims["C_COMMERCIAL"]["missing_items"].extend(
                    mi.get("item", "") for mi in result.missing_information
                )

        if not dims:
            return None

        # Determine overall validation: any FAILED gate means validation incomplete.
        any_failed = any(
            d.get("status") == "FAILED" for d in dims.values()
        )
        any_unresolved = any(
            not d.get("evidence_ids") for d in dims.values()
        )

        return {
            "gates": dims,
            "validation_complete": not any_failed and not any_unresolved,
            "any_gate_failed": any_failed,
            "missing_evidence": any_unresolved,
            "financial_override_blocked": True,
            "note": "Financial savings never override mandatory safety, technical, or authorization gates.",
        }

    def _build_agent_contributions(self, agents: dict[str, Any]) -> list[dict]:
        """Build per-agent contribution summaries with evidence traceability."""
        contributions = []
        for agent_id in (
            "discover_assets",
            "assess_interoperability",
            "assess_condition",
            "assess_transfer_authorization",
            "analyse_procurement",
            "waste_intelligence",
            "project_risk",
            "construction_memory",
        ):
            result = agents.get(agent_id)
            if result is None:
                continue
            evidence_ids: set[str] = set()
            for gf in result.gate_findings:
                evidence_ids.update(getattr(gf, "evidence_ids", []))
            # Agent-specific payload evidence
            payload = result.payload if isinstance(result.payload, dict) else {}
            if agent_id == "waste_intelligence":
                for wr in payload.get("waste_records", []):
                    evidence_ids.update(wr.get("evidence_ids", []))
            elif agent_id == "construction_memory":
                for opp in payload.get("reuse_opportunities", []):
                    evidence_ids.update(opp.get("evidence_ids", []))
                for fb in payload.get("learning_feedback", []):
                    evidence_ids.update(fb.get("evidence_ids", []))
            elif agent_id == "project_risk":
                for entry in payload.get("risk_register", []):
                    evidence_ids.update(entry.get("evidence_ids", []))

            contributions.append({
                "agent_id": agent_id,
                "status": result.status,
                "data_origin": str(result.data_origin),
                "evidence_ids": sorted(evidence_ids),
                "evidence_count": len(evidence_ids),
                "gate_findings_count": len(result.gate_findings),
                "missing_information_count": len(result.missing_information),
                "errors_count": len(result.errors),
                "has_errors": len(result.errors) > 0,
                "run_notes": result.run_notes,
            })
        return contributions

    def _collect_evidence_from_agents(
        self, agents: dict[str, Any], existing: list[str]
    ) -> list[str]:
        """Collect all evidence IDs from non-failed agents into the existing list."""
        evidence = set(existing)
        for agent_id, result in agents.items():
            if result is None or result.status == "FAILED":
                continue
            for gf in result.gate_findings:
                evidence.update(getattr(gf, "evidence_ids", []))
            payload = result.payload if isinstance(result.payload, dict) else {}
            if agent_id == "waste_intelligence":
                for wr in payload.get("waste_records", []):
                    evidence.update(wr.get("evidence_ids", []))
            elif agent_id == "construction_memory":
                for opp in payload.get("reuse_opportunities", []):
                    evidence.update(opp.get("evidence_ids", []))
                for fb in payload.get("learning_feedback", []):
                    evidence.update(fb.get("evidence_ids", []))
            elif agent_id == "project_risk":
                for entry in payload.get("risk_register", []):
                    evidence.update(entry.get("evidence_ids", []))
        return sorted(evidence)

    def _build_failure_recommendation(self, state: OrchestratorState, error: str) -> FinalRecommendation:
        """Build a useful failure response per Part 2 Section 14."""
        import re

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

        project_id = state.intake.get("receiving_project_id", "PRJ-UNKNOWN")
        if not re.fullmatch(r"PRJ-[A-Z0-9-]{3,40}", str(project_id)):
            project_id = "PRJ-UNKNOWN"

        fail_option = OptionAssessment(
            option_id="OPT-FAIL",
            option_type="PROCURE_NEW",
            project_id=project_id,
            tier="ELIMINATED",
            elimination_reasons=[GateId.G1_AVAILABILITY],
            dimensions=dims,
        )

        rec_id = f"REC-F-{state.request_id[:8].upper().replace('-', '')}"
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
