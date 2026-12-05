# MCP and Tool Access (Dev 2)

## One registry, two bindings

`src/buildcycle/mcp_server/registry.py` registers every tool and agent once on a
`Dispatcher`. Both bindings use the same names, arguments and handlers:

* **In-process binding** - `await dispatcher.invoke(tool_name, arguments,
  caller=role)`.
* **MCP stdio binding** - `python -m buildcycle.mcp_server.server`, a
  line-delimited JSON-RPC server over stdin/stdout.

A specialist can therefore move to a remote host later without changing agent
code or schemas.

`src/buildcycle/mcp_server/dispatcher.py` owns the role allow-lists. The caller
role is taken from invocation context, never from tool arguments, so a model
cannot claim to be the orchestrator.

## Roles and enforcement

| Role | Meaning |
|---|---|
| `orchestrator` | Dev 3 orchestrator. May call all five agents and `propose_update` / `create_handoff`. |
| `external_client`, `ui` | May call only `orchestrate_equipment_decision`. |
| `test_harness` | Standalone MCP/stdio and offline tests. May call the specialists, nearly all deterministic tools and the orchestrator entry point for conformance testing. |
| `<agent id>` | Each specialist may call only its own deterministic tools. No agent-to-agent, no orchestrator, no `propose_update`, no `create_handoff`. |

`NEVER_CALLABLE_BY_AGENTS` contains all five agents,
`orchestrate_equipment_decision`, `propose_update` and `create_handoff`.
`score_confidence` is orchestrator/test-only; agents expose confidence *inputs*,
not scores.

## Allow-list matrix

| Tool | external/ui | orchestrator | test_harness | discover | interop | condition | authorization | procurement |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `orchestrate_equipment_decision` | yes | - | yes | - | - | - | - | - |
| `discover_assets` | - | yes | yes | - | - | - | - | - |
| `assess_interoperability` | - | yes | yes | - | - | - | - | - |
| `assess_condition` | - | yes | yes | - | - | - | - | - |
| `assess_transfer_authorization` | - | yes | yes | - | - | - | - | - |
| `analyse_procurement` | - | yes | yes | - | - | - | - | - |
| `validate_schema` | - | yes | yes | yes | yes | yes | yes | yes |
| `get_record` | - | yes | yes | yes | yes | yes | yes | yes |
| `search_records` | - | yes | yes | yes | - | yes | - | yes |
| `search_passages` | - | yes | yes | yes | yes | yes | yes | yes |
| `read_document_region` | - | yes | yes | yes | yes | yes | yes | yes |
| `validate_evidence` | - | yes | yes | yes | yes | yes | yes | yes |
| `compare_specifications` | - | yes | yes | - | yes | - | - | - |
| `reconcile_inventory` | - | yes | yes | yes | - | - | - | - |
| `compute_cost_schedule` | - | yes | yes | - | - | - | - | yes |
| `score_confidence` | - | yes | yes | - | - | - | - | - |
| `propose_update` | - | yes | - | - | - | - | - | - |
| `create_handoff` | - | yes | - | - | - | - | - | - |

The same matrix is exported as `DEFAULT_ALLOWED_CALLERS`; the per-agent view is
`AGENT_MAY_CALL`. `agent_call_denials()` returns any inconsistency and is
asserted empty by `tests/mcp/test_allowlists.py`.

Policy defaults are injected by the dispatcher before prevalidation and are
recorded under `constraints._policy_assumptions` with `ASSUMED` status. They
match `buildcycle://policy/project-defaults`:

```json
{
  "physical_verification_max_age_days": 30,
  "inspection_validity_days": 180,
  "min_gate_confidence_band": "MEDIUM"
}
```

## Tool catalogue

Every deterministic tool is a deterministic service over the store plus
validated arguments. Absent ids return `UNKNOWN_ENTITY`; invalid arguments return
`VALIDATION_ERROR`. Evidence tier and reliability are assigned by the store when
a document region is registered; retrieval tools return those values. The
canonical `compare_specifications` input also carries the caller's candidate
tier, so the live model must pass the tier returned by retrieval rather than a
tier of its own choosing.

