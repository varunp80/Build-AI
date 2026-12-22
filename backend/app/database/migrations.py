"""Database schema migration runner and initialization (SQLite & PostgreSQL)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any

from .connection import (
    PostgresConnectionAdapter,
    connect_postgres,
    connect_sqlite,
    is_postgres_url,
    transaction,
)

_DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sqlite_ddl_to_postgres(sql_text: str) -> str:
    """Convert SQLite migration DDL to PostgreSQL-compatible DDL."""
    text = sql_text
    text = re.sub(r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b", "BIGSERIAL PRIMARY KEY", text, flags=re.IGNORECASE)
    text = re.sub(r"\bpassage_id\s+INTEGER\s+PRIMARY\s+KEY\b", "passage_id SERIAL PRIMARY KEY", text, flags=re.IGNORECASE)
    text = re.sub(r"\bCREATE\s+VIEW\s+IF\s+NOT\s+EXISTS\b", "CREATE OR REPLACE VIEW", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\bdatetime\s*\(\s*'now'\s*\)",
        "to_char(NOW() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\bINSERT\s+OR\s+IGNORE\s+INTO\s+([^;]+);",
        r"INSERT INTO \1 ON CONFLICT DO NOTHING;",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # Remove SQLite FTS5 virtual table and FTS sync triggers (not valid in PostgreSQL).
    text = re.sub(
        r"CREATE\s+VIRTUAL\s+TABLE\s+IF\s+NOT\s+EXISTS\s+passages_fts\s+USING\s+fts5\s*\([^;]*\)\s*;",
        "",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    text = re.sub(
        r"CREATE\s+TRIGGER\s+IF\s+NOT\s+EXISTS\s+passages_(?:ai|ad|au)\b.*?END\s*;",
        "",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # Convert SQLite RAISE(ABORT, ...) append-only triggers to PostgreSQL trigger functions.
    def _convert_trigger(match: re.Match[str]) -> str:
        trig_name = match.group(1)
        event = match.group(2).upper()
        table = match.group(3)
        message = match.group(4)
        fn_name = f"fn_{trig_name}"
        return (
            f"CREATE OR REPLACE FUNCTION {fn_name}() RETURNS trigger AS $$\n"
            f"BEGIN\n"
            f"  RAISE EXCEPTION '{message}';\n"
            f"END;\n"
            f"$$ LANGUAGE plpgsql;\n"
            f"DROP TRIGGER IF EXISTS {trig_name} ON {table};\n"
            f"CREATE TRIGGER {trig_name} BEFORE {event} ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION {fn_name}();"
        )

    text = re.sub(
        r"CREATE\s+TRIGGER\s+IF\s+NOT\s+EXISTS\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+"
        r"BEFORE\s+(UPDATE|DELETE)\s+ON\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+"
        r"BEGIN\s+SELECT\s+RAISE\s*\(\s*ABORT\s*,\s*'([^']*)'\s*\)\s*;\s*END\s*;",
        _convert_trigger,
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return text


def run_migrations(conn: Any, migrations_dir: Path | None = None) -> list[str]:
    """Apply any unapplied `.sql` migrations in sorted order."""
    mdir = migrations_dir or _DEFAULT_MIGRATIONS_DIR
    if not mdir.exists():
        raise FileNotFoundError(f"Migrations directory not found: {mdir}")

    is_pg = isinstance(conn, PostgresConnectionAdapter)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
          version TEXT PRIMARY KEY,
          applied_at TEXT NOT NULL,
          description TEXT NOT NULL
        );
        """
    )

    applied = {
        row["version"]
        for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }

    newly_applied: list[str] = []
    for sql_file in sorted(mdir.glob("*.sql")):
        version = sql_file.stem
        if version in applied:
            continue
        sql_text = sql_file.read_text(encoding="utf-8")
        if is_pg:
            pg_sql = sqlite_ddl_to_postgres(sql_text)
            conn.executescript(pg_sql)
            with transaction(conn, immediate=True):
                conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at, description) "
                    "VALUES (?, ?, ?) ON CONFLICT (version) DO NOTHING",
                    (version, _utc_now_iso(), sql_file.name),
                )
        else:
            conn.executescript(sql_text)
            with transaction(conn, immediate=True):
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
                    (version, _utc_now_iso(), sql_file.name),
                )
        newly_applied.append(version)

    return newly_applied


def init_db(db_path: str | Path = ":memory:", migrations_dir: Path | None = None) -> Any:
    """Open (or create) the SQLite or PostgreSQL database and apply all migrations."""
    if is_postgres_url(db_path):
        conn = connect_postgres(str(db_path))
    else:
        conn = connect_sqlite(db_path)
    run_migrations(conn, migrations_dir=migrations_dir)
    return conn


def get_applied_migrations(conn: Any) -> list[dict[str, str]]:
    rows = conn.execute(
        "SELECT version, applied_at, description FROM schema_migrations ORDER BY version"
    ).fetchall()
    return [dict(r) for r in rows]
