"""MCP tool registry wiring for Dev 2.

Registers two groups with the dispatcher:

* the deterministic services from :mod:`buildcycle.tools.deterministic`, bound to
  the store;
* the eight registered specialist agents, each of which runs through the shared wrapper when
  ``_use_wrapper`` is true, or its deterministic implementation otherwise.

The deterministic implementations are the offline/replay path used by tests and
by the demo.  The wrapper path is the live-model path; it applies exactly the
same post-validation and evidence checks.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
from typing import Any, Awaitable, Callable
from uuid import uuid4

from buildcycle.agents.authorization import run_assess_transfer_authorization
from buildcycle.agents.condition import run_assess_condition
from buildcycle.agents.construction_memory import run_construction_memory
from buildcycle.agents.discover import run_discover_assets
from buildcycle.agents.interop import run_assess_interoperability
from buildcycle.agents.prevalidate import PREVALIDATORS, apply_policy_defaults
from buildcycle.agents.procurement import run_analyse_procurement
from buildcycle.agents.project_risk import run_project_risk
from buildcycle.agents.waste_intelligence import run_waste_intelligence
from buildcycle.agents.wrapper import AgentSpec, SpecialistAgentWrapper
from buildcycle.contracts.models import AgentRequest, AgentResult, ErrorObject

from pydantic import ValidationError
from buildcycle.mcp_server.dispatcher import (
    DEFAULT_ALLOWED_CALLERS,
    Dispatcher,
    InvocationContext,
    ToolDef,
)
from buildcycle.store.memory import InMemoryStore, StoreError
from buildcycle.tools import deterministic as tools

AGENT_RUNNERS: dict[str, Callable[[dict[str, Any], Any], Awaitable[dict[str, Any]]]] = {
    "discover_assets": run_discover_assets,
    "assess_interoperability": run_assess_interoperability,
    "assess_condition": run_assess_condition,
    "assess_transfer_authorization": run_assess_transfer_authorization,
    "analyse_procurement": run_analyse_procurement,
    "waste_intelligence": run_waste_intelligence,
    "project_risk": run_project_risk,
    "construction_memory": run_construction_memory,
}

AGENT_DESCRIPTIONS = {
    "discover_assets": (
        "Retrieves and identifies candidate equipment from records and reports verification and availability evidence. "
        "Does not judge technical compatibility, condition, ownership or cost."
    ),
    "assess_interoperability": (
        "Assesses technical interoperability requirement-by-requirement against stored specifications. "
        "Does not assign a gate status, recommend reuse/procurement, or provide engineering sign-off."
    ),
    "assess_condition": (
        "Classifies reuse readiness from inspection, maintenance, test and storage records and reports what is missing. "
        "Does not certify equipment as safe or operational and does not estimate cost or remaining life."
    ),
    "assess_transfer_authorization": (
        "Identifies ownership, transfer conditions and approval requirements from stored records and reports missing approvals. "
        "Never approves a transfer, predicts approval or gives legal advice."
    ),
    "analyse_procurement": (
        "Extracts, normalises and levels supplier quotations and reports commercial risks and gaps. "
        "Analyses procurement only; never compares with reuse, recommends a decision or fabricates prices/lead times."
    ),
    "waste_intelligence": (
        "Analyses planned vs consumed material quantities from workspace records, classifies waste root causes "
        "(over-ordering, damage, delivery error, theft, measurement error), quantifies cost impact and emits "
        "waste reduction recommendations. Never fabricates quantities or cost figures."
    ),
    "project_risk": (
        "Assesses project-level risk across schedule, cost, safety, compliance and technical categories from "
        "gate statuses, recovery items and recommendation records. Produces a risk register with probability x impact "
        "scoring and mitigation suggestions. Never assigns blame or predicts outcomes beyond stored evidence."
    ),
    "construction_memory": (
        "Matches surplus materials from completed projects to active project needs, enabling cross-project reuse. "
        "Records consumption feedback (estimated vs actual rates) to refine historical planning rates. Never assumes "
        "reuse is possible without verified, authorized surplus stock."
    ),
}

AGENT_TIMEOUTS = {
    "discover_assets": 120000,
    "assess_interoperability": 90000,
    "assess_condition": 90000,
    "assess_transfer_authorization": 90000,
    "analyse_procurement": 90000,
    "waste_intelligence": 90000,
    "project_risk": 90000,
    "construction_memory": 90000,
}

_DETERMINISTIC_TOOLS: dict[str, Callable[[InMemoryStore, dict[str, Any]], dict[str, Any]]] = {
    "validate_schema": tools.validate_schema,
    "get_record": tools.get_record,
    "search_records": tools.search_records,
    "search_passages": tools.search_passages,
    "read_document_region": tools.read_document_region,
    "validate_evidence": tools.validate_evidence,
    "compare_specifications": tools.compare_specifications,
    "reconcile_inventory": tools.reconcile_inventory,
    "compute_cost_schedule": tools.compute_cost_schedule,
    "score_confidence": tools.score_confidence,
    "propose_update": tools.propose_update,
    "create_handoff": tools.create_handoff,
}

_DETERMINISTIC_TIMEOUTS = {
    "validate_schema": 5000,
    "get_record": 5000,
    "search_records": 10000,
    "search_passages": 10000,
    "read_document_region": 10000,
    "validate_evidence": 10000,
    "compare_specifications": 10000,
    "reconcile_inventory": 20000,
    "compute_cost_schedule": 15000,
    "score_confidence": 5000,
    "propose_update": 10000,
    "create_handoff": 5000,
}

_WRITES_STATE = {
    "search_passages": True,
    "read_document_region": True,
    "compute_cost_schedule": True,
    "propose_update": True,
    "create_handoff": True,
}


def register_dev2_tools(
    dispatcher: Dispatcher,
    *,
    model_call: Callable[..., Any] | None = None,
    master_prompt: str = "prompts/master_v1_1.md",
    scb_prompt: str = "prompts/scb_v1_1.md",
    store: InMemoryStore | None = None,
    store_for_wrapper: bool = True,
) -> dict[str, SpecialistAgentWrapper]:
    """Register deterministic tools and all eight agents on a dispatcher."""
    store = store or InMemoryStore()
    wrappers: dict[str, SpecialistAgentWrapper] = {}
    # Idempotency is enforced for both the deterministic and live-model paths.
    idempotency: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}

    def _hash(payload: dict[str, Any]) -> str:
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()

    async def invoke_for_agent(caller: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return await dispatcher.invoke(tool_name, arguments, caller=caller)

    # ---- deterministic services -------------------------------------------------
    for name, fn in _DETERMINISTIC_TOOLS.items():
        dispatcher.register(
            ToolDef(
                name=name,
                handler=_deterministic_handler(store, fn),
                allowed_callers=DEFAULT_ALLOWED_CALLERS[name],
                timeout_ms=_DETERMINISTIC_TIMEOUTS[name],
                writes_state=_WRITES_STATE.get(name, False),
                description=_deterministic_description(name),
                retries=0,
            )
        )

    # ---- specialist agents ------------------------------------------------------
    if model_call is None:
        model_call = _unconfigured_model

    for agent_id, runner in AGENT_RUNNERS.items():
        spec = AgentSpec(agent_id=agent_id, prompt_path=_prompt_path(agent_id), prevalidate=PREVALIDATORS[agent_id])
        wrapper = SpecialistAgentWrapper(
            spec=spec,
            master_prompt_path=master_prompt,
            scb_prompt_path=scb_prompt,
            model_call=model_call,
            invoke_tool=invoke_for_agent,
            store=store if store_for_wrapper else None,
        )
        wrappers[agent_id] = wrapper

        # The offline/replay path also runs through the shared wrapper.  Its
        # "model" is the deterministic implementation, so every agent gets the
        # same post-validation, evidence checks, run logging and idempotency.
        deterministic_wrapper = SpecialistAgentWrapper(
            spec=spec,
            master_prompt_path=master_prompt,
            scb_prompt_path=scb_prompt,
            model_call=_deterministic_model(runner, dispatcher, agent_id),
            invoke_tool=invoke_for_agent,
            store=store if store_for_wrapper else None,
        )

        dispatcher.register(
            ToolDef(
                name=agent_id,
                handler=_agent_handler(agent_id, deterministic_wrapper, wrapper, idempotency, _hash),
                allowed_callers=DEFAULT_ALLOWED_CALLERS[agent_id],
                timeout_ms=AGENT_TIMEOUTS[agent_id],
                writes_state=True,
                description=AGENT_DESCRIPTIONS[agent_id],
                retries=1,
            )
        )

    # ---- orchestrator entry point (owned by Dev 3) ------------------------------
    dispatcher.register(
        ToolDef(
            name="orchestrate_equipment_decision",
            handler=_orchestrator_handler,
            allowed_callers=DEFAULT_ALLOWED_CALLERS["orchestrate_equipment_decision"],
            timeout_ms=300000,
            writes_state=True,
            description=(
                "Investigates whether to reuse, transfer, refurbish or procure new equipment for a receiving project. "
                "Executes the real buildcycle.orchestrator.Orchestrator through a DispatcherToolInvoker. "
                "Never executes or approves anything; returns a FinalRecommendation only."
            ),
            retries=0,
        )
    )
    return wrappers


def _deterministic_handler(store: InMemoryStore, fn: Callable[[InMemoryStore, dict[str, Any]], dict[str, Any]]):
    async def handler(args: dict[str, Any], ctx: InvocationContext) -> dict[str, Any]:
        try:
            return fn(store, args)
        except StoreError:
            raise
        except Exception as exc:  # noqa: BLE001 - surfaced as TOOL_FAILURE by dispatcher
            raise RuntimeError(str(exc)) from exc

    return handler


def _deterministic_model(
    runner: Callable[[dict[str, Any], Any], Awaitable[dict[str, Any]]],
    dispatcher: Dispatcher,
    agent_id: str,
) -> Callable[[str, str, dict[str, Any]], Awaitable[dict[str, Any]]]:
    """Adapt a deterministic agent implementation to the wrapper's model signature."""

    async def _call(system_prompt: str, user_message: str, request: dict[str, Any]) -> dict[str, Any]:
        return await runner(request, _ToolCtx(dispatcher, agent_id))

    return _call


