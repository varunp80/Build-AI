"""SQLite schema migration runner and initialization."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from .connection import connect_sqlite, transaction

_DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_migrations(conn: sqlite3.Connection, migrations_dir: Path | None = None) -> list[str]:
    """Apply any unapplied `.sql` migrations in sorted order."""
    mdir = migrations_dir or _DEFAULT_MIGRATIONS_DIR
    if not mdir.exists():
        raise FileNotFoundError(f"Migrations directory not found: {mdir}")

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
        # executescript commits any open transaction first; run statements cleanly inside transaction
        with transaction(conn, immediate=True):
            # Split cleanly? SQLite triggers contain semicolons inside BEGIN...END!
            # So we use executescript on a clean connection state or parse carefully.
            pass
        # Note: conn.executescript() issues COMMIT before running, which is safe when not in_transaction.
        conn.executescript(sql_text)
        with transaction(conn, immediate=True):
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
                (version, _utc_now_iso(), sql_file.name),
            )
        newly_applied.append(version)

    return newly_applied


def init_db(db_path: str | Path = ":memory:", migrations_dir: Path | None = None) -> sqlite3.Connection:
    """Open (or create) the SQLite database and apply all migrations."""
    conn = connect_sqlite(db_path)
    run_migrations(conn, migrations_dir=migrations_dir)
    return conn


def get_applied_migrations(conn: sqlite3.Connection) -> list[dict[str, str]]:
    rows = conn.execute(
        "SELECT version, applied_at, description FROM schema_migrations ORDER BY version"
    ).fetchall()
    return [dict(r) for r in rows]
