# Verification

Verified in this workspace on Windows with Python 3.12.10 at
`C:\Users\subha\AppData\Local\Programs\Python\Python312\python.exe`.

## Commands

```powershell
$py = "C:\Users\subha\AppData\Local\Programs\Python\Python312\python.exe"
& $py -m pytest -q
```

Expected result: **74 passed**. The suite is offline: it uses the in-memory store
and synthetic documents, `MockLLMAdapter` / `ReplayAdapter`, and a real stdio
subprocess for MCP conformance. No network or provider credentials are needed.

## What the suite verifies

* All five specialists return schema-valid `AgentResult` payloads through the
  dispatcher.
* Evidence ids resolve and hash-match; P6 `checked` / `best_evidence`
  consistency is enforced.
* Agents never emit a gate status or numeric confidence.
* Dispatcher allow-lists prevent agent-to-agent calls, orchestrator calls,
  `propose_update`, `create_handoff` and `score_confidence` by agents.
* Idempotent replay returns the stored result; key reuse with different
  arguments returns `VALIDATION_ERROR` / `IDEMPOTENCY_KEY_REUSED`.
* Malformed model output is retried exactly once, then fails with
  `MODEL_OUTPUT_INVALID`.
* Record/replay round-trips exactly for all five agents.
* MCP JSON-RPC over real stdio lists tools, runs specialists, refuses
  out-of-role calls and exits cleanly.
* Golden arithmetic (freight 3,763.20; refurbish total 62,663.20; delta
  -1,177,336.80; null-duration `PARTIAL`) and comparison/confidence rules.

## Test counts

| File | Tests |
|---|---:|
| `tests/agents/test_agents.py` | 11 |
| `tests/agents/test_agent2_interop.py` | 1 |
| `tests/tools/test_deterministic.py` | 27 |
| `tests/mcp/test_allowlists.py` | 12 |
| `tests/mcp/test_dispatcher.py` | 2 |
| `tests/mcp/test_stdio_conformance.py` | 5 |
| `tests/llm/test_adapter.py` | 14 |
| `tests/wrapper/test_wrapper.py` | 2 |
| **Total** | **74** |

## Not run here

* Live model/provider calls (no credentials; intentionally outside the offline
  suite).
* Dev 1 canonical store integration and Dev 3 scenario/kernel tests (owned by
  those developers).
