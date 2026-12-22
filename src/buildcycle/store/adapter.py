"""Store Adapter: Exposes Dev 2 InMemoryStore interface over Dev 1 BuildCycleStore.

This allows Dev 2 agents to work with the canonical SQLite-backed store
while maintaining the same interface they expect.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import threading
from datetime import date, datetime, timezone
from typing import Any

from pydantic import BaseModel

_BACKEND_DIR = Path(__file__).resolve().parents[3] / "backend"
if _BACKEND_DIR.exists() and str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from backend.app.database.migrations import init_db
from buildcycle.store.documents import (
    Document,
    build_evidence,
    canonical_location,
    evidence_id_for,
    utc_now_iso,
    resolve_document_tier,
    canonical_document_type,
)
from buildcycle.store.memory import (
    EvidenceUnresolvableError,
    StoreError,
    StoreSearchResult,
    StoreValidationError,
    UnknownEntityError,
    parse_date,
)


def _as_dict(record: Any) -> dict[str, Any]:
    if isinstance(record, BaseModel):
        return record.model_dump(mode="json")
    if not isinstance(record, dict):
        raise StoreValidationError(f"Record must be a dict or Pydantic model, got {type(record)!r}")
    return copy.deepcopy(record)


def _get_id(record: dict[str, Any], entity_type: str) -> str | None:
    candidates = {
        "Project": ["project_id"],
        "Equipment": ["equipment_id"],
        "EquipmentSpecification": ["specification_id"],
        "AssetRecord": ["asset_record_id"],
        "EquipmentAvailability": ["availability_id"],
        "EquipmentCondition": ["condition_id"],
        "InspectionRecord": ["inspection_record_id"],
        "OwnershipRecord": ["ownership_record_id"],
        "TransferAuthorization": ["authorization_id"],
        "ProjectRequirement": ["requirement_id"],
        "Supplier": ["supplier_id"],
        "SupplierQuotation": ["quotation_id"],
        "DeliverySchedule": ["delivery_schedule_id"],
        "Evidence": ["evidence_id"],
        "HandoffRequest": ["handoff_id"],
        "CostScheduleResult": ["computation_id"],
        "AgentResult": ["task_id"],
    }
    for key in candidates.get(entity_type, []):
        if record.get(key):
            return str(record[key])
    return None


class BuildCycleStoreAdapter:
    """
    Adapter that exposes the InMemoryStore interface (used by Dev 2 agents)
    over the Dev 1 BuildCycleStore (SQLite).
    """

    def __init__(self, db_path: str = ":memory:") -> None:
        from backend.app.database.connection import connection_lock
        self.db_path = str(db_path)
        self.conn: sqlite3.Connection = init_db(self.db_path)
        self._db_lock = connection_lock(self.conn)

        # In-memory caches for documents and evidence (Dev 2 interface)
        self.documents: dict[str, Document] = {}
        self._evidence: dict[str, dict[str, Any]] = {}
        self._evidence_key: dict[tuple[str, str, str], str] = {}
        self._versions: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.agent_runs: list[dict[str, Any]] = []
        self.handoffs: dict[str, dict[str, Any]] = {}
        self.computations: dict[str, dict[str, Any]] = {}

        # Sync documents from SQLite on init
        self._sync_documents_from_db()
        self._sync_evidence_from_db()
        self._sync_records_from_db()

    def _row_to_document(self, row: Any) -> Document:
        verifier_data = json.loads(row[11]) if row[11] else {}
        return Document(
            document_id=row[0],
            doc_type=row[1],
            content="",
            version=row[7],
            data_origin=row[4] if row[4] else "SYNTHETIC",
            issuer=row[5],
            issued_at=row[6],
            signed=bool(row[9]) if row[9] is not None else None,
            observed_in_person=bool(row[10]) if row[10] is not None else None,
            verifier=verifier_data.get("name") if isinstance(verifier_data, dict) else None,
            location_observed=verifier_data.get("location_observed") if isinstance(verifier_data, dict) else None,
            serial_observed=verifier_data.get("serial_observed") if isinstance(verifier_data, dict) else None,
            metadata={"uri": row[12]} if row[12] else {},
            stored_hash=row[8],
        )

    def _sync_documents_from_db(self) -> None:
        """Load documents from SQLite into in-memory cache."""
        rows = self._fetchall(
            "SELECT document_id, doc_type, tier, reliability, data_origin, issuer, issued_at, "
            "document_version, content_hash, signed, observed_in_person, verifier_json, uri, registered_at "
            "FROM documents"
        )
        for row in rows:
            doc = self._row_to_document(row)
            self.documents[doc.document_id] = doc

    def _sync_evidence_from_db(self) -> None:
        """Load evidence from SQLite into in-memory cache."""
        rows = self._fetchall(
            "SELECT evidence_id, body_json FROM evidence"
        )
        for row in rows:
            self._evidence[row[0]] = json.loads(row[1])
            # Rebuild _evidence_key for idempotency
            ev = self._evidence[row[0]]
            key = (ev["source_document_id"], str(ev["document_version"]), _location_key(ev["location"]))
            self._evidence_key[key] = ev["evidence_id"]

    def _sync_records_from_db(self) -> None:
        """Load records from SQLite into in-memory cache."""
        rows = self._fetchall(
            "SELECT entity_type, entity_id, body_json FROM entities_current"
        )
        for row in rows:
            record = json.loads(row[2])
            entity_type = row[0]
            entity_id = row[1]
            key = (entity_type, entity_id)
            self._versions.setdefault(key, []).append(copy.deepcopy(record))

    def close(self) -> None:
        from backend.app.database.connection import release_connection_lock
        release_connection_lock(self.conn)
        self.conn.close()

    def _execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        """Execute a SQL statement with a reentrant lock to serialize cross-thread access.

        The underlying SQLite connection is shared with ``DispatcherToolInvoker`` and may
        be used from multiple orchestrator threads (via ThreadPoolExecutor).  SQLite's
        ``check_same_thread=False`` only permits cross-thread use; it does not make the
        connection object itself thread-safe.  This lock serializes all access so that
        concurrent reads/writes from parallel agent runs cannot corrupt the connection
        state or interleave transactions.
        """
        with self._db_lock:
            return self.conn.execute(sql, params)

    def _fetchall(self, sql: str, params: tuple = ()) -> list[Any]:
        """Execute a SELECT and materialize all rows under `_db_lock`."""
        with self._db_lock:
            return self.conn.execute(sql, params).fetchall()

    def _fetchone(self, sql: str, params: tuple = ()) -> Any:
        """Execute a SELECT and materialize one row under `_db_lock`."""
        with self._db_lock:
            return self.conn.execute(sql, params).fetchone()

    # ------------------------------------------------------------------
    # Documents and evidence (Dev 2 interface)
    # ------------------------------------------------------------------
    def register_document(self, document: Document) -> Document:
        if not document.document_id.startswith("DOC-"):
            raise StoreValidationError("document_id must start with DOC-")
        if document.document_id in self.documents:
            existing = self.documents[document.document_id]
            if existing.version == document.version and existing.hash != document.hash:
                raise StoreValidationError(
                    f"Document {document.document_id} version {document.version} was registered with different content."
                )
            return existing
        self.documents[document.document_id] = document

        # Resolve tier and reliability
        tier, reliability, _assumptions = resolve_document_tier(
            document.doc_type,
            signed=document.signed,
            issued=document.issued,
            observed_in_person=document.observed_in_person,
            verifier=document.verifier,
            issued_at=document.issued_at,
            location_observed=document.location_observed,
            serial_observed=document.serial_observed,
        )

        # Persist to SQLite (Dev 1 schema: documents + document_versions + passages)
        verifier_json = json.dumps({
            "name": document.verifier,
            "location_observed": document.location_observed,
            "serial_observed": document.serial_observed,
        }) if document.verifier else None

        doc_type_canon = canonical_document_type(document.doc_type)
        data_origin_val = document.data_origin.value if hasattr(document.data_origin, "value") else str(document.data_origin)
        now = utc_now_iso()
        uri_val = document.metadata.get("uri") if document.metadata else None
        signed_int = None if document.signed is None else (1 if document.signed else 0)
        obs_int = None if document.observed_in_person is None else (1 if document.observed_in_person else 0)

        self._execute(
            "INSERT OR REPLACE INTO documents (document_id, doc_type, tier, reliability, data_origin, issuer, issued_at, "
            "document_version, content_hash, signed, observed_in_person, verifier_json, uri, registered_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                document.document_id,
                doc_type_canon,
                tier.value,
                reliability.value,
                data_origin_val,
                document.issuer,
                document.issued_at,
                document.version,
                document.hash,
                signed_int,
                obs_int,
                verifier_json,
                uri_val,
                now,
            ),
        )
        self._execute(
            "INSERT OR IGNORE INTO document_versions (document_id, document_version, doc_type, tier, reliability, "
            "data_origin, issuer, issued_at, content_hash, signed, observed_in_person, verifier_json, uri, registered_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                document.document_id,
                document.version,
                doc_type_canon,
                tier.value,
                reliability.value,
                data_origin_val,
                document.issuer,
                document.issued_at,
                document.hash,
                signed_int,
                obs_int,
                verifier_json,
                uri_val,
                now,
            ),
        )
        if document.content:
            from backend.app.store.hashing import canonicalize_location, compute_location_hash
            loc = canonicalize_location({"clause": "body", "char_start": 0, "char_end": len(document.content)})
            self._execute(
                "INSERT OR IGNORE INTO passages (document_id, document_version, location_json, location_hash, text) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    document.document_id,
                    document.version,
                    json.dumps(loc, sort_keys=True),
                    compute_location_hash(loc),
                    document.content,
                ),
            )
        with self._db_lock:
            self.conn.commit()
        return document

    def get_document(self, document_id: str) -> Document:
        with self._db_lock:
            row = self._execute(
                "SELECT document_id, doc_type, tier, reliability, data_origin, issuer, issued_at, "
                "document_version, content_hash, signed, observed_in_person, verifier_json, uri, registered_at "
                "FROM documents WHERE document_id = ?",
                (document_id,),
            ).fetchone()
            if row:
                cached = self.documents.get(document_id)
                if cached and cached.content and cached.version == row[7]:
                    return cached
                doc = self._row_to_document(row)
                self.documents[doc.document_id] = doc
                return doc
            if document_id in self.documents:
                return self.documents[document_id]
        raise UnknownEntityError(f"Unknown document_id: {document_id}")

    def register_evidence(
        self,
        document_id: str,
        location: dict[str, Any] | None = None,
        *,
        supports: list[dict[str, str]] | None = None,
        supersedes_evidence_id: str | None = None,
    ) -> dict[str, Any]:
        """Idempotently register an evidence location for a document version."""
        document = self.get_document(document_id)
        if not document.content:
            from backend.app.evidence.service import register_evidence as dev1_register_evidence
            try:
                with self._db_lock:
                    ev = dev1_register_evidence(
                        self.conn,
                        document_id=document_id,
                        location=location or {},
                        document_version=document.version,
                        supports=supports,
                        supersedes_evidence_id=supersedes_evidence_id,
                    )
                self._evidence[ev["evidence_id"]] = ev
                return copy.deepcopy(ev)
            except Exception:
                pass
        loc = canonical_location(location)
        evidence_id = evidence_id_for(document.document_id, document.version, loc)
        key = (document.document_id, document.version, _location_key(loc))
        if key in self._evidence_key:
            existing_id = self._evidence_key[key]
            existing = self._evidence[existing_id]
            if supports:
                merged = {(s.get("entity_id"), s.get("attribute")) for s in existing.get("supports", [])}
                for support in supports:
                    if (support.get("entity_id"), support.get("attribute")) not in merged:
                        existing["supports"].append(support)
            return copy.deepcopy(existing)

        evidence = build_evidence(
            document,
            loc,
            supports=supports,
            supersedes_evidence_id=supersedes_evidence_id,
        )
        self._evidence[evidence_id] = evidence
        self._evidence_key[key] = evidence_id

        with self._db_lock:
            self._execute(
                "INSERT OR REPLACE INTO evidence (evidence_id, document_id, document_version, location_hash, body_json, supersedes_evidence_id, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    evidence_id,
                    evidence["source_document_id"],
                    evidence["document_version"],
                    hashlib.sha256(json.dumps(evidence["location"], sort_keys=True).encode()).hexdigest()[:16],
                    json.dumps(evidence),
                    evidence.get("supersedes_evidence_id"),
                    utc_now_iso(),
                )
            )
            self.conn.commit()
        return copy.deepcopy(evidence)

    def get_evidence(self, evidence_id: str) -> dict[str, Any]:
        with self._db_lock:
            row = self._execute(
                "SELECT body_json FROM evidence WHERE evidence_id = ?", (evidence_id,)
            ).fetchone()
            if row:
                ev = json.loads(row[0])
                self._evidence[evidence_id] = ev
                return copy.deepcopy(ev)
            if evidence_id in self._evidence:
                return copy.deepcopy(self._evidence[evidence_id])
        raise EvidenceUnresolvableError(f"Unknown evidence_id: {evidence_id}")

    def all_evidence(self) -> list[dict[str, Any]]:
        with self._db_lock:
            self._sync_evidence_from_db()
            return [copy.deepcopy(e) for e in self._evidence.values()]

    def find_evidence(self, *, document_id: str | None = None, supports: tuple[str, str] | None = None) -> list[dict[str, Any]]:
        with self._db_lock:
            self._sync_evidence_from_db()
            out = []
            for evidence in self._evidence.values():
                if document_id and evidence["source_document_id"] != document_id:
                    continue
                if supports:
                    if not any(
                        s.get("entity_id") == supports[0] and s.get("attribute") == supports[1]
                        for s in evidence.get("supports", [])
                    ):
                        continue
                out.append(copy.deepcopy(evidence))
            return out

    def search_passages(self, document_ids: list[str], query: str, limit: int = 8) -> list[dict[str, Any]]:
        if not document_ids:
            raise StoreValidationError("document_ids must contain at least one id")
        if len(query or "") < 2:
            raise StoreValidationError("query must be at least 2 characters")
        docs = [self.get_document(doc_id) for doc_id in document_ids]
        if all(not d.content for d in docs):
            from backend.app.retrieval.service import search_passages as dev1_search_passages
            with self._db_lock:
                res = dev1_search_passages(self.conn, document_ids=document_ids, query=query, limit=limit)
            passages = res.get("passages", [])
            for ev in passages:
                self._evidence[ev["evidence_id"]] = ev
            return passages
        matches: list[tuple[int, str, dict[str, Any]]] = []
        for document in docs:
            document_id = document.document_id
            if not document.content:
                from backend.app.retrieval.service import search_passages as dev1_search_passages
                with self._db_lock:
                    res = dev1_search_passages(self.conn, document_ids=[document_id], query=query, limit=limit)
                for ev in res.get("passages", []):
                    self._evidence[ev["evidence_id"]] = ev
                    matches.append((0, document_id, ev))
                continue
            content = document.content or ""
            lowered = content.lower()
            needle = query.lower()
            start = 0
            found = 0
            while found < limit:
                idx = lowered.find(needle, start)
                if idx < 0:
                    break
                line_start = content.rfind("\n", 0, idx) + 1
                line_end = content.find("\n", idx)
                if line_end < 0:
                    line_end = len(content)
                location = {"char_start": line_start, "char_end": line_end}
                evidence = self.register_evidence(document_id, location)
                matches.append((idx, document_id, evidence))
                found += 1
                start = line_end + 1
        matches.sort(key=lambda item: (item[0], item[1]))
        return [m[2] for m in matches[:limit]]

    def read_document_region(self, document_id: str, location: dict[str, Any]) -> dict[str, Any]:
        doc = self.get_document(document_id)
        if not location:
            raise StoreValidationError("location is required")
        if not doc.content:
            from backend.app.retrieval.service import read_document_region as dev1_read_region
            with self._db_lock:
                ev = dev1_read_region(self.conn, document_id=document_id, location=location, document_version=doc.version)["evidence"]
            self._evidence[ev["evidence_id"]] = ev
            return ev
        return self.register_evidence(document_id, location)

    # ------------------------------------------------------------------
    # Records (Dev 2 interface) - delegate to BuildCycleStore services
    # ------------------------------------------------------------------
    def put_record(self, entity_type: str, entity_id: str, record: dict[str, Any] | BaseModel) -> dict[str, Any]:
        payload = _as_dict(record)
        key = (entity_type, entity_id)
        history = self._versions.setdefault(key, [])
        version = int(payload.get("record_version") or (len(history) + 1))
        if history and version <= int(history[-1].get("record_version", len(history))):
            version = int(history[-1].get("record_version", len(history))) + 1
        payload["record_version"] = version
        payload.setdefault("data_origin", "SYNTHETIC")
        payload.setdefault("created_at", utc_now_iso())
        payload.setdefault("updated_at", utc_now_iso())
        history.append(copy.deepcopy(payload))

        # Also persist to SQLite via BuildCycleStore services
        from backend.app.store.repositories.entity_repo import save_entity
        with self._db_lock:
            save_entity(self.conn, entity_type, payload, caller="adapter", validate=False)

        return copy.deepcopy(payload)

    def put_records(self, records: list[dict[str, Any]]) -> None:
        for record in records:
            entity_type = record.get("entity_type")
            if not entity_type:
                raise StoreValidationError("Seed records require an explicit entity_type")
            entity_id = record.get("entity_id") or _get_id(record, entity_type)
            if not entity_id:
                raise StoreValidationError(f"Seed record for {entity_type} has no id")
            payload = {k: v for k, v in record.items() if k not in {"entity_type", "entity_id"}}
            self.put_record(entity_type, str(entity_id), payload)

    def get_record(self, entity_type: str, entity_id: str, version: int | None = None) -> dict[str, Any]:
        from backend.app.retrieval.service import get_record as dev1_get_record
        from backend.app.store.errors import BuildCycleError
        try:
            with self._db_lock:
                result = dev1_get_record(self.conn, entity_type=entity_type, entity_id=entity_id, version=version)
            return result
        except BuildCycleError as exc:
            if exc.error_code.value == "UNKNOWN_ENTITY":
                raise UnknownEntityError(str(exc)) from exc
            raise StoreValidationError(str(exc)) from exc

    def record_exists(self, entity_type: str, entity_id: str) -> bool:
        row = self._fetchone(
            "SELECT 1 FROM entities_current WHERE entity_type = ? AND entity_id = ?",
            (entity_type, entity_id),
        )
        return row is not None

    def search_records(
        self,
        entity_type: str,
        filters: dict[str, Any] | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> StoreSearchResult:
        if limit < 1 or limit > 100:
            raise StoreValidationError("limit must be between 1 and 100")
        filters = filters or {}
        rows = self._fetchall(
            "SELECT body_json FROM entities_current WHERE entity_type = ? ORDER BY entity_id ASC",
            (entity_type,),
        )
        matches: list[dict[str, Any]] = []
        for row in rows:
            record = json.loads(row[0])
            if _matches_filters(record, filters):
                matches.append(record)

        def sort_key(record: dict[str, Any]) -> str:
            return str(_get_id(record, entity_type) or "")

        matches.sort(key=sort_key)
        offset = int(cursor or 0)
        page = matches[offset : offset + limit]
        next_cursor = str(offset + limit) if offset + limit < len(matches) else None
        return StoreSearchResult(records=page, next_cursor=next_cursor, total_estimate=len(matches))

    def find_by_field(self, entity_type: str, field: str, value: Any) -> list[dict[str, Any]]:
        rows = self._fetchall(
            "SELECT body_json FROM entities_current WHERE entity_type = ? ORDER BY entity_id ASC",
            (entity_type,),
        )
        out = []
        for row in rows:
            rec = json.loads(row[0])
            if rec.get(field) == value:
                out.append(rec)
        return out

    # ------------------------------------------------------------------
    # Append-only run log
    # ------------------------------------------------------------------
    def append_agent_run(self, record: dict[str, Any]) -> None:
        with self._db_lock:
            self.agent_runs.append(copy.deepcopy(record))
        # Translate Dev 2 wrapper parameters to Dev 1 save_agent_run parameters
        def _ts(val: Any) -> str:
            if isinstance(val, (int, float)):
                return datetime.fromtimestamp(val, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if isinstance(val, str) and val:
                return val
            return utc_now_iso()

        try:
            from backend.app.audit.service import save_agent_run
            result_obj = record.get("result_obj") if "result_obj" in record else record.get("result")
            error_obj = record.get("error_obj") if "error_obj" in record else record.get("error")
            with self._db_lock:
                save_agent_run(
                    self.conn,
                    task_id=record.get("task_id", ""),
                    correlation_id=record.get("correlation_id") or record.get("task_id", ""),
                    agent_id=record.get("agent_id", ""),
                    idempotency_key=record.get("idempotency_key", ""),
                    args_hash=record.get("request_hash", ""),
                    prompt_hash=record.get("prompt_hash") or "",
                    model_id=record.get("model_id", "deterministic"),
                    request_obj=record.get("request_obj", {"agent_id": record.get("agent_id", "")}),
                    result_obj=result_obj,
                    status=record.get("status", "PARTIAL"),
                    error_obj=error_obj,
                    orchestration_run_id=record.get("orchestration_run_id"),
                    started_at=_ts(record.get("started_at")),
                    finished_at=_ts(record.get("finished_at")),
                    input_tokens=record.get("input_tokens"),
                    output_tokens=record.get("output_tokens"),
                )
        except Exception:
            # If audit logging fails, don't break the agent run
            pass

    def get_agent_runs(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(r) for r in self.agent_runs]

    def append_handoff(self, handoff: dict[str, Any]) -> dict[str, Any]:
        handoff_id = handoff.get("handoff_id")
        if not handoff_id:
            raise StoreValidationError("handoff_id is required")
        self.handoffs[handoff_id] = copy.deepcopy(handoff)
        from backend.app.handoffs.service import create_handoff
        with self._db_lock:
            create_handoff(self.conn, **handoff)
        return copy.deepcopy(handoff)

    def save_computation(self, computation: dict[str, Any]) -> None:
        computation_id = computation.get("computation_id")
        if not computation_id:
            raise StoreValidationError("computation_id is required")
        self.computations[str(computation_id)] = copy.deepcopy(computation)
        from backend.app.audit.service import save_computation
        with self._db_lock:
            save_computation(self.conn, computation=computation, mode="DETERMINISTIC")


def _location_key(location: dict[str, Any]) -> str:
    return json.dumps(canonical_location(location), sort_keys=True, separators=(",", ":"))


def _matches_filters(record: dict[str, Any], filters: dict[str, Any]) -> bool:
    for key, expected in filters.items():
        if expected is None:
            continue
        if key == "excluded_project_ids":
            excluded = set(expected or [])
            actual = record.get("recorded_project_id") or record.get("project_id")
            if actual in excluded:
                return False
            continue
        if key == "project_id":
            if record.get("project_id") != expected and record.get("recorded_project_id") != expected:
                return False
            continue
        if key == "recorded_project_id":
            if record.get("recorded_project_id") != expected:
                return False
            continue
        actual = record.get(key)
        if actual is None and isinstance(record.get("raw_fields"), dict):
            actual = record["raw_fields"].get(key)
        if actual != expected:
            return False
    return True


def _verification_summary(record: dict[str, Any]) -> dict[str, Any]:
    verified: list[str] = []
    conflicting: list[str] = []

    def walk(prefix: str, value: Any) -> None:
        if isinstance(value, dict):
            status = value.get("verification_status")
            if status == "VERIFIED":
                verified.append(prefix)
            elif status == "CONFLICTING":
                conflicting.append(prefix)
            for key, child in value.items():
                walk(f"{prefix}.{key}" if prefix else key, child)
        elif isinstance(value, list):
            for idx, child in enumerate(value):
                walk(f"{prefix}[{idx}]", child)

    walk("", record)
    return {"verified_fields": verified, "conflicting_fields": conflicting}