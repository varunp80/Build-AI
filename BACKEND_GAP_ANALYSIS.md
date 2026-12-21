# Backend Gap Analysis — Nexus Cycle AI

**Source inspected:** `C:\Build-AI\src\buildcycle\` (FastAPI backend), `C:\Build-AI\tests/` (138 tests, all passing), `C:\Build-AI\docs/`.

**Constraint honored:** No code was modified, no backend rebuild performed, no features invented. This report documents actual implementation only.

---

## Executive Summary

| # | Feature | Status | Existing Backend Coverage | Missing / Partial |
|---|---------|--------|---------------------------|-------------------|
| 1 | Construction Memory / Historical Learning | **PARTIAL** | SQLite project/material store; `/api/v1/historical/analyse` derives rates from completed projects | No cross-project material reuse history matching; no learning feedback loop; no predictive modeling from historical data |
| 2 | Waste Intelligence | **PARTIAL** | `/api/v1/waste/analyse` computes variance, unexplained qty, cost impact per material | No waste root-cause classification; no waste reduction recommendations; no trend/forecast |
| 3 | Seven AI Agents | **MISSING** | 5 specialist agents implemented (discover, interop, condition, authorization, procurement) | 2 agents not implemented (likely risk analysis + waste intelligence agents) |
| 4 | Agent Coordination | **IMPLEMENTED** | Orchestrator with 9-phase pipeline; 5 agents run in parallel; gate validation, contradiction detection, scoring | Coordination limited to transformer/electrical reuse domain; no generic multi-project workflow DAG |
| 5 | Material Requirements | **IMPLEMENTED** | `/api/v1/materials/calculate` subtracts verified leftover stock; historical rate estimation | No BOM/requirement import; no multi-unit conversion beyond kg↔tons; no requirement versioning |
| 6 | Procurement Intelligence | **IMPLEMENTED** | `analyse_procurement` agent normalizes quotes, computes landed cost/schedule; `/api/v1/suppliers/compare` ranks suppliers | No RFQ generation; no bid evaluation workflow; no contract management |
| 7 | Surplus Verification / Reuse | **IMPLEMENTED** | Recovery items with physical_verified/authorization_granted flags; G1-G4 safety gates; 409-block on uncleared approval | No barcode/QR scanning; no physical inspection scheduling; no chain-of-custody tracking |
| 8 | Project Risk Analysis | **MISSING** | Risk inferred from gate statuses (G1-G4, C_COMMERCIAL) and tier (CLEARED/CONDITIONAL/ELIMINATED) | No dedicated risk register; no risk scoring matrix; no risk mitigation planning; no Monte Carlo/schedule risk |
| 9 | Human Approval / Audit History | **PARTIAL** | `/api/v1/recommendations/{id}/decision` with 409 gate block; `workspace_activities` log; evidence hash validation | No role-based access control; no digital signature capture; no approval workflow with escalation; no audit export |
| 10 | Jira Integration | **MISSING** | No Jira client, webhook, or sync logic | No issue creation, no status sync, no Jira-backed handoff tracking |
| 11 | Confluence Integration | **MISSING** | No Confluence client, page fetch, or sync logic | No document ingestion from Confluence, no page linking, no knowledge-base sync |

---

## 1. Existing API Endpoints (complete inventory)

### Workspace router (`api/workspace_service.py`, prefix `/api/v1`)

| Endpoint | Method | Purpose | Status |
|---|---|---|---|
| `/workspace/bootstrap` | GET | Seed state + projects/materials/agents/recovery | Implemented |
| `/workspace/reset-demo` | POST | Reset workspace tables to baseline | Implemented |
| `/projects` | GET | List projects (filter by status/search) | Implemented |
| `/projects` | POST | Create project (+ materials + required recovery items) | Implemented |
| `/projects/{id}` | PUT | Update project fields | Implemented |
| `/projects/{id}/leftover` | POST | Record verified leftover stock; create recovery lot | Implemented |
| `/materials` | GET | List materials (optional project filter) | Implemented |
| `/materials` | POST | Add material to inventory | Implemented |
| `/materials/{id}` | PATCH | Update material quantities | Implemented |
| `/materials/calculate` | POST | Calculate material needs minus verified leftover | Implemented |
| `/recovery/matches` | GET | Compute source→destination surplus matches with gates | Implemented |
| `/recovery/items/{id}/verify` | POST | Record physical verification + authorization | Implemented |
| `/recovery/matches/{id}/decide` | POST | Approve/reject transfer (409 if gates not CLEARED) | Implemented |
| `/suppliers` | GET | List static suppliers + equipment quotations | Implemented |
| `/suppliers/compare` | POST | Rank suppliers by cost/lead-time/reliability score | Implemented |
| `/recommendations` | GET | List workspace recommendations | Implemented |
| `/recommendations` | POST | Create recommendation (gate-derived tier) | Implemented |
| `/recommendations/{id}/decision` | POST | Approve/reject/review (409 gate block) | Implemented |
| `/agents/summary` | GET | Agent catalog + run history | Implemented |
| `/workflows/run` | POST | Run 5-agent orchestrator; scenarios A–G | Implemented |
| `/historical/analyse` | POST | Historical material rates from completed projects | Implemented |
| `/waste/analyse` | GET | Waste variance/cost impact per material | Implemented |
| `/documents/{id}` | GET | Document metadata | Implemented |

### Main router (`api/main.py`, prefix `/api/v1`)

| Endpoint | Method | Purpose | Status |
|---|---|---|---|
| `/equipment/decide` | POST | Full orchestration → FinalRecommendation | Implemented |
| `/projects/{id}` | GET | Project details (Dev 1 store + workspace fallback) | Implemented |
| `/projects/{id}/requirements` | GET | ProjectRequirement records | Implemented |
| `/equipment/{id}` | GET | Equipment details | Implemented |
| `/equipment/{id}/availability` | GET | EquipmentAvailability records | Implemented |
| `/equipment/{id}/condition` | GET | EquipmentCondition records | Implemented |
| `/equipment/{id}/ownership` | GET | OwnershipRecord records | Implemented |
| `/equipment/{id}/authorization` | GET | TransferAuthorization records | Implemented |
| `/quotations` | GET | SupplierQuotation records | Implemented |
| `/evidence` | GET | Search evidence passages | Implemented |
| `/evidence/{id}` | GET | Single evidence record | Implemented |
| `/schema/{name}` | GET | JSON schema for model | Implemented |
| `/policy/gates` | GET | Gate applicability matrix + evidence standards | Implemented |
| `/policy/confidence` | GET | Confidence scoring policy + caps | Implemented |
| `/health` | GET | Health check | Implemented |
| `/` | GET | Root status | Implemented |

**No authentication middleware exists on any endpoint.** Frontend stores a client-side token only (`AppContext.jsx`).

---

## 2. Existing DB Models (workspace SQLite schema)

Tables in `backend/data/buildcycle_app.db`:
- `workspace_projects` — project CRUD, status, progress, budget, materials JSON
- `workspace_materials` — purchased/available/reserved/incoming/consumed/leftover/required/rate
- `workspace_recovery_items` — AVAILABLE/REQUIRED lots with condition_status, physical_verified, authorization_granted, evidence_ids_json
- `workspace_recovery_transfers` — approved/rejected transfer records
- `workspace_recommendations` — recommendation CRUD with gates_json, option_tier, decision status
- `workspace_activities` — activity log
- `agent_runs` — per-agent run history (status, started/finished, request_hash, prompt_hash)

Dev 1 entity store (same SQLite):
- `entities_current` / `entities_history` — Project, Equipment, EquipmentSpecification, EquipmentCondition, EquipmentAvailability, OwnershipRecord, TransferAuthorization, SupplierQuotation, DeliverySchedule, InspectionRecord, ProjectRequirement
- `documents` / `passages` — document ingestion + passage extraction
- `evidence` — evidence records with tier, verification_status, content_hash
- `computations` — saved compute_cost_schedule results

**Missing models:** No User, Role, Permission, AuditLog, JiraIssue, ConfluencePage, IntegrationSync, RiskRegister, BOM, RFQ, Contract tables.

---

## 3. Static-Logic AI Workflows (no LLM)

All "AI" reasoning is deterministic/static logic:

| Component | File | Logic |
|-----------|------|-------|
| Orchestrator 9-phase pipeline | `orchestrator/orchestrator.py` | Intake → Requirement → Discovery/Procurement → Reconcile → Compare Specs → Fanout → Validate → Contradictions → Commercial → Scoring → Decide |
| Agent dispatch | `mcp_server/dispatcher.py` + `registry.py` | Role-based allow-lists; policy-default injection; tool invocation via `tools/deterministic.py` |
| Specification comparison | `tools/deterministic.py:compare_specifications` | P5 tier precedence (T1>T2>T3>T4); specificity tie-break; unit conversion; EQ/GTE/LTE/RANGE/IN/TEXT_MATCH/EXISTS operators |
| Cost & schedule | `tools/deterministic.py:compute_cost_schedule` | NORMALISE_QUOTE / OPTION_PLAN modes; FX conversion; critical path; PARTIAL/COMPLETE/FAILED status; no default filling |
| Confidence scoring | `tools/deterministic.py:score_confidence` | GATE/DECISION modes; tier-weighted geometric mean; caps (missing mandatory 0.49, no T1/T2 0.30, unresolved conflict 0.40, G1 no T1 0.35, G2 no unit-level 0.50) |
| Evidence validation | `tools/deterministic.py:validate_evidence` | Hash recomputation against source document; tier/resolution; supersession check; value-in-passage check |
| Schema validation | `tools/deterministic.py:validate_schema` | Pydantic model validation + invariants (P6 checked/boolean, evidence resolvability) |
| Inventory reconciliation | `tools/deterministic.py:reconcile_inventory` | Serial/model-tag clustering; CONTRADICTORY/DUPLICATE classification; stale/incomplete/unmapped detection |
| Gate assignment | `kernel/gate_assigner.py` | G1-G4 + C_COMMERCIAL status assignment per option applicability matrix |
| Option ranking | `kernel/ranker.py` | Tier + confidence + cost + schedule ranking by priority (SCHEDULE/COST/etc.) |
| Recommendation building | `kernel/recommendation_builder.py` | FinalRecommendation assembly with weakest dimension, decision confidence, cost/schedule implications |

**Performance bottlenecks:**
- Orchestrator runs agents sequentially (commented "simulated sequentially here") despite `max_parallel = 4` config — no actual `asyncio.gather`
- `validate_evidence` iterates `store.all_evidence()` for supersession check on every claim — O(n) per evidence ID
- `score_confidence` recomputed per gate per option; no caching
- `compute_cost_schedule` saves every computation to store — write amplification on repeated runs
- No connection pooling; single SQLite connection shared across requests (concurrency bottleneck)
- `datetime.utcnow()` deprecated calls in orchestrator.py:1345 and recommendation_builder.py:107

---

## 4. Gap Analysis by Feature

### Feature 1 — Construction Memory / Historical Learning

**Status: PARTIAL**

**Existing:**
- `/api/v1/historical/analyse` derives per-material consumption rates from completed projects in SQLite (`workspace_projects` with status='completed')
- `_MATERIAL_HIST_RATES` baseline rates for Cement/Steel/Sand/Aggregate/Bricks
- `_calculate_material_needs` subtracts verified leftover from completed projects
- Seeded data: Project Alpha (completed, 40 bags cement surplus), Project Zeta (completed, unverified steel)

**Missing:**
- No cross-project material reuse matching engine (material from Project A → need in Project B)
- No learning feedback loop (actual vs estimated consumption never fed back to refine rates)
- No predictive demand forecasting
- No historical decision audit (what was approved, what was actually reused)
- No material-grade compatibility matrix for reuse

**Endpoints missing:** None beyond `/api/v1/historical/analyse` (exists but limited to rate derivation)

**DB models missing:** `MaterialReuseHistory`, `ConsumptionFeedback`, `DemandForecast`

---

### Feature 2 — Waste Intelligence

**Status: PARTIAL**

**Existing:**
- `/api/v1/waste/analyse` computes planned vs actual variance, unexplained qty, cost impact, severity (Low/Medium/High)
- Reads `workspace_materials` (required_qty, consumed_qty, leftover_qty, rate)

**Missing:**
- No waste root-cause classification (over-ordering, theft, damage, delivery error)
- No waste reduction recommendations
- No waste trend over time
- No waste forecast
- No waste-to-reuse opportunity linking (waste material → potential surplus for another project)

**Endpoints missing:** `/api/v1/waste/root-cause`, `/api/v1/waste/recommendations`, `/api/v1/waste/trend`

**DB models missing:** `WasteRecord`, `WasteCause`, `WasteReductionPlan`

---

### Feature 3 — Seven AI Agents

**Status: MISSING (5 of 7 implemented)**

**Existing agents (5):**
1. `discover_assets` — cross-site asset identification, T1 existence verification, release confirmation (G1)
2. `assess_interoperability` — unit-normalized spec comparison with T1/T2 precedence (G2)
3. `assess_condition` — inspection/maintenance/test/storage evaluation (G3)
4. `assess_transfer_authorization` — title verification, transfer clause, signed consent (G4)
5. `analyse_procurement` — quotation normalization, landed cost/schedule (Commercial/C)

**Missing agents (2):**
- No risk analysis agent (would feed Feature 8)
- No waste intelligence agent (would feed Feature 2)

**Files:** `agents/discover.py`, `agents/interop.py`, `agents/condition.py`, `agents/authorization.py`, `agents/procurement.py`

**DB models missing:** `AgentRegistry`, `AgentCapability`, `AgentPerformance`

---

### Feature 4 — Agent Coordination

**Status: IMPLEMENTED**

**Existing:**
- 9-phase orchestrator pipeline (`orchestrator/orchestrator.py`)
- Parallel agent invocation within phases (discover + procurement in Phase 2; interop + condition + auth in Phase 5)
- Gate validation (schema + evidence)
- Contradiction detection (identity, value, authority)
- Confidence scoring per gate
- Option ranking and recommendation
- Failure handling with `_build_failure_recommendation`

**Agent run tracking:** `agent_runs` table records every agent invocation with status, timestamps, hashes

**Limitations:**
- Agents invoked sequentially within orchestrator despite `max_parallel = 4` (comment: "simulated sequentially here")
- Coordination scoped to transformer/electrical reuse domain only
- No generic workflow DAG engine
- No cross-orchestrator dependency management

**Endpoints:** `/api/v1/workflows/run`, `/api/v1/agents/summary`, `/api/v1/equipment/decide`

---

### Feature 5 — Material Requirements

**Status: IMPLEMENTED**

**Existing:**
- `/api/v1/materials/calculate` — subtracts verified leftover (READY_FOR_REUSE + physical_verified + authorization_granted) from requirements
- Unit normalization (bags↔bags, kg↔tons, litres, nos, sq.ft)
- Reserved stock exclusion when `useStoreStock=true`
- Unit mismatch detection (Cement in bags vs kg request → not subtracted)
- NOT_RECOMMENDED condition exclusion
- Negative quantity → 422
- Historical rate estimation when no store stock
- Seeded materials: Cement, Steel, Sand, Aggregate, Bricks for prj-beta

**Missing:**
- No BOM import/export
- No multi-level requirement versioning
- No grade/substitution matrix
- No requirement change approval workflow

**Endpoints:** `/api/v1/materials/calculate`, `/api/v1/materials`, `/api/v1/projects/{id}/leftover`

**DB models:** `workspace_materials`, `workspace_recovery_items`

---

### Feature 6 — Procurement Intelligence

**Status: IMPLEMENTED**

**Existing:**
- `analyse_procurement` agent normalizes supplier quotations, computes line-item costs, freight, taxes
- `compute_cost_schedule` (OPTION_PLAN mode) computes total cost, earliest on-site date, schedule margin
- `/api/v1/suppliers/compare` ranks suppliers by weighted score (45% cost, 30% lead time, 25% reliability)
- Seeded suppliers: UltraTech Depot, Shree Cement Hub, Nuvoco Direct, Jindal Steel Works, Kamdhenu Yard
- FX conversion support in `compute_cost_schedule`
- Delivery schedule vs predicted lead time distinction

**Missing:**
- No RFQ generation/templating
- No bid evaluation workflow (technical + commercial scoring)
- No contract management
- No supplier performance tracking history
- No purchase order generation

**Endpoints:** `/api/v1/suppliers/compare`, `/api/v1/quotations`

**DB models:** `SupplierQuotation`, `DeliverySchedule`, `Supplier`

---

### Feature 7 — Surplus Verification / Reuse

**Status: IMPLEMENTED**

**Existing:**
- Recovery items with `condition_status`, `physical_verified`, `authorization_granted` flags
- `/api/v1/recovery/items/{id}/verify` records T1 physical verification + T2 transfer authorization
- `/api/v1/recovery/matches/{id}/decide` approves transfer (409 if tier != CLEARED)
- G1-G4 safety gates per option
- `_recovery_gate_status` maps physical_verified → G1, condition → G3, authorization → G4
- Double-transfer prevention (consumed match returns 404 on second approval)
- Seeded: Alpha cement (verified, RELEASE_CONFIRMED), Zeta steel (unverified, INSPECTION_REQUIRED)

**Missing:**
- No barcode/QR asset tagging
- No physical inspection scheduling/calendar
- No chain-of-custody transfer log
- No condition degradation tracking over time
- No refurbishment scope execution tracking

**Endpoints:** `/api/v1/recovery/matches`, `/api/v1/recovery/items/{id}/verify`, `/api/v1/recovery/matches/{id}/decide`

**DB models:** `workspace_recovery_items`, `workspace_recovery_transfers`

---

### Feature 8 — Project Risk Analysis

**Status: MISSING**

**Existing (risk inferred only):**
- Gate statuses (G1-G4, C_COMMERCIAL) → PASS/FAIL/UNRESOLVED
- Option tier → CLEARED/CONDITIONAL/ELIMINATED
- `risk` field on workspace recommendations (set manually on create, Low/Medium/High derived from tier in workflow run)
- `_recovery_gate_status` blockers list
- `unresolved_contradictions` in FinalRecommendation

**Missing:**
- No dedicated risk register
- No risk scoring matrix (probability × impact)
- No risk categories (schedule, cost, safety, compliance, technical)
- No risk mitigation planning
- No risk trend monitoring
- No Monte Carlo schedule/cost simulation
- No early-warning indicators

**Endpoints missing:** `/api/v1/risk/register`, `/api/v1/risk/assess`, `/api/v1/risk/mitigation`

**DB models missing:** `RiskRegister`, `RiskAssessment`, `RiskMitigation`

---

### Feature 9 — Human Approval / Audit History

**Status: PARTIAL**

**Existing:**
- `/api/v1/recommendations/{id}/decision` — approve/reject/review with 409 gate block (UNRESOLVED/FAIL gates block approval)
- `workspace_activities` table — activity log with icon, tone, title, detail, created_at
- Evidence hash validation (`validate_evidence` recomputes document hash)
- `agent_runs` table — per-agent run history
- `store.append_handoff` — handoff creation for unresolved contradictions
- `propose_update` — field update with VERIFIED field conflict recording
- `create_handoff` — deduplicated handoff creation (orchestrator-only)
- `decided_by`, `decided_at`, `decision_note` on recommendations

**Missing:**
- No authentication/authorization middleware (any caller can approve)
- No role-based access control (RBAC)
- No digital signature capture
- No approval workflow with escalation matrix
- No audit export (CSV/PDF)
- No user session management
- No approval history with diff visualization
- No "four-eyes" principle (single approver can approve)

**Endpoints missing:** `/api/v1/auth/*`, `/api/v1/audit/*`, `/api/v1/approvals/*`

**DB models missing:** `User`, `Role`, `Permission`, `AuditLog`, `ApprovalWorkflow`, `Session`

---

### Feature 10 — Jira Integration

**Status: MISSING**

**Existing:** None. No Jira client, webhook, or sync logic anywhere in the codebase.

**Missing:**
- No Jira issue creation from handoffs/recommendations
- No Jira status sync
- No Jira-backed handoff tracking
- No Jira webhook receiver
- No Jira credentials management

**Endpoints missing:** `/api/v1/integrations/jira/*`

**DB models missing:** `JiraIssue`, `JiraSync`, `IntegrationCredential`

---

### Feature 11 — Confluence Integration

**Status: MISSING**

**Existing:** None. No Confluence client, page fetch, or sync logic anywhere in the codebase.

**Missing:**
- No Confluence page ingestion as evidence documents
- No Confluence page linking to recommendations/hand-offs
- No knowledge-base sync
- No Confluence credentials management

**Endpoints missing:** `/api/v1/integrations/confluence/*`

**DB models missing:** `ConfluencePage`, `ConfluenceSync`

---

## 5. Authentication Gap (Cross-Cutting)

**Critical gap:** The backend has **zero authentication**. All `/api/v1/*` endpoints are open. The frontend implements client-side token storage (`AppContext.jsx`) but the backend does not validate any token. This affects all 11 features — any caller can create projects, approve recommendations, modify materials, or run orchestration.

---

## 6. Test Coverage

**138 tests pass** across:
- `tests/test_workspace_api_integration.py` — 6 E2E tests (bootstrap, material calc, workflow A-G, gate enforcement, CORS)
- `tests/test_deterministic.py` — deterministic tool tests (compare specs, cost schedule, confidence)
- `tests/test_e2e_transformer_integration.py` — transformer scenarios A-G + API endpoints
- `tests/agents/test_agents.py` — 5 agent behavioral tests
- `tests/agents/test_agent2_interop.py` — interop agent schema test
- `tests/mcp/test_dispatcher.py`, `tests/mcp/test_allowlists.py`, `tests/mcp/test_stdio_conformance.py` — MCP dispatcher tests
- `tests/tools/test_deterministic.py` — deterministic tool tests
- `tests/wrapper/test_wrapper.py` — wrapper tests
- `tests/llm/test_adapter.py` — LLM adapter tests

**Coverage gaps:** No tests for authentication (none exists), no tests for Jira/Confluence (none exists), no tests for risk analysis (none exists), no tests for waste intelligence beyond `/waste/analyse` basic check.

---

## 7. Recommendations for Implementation (pending approval)

Priority order for closing gaps:

1. **Authentication layer** (blocks all other secure features) — JWT middleware, role-based access, `/api/v1/auth/*`
2. **Two missing agents** (risk analysis, waste intelligence) — Feature 3 completion
3. **Risk analysis endpoints** — Feature 8 (`/api/v1/risk/*`)
4. **Jira integration** — Feature 10 (`/api/v1/integrations/jira/*`)
5. **Confluence integration** — Feature 11 (`/api/v1/integrations/confluence/*`)
6. **Audit export + approval workflow hardening** — Feature 9 completion
7. **Performance fixes** — async parallel agent execution, evidence supersession O(n) fix, connection pooling
8. **Construction memory enhancement** — cross-project reuse matching, feedback loop
