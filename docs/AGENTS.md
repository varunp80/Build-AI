# Specialist Agents (Dev 2)

This document describes the five specialist agents, the shared wrapper that runs
them, and the contract rules they must satisfy. It complements
`docs/MCP_AND_TOOL_ACCESS.md` (registry, roles and tools) and
`docs/DEVELOPER_2.md` (completion report and Dev 3 handoff).

## Execution model

Each agent has one implementation and two ways to run it:

| Path | Selected by | Model | What is exercised |
|---|---|---|---|
| Deterministic / offline | default | none | The agent implementation calls deterministic tools through the dispatcher. |
| Live model | `"_use_wrapper": true` on the tool arguments | an injected `model_call` / `LLMAdapter` | Prompt assembly, model call, structured validation and evidence checks. |

Both paths run through `SpecialistAgentWrapper`. The deterministic path is the
default so the repository's tests and demos are completely offline; it is not a
stub. The live path applies exactly the same post-validation, evidence checks,
run logging and idempotency as the deterministic path.

A call with `"_use_wrapper": true` and no configured model fails with a
structured error; it never silently falls back. Configure one with
`model_call=make_model_call(build_adapter(LLMConfig.from_env()))`.

## Shared wrapper pipeline

`src/buildcycle/agents/wrapper.py` performs these steps in order:

1. **Request validation.** Parse the payload as `AgentRequest` (Pydantic,
   `extra="forbid"`). P1 `quotation_ids` and P6 `ConfidenceItem.checked` are part
   of the contract.
2. **Agent preconditions.** Run the agent-specific rules in
   `src/buildcycle/agents/prevalidate.py` (required demand filter, option type,
   requirement references, equipment/project ids, and so on). Policy defaults
   are injected by the dispatcher before this step and marked as ASSUMPTIONs.
3. **Idempotency.** Key is `(agent_id, idempotency_key)` plus a SHA-256 of the
   canonical request. Same key and same arguments return the stored result.
   Same key with different arguments return `VALIDATION_ERROR` /
   `IDEMPOTENCY_KEY_REUSED`.
4. **Prompt assembly.** Concatenate `prompts/master_v1_1.md`,
   `prompts/scb_v1_1.md` and the agent prompt, with `---` separators. The
   SHA-256 of the assembled system prompt is recorded in the run log.
5. **Model call with deadline.** Call `model_call(system_prompt, user_message,
   request)` inside `asyncio.wait_for(..., request.deadline_ms / 1000)`.
6. **Structured validation.** Validate `AgentResult`, then the agent-specific
   payload model through `AGENT_PAYLOAD_MODELS`. Check that `task_id`,
   `agent_id` and `data_origin` match the request. Reject gate fields that agents
   must not set.
7. **P6 evidence consistency.** `checked` must be a boolean. `checked=true`
   requires `best_evidence` harvested from stored evidence; `checked=false` must
   not carry `best_evidence`.
8. **Evidence resolution.** Every evidence id named anywhere in the result is
   passed to `validate_evidence`; unresolved ids or hash mismatches are
   validation errors.
9. **One retry.** On malformed output or evidence errors the wrapper retries
   exactly once, appending `_validation_errors` and a correction instruction to
   the user message. If the retry is still invalid the result is `FAILED` with
   `MODEL_OUTPUT_INVALID`.
10. **Run logging.** Append a run record to the store's append-only
    `agent_runs` list: agent id, task id, idempotency key, request hash, prompt
    hash, status, timestamps, exact returned result and error (if any).

The dispatcher adds a separate idempotency guard before the wrapper, so the same
protections apply to both execution paths.

## Contract invariants enforced for every agent

| Rule | Enforcement |
|---|---|
| P1: `quotation_ids` exists on `AgentRequest` | `contracts/models.py` |
| P6: `ConfidenceItem.checked` is a required boolean | Pydantic plus wrapper consistency check |
| P7: `DRAFT_DOCUMENT` / `EMAIL` are T3 evidence | Store document-type tier assignment |
| No gate status from agents | `GateFinding` has no `status` field (`extra="forbid"`) |
| No numeric confidence from agents | `ConfidenceInputs` carries inputs, not a score |
| Every finding has resolvable evidence | Wrapper calls `validate_evidence` |
| No T3/T4-only support for a PASS | Agents emit `UNVERIFIABLE` / `not_checked`; gate assignment belongs to Dev 3 |
| Never overwrite `VERIFIED` | `propose_update` is orchestrator-only and protects verified fields |
| No composite reuse score | No such field in any agent payload |
| SYNTHETIC labels preserved | `data_origin` is validated against the request |
| `data_origin` / `evidence_tier` mandatory | Required fields on `AgentResult` / `Finding` |

