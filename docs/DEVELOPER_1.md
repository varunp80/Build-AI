# Developer 1 — Data, Evidence & Foundational Services Guide

**Role:** Data, Evidence & Foundational Services  
**Stack:** Python 3.14, Pydantic `>=2.10,<3.0`, jsonschema (Draft 2020-12) `>=4.23,<5.0`, SQLite 3 (WAL + FTS5), pytest `>=8.3,<9.0`  
**Canonical Schema Version:** `1.1`

---

## 1. Module Layout (`backend/app/`)

- `app/models/` — Canonical Pydantic v2 models (`enums.py`, `primitives.py`, `entities.py`, `evidence.py`, `agents.py`, `decisions.py`).
- `app/schemas/` — Canonical `buildcycle.schema.json` (Draft 2020-12) + `loader.py` + `validator.py` (`validate_schema`).
- `app/database/` — SQLite connection/transaction helpers (`connection.py`) and migration runner (`migrations.py`).
- `app/store/ids.py` — Transactional canonical ID steward (`mint_id`, `validate_id_format`).
- `app/store/hashing.py` — Content & canonical location SHA-256 hashing.
- `app/store/errors.py` — Canonical `ErrorObject` exception (`BuildCycleError`).
- `app/store/repositories/entity_repo.py` — Append-only versioned entity persistence (`save_entity`, `get_entity_row`).
- `app/store/services/store_service.py` — Unified `BuildCycleStore` facade.
- `app/ingestion/` — CSV/JSON/Markdown ingestion (`ingestor.py`) and idempotent synthetic fixture loader (`fixtures.py`).
- `app/evidence/` — H2 tier assignment (`tiers.py`), evidence registration & `validate_evidence` (`service.py`).
- `app/retrieval/` — `get_record`, `search_records`, `search_passages`, `read_document_region`.
- `app/reconciliation/` — Deterministic `reconcile_inventory`.
- `app/updates/` — Controlled `propose_update` disposition engine.
- `app/verification/verification.py` — Human & T1-only `record_verification` (`VerificationEvent`).
- `app/handoffs/` — Deduplicating `create_handoff` persistence.
- `app/audit/` — `tool_calls` boundary enforcement, `agent_runs` idempotency, `computations`, `orchestration_runs`.
- `app/services.py` — Flat public import facade for Developer 2 & Developer 3.

---

## 2. Public Python Interfaces & Signatures

Recommended single import entrypoint:

```python
from app.services import BuildCycleStore, validate_schema
from app.models import AgentRequest, AgentResult, FinalRecommendation
```

### Key Store Methods (`BuildCycleStore`)
- `store.validate_schema(schema_ref, instance, *, run_invariants=True, check_store_refs=True, caller=None) -> dict`
- `store.get_record(entity_type, entity_id, *, version=None, caller=None) -> dict`
- `store.search_records(entity_type, *, filters=None, limit=50, cursor=None, caller=None) -> dict`
- `store.search_passages(document_ids, query, *, limit=8, caller=None) -> dict`
- `store.read_document_region(document_id, location, *, document_version=None, caller=None) -> dict`
- `store.validate_evidence(claims, *, caller=None) -> dict`
- `store.reconcile_inventory(*, asset_record_ids=None, filter=None, match_keys=None, stale_after_days=None, as_of=None, caller=None) -> dict`
- `store.propose_update(updates, *, caller="orchestrator") -> dict`
- `store.create_handoff(*, created_by="orchestrator", reason_code, required_role, blocking_gate, question, ..., caller="orchestrator") -> dict`
- `store.record_verification(*, entity_type, entity_id, field, verified_value, actor, basis_evidence_ids, unit=None, note=None, caller="human_reviewer") -> dict`
- `store.mint_id(entity_type, *, caller="data_steward", scope_tag=None) -> str`
- `store.save_agent_run(...)`, `store.get_agent_run_by_idempotency(agent_id, idempotency_key)`
- `store.save_computation(computation, mode)`, `store.save_orchestration_run(...)`
- `store.verify_no_agent_to_agent_calls() -> bool`

---

## 3. Developer 2 Integration Guide

Developer 2 owns specialist prompts, LLM adapters, agent wrapper, replay, and the MCP registry/dispatcher.

```python
from app.models import AgentRequest, AgentResult, Evidence, Finding
from app.services import BuildCycleStore

store = BuildCycleStore("backend/data/buildcycle.db")

# 1. Pre-validate incoming AgentRequest
req_check = store.validate_schema("AgentRequest", raw_request, check_store_refs=False)
if not req_check["valid"]:
    # return ErrorObject(VALIDATION_ERROR, field_errors=req_check["errors"])
    ...

# 2. Check idempotency before calling LLM
existing = store.get_agent_run_by_idempotency(raw_request["agent_id"], raw_request["idempotency_key"])

# 3. Execute agent tools via store with agent caller context (enforces allow-list & audits tool_calls)
passages = store.search_passages(
    document_ids=["DOC-S1-FAT"],
    query="40 kA",
    caller=f"agent:{raw_request['agent_id']}",
)

# 4. Post-validate AgentResult and cited evidence
res_check = store.validate_schema("AgentResult", raw_result, run_invariants=True, check_store_refs=True)
ev_check = store.validate_evidence([{"evidence_id": eid} for eid in cited_ids])

# 5. Persist agent run
store.save_agent_run(...)
```

