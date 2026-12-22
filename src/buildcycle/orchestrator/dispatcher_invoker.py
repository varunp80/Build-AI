"""Dispatcher-backed Tool Invoker using Dev 2 MCP Dispatcher and Dev 1 BuildCycleStore.

This replaces the stub DatabaseToolInvoker with a real implementation that:
1. Uses the MCP dispatcher to invoke actual Dev 2 specialist agents
2. Uses BuildCycleStoreAdapter for shared database access
3. Preserves all agent prompts, wrappers, structured outputs and evidence references
"""
from __future__ import annotations

import asyncio
import concurrent.futures
from pathlib import Path
import sys
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parents[3] / "backend"
if _BACKEND_DIR.exists() and str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from backend.app.database.connection import connection_lock
from backend.app.store.services.store_service import BuildCycleStore
from buildcycle.deterministic import (
    compare_specifications_dict,
    compute_cost_schedule,
    score_confidence,
)
from buildcycle.mcp_server.dispatcher import Dispatcher
from buildcycle.mcp_server.registry import register_dev2_tools
from buildcycle.models.agent import AgentRequest, AgentResult
from buildcycle.models.evidence import FinalRecommendation
from buildcycle.models.primitives import DataOrigin, Decision
from buildcycle.store.adapter import BuildCycleStoreAdapter


