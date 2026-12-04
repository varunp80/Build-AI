# Developer 2 Completion Report

**Status: Dev 2 scope complete and verified offline.** All five specialist
agents, the provider-neutral adapter, the shared wrapper, the MCP registry /
dispatcher with role allow-lists, replay, tests and documentation are
implemented in this repository. Live-provider evaluation and Dev 1/Dev 3
integration remain outside this build (see "Partial / deferred").

## 1. Sources inspected

Read in full before implementation:

* `C:\Users\subha\Downloads\START_HERE.md`
* `C:\Users\subha\Downloads\BuildCycle_Team_Task_Split.md`
* `C:\Users\subha\Downloads\DEV_2_AGENTS_MCP_PROMPT.md` (agent prompts, tool
  catalogue, allow-lists, test strategy)
* `C:\Users\subha\Downloads\SHARED_CONTRACTS_AND_MANDATORY_PATCHES.md`
  (canonical E1-E6, P1-P9, evidence tiers, F1-F8 tool contracts)
* `C:\Users\subha\Downloads\INTEGRATION_PROTOCOL.md`

Shared contracts take precedence where older text conflicts.

## 2. What was built

| Area | File(s) |
|---|---|
| Contract layer (Dev 2 working copy) | `src/buildcycle/contracts/models.py` |
| Reference store and evidence/tier assignment | `src/buildcycle/store/memory.py`, `store/documents.py` |
| Deterministic tools (not stubs) | `src/buildcycle/tools/deterministic.py` |
| Shared helpers | `src/buildcycle/agents/common.py`, `agents/prevalidate.py` |
| Agent 1 discovery | `src/buildcycle/agents/discover.py` |
| Agent 2 interoperability | `src/buildcycle/agents/interop.py` |
| Agent 3 condition | `src/buildcycle/agents/condition.py` |
| Agent 4 authorization | `src/buildcycle/agents/authorization.py` |
| Agent 5 procurement | `src/buildcycle/agents/procurement.py` |
| Shared wrapper (validation, retry, evidence, logging) | `src/buildcycle/agents/wrapper.py` |
| Provider-neutral adapter, mock, replay, recorder | `src/buildcycle/llm/adapter.py` |
| Dispatcher + role allow-lists | `src/buildcycle/mcp_server/dispatcher.py` |
| Tool/agent registration, idempotency | `src/buildcycle/mcp_server/registry.py` |
| MCP stdio JSON-RPC server + resources | `src/buildcycle/mcp_server/server.py` |
| Canonical agent prompts | `prompts/agent1_discover.md` ... `agent5_procurement.md`, `master_v1_1.md`, `scb_v1_1.md` |
| Tests | `tests/agents/`, `tests/tools/`, `tests/mcp/`, `tests/llm/`, `tests/wrapper/`, `tests/conftest.py` |
| Docs | `docs/AGENTS.md`, `docs/MCP_AND_TOOL_ACCESS.md`, `docs/DEVELOPER_2.md`, `docs/VERIFICATION.md`, `README.md` |

No second backend was created and no Dev 1 store or Dev 3 orchestrator/kernel
logic was duplicated. The in-memory store is a reference implementation of the
published store/retrieval interface so Dev 2 could run offline; it is meant to be
replaced by Dev 1's canonical package.

## 3. Per-agent status

| Agent | Status | Implemented behaviour |
|---|---|---|
| `discover_assets` | Complete (deterministic + live-wrapper path) | Record/document retrieval, identity evidence, existence/availability status, duplicate reconciliation, no condition/compatibility/cost judgement. |
| `assess_interoperability` | Complete | Requirement-by-requirement `compare_specifications`, normalisation, P5 tier/specificity precedence, classification, engineering flags, checked/not-checked and confidence inputs. Does not assign gate status or numeric confidence. |
| `assess_condition` | Complete | Inspection/maintenance/test/storage inventory, validity dates, readiness classification, missing evidence reporting. Rejects `PROCURE_NEW`. |
| `assess_transfer_authorization` | Complete | Ownership and authorization records, transfer conditions, required approvals, approval state, handoffs for missing/conflicting authorization. Never approves or predicts approval. |
| `analyse_procurement` | Complete | Quotation extraction/normalisation, cost schedule via tool, scope gaps, quoted delivery vs predicted lead time, missing quotation details. Never compares with reuse or recommends a decision. |

All five run through `SpecialistAgentWrapper` on both paths. The deterministic
implementation is the default; `"_use_wrapper": true` selects a configured
model. See `docs/AGENTS.md` for per-agent contracts.

## 4. Provider configuration

`LLMConfig` is provider/model agnostic. Agent code imports no vendor SDK.

