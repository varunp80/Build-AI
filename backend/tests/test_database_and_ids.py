"""Tests for SQLite initialization, migrations, foreign keys, append-only triggers, and ID steward."""

from __future__ import annotations

import sqlite3

import pytest

from app.database import get_applied_migrations, init_db
from app.models.enums import ErrorCode
from app.store.errors import BuildCycleError
from app.store.ids import ENTITY_PREFIXES, mint_id, validate_id_format
from app.store.services import BuildCycleStore


def test_db_initialization_and_migrations():
    conn = init_db(":memory:")
    try:
        migrations = get_applied_migrations(conn)
        assert len(migrations) >= 1
        assert migrations[0]["version"] == "001_initial"

        tables = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            ).fetchall()
        }
        expected = {
            "schema_migrations",
            "id_sequences",
            "documents",
            "document_versions",
            "passages",
            "passages_fts",
            "evidence",
            "entities",
            "entities_current",
            "verification_events",
            "proposed_updates",
            "handoffs",
            "agent_runs",
            "computations",
            "tool_calls",
            "orchestration_runs",
        }
        assert expected.issubset(tables)
    finally:
        conn.close()


def test_foreign_key_enforcement():
    conn = init_db(":memory:")
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO passages (document_id, document_version, location_json, location_hash, text) VALUES (?, ?, ?, ?, ?)",
                ("DOC-NONEXISTENT", "1", "{}", "abc", "hello"),
            )
    finally:
        conn.close()


def test_append_only_triggers_and_versioning():
    store = BuildCycleStore(":memory:")
    try:
        eq_v1 = store.save_entity("Equipment", {
            "equipment_id": "EQ-TEST-0001",
            "equipment_class": "MV_SWITCHGEAR",
            "record_status": "ACTIVE",
        })
        assert eq_v1["record_version"] == 1

        eq_v2 = store.save_entity("Equipment", {
            "equipment_id": "EQ-TEST-0001",
            "equipment_class": "MV_SWITCHGEAR",
            "equipment_subtype": "11 kV Lineup",
            "record_status": "ACTIVE",
        })
        assert eq_v2["record_version"] == 2
        assert eq_v2["supersedes_version"] == 1

        # Historical version still intact
        v1_rec = store.get_record("Equipment", "EQ-TEST-0001", version=1)
        assert v1_rec["record_version"] == 1
        assert "equipment_subtype" not in v1_rec["record"]

        # Append-only triggers block UPDATE and DELETE on entities
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            store.conn.execute("UPDATE entities SET body_json = '{}' WHERE entity_id = 'EQ-TEST-0001'")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            store.conn.execute("DELETE FROM entities WHERE entity_id = 'EQ-TEST-0001'")
    finally:
        store.close()


def test_id_generation_uniqueness_patterns_and_agent_block():
    conn = init_db(":memory:")
    try:
        seen = set()
        for entity_type in ENTITY_PREFIXES:
            id1 = mint_id(conn, entity_type)
            id2 = mint_id(conn, entity_type)
            assert id1 != id2
            assert id1 not in seen and id2 not in seen
            seen.add(id1)
            seen.add(id2)
            assert validate_id_format(entity_type, id1)
            assert validate_id_format(entity_type, id2)

        # Agent caller cannot mint IDs
        with pytest.raises(BuildCycleError) as exc_info:
            mint_id(conn, "Equipment", caller="agent:discover_assets")
        assert exc_info.value.error_code == ErrorCode.VALIDATION_ERROR

        # Unknown entity type rejected
        with pytest.raises(BuildCycleError) as exc_info2:
            mint_id(conn, "NonExistentEntity")
        assert exc_info2.value.error_code == ErrorCode.UNKNOWN_ENTITY
    finally:
        conn.close()