class DispatcherToolInvoker:
    """
    Invokes tools using the MCP dispatcher for agents and BuildCycleStore
    for deterministic/database tools. This is the fully integrated invoker.
    """

    def __init__(
        self,
        db_path: str = ":memory:",
        model_call: callable = None,
    ):
        # Create the shared store adapter (Dev 2 interface over Dev 1 SQLite)
        self.store = BuildCycleStoreAdapter(db_path)

        # Share the exact same SQLite connection for raw_store (supports :memory: and live DB visibility)
        self.raw_store = BuildCycleStore(db_path, conn=self.store.conn)
        self._db_lock = connection_lock(self.store.conn)

        # Create dispatcher and register all Dev 2 tools + agents
        self.dispatcher = Dispatcher()
        self._wrappers = register_dev2_tools(
            self.dispatcher,
            store=self.store,
            model_call=model_call or (lambda *a, **k: {}),
            store_for_wrapper=True,
        )

        # Deterministic tools (stateless)
        self._deterministic_tools = {
            "compare_specifications": compare_specifications_dict,
            "compute_cost_schedule": compute_cost_schedule,
            "score_confidence": score_confidence,
        }

        # Store-backed tools that delegate to raw BuildCycleStore
        self._store_tools = {
            "validate_schema": self._validate_schema,
            "get_record": self._get_record,
            "search_records": self._search_records,
            "search_passages": self._search_passages,
            "read_document_region": self._read_document_region,
            "validate_evidence": self._validate_evidence,
            "reconcile_inventory": self._reconcile_inventory,
            "propose_update": self._propose_update,
            "create_handoff": self._create_handoff,
        }

    def invoke(self, tool_name: str, arguments: dict) -> Any:
        """Invoke a tool by name, routing to appropriate implementation."""
        # Deterministic tools (stateless + optional computation persistence)
        if tool_name in self._deterministic_tools:
            try:
                res = self._deterministic_tools[tool_name](arguments)
                if (
                    tool_name == "compute_cost_schedule"
                    and isinstance(res, dict)
                    and res.get("computation_id")
                ):
                    try:
                        with self._db_lock:
                            self.raw_store.save_computation(res, mode=arguments.get("mode", "OPTION_PLAN"))
                    except Exception:
                        pass
                return res
            except Exception as e:
                return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

        # Store-backed tools (require database)
        if tool_name in self._store_tools:
            try:
                with self._db_lock:
                    return self._store_tools[tool_name](arguments)
            except Exception as e:
                return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

        # Agent tools - invoke through MCP dispatcher
        agent_tools = {
            "discover_assets",
            "assess_interoperability",
            "assess_condition",
            "assess_transfer_authorization",
            "analyse_procurement",
            "waste_intelligence",
            "project_risk",
            "construction_memory",
        }

        if tool_name in agent_tools:
            try:
                return self._invoke_agent_via_dispatcher(tool_name, arguments)
            except Exception as e:
                return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

        return {"error_code": "UNKNOWN_TOOL", "message": f"Tool {tool_name} not found", "retryable": False}

    async def ainvoke(self, tool_name: str, arguments: dict) -> Any:
        """Async version for agent tools that need it."""
        agent_tools = {
            "discover_assets",
            "assess_interoperability",
            "assess_condition",
            "assess_transfer_authorization",
            "analyse_procurement",
            "waste_intelligence",
            "project_risk",
            "construction_memory",
        }

        if tool_name in agent_tools:
            return await self._ainvoke_agent_via_dispatcher(tool_name, arguments)

        # For non-agent tools, use sync version
        return self.invoke(tool_name, arguments)

    def _invoke_agent_via_dispatcher(self, agent_id: str, arguments: dict) -> dict:
        """Synchronous wrapper for agent invocation."""
        try:
            # Validate request structure
            request = AgentRequest.model_validate(arguments)
        except Exception as e:
            return {"error_code": "VALIDATION_ERROR", "message": f"Invalid AgentRequest: {e}", "retryable": False}

        try:
            asyncio.get_running_loop()
            loop_running = True
        except RuntimeError:
            loop_running = False

        if loop_running:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(asyncio.run, self._ainvoke_agent_via_dispatcher(agent_id, arguments)).result()

        return asyncio.run(self._ainvoke_agent_via_dispatcher(agent_id, arguments))

    async def _ainvoke_agent_via_dispatcher(self, agent_id: str, arguments: dict) -> dict:
        """Invoke a specialist agent through the MCP dispatcher."""
        # Validate request structure
        try:
            request = AgentRequest.model_validate(arguments)
        except Exception as e:
            return {"error_code": "VALIDATION_ERROR", "message": f"Invalid AgentRequest: {e}", "retryable": False}

        # Invoke through dispatcher with orchestrator caller role
        result = await self.dispatcher.invoke(
            agent_id,
            arguments,
            caller="orchestrator",
            request_id=arguments.get("correlation_id")
        )

        # Handle dispatcher error format
        if isinstance(result, dict) and result.get("isError"):
            error = result.get("error", {})
            return {
                "error_code": error.get("error_code", "TOOL_FAILURE"),
                "message": error.get("message", "Agent invocation failed"),
                "retryable": error.get("retryable", True),
            }

        # Validate result structure
        try:
            agent_result = AgentResult.model_validate(result)
            return agent_result.model_dump(mode="json", exclude_unset=True)
        except Exception as e:
            return {"error_code": "VALIDATION_ERROR", "message": f"Invalid AgentResult: {e}", "retryable": False}

    # --- Store-backed tool implementations (delegate to raw BuildCycleStore) ---

    def _validate_schema(self, args: dict) -> dict:
        schema_ref = args.get("schema_ref")
        instance = args.get("instance", {})
        run_invariants = args.get("run_invariants", True)
        check_store_refs = args.get("check_store_refs", True)

        return self.raw_store.validate_schema(
            schema_ref=schema_ref,
            instance=instance,
            run_invariants=run_invariants,
            check_store_refs=check_store_refs,
        )

    def _get_record(self, args: dict) -> dict:
        entity_type = args.get("entity_type")
        entity_id = args.get("entity_id")
        version = args.get("version")
        if not entity_type or not entity_id:
            return {"error_code": "VALIDATION_ERROR", "message": "entity_type and entity_id required", "retryable": False}
        try:
            return self.raw_store.get_record(entity_type, entity_id, version=version)
        except Exception as e:
            return {"error_code": "UNKNOWN_ENTITY", "message": str(e), "retryable": False}

    def _search_records(self, args: dict) -> dict:
        entity_type = args.get("entity_type")
        if not entity_type:
            return {"error_code": "VALIDATION_ERROR", "message": "entity_type required", "retryable": False}
        filters = args.get("filters") or {}
        limit = int(args.get("limit", 50))
        cursor = args.get("cursor")
        try:
            from backend.app.retrieval.service import SEARCH_RECORDS_ENTITY_TYPES
            if entity_type in SEARCH_RECORDS_ENTITY_TYPES:
                result = self.raw_store.search_records(entity_type, filters=filters, limit=limit, cursor=cursor)
                return {"records": result.get("records", []), "next_cursor": result.get("next_cursor"), "total_estimate": result.get("total_estimate", 0)}
            res = self.store.search_records(entity_type, filters=filters, limit=limit, cursor=cursor)
            return {"records": res.records, "next_cursor": res.next_cursor, "total_estimate": res.total_estimate or len(res.records)}
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _search_passages(self, args: dict) -> dict:
        document_ids = args.get("document_ids", [])
        query = args.get("query", "")
        limit = int(args.get("limit", 8))
        if not document_ids:
            return {"error_code": "VALIDATION_ERROR", "message": "document_ids required", "retryable": False}
        try:
            return self.raw_store.search_passages(document_ids, query, limit=limit)
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _read_document_region(self, args: dict) -> dict:
        document_id = args.get("document_id")
        location = args.get("location", {})
        document_version = args.get("document_version")
        if not document_id or not location:
            return {"error_code": "VALIDATION_ERROR", "message": "document_id and location required", "retryable": False}
        try:
            return {"evidence": self.raw_store.read_document_region(document_id, location, document_version=document_version)}
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _validate_evidence(self, args: dict) -> dict:
        claims = args.get("claims", [])
        if not claims:
            return {"error_code": "VALIDATION_ERROR", "message": "claims required", "retryable": False}
        try:
            return self.raw_store.validate_evidence(claims)
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _reconcile_inventory(self, args: dict) -> dict:
        try:
            return self.raw_store.reconcile_inventory(
                asset_record_ids=args.get("asset_record_ids"),
                filter=args.get("filter"),
                match_keys=args.get("match_keys"),
                stale_after_days=args.get("stale_after_days"),
                as_of=args.get("as_of"),
            )
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _propose_update(self, args: dict) -> dict:
        updates = args.get("updates", [])
        if not updates:
            return {"error_code": "VALIDATION_ERROR", "message": "updates required", "retryable": False}
        try:
            return self.raw_store.propose_update(updates, caller="orchestrator")
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _create_handoff(self, args: dict) -> dict:
        required = ["reason_code", "required_role", "blocking_gate", "question"]
        for field in required:
            if not args.get(field):
                return {"error_code": "VALIDATION_ERROR", "message": f"missing required field: {field}", "retryable": False}
        try:
            return self.raw_store.create_handoff(
                created_by="orchestrator",
                reason_code=args["reason_code"],
                required_role=args["required_role"],
                blocking_gate=args["blocking_gate"],
                question=args["question"],
                option_ids=args.get("option_ids"),
                equipment_ids=args.get("equipment_ids"),
                evidence_ids=args.get("evidence_ids"),
                requested_artifact=args.get("requested_artifact"),
                priority=args.get("priority"),
                due_by=args.get("due_by"),
                caller="orchestrator",
            )
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def __call__(self, tool_name: str, arguments: dict) -> Any:
        """Make the invoker callable for direct use by orchestrator."""
        return self.invoke(tool_name, arguments)

    def close(self):
        """Close database connections."""
        self.store.close()
        self.raw_store.close()


def create_dispatcher_invoker(
    db_path: str = ":memory:",
    model_call: callable = None,
) -> DispatcherToolInvoker:
    """Factory function to create a dispatcher-backed tool invoker."""
    return DispatcherToolInvoker(db_path, model_call)