def _agent_handler(
    agent_id: str,
    deterministic_wrapper: SpecialistAgentWrapper,
    wrapper: SpecialistAgentWrapper,
    idempotency: dict[tuple[str, str], tuple[str, dict[str, Any]]],
    hash_request: Callable[[dict[str, Any]], str],
):
    async def handler(args: dict[str, Any], ctx: InvocationContext) -> dict[str, Any]:
        raw = apply_policy_defaults(dict(args), agent_id)
        use_wrapper = bool(raw.pop("_use_wrapper", False))
        # Preconditions are enforced on *both* paths.  The wrapper also runs them
        # so a live-model call can never skip validation.
        try:
            request = AgentRequest.model_validate(raw)
        except ValidationError as exc:
            return _validation_failure(raw, agent_id, _pydantic_errors(exc))
        pre_errors = PREVALIDATORS[agent_id](request)
        if pre_errors:
            return _validation_failure(raw, agent_id, pre_errors)

        request_hash = hash_request(request.model_dump(mode="json"))
        idem_key = (agent_id, request.idempotency_key)
        if idem_key in idempotency:
            previous_hash, previous_result = idempotency[idem_key]
            if previous_hash != request_hash:
                return _validation_failure(
                    raw,
                    agent_id,
                    [
                        {
                            "path": "idempotency_key",
                            "problem": "IDEMPOTENCY_KEY_REUSED",
                            "received": request.idempotency_key,
                        }
                    ],
                    message="Idempotency key reused with different arguments",
                )
            return previous_result

        result = await (wrapper if use_wrapper else deterministic_wrapper).run(raw)
        idempotency[idem_key] = (request_hash, result)
        return result

    return handler