| Environment variable (default prefix `BUILDCYCLE_LLM_`) | Meaning | Default |
|---|---|---|
| `..._PROVIDER` | `mock`, `replay`, or any OpenAI-compatible provider | `mock` |
| `..._MODEL` | Model/recording name | `mock-structured` |
| `..._API_KEY_ENV` | Name of the environment variable holding the secret | unset |
| `..._BASE_URL` | Endpoint base; `/chat/completions` appended if absent | OpenAI default |
| `..._TEMPERATURE` | Sampling temperature | `0` |
| `..._TIMEOUT_S` | HTTP timeout | `60` |
| `..._MAX_TOKENS` | Output token limit | `4096` |
| `..._REPLAY_DIR` | Recording directory | `fixtures/recordings` |
| `..._RECORD_MODE` | Record live transcripts (`1`/`true`/`yes`) | off |

Adapters:

* `MockLLMAdapter` - offline unit tests; no network.
* `OpenAICompatibleAdapter` - OpenAI-compatible `/chat/completions` with JSON
  response format; works with hosted gateways and local servers. Requires
  `httpx` (declared dependency).
* `ReplayAdapter` / `RecordingAdapter` - offline replay and transcript capture.
  Replay key is `hash(agent_id, prompt_hash, request_hash)`; a changed prompt or
  request cannot silently reuse a stale transcript. A missing recording raises a
  visible non-retryable `LLMAdapterError`.

Example:

```powershell
$env:BUILDCYCLE_LLM_PROVIDER = "openai"
$env:BUILDCYCLE_LLM_MODEL = "gpt-4.1-mini"
$env:BUILDCYCLE_LLM_API_KEY_ENV = "OPENAI_API_KEY"
$env:BUILDCYCLE_LLM_BASE_URL = "https://api.openai.com/v1"
```

```python
from buildcycle.llm.adapter import LLMConfig, build_adapter, make_model_call
from buildcycle.mcp_server.registry import register_dev2_tools

config = LLMConfig.from_env()
register_dev2_tools(dispatcher, store=store, model_call=make_model_call(build_adapter(config)))
```

## 5. Tools and schemas

Registered deterministic tools (12):

`validate_schema`, `get_record`, `search_records`, `search_passages`,
`read_document_region`, `validate_evidence`, `compare_specifications`,
`reconcile_inventory`, `compute_cost_schedule`, `score_confidence`,
`propose_update`, `create_handoff`.

Registered agent tools (5): `discover_assets`, `assess_interoperability`,
`assess_condition`, `assess_transfer_authorization`, `analyse_procurement`.

Orchestrator entry point: `orchestrate_equipment_decision` (Dev 3-owned
placeholder returning `AGENT_UNAVAILABLE`).

Inputs/outputs are documented in `docs/MCP_AND_TOOL_ACCESS.md`. All tools return
shared-contract shapes; errors are structured `ErrorObject`s. Golden arithmetic
is covered by tests: freight 3,763.20, refurbish total 62,663.20, delta
-1,177,336.80 and null-duration `PARTIAL` with null dependent outputs.

## 6. Allow-list matrix

The dispatcher enforces allow-lists in code, not in prompts:

* External/UI: `orchestrate_equipment_decision` only.
* Orchestrator: all five agents, all deterministic tools, `propose_update`,
  `create_handoff`.
* Test harness: specialists, nearly all deterministic tools and the orchestrator
  entry point for conformance tests.
* Agents: only their own tools; never another agent, the orchestrator,
  `propose_update`, `create_handoff` or `score_confidence`.

The full matrix, including per-agent `may_call` lists, is in
`docs/MCP_AND_TOOL_ACCESS.md` and exported as `DEFAULT_ALLOWED_CALLERS` /
`AGENT_MAY_CALL`. `agent_call_denials()` is asserted empty.

## 7. Tests and results

Run offline with Python 3.12.10:

```powershell
$py = "C:\Users\subha\AppData\Local\Programs\Python\Python312\python.exe"
& $py -m pytest -q
```

Last full run: **74 passed, 0 failed** (about 1 second). No live model or network
was used.

| Test file | Tests | Coverage |
|---|---:|---|
| `tests/agents/test_agents.py` | 11 | All five agents through the dispatcher, prevalidation, evidence, run logging. |
| `tests/agents/test_agent2_interop.py` | 1 | Agent 2 schema-shaped output. |
| `tests/tools/test_deterministic.py` | 27 | Comparison operators/units/P5, cost goldens, confidence caps, evidence, reconcile, updates, handoffs. |
| `tests/mcp/test_allowlists.py` | 12 | Every tool has a list, matrix consistency, forbidden calls, timeouts, idempotency, handoff. |
| `tests/mcp/test_dispatcher.py` | 2 | Dispatcher allow-list and Agent 2 dispatch. |
| `tests/mcp/test_stdio_conformance.py` | 5 | JSON-RPC methods/resources, all specialists over MCP, role refusals, unknown method/tool, real subprocess stdio. |
| `tests/llm/test_adapter.py` | 14 | Config, replay key, adapter selection, missing recording, record/replay for all five agents, one-retry behaviour, prompt headers. |
| `tests/wrapper/test_wrapper.py` | 2 | Wrapper prevalidation and idempotency. |