| Tool | Key arguments | Result |
|---|---|---|
| `validate_schema` | `schema_ref`, `instance`, `run_invariants?` | `{valid, errors[], invariant_violations[]}` for the named shared contract. |
| `get_record` | `entity_type`, `entity_id`, `version?` | Stored record (optionally a past version). |
| `search_records` | `entity_type`, `filters?`, `limit?`, `cursor?` | `{records[], next_cursor, total_estimate}`; deterministic filters only. |
| `search_passages` | `document_ids[]`, `query`, `limit?` | `{passages[]}`; registers Evidence idempotently. |
| `read_document_region` | `document_id`, `location` | `{evidence}` for the exact region; registers Evidence idempotently. |
| `validate_evidence` | `claims[]` (`evidence_id`, optional `expected_value` / `unit` / `tolerance`) | `{results[]}` with `resolves`, `hash_ok`, `superseded`, tier, verification status and `value_check`. |
| `compare_specifications` | `subject_type` (`EQUIPMENT` / `QUOTED_ITEM`), `comparisons[]` | `{results[]}` with normalised values, `MATCH` / `MISMATCH` / `WITHIN_TOLERANCE` / `UNCHECKED` / `UNVERIFIABLE` / `CONFLICTING`, tier/specificity used and alternates. Applies P5 highest-tier precedence. |
| `reconcile_inventory` | `entity_type?`, `fields?`, `records?` | Duplicate/contradictory/near-duplicate clusters; never merges records. |
| `compute_cost_schedule` | `option_id`, `currency`, `as_of_date`, `line_items[]`, `fx_rates[]?`, `steps[]?` | `{status, outputs, inputs, flags[], computation_id}`. Missing required input gives `PARTIAL` and null dependent outputs. |
| `score_confidence` | `mode` (`GATE` / `DECISION`), `gate_inputs[]` / dimension inputs | Deterministic score and band. Orchestrator/test only. |
| `propose_update` | `updates[]` | Applies store-safe updates, never overwrites `VERIFIED`; returns per-update disposition. Orchestrator only. |
| `create_handoff` | `reason_code`, `required_role`, `blocking_gate`, `question`, ids | `{handoff_id, status, ...}`; deduplicates open handoffs. Orchestrator only. |
| `orchestrate_equipment_decision` | Dev 3-defined | `AGENT_UNAVAILABLE` placeholder in this build. |

The five agent tools take a canonical `AgentRequest` and return `AgentResult`.
`"_use_wrapper": true` is an integration switch that sends the request through
the live model wrapper instead of the deterministic implementation. It is
removed before `AgentRequest` validation and is not part of the shared schema.

## MCP protocol surface

`src/buildcycle/mcp_server/server.py` implements:

| Method | Behaviour |
|---|---|
| `initialize` | Returns protocol `2024-11-05`, `tools` and `resources` capabilities, server info `buildcycle-dev2`. |
| `ping` | Empty result. |
| `tools/list` | All registered tools with name, description and a permissive JSON input schema. |
| `tools/call` | `params.name`, `params.arguments`, optional `params._meta.caller` (defaults to `test_harness`). Returns MCP text content plus `isError`. |
| `resources/list` | Schema and policy resources. |
| `resources/read` | Reads `buildcycle://schemas/agent-request`, `buildcycle://schemas/agent-result` or `buildcycle://policy/project-defaults`. |
| anything else | JSON-RPC `-32601 Method not found`. |

Unknown tools, out-of-role callers and handler failures return a normal MCP
`result` with `isError: true`; the JSON body contains a shared-contract
`ErrorObject` (`VALIDATION_ERROR`, `TIMEOUT`, `TOOL_FAILURE`, ...).

The MCP input schemas are intentionally shallow discovery schemas. The
authoritative argument and payload validation is the shared-contract Pydantic
layer plus the deterministic handlers; this keeps the discovery surface stable
while the contract evolves.

## Running the stdio server

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m buildcycle.mcp_server.server
```

Each line on stdin is one JSON-RPC message; each response is one line on stdout.
Logging goes to stderr.

Standalone calls default to `test_harness`. To exercise the role guard:

```json
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"discover_assets","arguments":{"task_id":"t"},"_meta":{"caller":"assess_interoperability"}}}
```

That returns `isError: true` with `VALIDATION_ERROR`.

## MCP conformance results

`tests/mcp/test_stdio_conformance.py` starts the real server as a subprocess and
proves:

* `initialize`, `tools/list` and resources work over the actual stdio transport;
* all five specialists are independently callable and return their own
  `AgentResult`;
* an agent role calling another agent, the orchestrator, `propose_update`,
  `create_handoff` or `score_confidence` is refused;
* the orchestrator can create a handoff through the same boundary;
* unknown methods and unknown tools return structured errors.

These tests pass offline in the full suite; see `docs/VERIFICATION.md`.

## Dev 3 integration

1. Call the orchestrator entry point by binding
   `buildcycle.orchestrator.run` to the registry's
   `orchestrate_equipment_decision` handler (or replace it with
   `dispatcher.replace`).
2. Invoke specialists with `dispatcher.invoke(agent_id, agent_request,
   caller="orchestrator")`. Use the canonical `AgentRequest` and expect
   `AgentResult`.
3. Keep using `caller="orchestrator"` for `propose_update` and `create_handoff`;
   agents cannot perform writes that require the orchestrator role.
4. Configure a live model only through `LLMConfig` / `build_adapter` and pass
   `model_call=make_model_call(adapter)` to `register_dev2_tools`. Do not import
   a provider SDK inside agent code.
5. Gate status, confidence scoring, option ranking and the final decision remain
   in the kernel/orchestrator, not in these agents.
