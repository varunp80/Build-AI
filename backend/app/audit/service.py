"""Audit logging, access boundary checks, and run/computation persistence."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import sqlite3
from typing import Any

from app.database.connection import transaction
from app.models.enums import ErrorCode
from app.store.errors import BuildCycleError
from app.store.ids import mint_id

AGENT_ONLY_OR_AGENT_TOOLS = frozenset({
    "discover_assets",
    "assess_interoperability",
    "assess_condition",
    "assess_transfer_authorization",
    "analyse_procurement",
    "orchestrate_equipment_decision",
})

ORCHESTRATOR_ONLY_TOOLS = frozenset({
    "propose_update",
    "create_handoff",
})


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_arguments(args: Any) -> str:
    encoded = json.dumps(args if args is not None else {}, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def enforce_caller_boundary(caller: str, tool: str) -> None:
    """Enforce Part 5 F3 & Part 7 H4 caller access boundaries at the storage/audit layer."""
    if caller.startswith("agent:"):
        if tool in AGENT_ONLY_OR_AGENT_TOOLS or tool in ORCHESTRATOR_ONLY_TOOLS:
            raise BuildCycleError(
                ErrorCode.VALIDATION_ERROR,
                f"Caller '{caller}' is forbidden from calling '{tool}'",
                retryable=False,
                tool=tool,
                field_errors=[{"path": "caller", "problem": "FORBIDDEN_CALLER_TOOL_COMBINATION", "received": caller}],
            )


def record_tool_call(
    conn: sqlite3.Connection,
    *,
    caller: str,
    tool: str,
    args: Any,
    status: str,
    duration_ms: int | None = None,
    orchestration_run_id: str | None = None,
    started_at: str | None = None,
) -> int:
    """Audit a tool invocation in `tool_calls`. Rejects forbidden agent-to-agent calls."""
    enforce_caller_boundary(caller, tool)
    args_hash = hash_arguments(args)
    ts = started_at or _utc_now_iso()
    with transaction(conn, immediate=True):
        cur = conn.execute(
            """
            INSERT INTO tool_calls (
              orchestration_run_id, caller, tool, args_hash, status, duration_ms, started_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (orchestration_run_id, caller, tool, args_hash, status, duration_ms, ts),
        )
        return int(cur.lastrowid)


def verify_no_agent_to_agent_calls(conn: sqlite3.Connection) -> bool:
    """Run the Part 7 H4 SQL invariant check: returns True iff zero forbidden rows exist."""
    row = conn.execute(
        """
        SELECT 1 FROM tool_calls
        WHERE caller LIKE 'agent:%'
          AND tool IN (
            'discover_assets',
            'assess_interoperability',
            'assess_condition',
            'assess_transfer_authorization',
            'analyse_procurement',
            'orchestrate_equipment_decision'
          )
        LIMIT 1
        """
    ).fetchone()
    return row is None


def save_agent_run(
    conn: sqlite3.Connection,
    *,
    task_id: str,
    correlation_id: str,
    agent_id: str,
    idempotency_key: str,
    args_hash: str,
    prompt_hash: str,
    model_id: str,
    request_obj: dict[str, Any],
    result_obj: dict[str, Any] | None,
    status: str,
    error_obj: dict[str, Any] | None = None,
    orchestration_run_id: str | None = None,
    started_at: str | None = None,
    finished_at: str | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> str:
    """Persist an append-only agent run with idempotency protection on (agent_id, idempotency_key)."""
    now = _utc_now_iso()
    with transaction(conn, immediate=True):
        existing = conn.execute(
            "SELECT run_id, args_hash FROM agent_runs WHERE agent_id = ? AND idempotency_key = ?",
            (agent_id, idempotency_key),
        ).fetchone()
        if existing is not None:
            if existing["args_hash"] != args_hash:
                raise BuildCycleError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Idempotency key '{idempotency_key}' reused with different arguments for {agent_id}",
                    retryable=False,
                    tool="audit.save_agent_run",
                    field_errors=[{"path": "idempotency_key", "problem": "IDEMPOTENCY_KEY_REUSED"}],
                )
            return existing["run_id"]

        run_id = mint_id(conn, "AgentRun", caller="agent_wrapper")
        conn.execute(
            """
            INSERT INTO agent_runs (
              run_id, orchestration_run_id, task_id, correlation_id, agent_id, idempotency_key,
              args_hash, prompt_hash, model_id, request_json, result_json, status, error_json,
              started_at, finished_at, input_tokens, output_tokens
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                orchestration_run_id,
                task_id,
                correlation_id,
                agent_id,
                idempotency_key,
                args_hash,
                prompt_hash,
                model_id,
                json.dumps(request_obj, sort_keys=True),
                json.dumps(result_obj, sort_keys=True) if result_obj is not None else None,
                status,
                json.dumps(error_obj, sort_keys=True) if error_obj is not None else None,
                started_at or now,
                finished_at or now,
                input_tokens,
                output_tokens,
            ),
        )
        return run_id


def get_agent_run_by_idempotency(
    conn: sqlite3.Connection,
    agent_id: str,
    idempotency_key: str,
) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM agent_runs WHERE agent_id = ? AND idempotency_key = ?",
        (agent_id, idempotency_key),
    ).fetchone()
    if row is None:
        return None
    out = dict(row)
    out["request"] = json.loads(out["request_json"])
    out["result"] = json.loads(out["result_json"]) if out["result_json"] else None
    out["error"] = json.loads(out["error_json"]) if out["error_json"] else None
    return out


def save_computation(
    conn: sqlite3.Connection,
    *,
    computation: dict[str, Any],
    mode: str,
) -> str:
    """Persist a CostScheduleResult into `computations`."""
    comp_id = computation.get("computation_id") or mint_id(conn, "CostScheduleResult", caller="orchestrator")
    payload = dict(computation)
    payload["computation_id"] = comp_id
    now = _utc_now_iso()
    with transaction(conn, immediate=True):
        conn.execute(
            """
            INSERT OR REPLACE INTO computations (computation_id, option_id, mode, body_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (comp_id, payload["option_id"], mode, json.dumps(payload, sort_keys=True), now),
        )
    return comp_id


def save_orchestration_run(
    conn: sqlite3.Connection,
    *,
    request_obj: dict[str, Any],
    kernel_version: str,
    policy_version: str,
    status: str,
    recommendation_obj: dict[str, Any] | None = None,
    orchestration_run_id: str | None = None,
    started_at: str | None = None,
    finished_at: str | None = None,
) -> str:
    now = _utc_now_iso()
    run_id = orchestration_run_id or mint_id(conn, "OrchestrationRun", caller="orchestrator")
    with transaction(conn, immediate=True):
        conn.execute(
            """
            INSERT OR REPLACE INTO orchestration_runs (
              orchestration_run_id, request_json, kernel_version, policy_version,
              status, recommendation_json, started_at, finished_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                json.dumps(request_obj, sort_keys=True),
                kernel_version,
                policy_version,
                status,
                json.dumps(recommendation_obj, sort_keys=True) if recommendation_obj is not None else None,
                started_at or now,
                finished_at,
            ),
        )
    return run_id