Invariants explicitly asserted: no gate `status`, P6 `checked` boolean and
evidence consistency, resolvable evidence with hash match, no agent-to-agent or
orchestrator calls, idempotent replay, `IDEMPOTENCY_KEY_REUSED`, exactly one
retry then `MODEL_OUTPUT_INVALID`, and `VERIFIED` protection in `propose_update`.

## 8. MCP stdio conformance

`tests/mcp/test_stdio_conformance.py::test_real_stdio_transport_and_role_refusal`
starts `python -m buildcycle.mcp_server.server` as a real subprocess and sends
newline-delimited JSON-RPC. It verifies:

* `initialize` returns `buildcycle-dev2` protocol info;
* `tools/list` contains all five specialists and the deterministic tools;
* an out-of-role call (`assess_interoperability` -> `discover_assets`) is refused;
* an in-role call reaches the agent and returns a valid `AgentResult`;
* the process exits cleanly.

In-process protocol tests additionally cover resources, all five specialists,
orchestrator-only handoffs and structured errors. Results: **5/5 passing**.

## 9. Replay coverage

* Record/replay round-trip is tested for **all five agents** through the shared
  wrapper (`test_each_specialist_records_and_replays_identically`). The recorded
  result and replayed result are canonicalised through `AgentResult` and compared
  exactly.
* The replay key includes agent id, assembled prompt hash and request hash, so a
  prompt or request change invalidates the recording.
* A missing recording fails with `LLMAdapterError(retryable=False)`; it never
  silently passes.
* `fixtures/recordings/replay_replay.json` and
  `fixtures/recordings/mock_mock-structured.json` contain checked-in example
  transcripts.

No live-model transcript was recorded in this environment; live replay coverage
is therefore partial (see below).

## 10. Known gaps and blockers

| Item | State |
|---|---|
| Canonical Dev 1 models/store | Dev 2 uses an aligned working contract and in-memory reference store. Replace imports with Dev 1's canonical package when published. This is an integration step, not a blocker for the offline suite. |
| Dev 3 orchestrator/kernel | `orchestrate_equipment_decision` is an explicit placeholder by design. Gate assignment, scoring, ranking and decisions are Dev 3-owned. |
| Live LLM evaluation | Not run: no provider credentials and live tests are intentionally separate from the offline suite. |
| Streamable HTTP MCP binding | Not implemented; in-process and stdio bindings share the same registry. |
| Production persistence | In-memory reference store only; Dev 1 owns the SQLite store. |
| Shallow MCP input schemas | Discovery schemas are intentionally permissive; authoritative validation is Pydantic + tools. |
| Scenario/kernel/property tests | Dev 3 scope. |

No unresolved Dev 2 test failure or blocker remains.

## 11. Dev 3 handoff

1. Replace `orchestrate_equipment_decision` with
   `buildcycle.orchestrator.run` via `dispatcher.replace`, or bind the same
   handler when registering.
2. Call `await dispatcher.invoke(agent_id, agent_request, caller="orchestrator")`
   for each specialist and consume `AgentResult`. The deterministic path runs
   without a model; add `"_use_wrapper": True` and a `model_call` for a live
   model.
3. Use `caller="orchestrator"` for `propose_update` and `create_handoff`; do not
   route those through agent roles.
4. Keep gate status, confidence scoring, option building/ranking and the final
   decision in the kernel/orchestrator. The agents deliberately expose only
   findings, checked/not-checked items and confidence inputs.
5. When Dev 1 publishes canonical models/store, switch imports and re-run the
   full suite plus the Dev 3 scenario tests.
6. For remote specialists, reuse the stdio server and the same tool names; only
   the binding changes.

## 12. Complete vs partial

**Complete:** provider-neutral adapter, shared wrapper, all five specialists,
deterministic tool layer, registry/dispatcher with role allow-lists and
idempotency, replay, run logging, MCP stdio conformance, docs and offline tests.

**Partial / pending integration:** live-provider evaluation, Dev 1 canonical
store/models, Dev 3 orchestration/kernel, Streamable HTTP transport and production
persistence. None of these was stubbed and claimed as complete.