def _pydantic_errors(exc: ValidationError) -> list[dict[str, Any]]:
    return [
        {
            "path": ".".join(str(x) for x in e.get("loc", [])),
            "problem": e.get("msg", "invalid"),
            "received": e.get("input"),
        }
        for e in exc.errors()
    ]


def _validation_failure(
    raw: dict[str, Any], agent_id: str, errors: list[dict[str, Any]], *, message: str = "Request failed agent preconditions"
) -> dict[str, Any]:
    """Return a contract-shaped FAILED result for precondition violations."""
    data_origin = raw.get("data_origin") if raw.get("data_origin") in {"SYNTHETIC", "PUBLIC", "CLIENT"} else "SYNTHETIC"
    return AgentResult(
        task_id=raw.get("task_id") if isinstance(raw.get("task_id"), str) else "unknown-task",
        agent_id=agent_id,
        status="FAILED",
        data_origin=data_origin,
        gate_findings=[],
        payload={},
        proposed_updates=[],
        handoff_suggestions=[],
        missing_information=[],
        confidence_inputs=[],
        errors=[
            ErrorObject(
                error_code="VALIDATION_ERROR",
                message=message,
                retryable=False,
                field_errors=[
                    {
                        "path": str(e.get("path", "")),
                        "problem": str(e.get("problem", "")),
                        "received": e.get("received"),
                    }
                    for e in errors
                ],
            )
        ],
        run_notes="Deterministic prevalidation rejected the request.",
    ).model_dump(mode="json")