## Agent Status

All five specialists are implemented. "Deterministic-first" means the agent
logic and its tests are complete without a model; a real model can drive the
same wrapper when configured.

| Agent tool name | Source | Gate | Status | Deterministic outcome in seeded tests |
|---|---|---|---|---|
| `discover_assets` | `agents/discover.py` | `G1_AVAILABILITY` | Implemented | Identity corroborated, existence verified, release confirmed; evidence-backed attributes. |
| `assess_interoperability` | `agents/interop.py` | `G2_TECHNICAL` | Implemented | Per-requirement MATCH/MISMATCH/UNVERIFIABLE plus interoperability class. |
| `assess_condition` | `agents/condition.py` | `G3_CONDITION` | Implemented | Readiness class, evidence inventory, missing/expired evidence. |
| `assess_transfer_authorization` | `agents/authorization.py` | `G4_AUTHORIZATION` | Implemented | Ownership class, authorization state, required approvals, handoffs. |
| `analyse_procurement` | `agents/procurement.py` | `C_COMMERCIAL` | Implemented | Normalised quote, cost computation id, scope gaps, missing quotation details. |

## Agent 1 - `discover_assets`

**Purpose.** Retrieve and identify candidate equipment from records and
documents; report what the records show about identity, existence and
availability. It never judges technical compatibility, condition, ownership or
cost.

**Tools used.** `search_records`, `get_record`, `search_passages`,
`read_document_region`, `reconcile_inventory`, `validate_evidence`.

**Output (`Agent1Payload`).** `candidates[]` each carry exactly one of
`equipment_id` or `unresolved_entity_ref`, extracted attributes as `Finding`s,
`identification_status`, `identification_basis`, `existence_status`,
`existence_evidence_ids`, `availability_status`, `availability_evidence_ids`,
record-quality flags and the applied demand filter. `reconciliation_report` and
`unmatched_leads` complete the payload. `G1_AVAILABILITY` is emitted without a
gate status.

**Boundaries.** No invented equipment ids or serial numbers; no existence
`VERIFIED` from a single uncorroborated register entry; no condition or cost
judgement; duplicate/contradictory records are reported, never merged.

**Offline tests.** `tests/agents/test_agents.py::test_agent1_discover`,
`test_agent1_missing_demand_filter_is_validation_error`, plus replay coverage in
`tests/llm/test_adapter.py`.

## Agent 2 - `assess_interoperability`

**Purpose.** Compare requirement-by-requirement against stored specifications
and classify interoperability. It submits every pair to
`compare_specifications`; it never does arithmetic or unit conversion itself.

**Tools used.** `get_record`, `search_passages`, `read_document_region`,
`compare_specifications`, `validate_evidence`.

**Input.** `equipment_ids` or `quotation_ids`, `requirement_refs` with mandatory
item ids, and optionally `constraints.comparison_bundle`. The comparison bundle
contains `subject_type` (`EQUIPMENT` / `QUOTED_ITEM`) and `comparisons[]`
(`requirement_item_id`, `attribute_key`, `operator`, `required_value`,
`required_unit`, `mandatory`, `candidate_values[]`). Each candidate value carries
`value`, `unit`, `evidence_id`, `tier`, `specificity` and
`verification_status`. A top-level `comparison_bundle` is accepted as an
ergonomic dev convenience and moved under `constraints`; the canonical location
is `constraints.comparison_bundle`. In production, candidate values and their
tiers must come from store retrieval (`search_passages` /
`read_document_region` / `get_record`), never from model memory; the bundle is a
deterministic fixture input for offline tests and Dev 3.

**Output (`Agent2Payload`).** `requirement_results[]` with normalised required /
actual / unit, tool result, evidence ids/tier/specificity and notes;
`interoperability[]`; `engineering_review_flags[]`; `advisory_checks[]`.
`G2_TECHNICAL` findings are emitted without a gate status.

**Classification.** `EXACT_MATCH` only when all mandatory results MATCH with
usable unit-level evidence. Mismatch backed by usable evidence gives
`INCOMPATIBLE`; missing/mixed results give `POTENTIALLY_COMPATIBLE` or
`UNDETERMINED`; T3/T4-only values are `UNVERIFIABLE`, never a PASS.

