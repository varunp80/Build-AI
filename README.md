<<<<<<< HEAD
# BuildCycle1
=======
# BuildCycle Dev 2 - Specialist Agents and MCP

Dev 2 implementation of the BuildCycle specialist layer: a provider-neutral LLM
adapter, one shared specialist wrapper, all five agents, deterministic tools, a
role-enforcing MCP registry/dispatcher, in-process and stdio bindings, replay,
and an offline test suite.

## Status

Complete and tested offline:

* provider-neutral adapter (`mock`, OpenAI-compatible, replay/record);
* shared wrapper with prevalidation, idempotency, prompt assembly, structured
  validation, one retry, evidence checks and run logging;
* Agents 1-5: discovery, interoperability, condition, transfer authorization,
  procurement;
* 12 deterministic tools plus the five agent tools and the Dev 3 orchestrator
  placeholder;
* MCP stdio JSON-RPC server and in-process dispatcher with role allow-lists;
* 74 passing tests, including real subprocess stdio conformance and replay for
  all five agents.

Pending integration (not Dev 2 logic): Dev 1's canonical store/models, Dev 3's
orchestrator/kernel, live-provider evaluation and Streamable HTTP transport.

## Quick start

```powershell
$py = "C:\Users\subha\AppData\Local\Programs\Python\Python312\python.exe"
& $py -m pip install -e .[dev]
& $py -m pytest -q
```

Run the MCP server over stdio:

```powershell
$env:PYTHONPATH = "$PWD\src"
& $py -m buildcycle.mcp_server.server
```

Use a live model by setting `BUILDCYCLE_LLM_*` variables and passing
`model_call=make_model_call(build_adapter(LLMConfig.from_env()))` to
`register_dev2_tools`; send `"_use_wrapper": true` to run an agent through the
model instead of the deterministic implementation.

## Layout

| Path | Contents |
|---|---|
| `src/buildcycle/contracts/models.py` | Dev 2 working contract models (AgentRequest/AgentResult, E1-E6 shapes, P1/P6). |
| `src/buildcycle/llm/adapter.py` | Provider-neutral adapter, mock, replay/recording. |
| `src/buildcycle/agents/` | Wrapper, prevalidation, five specialists, shared helpers. |
| `src/buildcycle/tools/deterministic.py` | Deterministic services. |
| `src/buildcycle/store/` | Reference in-memory store and evidence tiering. |
| `src/buildcycle/mcp_server/` | Dispatcher, registry, stdio server. |
| `prompts/` | Master, SCB and canonical agent prompts. |
| `docs/` | Agent contracts, MCP/tool access, completion report, verification. |

## Documentation

* `docs/AGENTS.md` - wrapper pipeline, invariants, per-agent contracts.
* `docs/MCP_AND_TOOL_ACCESS.md` - tool catalogue, schemas, allow-list matrix,
  MCP protocol and Dev 3 integration.
* `docs/DEVELOPER_2.md` - completion report and handoff.
* `docs/VERIFICATION.md` - commands, result and coverage.
>>>>>>> myagent/dev-2-agents-mcp
