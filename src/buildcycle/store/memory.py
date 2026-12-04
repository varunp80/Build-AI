"""Reference store used by the Developer 2 execution layer and tests.

Developer 1 owns the production store.  This class is a deterministic,
in-memory implementation of the *published* store/retrieval interface so the
Dev 2 agents, dispatcher and MCP conformance harness can run before the Dev 1
package is available.  It enforces the evidence rules the agents rely on:

* evidence tier/reliability/data_origin come from registered document metadata;
* evidence registration is idempotent on ``(document version, location)``;
* an agent supplies a location, never passage text;
* ``agent_runs`` is append-only and stores the exact returned result.

Replace this class with Dev 1's store by keeping the same method signatures.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from buildcycle.store.documents import (
    Document,
    build_evidence,
    canonical_location,
    evidence_id_for,
    utc_now_iso,
)


class StoreError(Exception):
    """Base class for structured store errors."""

    error_code = "INTERNAL"


class UnknownEntityError(StoreError):
    error_code = "UNKNOWN_ENTITY"


class StoreValidationError(StoreError):
    error_code = "VALIDATION_ERROR"


class EvidenceUnresolvableError(StoreError):
    error_code = "EVIDENCE_UNRESOLVABLE"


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


@dataclass
class StoreSearchResult:
    records: list[dict[str, Any]]
    next_cursor: str | None = None
    total_estimate: int | None = None


class InMemoryStore:
    def __init__(self) -> None:
        self.documents: dict[str, Document] = {}
        self._evidence: dict[str, dict[str, Any]] = {}
        self._evidence_key: dict[tuple[str, str, str], str] = {}
        self._versions: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.agent_runs: list[dict[str, Any]] = []
        self.handoffs: dict[str, dict[str, Any]] = {}
        self.computations: dict[str, dict[str, Any]] = {}

    # ------------------------------------------------------------------
    # Documents and evidence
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
        return document

    def get_document(self, document_id: str) -> Document:
        try:
            return self.documents[document_id]
        except KeyError as exc:
            raise UnknownEntityError(f"Unknown document_id: {document_id}") from exc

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
        loc = canonical_location(location)
        evidence_id = evidence_id_for(document.document_id, document.version, loc)
        key = (document.document_id, document.version, _location_key(loc))
        if key in self._evidence_key:
            existing = self._evidence[key]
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
        return copy.deepcopy(evidence)

    def get_evidence(self, evidence_id: str) -> dict[str, Any]:
        try:
            return copy.deepcopy(self._evidence[evidence_id])
        except KeyError as exc:
            raise EvidenceUnresolvableError(f"Unknown evidence_id: {evidence_id}") from exc

    def all_evidence(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(e) for e in self._evidence.values()]

    def find_evidence(self, *, document_id: str | None = None, supports: tuple[str, str] | None = None) -> list[dict[str, Any]]:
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
        matches: list[tuple[int, str, dict[str, Any]]] = []
        for document_id in document_ids:
            document = self.get_document(document_id)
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
        self.get_document(document_id)
        if not location:
            raise StoreValidationError("location is required")
        return self.register_evidence(document_id, location)

    # ------------------------------------------------------------------
    # Records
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
        key = (entity_type, entity_id)
        history = self._versions.get(key)
        if not history:
            raise UnknownEntityError(f"Unknown {entity_type}: {entity_id}")
        if version is None:
            record = copy.deepcopy(history[-1])
        else:
            matching = [r for r in history if int(r.get("record_version", 1)) == version]
            if not matching:
                raise UnknownEntityError(f"Unknown {entity_type} version {version}: {entity_id}")
            record = copy.deepcopy(matching[-1])
        return {
            "record_version": int(record.get("record_version", len(history))),
            "record": record,
            "verification_summary": _verification_summary(record),
        }

    def record_exists(self, entity_type: str, entity_id: str) -> bool:
        return (entity_type, entity_id) in self._versions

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
        matches: list[dict[str, Any]] = []
        for (etype, _eid), history in self._versions.items():
            if etype != entity_type or not history:
                continue
            record = history[-1]
            if _matches_filters(record, filters):
                matches.append(copy.deepcopy(record))

        def sort_key(record: dict[str, Any]) -> str:
            return str(_get_id(record, entity_type) or "")

        matches.sort(key=sort_key)
        offset = int(cursor or 0)
        page = matches[offset : offset + limit]
        next_cursor = str(offset + limit) if offset + limit < len(matches) else None
        return StoreSearchResult(records=page, next_cursor=next_cursor, total_estimate=len(matches))

    def find_by_field(self, entity_type: str, field: str, value: Any) -> list[dict[str, Any]]:
        out = []
        for (etype, _eid), history in self._versions.items():
            if etype == entity_type and history and history[-1].get(field) == value:
                out.append(copy.deepcopy(history[-1]))
        return out

    # ------------------------------------------------------------------
    # Append-only run log
    # ------------------------------------------------------------------
    def append_agent_run(self, record: dict[str, Any]) -> None:
        self.agent_runs.append(copy.deepcopy(record))

    def get_agent_runs(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(r) for r in self.agent_runs]

    def append_handoff(self, handoff: dict[str, Any]) -> dict[str, Any]:
        handoff_id = handoff.get("handoff_id")
        if not handoff_id:
            raise StoreValidationError("handoff_id is required")
        self.handoffs[handoff_id] = copy.deepcopy(handoff)
        return copy.deepcopy(handoff)

    def save_computation(self, computation: dict[str, Any]) -> None:
        computation_id = computation.get("computation_id")
        if not computation_id:
            raise StoreValidationError("computation_id is required")
        self.computations[str(computation_id)] = copy.deepcopy(computation)


def _location_key(location: dict[str, Any]) -> str:
    import json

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


def parse_date(value: str | date | datetime | None) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None
