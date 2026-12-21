"""MCP-style dispatcher/registry with caller-role allow-lists.

Dev 2 owns the registry/dispatcher.  This is an in-process implementation with a
transport-neutral ``invoke`` abstraction; the stdio MCP server (``server.py``)
wraps the same registry and handlers.

Two safeguards are enforced here, not in prompts:

* every caller has an allow-list of tools, so agents cannot call agents and
  cannot reach ``propose_update``/``create_handoff``/the orchestrator;
* the caller role is supplied by the dispatcher from the call context, never
  taken from tool arguments, so a model cannot claim to be the orchestrator.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from buildcycle.contracts.models import ErrorObject

Handler = Callable[[dict[str, Any], "InvocationContext"], Awaitable[dict[str, Any]] | dict[str, Any]]

RETRYABLE_ERRORS = {"TIMEOUT", "AGENT_UNAVAILABLE", "RATE_LIMITED", "TOOL_FAILURE"}


@dataclass(frozen=True)
class ToolDef:
    name: str
    handler: Handler
    allowed_callers: set[str]
    timeout_ms: int = 30000
    writes_state: bool = False
    description: str = ""
    retries: int = 0
    input_schema: dict[str, Any] | None = None
    output_schema: dict[str, Any] | None = None


@dataclass
class InvocationContext:
    caller: str
    request_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class Dispatcher:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDef] = {}

    def register(self, tool: ToolDef) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def replace(self, tool: ToolDef) -> None:
        """Replace an existing handler (used by tests and Dev 3 bindings)."""
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolDef | None:
        return self._tools.get(name)

    def list_tools(self) -> list[ToolDef]:
        return sorted(self._tools.values(), key=lambda t: t.name)

    def may_call(self, caller: str, tool_name: str) -> bool:
        tool = self._tools.get(tool_name)
        return bool(tool and caller in tool.allowed_callers)

    async def invoke(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        caller: str,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        tool = self._tools.get(tool_name)
        if tool is None:
            return self._error("VALIDATION_ERROR", f"Unknown tool: {tool_name}", retryable=False, tool=tool_name)
        if caller not in tool.allowed_callers:
            return self._error(
                "VALIDATION_ERROR",
                f"Caller '{caller}' not allowed to invoke '{tool_name}'",
                retryable=False,
                tool=tool_name,
            )
        if not isinstance(arguments, dict):
            return self._error("VALIDATION_ERROR", "arguments must be an object", retryable=False, tool=tool_name)

        ctx = InvocationContext(caller=caller, request_id=request_id)
        attempts = max(1, tool.retries + 1)
        last: dict[str, Any] | None = None
        for attempt in range(attempts):
            try:
                result = tool.handler(arguments, ctx)
                if asyncio.iscoroutine(result):
                    result = await asyncio.wait_for(result, timeout=tool.timeout_ms / 1000)
                if not isinstance(result, dict):
                    return self._error("INTERNAL", "Tool handler returned non-object", retryable=False, tool=tool_name)
                if result.get("isError") and attempt + 1 < attempts and _error_code(result) in RETRYABLE_ERRORS:
                    last = result
                    continue
                return result
            except asyncio.TimeoutError:
                last = self._error("TIMEOUT", f"Tool timed out: {tool_name}", retryable=True, tool=tool_name)
            except Exception as exc:  # noqa: BLE001
                code = getattr(exc, "error_code", "TOOL_FAILURE")
                retryable = code in RETRYABLE_ERRORS
                last = self._error(code, str(exc), retryable=retryable, tool=tool_name)
            if attempt + 1 < attempts and _error_code(last) in RETRYABLE_ERRORS:
                continue
            return last
        return last or self._error("INTERNAL", "Tool invocation failed", retryable=False, tool=tool_name)

    @staticmethod
    def _error(code: str, message: str, *, retryable: bool, tool: str | None) -> dict[str, Any]:
        return {"isError": True, "error": ErrorObject(error_code=code, message=message, retryable=retryable, tool=tool).model_dump(mode="json")}


def _error_code(result: dict[str, Any] | None) -> str | None:
    if not isinstance(result, dict):
        return None
    error = result.get("error")
    if isinstance(error, dict):
        return error.get("error_code")
    return None


AGENT_IDS = (
    "discover_assets",
    "assess_interoperability",
    "assess_condition",
    "assess_transfer_authorization",
    "analyse_procurement",
    "waste_intelligence",
    "project_risk",
    "construction_memory",
)
ORCHESTRATOR = "orchestrator"
TEST = "test_harness"


def _all_agents() -> set[str]:
    return set(AGENT_IDS)


# Default allow-list matrix (F2/F3). The dispatcher enforces it; prompts do not.
DEFAULT_ALLOWED_CALLERS: dict[str, set[str]] = {
    "orchestrate_equipment_decision": {"external_client", "ui", TEST},
    "discover_assets": {ORCHESTRATOR, TEST},
    "assess_interoperability": {ORCHESTRATOR, TEST},
    "assess_condition": {ORCHESTRATOR, TEST},
    "assess_transfer_authorization": {ORCHESTRATOR, TEST},
    "analyse_procurement": {ORCHESTRATOR, TEST},
    "waste_intelligence": {ORCHESTRATOR, TEST},
    "project_risk": {ORCHESTRATOR, TEST},
    "construction_memory": {ORCHESTRATOR, TEST},
    "validate_schema": {ORCHESTRATOR, TEST} | _all_agents(),
    "get_record": {ORCHESTRATOR, TEST} | _all_agents(),
    "search_records": {ORCHESTRATOR, TEST, "discover_assets", "assess_condition", "analyse_procurement", "waste_intelligence", "project_risk", "construction_memory"},
    "search_passages": {ORCHESTRATOR, TEST} | _all_agents(),
    "read_document_region": {ORCHESTRATOR, TEST} | _all_agents(),
    "validate_evidence": {ORCHESTRATOR, TEST} | _all_agents(),
    "compare_specifications": {ORCHESTRATOR, TEST, "assess_interoperability"},
    "reconcile_inventory": {ORCHESTRATOR, TEST, "discover_assets"},
    "compute_cost_schedule": {ORCHESTRATOR, TEST, "analyse_procurement"},
    "score_confidence": {ORCHESTRATOR, TEST},  # agents only in standalone test mode
    "propose_update": {ORCHESTRATOR},
    "create_handoff": {ORCHESTRATOR},
}

NEVER_CALLABLE_BY_AGENTS = {
    "discover_assets",
    "assess_interoperability",
    "assess_condition",
    "assess_transfer_authorization",
    "analyse_procurement",
    "waste_intelligence",
    "project_risk",
    "construction_memory",
    "orchestrate_equipment_decision",
    "propose_update",
    "create_handoff",
}

# Per-agent `may_call` lists from F3, exposed for documentation and testing.
AGENT_MAY_CALL: dict[str, set[str]] = {
    "discover_assets": {"search_records", "get_record", "search_passages", "read_document_region", "reconcile_inventory", "validate_evidence"},
    "assess_interoperability": {"get_record", "search_passages", "read_document_region", "compare_specifications", "validate_evidence"},
    "assess_condition": {"get_record", "search_records", "search_passages", "read_document_region", "validate_evidence"},
    "assess_transfer_authorization": {"get_record", "search_passages", "read_document_region", "validate_evidence"},
    "analyse_procurement": {"get_record", "search_records", "search_passages", "read_document_region", "compute_cost_schedule", "validate_evidence"},
    "waste_intelligence": {"get_record", "search_records", "search_passages", "read_document_region", "validate_evidence"},
    "project_risk": {"get_record", "search_records", "search_passages", "read_document_region", "validate_evidence"},
    "construction_memory": {"get_record", "search_records", "search_passages", "read_document_region", "validate_evidence"},
}


def agent_call_denials() -> list[str]:
    """Return any agent may_call entry that the allow-list does not permit."""
    denials = []
    for agent, tools in AGENT_MAY_CALL.items():
        for tool in tools:
            if agent not in DEFAULT_ALLOWED_CALLERS.get(tool, set()):
                denials.append(f"{agent} -> {tool}")
    return denials
