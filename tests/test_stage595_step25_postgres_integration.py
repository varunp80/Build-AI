"""Genuine PostgreSQL integration tests (run in CI against PostgreSQL 16 or locally with POSTGRES_TEST_URL)."""
from __future__ import annotations

import os
from pathlib import Path
import sys
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if _BACKEND_DIR.exists() and str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from backend.app.audit.service import record_tool_call, verify_no_agent_to_agent_calls
from backend.app.database.connection import PostgresConnectionAdapter, redact_database_url, transaction
from backend.app.database.migrations import init_db
from backend.app.retrieval.service import search_passages
from backend.app.store.services.store_service import BuildCycleStore
from buildcycle.api.main import app
from buildcycle.api.workspace_service import ensure_workspace_seeded
from buildcycle.store.adapter import BuildCycleStoreAdapter


def _pg_url() -> str:
    url = (os.getenv("POSTGRES_TEST_URL") or os.getenv("DATABASE_URL") or "").strip()
    require_pg = os.getenv("REQUIRE_POSTGRES_INTEGRATION", "").lower() == "true"
    if not url:
        if require_pg:
            pytest.fail("REQUIRE_POSTGRES_INTEGRATION=true but POSTGRES_TEST_URL / DATABASE_URL is not set.")
        pytest.skip("Set POSTGRES_TEST_URL or DATABASE_URL to run live PostgreSQL integration tests.")
    if not url.lower().startswith(("postgres://", "postgresql://", "postgresql+")):
        if require_pg:
            pytest.fail("REQUIRE_POSTGRES_INTEGRATION=true requires a PostgreSQL connection URL.")
        pytest.skip("Configured database URL is not PostgreSQL.")
    return url


def _reset_schema(conn: PostgresConnectionAdapter) -> None:
    conn.executescript("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;")


@pytest.fixture()
def pg_conn():
    url = _pg_url()
    conn = init_db(url)
    try:
        _reset_schema(conn)
        conn.close()
        conn = init_db(url)
        yield conn, url
    finally:
        conn.close()


def test_postgres_migrations_tables_and_indexes(pg_conn):
    conn, url = pg_conn
    assert isinstance(conn, PostgresConnectionAdapter)
    assert redact_database_url(url) == conn.database_url
    assert conn.execute("SELECT 1 AS ok").fetchone()["ok"] == 1

    versions = {
        r["version"]
        for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
    }
    assert {
        "001_initial",
        "002_workspace_workflows",
        "003_intelligence",
        "004_jira_project_mappings",
    }.issubset(versions)

    # Idempotent re-initialization
    conn_again = init_db(url)
    conn_again.close()

    tables = {
        r["table_name"]
        for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    }
    for expected in (
        "documents",
        "evidence",
        "entities_current",
        "workspace_projects",
        "workspace_materials",
        "workspace_recommendations",
        "agent_runs",
        "jira_project_mappings",
        "tool_calls",
    ):
        assert expected in tables

    indexes = {
        r["indexname"]
        for r in conn.execute(
            "SELECT indexname FROM pg_indexes WHERE schemaname = 'public'"
        ).fetchall()
    }
    assert "idx_jira_project_mappings_active" in indexes
    assert "idx_jira_project_mappings_nexus" in indexes


def test_postgres_crud_and_nested_savepoint_transactions(pg_conn):
    conn, _ = pg_conn
    doc_id = f"DOC-PG-{uuid4().hex[:8]}"
    with transaction(conn):
        conn.execute(
            "INSERT OR REPLACE INTO documents "
            "(document_id, doc_type, tier, reliability, data_origin, issuer, issued_at, document_version, content_hash, registered_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (doc_id, "ASSET_REGISTER", "T1", "HIGH", "SYNTHETIC", "Test", "2026-12-22", "1", "hash1", "2026-12-22T00:00:00Z"),
        )
        # Nested savepoint rollback must not roll back the outer document insert
        with pytest.raises(RuntimeError):
            with transaction(conn):
                conn.execute(
                    "INSERT INTO documents "
                    "(document_id, doc_type, tier, reliability, data_origin, issuer, issued_at, document_version, content_hash, registered_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (f"{doc_id}-INNER", "ASSET_REGISTER", "T1", "HIGH", "SYNTHETIC", "Test", "2026-12-22", "1", "hash2", "2026-12-22T00:00:00Z"),
                )
                raise RuntimeError("Force inner savepoint rollback")

    outer = conn.execute("SELECT document_id FROM documents WHERE document_id = ?", (doc_id,)).fetchone()
    inner = conn.execute("SELECT document_id FROM documents WHERE document_id = ?", (f"{doc_id}-INNER",)).fetchone()
    assert outer is not None and outer["document_id"] == doc_id
    assert inner is None


def test_postgres_workspace_seeding_and_audit_logging(pg_conn):
    conn, url = pg_conn
    store = BuildCycleStoreAdapter(url)
    raw_store = BuildCycleStore(url, conn=store.conn)
    try:
        ensure_workspace_seeded(store.conn, raw_store)
        proj = store.conn.execute("SELECT id, name FROM workspace_projects WHERE id = ?", ("prj-beta",)).fetchone()
        assert proj is not None
        assert proj["name"] == "Project Beta"

        req = store.conn.execute(
            "SELECT entity_id FROM entities_current WHERE entity_type = ? AND entity_id = ?",
            ("ProjectRequirement", "REQ-TX-RECV-01"),
        ).fetchone()
        assert req is not None

        call_id = record_tool_call(
            store.conn,
            caller="orchestrator",
            tool="search_records",
            args={"entity_type": "ProjectRequirement"},
            status="OK",
            duration_ms=5,
        )
        assert call_id >= 1
        assert verify_no_agent_to_agent_calls(store.conn) is True
        count_row = store.conn.execute("SELECT COUNT(*) AS cnt FROM tool_calls WHERE tool = ?", ("search_records",)).fetchone()
        assert count_row["cnt"] >= 1

        passage_res = search_passages(
            store.conn,
            query="2500",
            document_ids=["DOC-TX-REQ"],
            limit=5,
        )
        assert len(passage_res["passages"]) >= 1
    finally:
        store.conn.close()


def test_postgres_jira_mapping_persistence_across_restarts(pg_conn, monkeypatch):
    _, url = pg_conn
    secret = "ci-postgres-test-secret"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")
    monkeypatch.setenv("BACKEND_SHARED_SECRET", secret)
    headers = {"Authorization": f"Bearer {secret}"}

    with TestClient(app) as client:
        create_resp = client.post(
            "/api/v1/jira/mappings",
            json={
                "jiraSite": "https://example-ci.atlassian.net",
                "jiraProjectId": "10000",
                "jiraProjectKey": "KAN",
                "nexusProjectId": "prj-beta",
            },
            headers=headers,
        )
        assert create_resp.status_code == 201, create_resp.text
        mapping_id = create_resp.json()["id"]

        list_resp = client.get("/api/v1/jira/mappings", headers=headers)
        assert list_resp.status_code == 200
        assert any(item["id"] == mapping_id and item["isActive"] is True for item in list_resp.json())

    # Simulate fresh process connection reading persisted mapping
    fresh_conn = init_db(url)
    try:
        row = fresh_conn.execute(
            "SELECT id, nexus_project_id, is_active FROM jira_project_mappings WHERE id = ?",
            (mapping_id,),
        ).fetchone()
        assert row is not None
        assert row["nexus_project_id"] == "prj-beta"
        assert row["is_active"] == 1
    finally:
        fresh_conn.close()
