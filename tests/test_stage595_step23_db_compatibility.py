"""Unit and compatibility tests for Step 23 SQLite + PostgreSQL database layer."""
from __future__ import annotations

from pathlib import Path
import sys

_BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if _BACKEND_DIR.exists() and str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from backend.app.database.connection import (
    PostgresConnectionAdapter,
    PostgresRow,
    is_postgres_url,
    normalize_database_url,
    redact_database_url,
    transaction,
    translate_sqlite_to_postgres,
)
from backend.app.database.migrations import init_db, sqlite_ddl_to_postgres
from buildcycle.api.main import _default_db_path


def test_is_postgres_url_and_normalize_database_url():
    assert is_postgres_url("postgres://user:pass@db.render.com:5432/nexus") is True
    assert is_postgres_url("postgresql://user:pass@localhost:5432/nexus") is True
    assert is_postgres_url("/tmp/buildcycle_app.db") is False
    assert is_postgres_url(":memory:") is False

    remote = normalize_database_url("postgres://user:secret@dpg-123.oregon-postgres.render.com/nexus")
    assert remote.startswith("postgresql+psycopg://")
    assert "sslmode=require" in remote

    local = normalize_database_url("postgresql://user:secret@localhost:5432/nexus")
    assert local.startswith("postgresql+psycopg://")
    assert "sslmode=" not in local


def test_redact_database_url_hides_password():
    raw = "postgresql://nexus_user:super-secret-pw@dpg-123.render.com:5432/nexus"
    redacted = redact_database_url(raw)
    assert "super-secret-pw" not in redacted
    assert "nexus_user:***@dpg-123.render.com:5432/nexus" in redacted
    assert redact_database_url("/tmp/buildcycle_app.db") == "/tmp/buildcycle_app.db"


def test_translate_sqlite_to_postgres_preserves_string_literals():
    sql = "SELECT * FROM jira_project_mappings WHERE jira_site = ? AND note = 'why?' AND is_active = ?"
    translated = translate_sqlite_to_postgres(sql)
    assert translated == "SELECT * FROM jira_project_mappings WHERE jira_site = :p0 AND note = 'why?' AND is_active = :p1"

    ins_ignore = translate_sqlite_to_postgres("INSERT OR IGNORE INTO workspace_projects (id) VALUES (?)")
    assert ins_ignore == "INSERT INTO workspace_projects (id) VALUES (:p0) ON CONFLICT DO NOTHING"

    ins_replace = translate_sqlite_to_postgres(
        "INSERT OR REPLACE INTO documents (document_id, doc_type) VALUES (?, ?)"
    )
    assert ins_replace == (
        "INSERT INTO documents (document_id, doc_type) VALUES (:p0, :p1) "
        "ON CONFLICT (document_id) DO UPDATE SET doc_type = EXCLUDED.doc_type"
    )


def test_sqlite_ddl_to_postgres_converts_all_project_migrations():
    migrations_dir = Path(__file__).resolve().parents[1] / "backend" / "migrations"
    sql_files = sorted(migrations_dir.glob("*.sql"))
    assert len(sql_files) >= 4
    for sql_file in sql_files:
        converted = sqlite_ddl_to_postgres(sql_file.read_text(encoding="utf-8"))
        assert "AUTOINCREMENT" not in converted.upper()
        assert "USING fts5" not in converted
        assert "RAISE(ABORT" not in converted
        assert "CREATE VIEW IF NOT EXISTS" not in converted.upper()
        assert "INSERT OR IGNORE" not in converted.upper()
        assert "datetime('now')" not in converted.lower()
        if sql_file.name == "001_initial.sql":
            assert "BIGSERIAL PRIMARY KEY" in converted
            assert "CREATE OR REPLACE VIEW entities_current AS" in converted
            assert "LANGUAGE plpgsql" in converted
        if sql_file.name == "003_intelligence.sql":
            assert "ON CONFLICT DO NOTHING;" in converted


def test_postgres_connection_adapter_and_transaction_with_mock_engine():
    executed: list[tuple[str, dict]] = []

    class _FakeResult:
        returns_rows = True
        rowcount = 1

        def keys(self):
            return ["id", "jira_project_key"]

        def fetchall(self):
            return [("JM-1", "KAN")]

    class _FakeConn:
        def __init__(self):
            self.committed = False
            self.rolled_back = False

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def begin(self):
            return self

        def execute(self, stmt, params=None):
            executed.append((str(stmt), dict(params or {})))
            return _FakeResult()

        def exec_driver_sql(self, sql):
            executed.append((sql, {}))

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

        def close(self):
            return None

    class _FakeEngine:
        def connect(self):
            return _FakeConn()

        def begin(self):
            return _FakeConn()

        def dispose(self):
            return None

    adapter = PostgresConnectionAdapter(_FakeEngine(), "postgresql://u:secret@host/db")
    assert "secret" not in adapter.database_url

    with transaction(adapter):
        with transaction(adapter):
            cur = adapter.execute("SELECT id, jira_project_key FROM jira_project_mappings WHERE id = ?", ("JM-1",))
            row = cur.fetchone()
            assert isinstance(row, PostgresRow)
            assert row["id"] == "JM-1"
            assert row[1] == "KAN"

    sql_log = [s for s, _ in executed]
    assert any("SAVEPOINT sp_nested_1;" in s for s in sql_log)
    assert any("RELEASE SAVEPOINT sp_nested_1;" in s for s in sql_log)

    # Verify RETURNING call_id is appended for tool_calls inserts to populate lastrowid
    class _InsertResult:
        returns_rows = True
        rowcount = 1

        def fetchone(self):
            return (42,)

    class _InsertConn(_FakeConn):
        def execute(self, stmt, params=None):
            executed.append((str(stmt), dict(params or {})))
            return _InsertResult()

    class _InsertEngine(_FakeEngine):
        def begin(self):
            return _InsertConn()

    insert_adapter = PostgresConnectionAdapter(_InsertEngine(), "postgresql://u:secret@host/db")
    cur = insert_adapter.execute(
        "INSERT INTO tool_calls (orchestration_run_id, caller, tool, args_hash, status, duration_ms, started_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("run-1", "orchestrator", "search_records", "abc", "OK", 1, "2026-12-22T00:00:00Z"),
    )
    assert cur.lastrowid == 42
    assert any("RETURNING call_id" in s for s, _ in executed)


