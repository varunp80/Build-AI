"""Line-delimited JSON-RPC MCP server over stdio.

The server is a thin protocol binding over the same :class:`Dispatcher` used
in-process.  Tool names, input schemas and handlers are identical, so moving a
specialist to a remote host only changes the registry binding, never the agent.

Standalone (judge/demo) calls default to the ``test_harness`` caller role, which
is the role the shared allow-list matrix grants direct specialist access for
conformance testing.  A caller may override the role with
``params._meta.caller``.  Agents still cannot call agents, the orchestrator,
``propose_update`` or ``create_handoff`` because the dispatcher enforces the
allow-list regardless of what the model asks for.
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
from typing import Any

from buildcycle.contracts.models import AGENT_PAYLOAD_MODELS
from buildcycle.mcp_server.dispatcher import AGENT_IDS, Dispatcher
from buildcycle.mcp_server.registry import register_dev2_tools

logger = logging.getLogger("buildcycle.mcp")

PROTOCOL_VERSION = "2024-11-05"

RESOURCES: dict[str, dict[str, Any]] = {
    "buildcycle://schemas/agent-request": {
        "name": "AgentRequest",
        "description": "Canonical specialist request schema (AgentRequest).",
        "mimeType": "application/schema+json",
    },
    "buildcycle://schemas/agent-result": {
        "name": "AgentResult",
        "description": "Canonical specialist response envelope (AgentResult).",
        "mimeType": "application/schema+json",
    },
    "buildcycle://policy/project-defaults": {
        "name": "Project policy defaults",
        "description": "Default policy values injected as explicit ASSUMPTIONs when omitted.",
        "mimeType": "application/json",
    },
}


def _tool_schema(name: str) -> dict[str, Any]:
    """Return a permissive but valid JSON Schema for a tool.

    The canonical per-tool schemas live in the shared-contract document and are
    enforced by the deterministic handlers and payload models.  The MCP schema is
    intentionally shallow so it stays a stable discovery surface.
    """
    return {
        "type": "object",
        "additionalProperties": True,
        "description": f"Arguments for {name}. See docs/MCP_AND_TOOL_ACCESS.md.",
    }


def list_tools(dispatcher: Dispatcher) -> list[dict[str, Any]]:
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "inputSchema": tool.input_schema or _tool_schema(tool.name),
        }
        for tool in dispatcher.list_tools()
    ]


def _resource_payload(uri: str) -> dict[str, Any]:
    if uri == "buildcycle://policy/project-defaults":
        return {
            "physical_verification_max_age_days": 30,
            "inspection_validity_days": 180,
            "min_gate_confidence_band": "MEDIUM",
            "engineering_signoff_required_classes": [
                "MV_SWITCHGEAR",
                "LV_SWITCHGEAR",
                "TRANSFORMER",
                "UPS",
                "DIESEL_GENERATOR",
            ],
        }
    if uri == "buildcycle://schemas/agent-request":
        return {"$ref": "AgentRequest", "agent_ids": list(AGENT_IDS)}
    if uri == "buildcycle://schemas/agent-result":
        return {"$ref": "AgentResult", "payload_models": {k: v.__name__ for k, v in AGENT_PAYLOAD_MODELS.items()}}
    raise KeyError(uri)


async def handle_message(dispatcher: Dispatcher, message: dict[str, Any]) -> dict[str, Any] | None:
    """Handle one JSON-RPC message.  Returns None for notifications."""
    method = message.get("method")
    request_id = message.get("id")
    params = message.get("params") or {}

    if request_id is None and method and method.startswith("notifications/"):
        return None

    def ok(result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def err(code: int, text: str, data: Any = None) -> dict[str, Any]:
        error: dict[str, Any] = {"code": code, "message": text}
        if data is not None:
            error["data"] = data
        return {"jsonrpc": "2.0", "id": request_id, "error": error}

    try:
        if method == "initialize":
            return ok(
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}, "resources": {}},
                    "serverInfo": {"name": "buildcycle-dev2", "version": "0.1.0"},
                }
            )
        if method == "ping":
            return ok({})
        if method == "tools/list":
            return ok({"tools": list_tools(dispatcher)})
        if method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments") or {}
            meta = params.get("_meta") or {}
            caller = meta.get("caller") or "test_harness"
            result = await dispatcher.invoke(name, arguments, caller=caller, request_id=str(request_id))
            is_error = bool(isinstance(result, dict) and result.get("isError"))
            return ok({"content": [{"type": "text", "text": json.dumps(result, default=str)}], "isError": is_error})
        if method == "resources/list":
            return ok(
                {
                    "resources": [
                        {"uri": uri, "name": spec["name"], "description": spec["description"], "mimeType": spec["mimeType"]}
                        for uri, spec in RESOURCES.items()
                    ]
                }
            )
        if method == "resources/read":
            uri = params.get("uri")
            payload = _resource_payload(uri)
            return ok(
                {
                    "contents": [
                        {
                            "uri": uri,
                            "mimeType": RESOURCES[uri]["mimeType"],
                            "text": json.dumps(payload, indent=2, default=str),
                        }
                    ]
                }
            )
        return err(-32601, f"Method not found: {method}")
    except KeyError as exc:
        return err(-32602, f"Invalid params: {exc}")
    except Exception as exc:  # noqa: BLE001 - protocol boundary
        logger.exception("MCP handler failed")
        return err(-32603, f"Internal error: {exc}")


def run_stdio(dispatcher: Dispatcher | None = None) -> None:
    dispatcher = dispatcher or Dispatcher()
    if dispatcher.get("discover_assets") is None:
        register_dev2_tools(dispatcher)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
        else:
            response = asyncio.run(handle_message(dispatcher, message))
        if response is not None:
            sys.stdout.write(json.dumps(response, default=str) + "\n")
            sys.stdout.flush()


def main() -> None:
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    run_stdio()


if __name__ == "__main__":
    main()
