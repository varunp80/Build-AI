"""Deterministic document ingestion & passage extraction (CSV, JSON, Markdown)."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
from typing import Any

from app.database.connection import transaction
from app.evidence.tiers import TierClassification, classify_document_tier
from app.models.enums import DataOrigin, ErrorCode
from app.store.errors import BuildCycleError
from app.store.hashing import canonicalize_location, compute_content_hash, compute_location_hash
from app.store.ids import mint_id

MAX_PASSAGE_CHARS = 1400


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _chunk_text(text: str, max_len: int = MAX_PASSAGE_CHARS) -> list[tuple[int, int, str]]:
    """Split text cleanly into chunks <= max_len keeping character offsets."""
    if len(text) <= max_len:
        return [(0, len(text), text)]
    chunks: list[tuple[int, int, str]] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_len)
        if end < len(text):
            split_at = text.rfind("\n", start, end)
            if split_at > start + 200:
                end = split_at
        chunks.append((start, end, text[start:end].strip()))
        start = end
        while start < len(text) and text[start] in "\r\n":
            start += 1
    return chunks


def extract_passages(content: str, fmt: str) -> list[tuple[dict[str, Any], str]]:
    """Deterministically extract `(location_dict, passage_text)` pairs for CSV, JSON, or Markdown."""
    fmt_norm = fmt.lower().lstrip(".")
    passages: list[tuple[dict[str, Any], str]] = []

    if fmt_norm == "csv":
        reader = csv.DictReader(io.StringIO(content))
        for idx, row in enumerate(reader, start=1):
            parts = [f"{k}: {v}" for k, v in row.items() if k is not None and v is not None and str(v).strip() != ""]
            row_text = " | ".join(parts)
            if not row_text:
                continue
            for c_start, c_end, chunk in _chunk_text(row_text):
                loc: dict[str, Any] = {"sheet": "csv", "row": idx}
                if len(row_text) > MAX_PASSAGE_CHARS:
                    loc["char_start"] = c_start
                    loc["char_end"] = c_end
                passages.append((loc, chunk))
        return passages

    if fmt_norm == "json":
        parsed = json.loads(content)
        if isinstance(parsed, list):
            for idx, item in enumerate(parsed, start=1):
                item_text = json.dumps(item, ensure_ascii=False)
                for c_start, c_end, chunk in _chunk_text(item_text):
                    loc = {"row": idx, "field": "$"}
                    if len(item_text) > MAX_PASSAGE_CHARS:
                        loc["char_start"] = c_start
                        loc["char_end"] = c_end
                    passages.append((loc, chunk))
        elif isinstance(parsed, dict):
            for key, val in parsed.items():
                val_text = f"{key}: {json.dumps(val, ensure_ascii=False)}" if isinstance(val, (dict, list)) else f"{key}: {val}"
                for c_start, c_end, chunk in _chunk_text(val_text):
                    loc = {"field": str(key)}
                    if len(val_text) > MAX_PASSAGE_CHARS:
                        loc["char_start"] = c_start
                        loc["char_end"] = c_end
                    passages.append((loc, chunk))
        else:
            passages.append(({"field": "$"}, str(parsed)[:MAX_PASSAGE_CHARS]))
        return passages

    if fmt_norm in ("md", "markdown", "txt"):
        # Split on markdown headings while preserving character offsets
        heading_pattern = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
        matches = list(heading_pattern.finditer(content))
        if not matches:
            for c_start, c_end, chunk in _chunk_text(content.strip()):
                if chunk:
                    passages.append(({"clause": "body", "char_start": c_start, "char_end": c_end}, chunk))
            return passages

        # Include preamble before first heading if non-empty
        if matches[0].start() > 0:
            preamble = content[: matches[0].start()].strip()
            if preamble:
                for c_start, c_end, chunk in _chunk_text(preamble):
                    passages.append(({"clause": "preamble", "char_start": c_start, "char_end": c_end}, chunk))

        for i, m in enumerate(matches):
            sec_start = m.start()
            sec_end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
            clause_name = m.group(2).strip()
            sec_text = content[sec_start:sec_end].strip()
            if not sec_text:
                continue
            for rel_start, rel_end, chunk in _chunk_text(sec_text):
                loc = {
                    "clause": clause_name,
                    "char_start": sec_start + rel_start,
                    "char_end": sec_start + rel_end,
                }
                passages.append((loc, chunk))
        return passages

    raise BuildCycleError(
        ErrorCode.VALIDATION_ERROR,
        f"Unsupported MVP document format '{fmt}'. Supported formats: csv, json, md",
        retryable=False,
        tool="ingestion.extract_passages",
    )


def ingest_document(
    conn: sqlite3.Connection,
    *,
    doc_type: str,
    content: str | bytes,
    file_format: str,
    document_id: str | None = None,
    document_version: str = "1",
    data_origin: str = DataOrigin.SYNTHETIC.value,
    issuer: str | None = None,
    issued_at: str | None = None,
    signed: bool | None = None,
    observed_in_person: bool | None = None,
    verifier: dict[str, Any] | str | None = None,
    location: str | None = None,
    observed_serial: str | None = None,
    uri: str | None = None,
    caller: str = "ingestion_pipeline",
) -> dict[str, Any]:
    """Register a document and extract/store its passages idempotently.

    The store determines `tier`, `reliability`, and effective `doc_type` via Part 7 H2.
    """
    if caller.startswith("agent:"):
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            "Agents cannot ingest documents directly",
            retryable=False,
            tool="ingestion.ingest_document",
        )

    if data_origin not in {d.value for d in DataOrigin}:
        raise BuildCycleError(
            ErrorCode.VALIDATION_ERROR,
            f"Invalid data_origin '{data_origin}'",
            retryable=False,
            tool="ingestion.ingest_document",
        )

    raw_bytes = content.encode("utf-8") if isinstance(content, str) else content
    text_content = content if isinstance(content, str) else content.decode("utf-8")
    content_hash = compute_content_hash(raw_bytes)
    now = _utc_now_iso()

    classification: TierClassification = classify_document_tier(
        doc_type,
        signed=signed,
        observed_in_person=observed_in_person,
        verifier=verifier,
        issued_at=issued_at,
        location=location,
        observed_serial=observed_serial,
    )

    doc_id = document_id or mint_id(conn, "Document", caller=caller)
    verifier_obj = (
        verifier
        if isinstance(verifier, dict)
        else ({"name": verifier} if isinstance(verifier, str) and verifier.strip() else None)
    )
    verifier_json = json.dumps(verifier_obj, sort_keys=True) if verifier_obj is not None else None
    signed_int = None if signed is None else (1 if signed else 0)
    obs_int = None if observed_in_person is None else (1 if observed_in_person else 0)

    with transaction(conn, immediate=True):
        existing_ver = conn.execute(
            """
            SELECT * FROM document_versions
            WHERE document_id = ? AND document_version = ?
            """,
            (doc_id, str(document_version)),
        ).fetchone()

        if existing_ver is not None:
            if existing_ver["content_hash"] != content_hash:
                raise BuildCycleError(
                    ErrorCode.CONFLICT,
                    f"Document {doc_id} version {document_version} already exists with a different content_hash",
                    retryable=False,
                    tool="ingestion.ingest_document",
                )
            passage_count = conn.execute(
                "SELECT COUNT(*) AS c FROM passages WHERE document_id = ? AND document_version = ?",
                (doc_id, str(document_version)),
            ).fetchone()["c"]
            return {
                "document_id": doc_id,
                "document_version": str(document_version),
                "doc_type": existing_ver["doc_type"],
                "tier": existing_ver["tier"],
                "reliability": existing_ver["reliability"],
                "data_origin": existing_ver["data_origin"],
                "content_hash": content_hash,
                "passage_count": int(passage_count),
                "idempotent_hit": True,
                "downgraded": classification.downgraded,
                "downgrade_reason": classification.downgrade_reason,
                "assumption_note": classification.assumption_note,
            }

        existing_doc = conn.execute(
            "SELECT document_id FROM documents WHERE document_id = ?",
            (doc_id,),
        ).fetchone()

        if existing_doc is None:
            conn.execute(
                """
                INSERT INTO documents (
                  document_id, doc_type, tier, reliability, data_origin, issuer, issued_at,
                  document_version, content_hash, signed, observed_in_person, verifier_json, uri, registered_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    classification.effective_doc_type,
                    classification.tier.value,
                    classification.reliability.value,
                    data_origin,
                    issuer,
                    issued_at,
                    str(document_version),
                    content_hash,
                    signed_int,
                    obs_int,
                    verifier_json,
                    uri,
                    now,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE documents
                SET doc_type = ?, tier = ?, reliability = ?, data_origin = ?, issuer = ?,
                    issued_at = ?, document_version = ?, content_hash = ?, signed = ?,
                    observed_in_person = ?, verifier_json = ?, uri = ?, registered_at = ?
                WHERE document_id = ?
                """,
                (
                    classification.effective_doc_type,
                    classification.tier.value,
                    classification.reliability.value,
                    data_origin,
                    issuer,
                    issued_at,
                    str(document_version),
                    content_hash,
                    signed_int,
                    obs_int,
                    verifier_json,
                    uri,
                    now,
                    doc_id,
                ),
            )

        conn.execute(
            """
            INSERT INTO document_versions (
              document_id, document_version, doc_type, tier, reliability, data_origin,
              issuer, issued_at, content_hash, signed, observed_in_person, verifier_json, uri, registered_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc_id,
                str(document_version),
                classification.effective_doc_type,
                classification.tier.value,
                classification.reliability.value,
                data_origin,
                issuer,
                issued_at,
                content_hash,
                signed_int,
                obs_int,
                verifier_json,
                uri,
                now,
            ),
        )

        extracted = extract_passages(text_content, file_format)
        for loc_dict, passage_text in extracted:
            canon_loc = canonicalize_location(loc_dict)
            loc_hash = compute_location_hash(canon_loc)
            conn.execute(
                """
                INSERT OR IGNORE INTO passages (
                  document_id, document_version, location_json, location_hash, text
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    str(document_version),
                    json.dumps(canon_loc, sort_keys=True),
                    loc_hash,
                    passage_text,
                ),
            )

    return {
        "document_id": doc_id,
        "document_version": str(document_version),
        "doc_type": classification.effective_doc_type,
        "tier": classification.tier.value,
        "reliability": classification.reliability.value,
        "data_origin": data_origin,
        "content_hash": content_hash,
        "passage_count": len(extracted),
        "idempotent_hit": False,
        "downgraded": classification.downgraded,
        "downgrade_reason": classification.downgrade_reason,
        "assumption_note": classification.assumption_note,
    }


def ingest_manifest(
    conn: sqlite3.Connection,
    manifest_path: str | Path,
    *,
    caller: str = "ingestion_pipeline",
) -> list[dict[str, Any]]:
    """Ingest a JSON manifest (single record or list of records) relative to `manifest_path` parent."""
    mpath = Path(manifest_path)
    base_dir = mpath.parent
    raw = json.loads(mpath.read_text(encoding="utf-8"))
    entries = raw if isinstance(raw, list) else [raw]

    results: list[dict[str, Any]] = []
    for entry in entries:
        file_rel = entry["file"]
        fpath = (base_dir / file_rel).resolve()
        fmt = fpath.suffix.lstrip(".")
        content = fpath.read_bytes()
        res = ingest_document(
            conn,
            document_id=entry.get("document_id"),
            doc_type=entry["doc_type"],
            content=content,
            file_format=fmt,
            document_version=str(entry.get("document_version", "1")),
            data_origin=entry.get("data_origin", DataOrigin.SYNTHETIC.value),
            issuer=entry.get("issuer"),
            issued_at=entry.get("issued_at"),
            signed=entry.get("signed"),
            observed_in_person=entry.get("observed_in_person"),
            verifier=entry.get("verifier"),
            location=entry.get("location"),
            observed_serial=entry.get("observed_serial"),
            uri=str(file_rel),
            caller=caller,
        )
        results.append(res)
    return results
