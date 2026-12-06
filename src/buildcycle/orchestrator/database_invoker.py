"""Database-backed Tool Invoker using Dev 1 BuildCycleStore.

This replaces the stub ToolInvoker with a real implementation that persists
to the SQLite database via the Dev 1 canonical store facade.
"""
from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parents[3] / "backend"
if _BACKEND_DIR.exists() and str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from backend.app.store.services.store_service import BuildCycleStore
from buildcycle.deterministic import (
    compare_specifications_dict,
    compute_cost_schedule,
    score_confidence,
)
from buildcycle.models.agent import AgentRequest, AgentResult
from buildcycle.models.evidence import FinalRecommendation
from buildcycle.models.primitives import DataOrigin, Decision


class DatabaseToolInvoker:
    """Invokes tools using the Dev 1 BuildCycleStore (SQLite backend)."""

    def __init__(self, db_path: str = ":memory:"):
        self.store = BuildCycleStore(db_path)
        self._deterministic_tools = {
            "compare_specifications": compare_specifications_dict,
            "compute_cost_schedule": compute_cost_schedule,
            "score_confidence": score_confidence,
        }

    def invoke(self, tool_name: str, arguments: dict) -> Any:
        """Invoke a tool by name, routing to appropriate implementation."""
        # Deterministic tools (stateless, use in-memory implementations)
        if tool_name in self._deterministic_tools:
            try:
                return self._deterministic_tools[tool_name](arguments)
            except Exception as e:
                return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

        # Store-backed tools (require database)
        store_tools = {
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

        if tool_name in store_tools:
            try:
                return store_tools[tool_name](arguments)
            except Exception as e:
                return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

        # Agent tools (delegate to Dev 2 agent implementations via MCP dispatcher)
        agent_tools = {
            "discover_assets": self._invoke_agent,
            "assess_interoperability": self._invoke_agent,
            "assess_condition": self._invoke_agent,
            "assess_transfer_authorization": self._invoke_agent,
            "analyse_procurement": self._invoke_agent,
        }

        if tool_name in agent_tools:
            try:
                return agent_tools[tool_name](tool_name, arguments)
            except Exception as e:
                return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

        return {"error_code": "UNKNOWN_TOOL", "message": f"Tool {tool_name} not found", "retryable": False}

    # --- Store-backed tool implementations ---

    def _validate_schema(self, args: dict) -> dict:
        schema_ref = args.get("schema_ref")
        instance = args.get("instance", {})
        run_invariants = args.get("run_invariants", True)
        check_store_refs = args.get("check_store_refs", True)

        store = self.store if check_store_refs else None
        return self.store.validate_schema(
            schema_ref=schema_ref,
            instance=instance,
            run_invariants=run_invariants,
            check_store_refs=check_store_refs,
            store=store,
        )

    def _get_record(self, args: dict) -> dict:
        entity_type = args.get("entity_type")
        entity_id = args.get("entity_id")
        version = args.get("version")
        if not entity_type or not entity_id:
            return {"error_code": "VALIDATION_ERROR", "message": "entity_type and entity_id required", "retryable": False}
        try:
            return self.store.get_record(entity_type, entity_id, version=version)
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
            result = self.store.search_records(entity_type, filters=filters, limit=limit, cursor=cursor)
            return {"records": result.get("records", []), "next_cursor": result.get("next_cursor"), "total_estimate": result.get("total_estimate", 0)}
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _search_passages(self, args: dict) -> dict:
        document_ids = args.get("document_ids", [])
        query = args.get("query", "")
        limit = int(args.get("limit", 8))
        if not document_ids:
            return {"error_code": "VALIDATION_ERROR", "message": "document_ids required", "retryable": False}
        try:
            return self.store.search_passages(document_ids, query, limit=limit)
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _read_document_region(self, args: dict) -> dict:
        document_id = args.get("document_id")
        location = args.get("location", {})
        document_version = args.get("document_version")
        if not document_id or not location:
            return {"error_code": "VALIDATION_ERROR", "message": "document_id and location required", "retryable": False}
        try:
            return {"evidence": self.store.read_document_region(document_id, location, document_version=document_version)}
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _validate_evidence(self, args: dict) -> dict:
        claims = args.get("claims", [])
        if not claims:
            return {"error_code": "VALIDATION_ERROR", "message": "claims required", "retryable": False}
        try:
            return self.store.validate_evidence(claims)
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _reconcile_inventory(self, args: dict) -> dict:
        try:
            return self.store.reconcile_inventory(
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
            return self.store.propose_update(updates, caller="orchestrator")
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def _create_handoff(self, args: dict) -> dict:
        required = ["reason_code", "required_role", "blocking_gate", "question"]
        for field in required:
            if not args.get(field):
                return {"error_code": "VALIDATION_ERROR", "message": f"missing required field: {field}", "retryable": False}
        try:
            return self.store.create_handoff(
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

    # --- Agent tool implementations ---

    def _invoke_agent(self, agent_id: str, arguments: dict) -> dict:
        """Invoke a specialist agent.

        For now, returns a stub response. In production, this would:
        1. Validate the AgentRequest
        2. Dispatch to the Dev 2 agent implementation (via MCP or in-process)
        3. Return the AgentResult
        """
        # Validate request structure
        try:
            request = AgentRequest.model_validate(arguments)
        except Exception as e:
            return {"error_code": "VALIDATION_ERROR", "message": f"Invalid AgentRequest: {e}", "retryable": False}

        # TODO: Integrate with Dev 2 agent implementations
        # For now, return a structured stub that passes schema validation
        return AgentResult(
            task_id=request.task_id,
            agent_id=request.agent_id,
            status="PARTIAL",
            data_origin=request.data_origin,
            gate_findings=[],
            payload={},
            proposed_updates=[],
            handoff_suggestions=[],
            missing_information=[],
            confidence_inputs=[],
            errors=[],
            run_notes=f"Agent {agent_id} invoked via database invoker (stub)",
        ).model_dump(mode="json")

    def __call__(self, tool_name: str, arguments: dict) -> Any:
        """Make the invoker callable for direct use by orchestrator."""
        return self.invoke(tool_name, arguments)

    def close(self):
        """Close the database connection."""
        self.store.close()


def create_database_invoker(db_path: str = ":memory:") -> DatabaseToolInvoker:
    """Factory function to create a database-backed tool invoker."""
    return DatabaseToolInvoker(db_path)