def test_default_db_path_prefers_database_url_over_sqlite_path(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@db.example.com/nexus")
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", "/tmp/ignored.db")
    assert _default_db_path() == "postgres://u:p@db.example.com/nexus"

    monkeypatch.delenv("DATABASE_URL")
    assert _default_db_path() == "/tmp/ignored.db"


def test_sqlite_init_db_still_applies_all_migrations(tmp_path):
    db_file = tmp_path / "compat.db"
    conn = init_db(db_file)
    try:
        rows = conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        versions = {r["version"] for r in rows}
        assert {
            "001_initial",
            "002_workspace_workflows",
            "003_intelligence",
            "004_jira_project_mappings",
        }.issubset(versions)
    finally:
        conn.close()


def test_app_and_backend_app_database_connection_share_identity_and_locks(tmp_path):
    import app.database.connection as app_conn_mod
    import backend.app.database.connection as backend_conn_mod

    assert app_conn_mod is backend_conn_mod
    conn = backend_conn_mod.connect_sqlite(tmp_path / "shared_lock.db")
    try:
        assert app_conn_mod.connection_lock(conn) is backend_conn_mod.connection_lock(conn)
    finally:
        backend_conn_mod.release_connection_lock(conn)
        conn.close()


def test_postgres_url_variants_and_invalid_database_url_never_call_sqlite(monkeypatch):
    import sqlite3
    import pytest
    import backend.app.database.connection as conn_mod
    from backend.app.store.services.store_service import BuildCycleStore
    from buildcycle.orchestrator.dispatcher_invoker import create_dispatcher_invoker

    assert is_postgres_url("psql 'postgresql://u:p@ep-a.neon.tech/neondb?sslmode=require'") is True
    assert normalize_database_url("psql 'postgresql://u:p@ep-a.neon.tech/neondb'").startswith("postgresql+psycopg://")

    # Invalid DATABASE_URL (e.g., bare database name 'neondb') must raise instead of falling back to SQLite.
    monkeypatch.setenv("DATABASE_URL", "neondb")
    with pytest.raises(RuntimeError, match="not a valid PostgreSQL"):
        _default_db_path()
    with pytest.raises(ValueError, match="refusing to fall back to SQLite"):
        conn_mod.open_database_connection("neondb")

    # Ensure sqlite3.connect is NEVER called when a PostgreSQL URL (even psql-wrapped) is used.
    def _forbid_sqlite(*args, **kwargs):
        raise AssertionError(f"sqlite3.connect must not be called for PostgreSQL URLs: {args!r}")

    monkeypatch.setattr(sqlite3, "connect", _forbid_sqlite)

    class _FakeCursor:
        def fetchone(self):
            return None

        def fetchall(self):
            return []

    class _FakePGAdapter:
        _is_postgres_adapter = True

        def __init__(self, url: str):
            import threading
            self.database_url = redact_database_url(url)
            self._lock = threading.RLock()
            self._tx_conn = None
            self._savepoint_depth = 0

        def execute(self, sql, params=()):
            if "SELECT version FROM schema_migrations" in sql:
                return type("_R", (), {
                    "fetchall": lambda _s: [
                        {"version": "001_initial"},
                        {"version": "002_workspace_workflows"},
                        {"version": "003_intelligence"},
                        {"version": "004_jira_project_mappings"},
                    ]
                })()
            return _FakeCursor()

        def executescript(self, sql_script):
            return None

        def close(self):
            return None

    pg_url = "psql 'postgresql://u:secret@ep-a.neon.tech/neondb?sslmode=require'"
    monkeypatch.setenv("DATABASE_URL", pg_url)
    resolved = _default_db_path()
    assert resolved == "postgresql://u:secret@ep-a.neon.tech/neondb?sslmode=require"

    monkeypatch.setattr(conn_mod, "connect_postgres", lambda url: _FakePGAdapter(url))
    invoker = create_dispatcher_invoker(resolved)
    try:
        assert getattr(invoker.store.conn, "_is_postgres_adapter", False) is True
        assert invoker.store.conn is invoker.raw_store.conn

        store_no_init = BuildCycleStore(resolved, auto_init=False)
        assert getattr(store_no_init.conn, "_is_postgres_adapter", False) is True
    finally:
        invoker.close()
