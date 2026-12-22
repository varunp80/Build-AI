"""Unified BuildCycleStore facade providing stable public Python interfaces for Dev 2 & Dev 3."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import time
from typing import Any

from app.audit.service import (
    enforce_caller_boundary,
    get_agent_run_by_idempotency,
    record_tool_call,
    save_agent_run,
    save_computation,
    save_orchestration_run,
    verify_no_agent_to_agent_calls,
)
from app.database.migrations import init_db
from app.evidence.service import register_evidence, validate_evidence
from app.handoffs.service import create_handoff
from app.ingestion.ingestor import ingest_document, ingest_manifest
from app.models.enums import ErrorCode
from app.reconciliation.service import reconcile_inventory
from app.retrieval.service import (
    get_record,
    read_document_region,
    search_passages,
    search_records,
)
from app.schemas.validator import validate_schema
from app.store.errors import BuildCycleError
from app.store.ids import mint_id
from app.store.repositories.entity_repo import get_entity_row, save_entity
from app.updates.service import propose_update
from app.verification.verification import get_verification_event as _get_ve, record_verification


class BuildCycleStore:
    """Thread-safe SQLite-backed store facade for Developer 1 services."""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        *,
        auto_init: bool = True,
        conn: sqlite3.Connection | None = None,
    ) -> None:
        from app.database.connection import connection_lock

        self.db_path = str(db_path)
        if conn is not None:
            self.conn = conn
        elif auto_init:
            self.conn: sqlite3.Connection = init_db(self.db_path)
        else:
            from app.database.connection import open_database_connection
            self.conn = open_database_connection(self.db_path)
        self._db_lock = connection_lock(self.conn)

    def close(self) -> None:
        self.conn.close()

    def _audit(
        self,
        *,
        caller: str | None,
        tool: str,
        args: Any,
        fn: Any,
        orchestration_run_id: str | None = None,
    ) -> Any:
        if caller is None:
            with self._db_lock:
                return fn()
        enforce_caller_boundary(caller, tool)
        t0 = time.perf_counter()
        with self._db_lock:
            try:
                out = fn()
                dur_ms = int((time.perf_counter() - t0) * 1000)
                record_tool_call(
                    self.conn,
                    caller=caller,
                    tool=tool,
                    args=args,
                    status="OK",
                    duration_ms=dur_ms,
                    orchestration_run_id=orchestration_run_id,
                )
                return out
            except Exception:
                dur_ms = int((time.perf_counter() - t0) * 1000)
                record_tool_call(
                    self.conn,
                    caller=caller,
                    tool=tool,
                    args=args,
                    status="ERROR",
                    duration_ms=dur_ms,
                    orchestration_run_id=orchestration_run_id,
                )
                raise

    # --- Internal helpers for store-backed invariant checks ---
    def evidence_exists(self, evidence_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM evidence WHERE evidence_id = ?", (evidence_id,)
        ).fetchone()
        return row is not None

    def get_evidence(self, evidence_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT body_json FROM evidence WHERE evidence_id = ?", (evidence_id,)
        ).fetchone()
        return json.loads(row["body_json"]) if row is not None else None

    def get_verification_event(self, verification_event_id: str) -> dict[str, Any] | None:
        return _get_ve(self.conn, verification_event_id)

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM documents WHERE document_id = ?", (document_id,)
        ).fetchone()
        return dict(row) if row is not None else None

    def search_records_raw(self, entity_type: str, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT body_json FROM entities_current WHERE entity_type = ? ORDER BY entity_id ASC",
            (entity_type,),
        ).fetchall()
        results = [json.loads(r["body_json"]) for r in rows]
        if filters:
            results = [
                rec
                for rec in results
                if all(rec.get(k) == v for k, v in filters.items() if v is not None)
            ]
        return results

    # --- Public Developer 1 Services ---
    def mint_id(self, entity_type: str, *, caller: str = "data_steward", scope_tag: str | None = None) -> str:
        return mint_id(self.conn, entity_type, caller=caller, scope_tag=scope_tag)

    def validate_schema(
        self,
        schema_ref: str,
        instance: Any,
        *,
        run_invariants: bool = True,
        check_store_refs: bool = True,
        caller: str | None = None,
        orchestration_run_id: str | None = None,
    ) -> dict[str, Any]:
        return self._audit(
            caller=caller,
            tool="validate_schema",
            args={"schema_ref": schema_ref, "run_invariants": run_invariants},
            orchestration_run_id=orchestration_run_id,
            fn=lambda: validate_schema(
                schema_ref,
                instance,
                run_invariants=run_invariants,
                store=self if check_store_refs else None,
            ),
        )

    def save_entity(
        self,
        entity_type: str,
        body: dict[str, Any],
        *,
        caller: str = "data_steward",
        validate: bool = True,
    ) -> dict[str, Any]:
        return save_entity(self.conn, entity_type, body, caller=caller, validate=validate)

    def get_record(
        self,
        entity_type: str,
        entity_id: str,
        *,
        version: int | None = None,
        caller: str | None = None,
        orchestration_run_id: str | None = None,
    ) -> dict[str, Any]:
        return self._audit(
            caller=caller,
            tool="get_record",
            args={"entity_type": entity_type, "entity_id": entity_id, "version": version},
            orchestration_run_id=orchestration_run_id,
            fn=lambda: get_record(self.conn, entity_type=entity_type, entity_id=entity_id, version=version),
        )

    def search_records(
        self,
        entity_type: str,
        *,
        filters: dict[str, Any] | None = None,
        limit: int = 50,
        cursor: str | None = None,
        caller: str | None = None,
        orchestration_run_id: str | None = None,
    ) -> dict[str, Any]:
        return self._audit(
            caller=caller,
            tool="search_records",
            args={"entity_type": entity_type, "filters": filters, "limit": limit, "cursor": cursor},
            orchestration_run_id=orchestration_run_id,
            fn=lambda: search_records(
                self.conn,
                entity_type=entity_type,
                filters=filters,
                limit=limit,
                cursor=cursor,
            ),
        )

    def ingest_document(self, **kwargs: Any) -> dict[str, Any]:
        return ingest_document(self.conn, **kwargs)

    def ingest_manifest(self, manifest_path: str | Path, *, caller: str = "ingestion_pipeline") -> list[dict[str, Any]]:
        return ingest_manifest(self.conn, manifest_path, caller=caller)

    def register_evidence(self, **kwargs: Any) -> dict[str, Any]:
        return register_evidence(self.conn, **kwargs)

    def search_passages(
        self,
        document_ids: list[str],
        query: str,
        *,
        limit: int = 8,
        caller: str | None = None,
        orchestration_run_id: str | None = None,
    ) -> dict[str, Any]:
        return self._audit(
            caller=caller,
            tool="search_passages",
            args={"document_ids": document_ids, "query": query, "limit": limit},
            orchestration_run_id=orchestration_run_id,
            fn=lambda: search_passages(self.conn, document_ids=document_ids, query=query, limit=limit),
        )

    def read_document_region(
        self,
        document_id: str,
        location: dict[str, Any],
        *,
        document_version: str | None = None,
        caller: str | None = None,
        orchestration_run_id: str | None = None,
    ) -> dict[str, Any]:
        return self._audit(
            caller=caller,
            tool="read_document_region",
            args={"document_id": document_id, "location": location, "document_version": document_version},
            orchestration_run_id=orchestration_run_id,
            fn=lambda: read_document_region(
                self.conn,
                document_id=document_id,
                location=location,
                document_version=document_version,
            ),
        )

    def validate_evidence(
        self,
        claims: list[dict[str, Any]],
        *,
        caller: str | None = None,
        orchestration_run_id: str | None = None,
    ) -> dict[str, Any]:
        return self._audit(
            caller=caller,
            tool="validate_evidence",
            args={"claims": claims},
            orchestration_run_id=orchestration_run_id,
            fn=lambda: validate_evidence(self.conn, claims),
        )

    def reconcile_inventory(
        self,
        *,
        asset_record_ids: list[str] | None = None,
        filter: dict[str, Any] | None = None,
        match_keys: list[str] | None = None,
        stale_after_days: int | None = None,
        as_of: str | None = None,
        caller: str | None = None,
        orchestration_run_id: str | None = None,
    ) -> dict[str, Any]:
        return self._audit(
            caller=caller,
            tool="reconcile_inventory",
            args={
                "asset_record_ids": asset_record_ids,
                "filter": filter,
                "match_keys": match_keys,
                "stale_after_days": stale_after_days,
                "as_of": as_of,
            },
            orchestration_run_id=orchestration_run_id,
            fn=lambda: reconcile_inventory(
                self.conn,
                asset_record_ids=asset_record_ids,
                filter=filter,
                match_keys=match_keys,
                stale_after_days=stale_after_days,
                as_of=as_of,
            ),
        )

    def propose_update(
        self,
        updates: list[dict[str, Any]],
        *,
        caller: str = "orchestrator",
        orchestration_run_id: str | None = None,
    ) -> dict[str, Any]:
        return self._audit(
            caller=caller,
            tool="propose_update",
            args={"updates": updates},
            orchestration_run_id=orchestration_run_id,
            fn=lambda: propose_update(self.conn, updates, caller=caller),
        )

    def create_handoff(
        self,
        *,
        created_by: str = "orchestrator",
        reason_code: str,
        required_role: str,
        blocking_gate: str,
        question: str,
        option_ids: list[str] | None = None,
        equipment_ids: list[str] | None = None,
        evidence_ids: list[str] | None = None,
        requested_artifact: str | None = None,
        priority: str | None = None,
        due_by: str | None = None,
        caller: str = "orchestrator",
        orchestration_run_id: str | None = None,
    ) -> dict[str, Any]:
        return self._audit(
            caller=caller,
            tool="create_handoff",
            args={
                "created_by": created_by,
                "reason_code": reason_code,
                "required_role": required_role,
                "blocking_gate": blocking_gate,
                "equipment_ids": equipment_ids,
            },
            orchestration_run_id=orchestration_run_id,
            fn=lambda: create_handoff(
                self.conn,
                created_by=created_by,
                reason_code=reason_code,
                required_role=required_role,
                blocking_gate=blocking_gate,
                question=question,
                option_ids=option_ids,
                equipment_ids=equipment_ids,
                evidence_ids=evidence_ids,
                requested_artifact=requested_artifact,
                priority=priority,
                due_by=due_by,
                caller=caller,
            ),
        )

    def record_verification(self, **kwargs: Any) -> dict[str, Any]:
        return record_verification(self.conn, **kwargs)

    # --- Audit / Run Persistence Support for Dev 2 & Dev 3 ---
    def save_agent_run(self, **kwargs: Any) -> str:
        return save_agent_run(self.conn, **kwargs)

    def get_agent_run_by_idempotency(self, agent_id: str, idempotency_key: str) -> dict[str, Any] | None:
        return get_agent_run_by_idempotency(self.conn, agent_id, idempotency_key)

    def save_computation(self, computation: dict[str, Any], mode: str) -> str:
        return save_computation(self.conn, computation=computation, mode=mode)

    def save_orchestration_run(self, **kwargs: Any) -> str:
        return save_orchestration_run(self.conn, **kwargs)

    def verify_no_agent_to_agent_calls(self) -> bool:
        return verify_no_agent_to_agent_calls(self.conn)