---

## 4. Developer 3 Integration Guide

Developer 3 owns deterministic comparison/cost/confidence tools, gate assignment, ranking, orchestrator, and the read-only API.

```python
from app.models import FinalRecommendation, OptionAssessment, CostScheduleResult
from app.services import BuildCycleStore

store = BuildCycleStore("backend/data/buildcycle.db")

# 1. Load requirement and project
proj = store.get_record("Project", "PRJ-SITE-A", caller="orchestrator")
req = store.get_record("ProjectRequirement", "REQ-S1-SITEA-MV", caller="orchestrator")

# 2. Reconcile candidate asset records
recon = store.reconcile_inventory(asset_record_ids=["AR-S1-014", "AR-S1-WH03"], caller="orchestrator")

# 3. Apply validated ProposedUpdates
upd = store.propose_update(validated_updates, caller="orchestrator")

# 4. Persist CostScheduleResult computations & create deduplicated handoffs
store.save_computation(cost_result, mode="OPTION_PLAN")
ho = store.create_handoff(
    created_by="orchestrator",
    reason_code="UNRESOLVED_CONTRADICTION",
    required_role="ELECTRICAL_ENGINEER",
    blocking_gate="G2_TECHNICAL",
    equipment_ids=["EQ-SC-MVSG-0007"],
    question="Which incomer breaker rating is authoritative for EQ-SC-MVSG-0007?",
    caller="orchestrator",
)

# 5. Validate FinalRecommendation before release
rec_check = store.validate_schema("FinalRecommendation", final_rec, run_invariants=True, check_store_refs=True)
assert rec_check["valid"]
```

---

## 5. Frontend Compatibility Assessment (`src/`)

Inspected `src/App.jsx`, `src/context/AppContext.jsx`, `src/data/mockData.js`, `src/services/mockService.js`, `src/services/api.js`, and all 12 page components:

- **Existing Tech Stack:** React 18.3.1, Vite 6.0.5, Tailwind CSS 3.4.17, React Router DOM 6.28.1, Recharts 2.15.0, Lucide React 0.468.0, Axios 1.7.9 (`VITE_API_BASE_URL=http://localhost:8000`, `VITE_USE_MOCK=true`).
- **Prepared Axios Endpoints (`src/services/api.js`):** `/health`, `/api/projects`, `/api/historical-projects`, `/api/historical/analyse`, `/api/materials`, `/api/materials/:id/inventory`, `/api/materials/analyse`, `/api/materials/boq`, `/api/suppliers`, `/api/suppliers/compare`, `/api/purchase-orders`, `/api/recovery/available`, `/api/recovery/required`, `/api/recovery/matches`, `/api/recovery/matches/:id/approve`, `/api/waste`, `/api/waste/analyse`, `/api/recommendations`, `/api/recommendations/:id/decision`, `/api/agents`, `/api/agents/:id/run`, `/api/agents/activity`, `/api/reports/summary`.
- **Identified Gaps (for Developer 3 API & future UI integration):**
  1. **Domain:** Existing frontend displays bulk construction consumables (`Cement`, `Steel`, `Sand`, `Aggregate`, `Bricks`) and area-based estimation; canonical backend contracts model serialized mission-critical equipment (`MV_SWITCHGEAR`, `DIESEL_GENERATOR`, etc.).
  2. **Confidence & Scoring:** Frontend displays single integer percentages (`confidence: 94`, `weightedScore: 91/100`), whereas canonical contracts prohibit composite scores and expose 5-dimension `ConfidenceResult` vectors (`0.0..1.0`, `HIGH/MEDIUM/LOW`, `UNCALIBRATED`).
  3. **Missing UI Data Surfaces:** The frontend currently has no views for `Evidence` passage provenance, `EquipmentAvailability` / T1 physical verification, `EquipmentCondition` defects & hold points, `TransferAuthorization` approval chains, `HandoffRequest` review queue, or human `VerificationEvent` submission.

---

## 6. Known Limitations & Assumptions

1. **MVP Search:** `search_passages` uses deterministic SQLite FTS5 (`bm25` ranking) with comma-grouped numeric handling; semantic/vector embeddings are deferred per P0 scope.
2. **File Formats:** MVP ingestion supports CSV, JSON, and Markdown; PDF/OCR is deferred per P0 scope.
3. **Human Verification Endpoint & `VERIFIED` Guard:** `record_verification` (`verification.py`) is the sole service allowed to write `VERIFIED` status (`caller="verification_service"`), and `save_entity` enforces this boundary plus database `VerificationEvent` checks against `data_steward`, `agent:*`, and all other callers.
4. **Store-Backed Invariant Validation:** Developer 3 should call `store.validate_schema(..., run_invariants=True, check_store_refs=True)` before releasing any `OptionAssessment` or `FinalRecommendation` so G1 `EquipmentAvailability` existence/release, direct `evidence` tier (`T1`/`T2` required for `PASS`), and `VerificationEvent` provenance are verified against SQLite.
5. **In-process Concurrency:** SQLite WAL + `BEGIN IMMEDIATE` handles single-process concurrent access cleanly for MVP; multi-node scaling would migrate to PostgreSQL behind the repository interface.