async def _orchestrator_handler(args: dict[str, Any], ctx: InvocationContext) -> dict[str, Any]:
    """Execute the real orchestrator via the MCP orchestrate_equipment_decision tool.

    Reuses buildcycle.orchestrator.Orchestrator with a DispatcherToolInvoker rather
    than duplicating orchestration logic.  Runs the synchronous orchestrator in an
    executor so the async MCP event loop is not blocked.
    """
    # --- Input validation -------------------------------------------------------
    request_text = args.get("request_text")
    receiving_project_id = args.get("receiving_project_id")
    if not request_text or not receiving_project_id:
        return {
            "isError": True,
            "error": ErrorObject(
                error_code="VALIDATION_ERROR",
                message="request_text and receiving_project_id are required",
                retryable=False,
                tool="orchestrate_equipment_decision",
            ).model_dump(mode="json"),
        }

    # --- Build orchestrator input ----------------------------------------------
    input_data = {
        "request_text": request_text,
        "receiving_project_id": receiving_project_id,
        "requirement_id": args.get("requirement_id"),
        "equipment_class": args.get("equipment_class"),
        "evidence_scope": args.get("evidence_scope", []),
        "policy_overrides": args.get("policy_overrides", {}),
        "idempotency_key": args.get("idempotency_key") or f"mcp-{uuid4().hex[:8]}",
        "required_on_site_date": args.get("required_on_site_date"),
        "decision_by_date": args.get("decision_by_date"),
        "as_of_date": args.get("as_of_date"),
        "priority": args.get("priority"),
    }

    # --- Lazy import to avoid circular imports ----------------------------------
    # dispatcher_invoker imports register_dev2_tools from this module, so the
    # orchestrator classes are imported inside the handler (after module load).
    from buildcycle.orchestrator.dispatcher_invoker import DispatcherToolInvoker
    from buildcycle.orchestrator.orchestrator import Orchestrator

    db_path = os.getenv("BUILDCYCLE_DB_PATH", ":memory:")
    invoker = DispatcherToolInvoker(db_path=db_path)
    try:
        orch = Orchestrator(invoker)
        loop = asyncio.get_event_loop()
        recommendation = await loop.run_in_executor(None, orch.run, input_data)
    except Exception as exc:  # noqa: BLE001 - surface orchestration errors as tool errors
        return {
            "isError": True,
            "error": ErrorObject(
                error_code="INTERNAL",
                message=f"Orchestrator execution failed: {exc}",
                retryable=False,
                tool="orchestrate_equipment_decision",
            ).model_dump(mode="json"),
        }
    finally:
        invoker.close()

    return recommendation.model_dump(mode="json")


async def _unconfigured_model(system_prompt: str, user_message: str, request: dict[str, Any]) -> dict[str, Any]:
    raise RuntimeError(
        "No model adapter configured. Pass model_call=make_model_call(build_adapter(...)) for the live path, "
        "or omit _use_wrapper to use the deterministic implementation."
    )


class _ToolCtx:
    """Thin async tool context passed to deterministic agent implementations."""

    def __init__(self, dispatcher: Dispatcher, caller: str):
        self.dispatcher = dispatcher
        self.caller = caller

    async def call(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        res = await self.dispatcher.invoke(tool_name, arguments, caller=self.caller)
        if isinstance(res, dict) and res.get("isError"):
            error = res.get("error") or {}
            raise ToolCallError(
                error.get("message", f"tool {tool_name} failed"),
                error_code=error.get("error_code", "TOOL_FAILURE"),
                tool=tool_name,
            )
        return res


class ToolCallError(RuntimeError):
    def __init__(self, message: str, *, error_code: str = "TOOL_FAILURE", tool: str | None = None):
        super().__init__(message)
        self.error_code = error_code
        self.tool = tool


def _prompt_path(agent_id: str) -> str:
    return {
        "discover_assets": "prompts/agent1_discover.md",
        "assess_interoperability": "prompts/agent2_interop.md",
        "assess_condition": "prompts/agent3_condition.md",
        "assess_transfer_authorization": "prompts/agent4_authorization.md",
        "analyse_procurement": "prompts/agent5_procurement.md",
        "waste_intelligence": "prompts/agent6_waste_intelligence.md",
        "project_risk": "prompts/agent7_project_risk.md",
        "construction_memory": "prompts/agent8_construction_memory.md",
    }[agent_id]


def _deterministic_description(name: str) -> str:
    return {
        "validate_schema": "Validates an object against a named shared-contract definition and runs cross-record invariants.",
        "get_record": "Reads one stored record, optionally at a past version. Absent ids return UNKNOWN_ENTITY.",
        "search_records": "Filters stored records deterministically; applies no semantic judgement.",
        "search_passages": "Finds passages in listed documents and registers Evidence idempotently.",
        "read_document_region": "Reads an exact document region and registers Evidence idempotently.",
        "validate_evidence": "Resolves evidence, recomputes the document hash and performs a deterministic value check.",
        "compare_specifications": "Deterministic requirement-by-requirement comparison with unit handling and P5 precedence.",
        "reconcile_inventory": "Finds duplicate, contradictory and near-duplicate inventory records; never merges them.",
        "compute_cost_schedule": "Generic deterministic cost and schedule calculator; never fills missing inputs with defaults.",
        "score_confidence": "Deterministic confidence scorer (GATE and DECISION modes) implementing the fixed policy.",
        "propose_update": "Orchestrator-only store-safe update application with VERIFIED-field protection.",
        "create_handoff": "Orchestrator-only handoff creation with open-handoff deduplication.",
    }[name]
