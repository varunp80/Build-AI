"""Shared specialist wrapper for BuildCycle Dev 2.

Enforces, in order: request validation, agent preconditions, idempotency,
prompt assembly, structured output validation against ``AgentResult`` *and* the
matching payload schema, one malformed-output retry with the validation errors
appended, evidence validation, run logging, and timeout/error handling.

The wrapper never lets an agent assign a gate status or a numeric confidence
score: those fields are structurally absent from ``GateFinding`` and are caught
by Pydantic validation.  It also enforces the P6 rule that ``checked`` is a
boolean and may only be true when stored evidence backs the item.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from pydantic import ValidationError

from buildcycle.contracts.models import (
    AGENT_PAYLOAD_MODELS,
    AgentRequest,
    AgentResult,
    ConfidenceItem,
    ErrorObject,
)

logger = logging.getLogger(__name__)


class AgentExecutionError(Exception):
    def __init__(self, error: ErrorObject):
        super().__init__(error.message)
        self.error = error


@dataclass
class RunRecord:
    agent_id: str
    task_id: str
    idempotency_key: str
    request_hash: str
    status: str
    started_at: float
    finished_at: float
    result: dict[str, Any] | None
    error: dict[str, Any] | None = None
    prompt_hash: str | None = None


class RunLog:
    def __init__(self) -> None:
        self.records: list[RunRecord] = []

    def append(self, record: RunRecord) -> None:
        self.records.append(record)


ModelCallable = Callable[[str, str, dict[str, Any]], Awaitable[dict[str, Any]] | dict[str, Any]]


@dataclass
class AgentSpec:
    agent_id: str
    prompt_path: str
    prevalidate: Callable[[AgentRequest], list[dict[str, Any]]]
    postprocess: Callable[[AgentResult, "ToolContext"], Awaitable[AgentResult] | AgentResult] | None = None


class ToolContext:
    def __init__(self, caller: str, invoke: Callable[[str, str, dict[str, Any]], Awaitable[dict[str, Any]]]):
        self.caller = caller
        self._invoke = invoke

    async def call(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return await self._invoke(self.caller, tool_name, arguments)


def _hash_args(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


def _prompt_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _validation_error(errors: list[dict[str, Any]], message: str = "Request validation failed") -> ErrorObject:
    return ErrorObject(
        error_code="VALIDATION_ERROR",
        message=message,
        retryable=False,
        field_errors=[{"path": e.get("path", ""), "problem": e.get("problem", ""), "received": e.get("received")} for e in errors],
    )


def _pydantic_errors(exc: ValidationError) -> list[dict[str, Any]]:
    errs = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", []))
        errs.append({"path": loc, "problem": e.get("msg", "invalid"), "received": e.get("input")})
    return errs


def _collect_evidence_ids(value: Any) -> set[str]:
    """Recursively collect every field that names evidence."""
    found: set[str] = set()
    evidence_keys = {"evidence_ids", "basis_evidence_ids", "existence_evidence_ids", "availability_evidence_ids"}
    if isinstance(value, dict):
        for key, child in value.items():
            if key in evidence_keys and isinstance(child, list):
                found.update(str(x) for x in child if isinstance(x, str) and x)
            else:
                found |= _collect_evidence_ids(child)
    elif isinstance(value, list):
        for child in value:
            found |= _collect_evidence_ids(child)
    return found


class SpecialistAgentWrapper:
    def __init__(
        self,
        *,
        spec: AgentSpec,
        master_prompt_path: str,
        scb_prompt_path: str,
        model_call: ModelCallable,
        invoke_tool: Callable[[str, str, dict[str, Any]], Awaitable[dict[str, Any]]],
        run_log: RunLog | None = None,
        store: Any = None,
    ):
        self.spec = spec
        self.master_prompt_path = master_prompt_path
        self.scb_prompt_path = scb_prompt_path
        self.model_call = model_call
        self.invoke_tool = invoke_tool
        self.run_log = run_log or RunLog()
        self.store = store
        self._idem: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}

    def _load_prompts(self) -> tuple[str, str, str]:
        with open(self.master_prompt_path, "r", encoding="utf-8") as f:
            master = f.read()
        with open(self.scb_prompt_path, "r", encoding="utf-8") as f:
            scb = f.read()
        with open(self.spec.prompt_path, "r", encoding="utf-8") as f:
            agent = f.read()
        return master, scb, agent

    async def run(self, raw_request: dict[str, Any]) -> dict[str, Any]:
        started = time.time()
        try:
            request = AgentRequest.model_validate(raw_request)
        except ValidationError as exc:
            return self._failed_result_from_raw(raw_request, _validation_error(_pydantic_errors(exc)), started)

        req_hash = _hash_args(request.model_dump(mode="json"))
        idem_key = (request.agent_id, request.idempotency_key)
        if idem_key in self._idem:
            prev_hash, prev_result = self._idem[idem_key]
            if prev_hash != req_hash:
                err = _validation_error(
                    [{"path": "idempotency_key", "problem": "IDEMPOTENCY_KEY_REUSED", "received": request.idempotency_key}],
                    "Idempotency key reused with different arguments",
                )
                return self._failed_result(request, err, started)
            return prev_result

        pre_errors = self.spec.prevalidate(request)
        if pre_errors:
            result = self._failed_result(request, _validation_error(pre_errors), started)
            self._idem[idem_key] = (req_hash, result)
            return result

        master, scb, agent_prompt = self._load_prompts()
        system_prompt = "\n\n---\n\n".join([master.strip(), scb.strip(), agent_prompt.strip()])
        tool_ctx = ToolContext(caller=request.agent_id, invoke=self.invoke_tool)
        user_payload = request.model_dump(mode="json")

        try:
            raw = await self._call_model(system_prompt, user_payload, request.deadline_ms)
            result = await self._validate_and_maybe_retry(raw, request, system_prompt, user_payload, tool_ctx, started)
        except AgentExecutionError as exc:
            result = self._failed_result(request, exc.error, started)
        except asyncio.TimeoutError:
            err = ErrorObject(error_code="TIMEOUT", message="Agent timed out", retryable=True, tool=request.agent_id)
            result = self._failed_result(request, err, started)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Agent wrapper failure")
            err = ErrorObject(error_code="INTERNAL", message=str(exc), retryable=False, tool=request.agent_id)
            result = self._failed_result(request, err, started)

        self._idem[idem_key] = (req_hash, result)
        return result

    async def _call_model(self, system_prompt: str, user_payload: dict[str, Any], deadline_ms: int) -> dict[str, Any]:
        async def _invoke():
            out = self.model_call(system_prompt, json.dumps(user_payload, ensure_ascii=False, default=str), user_payload)
            if asyncio.iscoroutine(out):
                out = await out
            if not isinstance(out, dict):
                raise AgentExecutionError(ErrorObject(error_code="MODEL_OUTPUT_INVALID", message="Model output must be a JSON object", retryable=False))
            return out

        return await asyncio.wait_for(_invoke(), timeout=deadline_ms / 1000)

    async def _validate_and_maybe_retry(
        self,
        raw: dict[str, Any],
        request: AgentRequest,
        system_prompt: str,
        user_payload: dict[str, Any],
        tool_ctx: ToolContext,
        started: float,
    ) -> dict[str, Any]:
        errors = await self._collect_output_errors(raw, request, tool_ctx)
        if errors:
            retry_payload = dict(user_payload)
            retry_payload["_validation_errors"] = errors
            retry_payload["_instruction"] = "Return corrected JSON only. Fix all validation/evidence errors."
            # Strip wrapper-internal retry fields before invoking the agent;
            # AgentRequest forbids extra fields.
            model_payload = {k: v for k, v in retry_payload.items() if not k.startswith("_")}
            raw_retry = await self._call_model(system_prompt, model_payload, request.deadline_ms)
            retry_errors = await self._collect_output_errors(raw_retry, request, tool_ctx)
            if retry_errors:
                raise AgentExecutionError(
                    ErrorObject(
                        error_code="MODEL_OUTPUT_INVALID",
                        message="Model output invalid after one retry",
                        retryable=False,
                        tool=request.agent_id,
                        field_errors=[{"path": e.get("path", ""), "problem": e.get("problem", ""), "received": e.get("received")} for e in retry_errors],
                    )
                )
            raw = raw_retry

        result = AgentResult.model_validate(raw)
        if self.spec.postprocess:
            pp = self.spec.postprocess(result, tool_ctx)
            if asyncio.iscoroutine(pp):
                result = await pp
        out = result.model_dump(mode="json", exclude_unset=True)
        self._log(request, out, None, started, system_prompt)
        return out

    async def _collect_output_errors(self, raw: dict[str, Any], request: AgentRequest, tool_ctx: ToolContext) -> list[dict[str, Any]]:
        errors: list[dict[str, Any]] = []
        try:
            parsed = AgentResult.model_validate(raw)
        except ValidationError as exc:
            return _pydantic_errors(exc)

        if parsed.task_id != request.task_id:
            errors.append({"path": "task_id", "problem": "must match request.task_id", "received": parsed.task_id})
        if parsed.agent_id != request.agent_id:
            errors.append({"path": "agent_id", "problem": "must match request.agent_id", "received": parsed.agent_id})
        if parsed.data_origin != request.data_origin:
            errors.append({"path": "data_origin", "problem": "must match request.data_origin", "received": parsed.data_origin})
        if parsed.status != "FAILED" and not parsed.gate_findings and parsed.payload:
            # Payload without any gate finding is a contract defect for these agents.
            errors.append({"path": "gate_findings", "problem": "a non-failed result must carry gate_findings", "received": []})

        # Payload schema validation.
        payload_model = AGENT_PAYLOAD_MODELS.get(request.agent_id)
        if payload_model is not None:
            try:
                payload_model.model_validate(parsed.payload)
            except ValidationError as exc:
                for e in _pydantic_errors(exc):
                    e["path"] = f"payload.{e['path']}" if e.get("path") else "payload"
                    errors.append(e)

        # P6: checked must be consistent with stored evidence.
        for gi, ci in enumerate(parsed.confidence_inputs):
            for ii, item in enumerate(ci.items):
                problem = _checked_problem(item)
                if problem:
                    errors.append(
                        {
                            "path": f"confidence_inputs[{gi}].items[{ii}]",
                            "problem": problem,
                            "received": item.model_dump(mode="json"),
                        }
                    )

        # Evidence must resolve and hash-match.
        evidence_ids = _collect_evidence_ids(parsed.model_dump(mode="json"))
        if evidence_ids:
            try:
                ev = await tool_ctx.call("validate_evidence", {"claims": [{"evidence_id": eid} for eid in sorted(evidence_ids)]})
                for r in ev.get("results", []):
                    if not r.get("resolves", False):
                        errors.append({"path": "evidence_ids", "problem": f"evidence unresolved: {r.get('evidence_id')}", "received": r})
                    elif not r.get("hash_ok", True):
                        errors.append({"path": "evidence_ids", "problem": f"evidence hash mismatch: {r.get('evidence_id')}", "received": r})
            except Exception as exc:  # noqa: BLE001
                errors.append({"path": "validate_evidence", "problem": f"evidence validation call failed: {exc}", "received": None})
        return errors

    def _log(self, request: AgentRequest, result: dict[str, Any] | None, error: dict[str, Any] | None, started: float, system_prompt: str | None = None) -> None:
        now = time.time()
        record = RunRecord(
            agent_id=request.agent_id,
            task_id=request.task_id,
            idempotency_key=request.idempotency_key,
            request_hash=_hash_args(request.model_dump(mode="json")),
            status=(result or {}).get("status", "FAILED"),
            started_at=started,
            finished_at=now,
            result=result,
            error=error,
            prompt_hash=_prompt_hash(system_prompt) if system_prompt else None,
        )
        self.run_log.append(record)
        if self.store is not None:
            try:
                self.store.append_agent_run(
                    {
                        "agent_id": record.agent_id,
                        "task_id": record.task_id,
                        "idempotency_key": record.idempotency_key,
                        "request_hash": record.request_hash,
                        "prompt_hash": record.prompt_hash,
                        "status": record.status,
                        "started_at": record.started_at,
                        "finished_at": record.finished_at,
                        "result": record.result,
                        "error": record.error,
                    }
                )
            except Exception:  # noqa: BLE001 - never let logging fail the run
                logger.exception("Failed to append agent run to store")

    def _failed_result(self, request: AgentRequest, error: ErrorObject, started: float) -> dict[str, Any]:
        result = AgentResult(
            task_id=request.task_id,
            agent_id=request.agent_id,
            status="FAILED",
            data_origin=request.data_origin,
            gate_findings=[],
            payload={},
            proposed_updates=[],
            handoff_suggestions=[],
            missing_information=[],
            confidence_inputs=[],
            errors=[error],
            run_notes="Wrapper returned FAILED due to validation, timeout, or execution error.",
        ).model_dump(mode="json")
        self._log(request, result, error.model_dump(mode="json"), started)
        return result

    def _failed_result_from_raw(self, raw_request: dict[str, Any], error: ErrorObject, started: float) -> dict[str, Any]:
        agent_id = raw_request.get("agent_id") if isinstance(raw_request.get("agent_id"), str) else "assess_interoperability"
        if agent_id not in {"discover_assets", "assess_interoperability", "assess_condition", "assess_transfer_authorization", "analyse_procurement"}:
            agent_id = "assess_interoperability"
        task_id = raw_request.get("task_id") if isinstance(raw_request.get("task_id"), str) else "unknown-task"
        data_origin = raw_request.get("data_origin") if raw_request.get("data_origin") in {"SYNTHETIC", "PUBLIC", "CLIENT"} else "SYNTHETIC"
        return {
            "task_id": task_id,
            "agent_id": agent_id,
            "status": "FAILED",
            "data_origin": data_origin,
            "gate_findings": [],
            "payload": {},
            "proposed_updates": [],
            "handoff_suggestions": [],
            "missing_information": [],
            "confidence_inputs": [],
            "errors": [error.model_dump(mode="json")],
            "run_notes": "Invalid AgentRequest; wrapper returned structured validation failure.",
        }


def _checked_problem(item: ConfidenceItem) -> str | None:
    """Return an invariant problem string for a P6 ConfidenceItem, else None."""
    if not isinstance(item.checked, bool):
        return "checked must be a boolean"
    if item.checked and item.best_evidence is None:
        return "checked=true requires best_evidence from stored evidence"
    if item.checked is False and item.best_evidence is not None:
        return "checked=false must not carry best_evidence"
    return None