**Offline tests.** `test_agent2_interoperability_real_tool`,
`test_agent2_t3_only_is_unverifiable`, `tests/agents/test_agent2_interop.py`, and
`tests/tools/test_deterministic.py` for the comparison operators, units and P5
tier precedence.

## Agent 3 - `assess_condition`

**Purpose.** Classify reuse readiness from inspection, maintenance, test and
storage records and report what is missing or expired. It never certifies
equipment as safe or operational, never uses another serial's report, and never
estimates cost or remaining life.

**Tools used.** `get_record`, `search_records`, `search_passages`,
`read_document_region`, `validate_evidence`.

**Output (`Agent3Payload`).** `conditions[]` (`EquipmentCondition`) with
`readiness_classification`, per-evidence-class inventory
(`INSPECTION_REPORT`, `MAINTENANCE_RECORD`, `TEST_RECORD`, `STORAGE_RECORD`)
showing present/current status and dates. `G3_CONDITION` findings are emitted
without a gate status.

**Boundaries.** `PROCURE_NEW` is rejected (`VALIDATION_ERROR`). Missing evidence
is reported, not assumed. Inspection validity comes from
`constraints.inspection_validity_days` (policy default injected as an
ASSUMPTION).

**Offline tests.** `test_agent3_condition`,
`test_agent3_rejects_procure_new`, and replay coverage.

## Agent 4 - `assess_transfer_authorization`

**Purpose.** Identify ownership/control, transfer conditions and approval
requirements from stored records, and report the state of authorization records.
It never approves a transfer, predicts approval or states legal conclusions.

**Tools used.** `get_record`, `search_passages`, `read_document_region`,
`validate_evidence`. `search_records` is deliberately not on the Agent 4
allow-list; the agent follows `ownership_record_ids` /
`authorization_record_ids` on the Equipment record or explicit record ids in
request constraints.

**Output (`Agent4Payload`).** `authorizations[]` with `equipment_id`,
`ownership` (`OwnershipRecord`) and `authorization` (`TransferAuthorization`).
`G4_AUTHORIZATION` findings are emitted without a gate status.

**Boundaries.** `PROCURE_NEW` is rejected. A missing or contradictory
authorization yields `UNDETERMINED` / `PARTIAL` and a handoff suggestion (for
example `CONFLICTING_OWNERSHIP`), never an inferred approval.

**Offline tests.** `test_agent4_authorization`,
`test_agent4_missing_authorization_is_reported`, and replay coverage.

## Agent 5 - `analyse_procurement`

**Purpose.** Extract, normalise and level supplier quotations and report
commercial risks and gaps. It analyses procurement only: it never compares
procurement with reuse, recommends a decision or fabricates prices, lead times,
taxes, freight or exchange rates.

**Tools used.** `get_record`, `search_records`, `search_passages`,
`read_document_region`, `compute_cost_schedule`, `validate_evidence`.

**Output (`Agent5Payload`).** `normalised_quotes[]` with a
`computation_id` pointing at the store's cost computation, `level_matrix`,
`scope_gaps[]`, `quoted_delivery[]`, `predicted_lead_time` (nullable with a
reason), supplier evidence summary, commercial risks, offered equipment specs
and missing quotation details. `C_COMMERCIAL` findings are emitted without a
gate status.

**Boundaries.** Arithmetic only through `compute_cost_schedule`; missing inputs
produce `PARTIAL` with null dependent outputs, never defaults. Quoted delivery
is kept separate from an evidence-based predicted lead time. An empty quotation
list is valid and returns `COMPLETE` with `missing_information` and a
`QUOTATION_GAP` handoff.

**Offline tests.** `test_agent5_procurement`,
`test_agent5_without_quotes_is_complete_with_missing_info`,
`tests/tools/test_deterministic.py` (golden freight 3,763.20; refurbish total
62,663.20; delta -1,177,336.80; null-duration PARTIAL), and replay coverage.

## Errors

Agents return `AgentResult` with `status="FAILED"` and a structured
`ErrorObject` rather than raising at the tool boundary:

| Code | Meaning |
|---|---|
| `VALIDATION_ERROR` | Request schema, agent precondition or idempotency-key reuse failure. |
| `MODEL_OUTPUT_INVALID` | Output still invalid after exactly one retry. |
| `TIMEOUT` | Model call exceeded `deadline_ms`. |
| `TOOL_FAILURE` | A deterministic tool failed unexpectedly. |
| `INTERNAL` | Unexpected wrapper failure. |

`orchestrate_equipment_decision` returns `AGENT_UNAVAILABLE` in this build
because orchestration and decision logic are owned by Dev 3.
