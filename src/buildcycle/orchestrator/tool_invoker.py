"""Tool Invoker - interface for invoking deterministic tools and agents."""
from __future__ import annotations

from typing import Any

from buildcycle.deterministic import (
    compare_specifications_dict,
    compute_cost_schedule,
    score_confidence,
)


class ToolInvoker:
    """Invokes tools - in-process for MVP, can be swapped for MCP client."""

    def __init__(self):
        self.tools = {
            "compare_specifications": compare_specifications_dict,
            "compute_cost_schedule": compute_cost_schedule,
            "score_confidence": score_confidence,
            "validate_schema": self._validate_schema,
            "get_record": self._get_record,
            "search_records": self._search_records,
            "search_passages": self._search_passages,
            "read_document_region": self._read_document_region,
            "validate_evidence": self._validate_evidence,
            "reconcile_inventory": self._reconcile_inventory,
            "propose_update": self._propose_update,
            "create_handoff": self._create_handoff,
            # Agent tools (stubs for now)
            "discover_assets": self._stub_agent,
            "assess_interoperability": self._stub_agent,
            "assess_condition": self._stub_agent,
            "assess_transfer_authorization": self._stub_agent,
            "analyse_procurement": self._stub_agent,
        }

    def invoke(self, tool_name: str, arguments: dict) -> Any:
        """Invoke a tool by name."""
        if tool_name not in self.tools:
            return {"error_code": "UNKNOWN_TOOL", "message": f"Tool {tool_name} not found", "retryable": False}

        try:
            return self.tools[tool_name](arguments)
        except Exception as e:
            return {"error_code": "TOOL_FAILURE", "message": str(e), "retryable": True}

    def __call__(self, tool_name: str, arguments: dict) -> Any:
        """Make the invoker callable for direct use by orchestrator."""
        return self.invoke(tool_name, arguments)

    # Deterministic tool implementations (stubs - would connect to store)
    def _validate_schema(self, args: dict) -> dict:
        # Would validate against JSON schema
        return {"valid": True, "errors": [], "invariant_violations": []}

    def _get_record(self, args: dict) -> dict:
        # Would query database
        return {"error_code": "UNKNOWN_ENTITY", "message": "Not implemented", "retryable": False}

    def _search_records(self, args: dict) -> dict:
        return {"records": [], "next_cursor": None, "total_estimate": 0}

    def _search_passages(self, args: dict) -> dict:
        return {"passages": []}

    def _read_document_region(self, args: dict) -> dict:
        return {"evidence": None}

    def _validate_evidence(self, args: dict) -> dict:
        return {"results": []}

    def _reconcile_inventory(self, args: dict) -> dict:
        return {"clusters": [], "incomplete_records": [], "stale_records": [], "unmapped_record_ids": []}

    def _propose_update(self, args: dict) -> dict:
        return {"results": []}

    def _create_handoff(self, args: dict) -> dict:
        return {"handoff_id": "HO-STUB", "status": "OPEN", "deduplicated_of": None}

    def _stub_agent(self, args: dict) -> dict:
        """Stub agent response for testing."""
        return {
            "task_id": args.get("task_id", ""),
            "agent_id": args.get("agent_id", ""),
            "status": "COMPLETE",
            "data_origin": "SYNTHETIC",
            "gate_findings": [],
            "payload": {},
            "proposed_updates": [],
            "handoff_suggestions": [],
            "missing_information": [],
            "confidence_inputs": [],
            "errors": [],
            "run_notes": "Stub response"
        }


def create_invoker() -> ToolInvoker:
    return ToolInvoker()
