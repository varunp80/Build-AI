"""Database connection management with SQLite and PostgreSQL support."""

from __future__ import annotations

import os
import re
import sqlite3
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_LOCK_GUARD = threading.Lock()
_CONN_LOCKS: dict[int, threading.RLock] = {}

_REPLACE_PK_COLUMNS: dict[str, tuple[str, ...]] = {
    "documents": ("document_id",),
    "evidence": ("evidence_id",),
    "workspace_recommendations": ("id",),
    "computations": ("computation_id",),
    "orchestration_runs": ("request_id",),
    "proposed_updates": ("update_id",),
}

_SERIAL_PK_COLUMNS: dict[str, str] = {
    "tool_calls": "call_id",
    "passages": "passage_id",
}


def clean_database_target(target: str | Path | None) -> str:
    """Normalize a DB path or URL, stripping accidental `psql ` prefixes or surrounding quotes."""
    if target is None:
        return ""
    raw = str(target).strip()
    if raw.lower().startswith("psql "):
        raw = raw[5:].strip()
    return raw.strip("'\"").strip()


def is_postgres_url(target: str | Path | None) -> bool:
    """Return True when target is a PostgreSQL connection URL."""
    raw = clean_database_target(target).lower()
    if not raw:
        return False
    return raw.startswith(("postgres://", "postgresql://", "postgresql+"))


def normalize_database_url(url: str) -> str:
    """Normalize PostgreSQL URLs to SQLAlchemy+psycopg and enforce SSL for remote hosts."""
    raw = clean_database_target(url)
    if raw.startswith("postgres://"):
        raw = "postgresql+psycopg://" + raw[len("postgres://"):]
    elif raw.startswith("postgresql://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql://"):]

    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if host and host not in {"localhost", "127.0.0.1", "::1"} and "sslmode" not in query:
        query["sslmode"] = "require"
    return urlunparse(parsed._replace(query=urlencode(query)))


def redact_database_url(target: str | Path) -> str:
    """Mask password in a database URL so credentials are never logged or exposed."""
    raw = str(target)
    if not is_postgres_url(raw):
        return raw
    parsed = urlparse(raw)
    if parsed.password is None:
        return raw
    user = parsed.username or ""
    host = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"{user}:***@{host}{port}" if user else f"***@{host}{port}"
    return urlunparse(parsed._replace(netloc=netloc))


def safe_database_metadata(target: str | Path | None) -> dict[str, str]:
    """Return non-secret database metadata (`db_backend`, `db_name`) without credentials, hosts, or usernames."""
    if not target:
        return {"db_backend": "SQLite", "db_name": "unknown"}
    raw = str(target).strip()
    redacted = redact_database_url(raw)
    if is_postgres_url(redacted):
        parsed = urlparse(redacted)
        db_name = (parsed.path or "").strip("/").split("/")[0] or "postgresql"
        return {"db_backend": "PostgreSQL", "db_name": db_name}
    if redacted == ":memory:":
        return {"db_backend": "SQLite", "db_name": ":memory:"}
    return {"db_backend": "SQLite", "db_name": Path(redacted).name or "sqlite.db"}


def _replace_qmark_placeholders(sql: str) -> tuple[str, int]:
    """Convert SQLite `?` placeholders outside string literals to `:p0, :p1, ...`."""
    out: list[str] = []
    idx = 0
    in_single = False
    in_double = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'" and not in_double:
            if in_single and i + 1 < n and sql[i + 1] == "'":
                out.append("''")
                i += 2
                continue
            in_single = not in_single
            out.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
        elif ch == "?" and not in_single and not in_double:
            out.append(f":p{idx}")
            idx += 1
        else:
            out.append(ch)
        i += 1
    return "".join(out), idx


def translate_sqlite_to_postgres(sql: str) -> str:
    """Translate common SQLite query idioms (`?`, `INSERT OR IGNORE/REPLACE`, `rowid`) to PostgreSQL."""
    text_sql = sql.strip()
    upper = text_sql.upper()

    if upper.startswith("INSERT OR IGNORE INTO "):
        body = text_sql[len("INSERT OR IGNORE INTO "):]
        text_sql = f"INSERT INTO {body} ON CONFLICT DO NOTHING"
    elif upper.startswith("INSERT OR REPLACE INTO "):
        body = text_sql[len("INSERT OR REPLACE INTO "):]
        match = re.match(r"^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\(([^)]+)\)\s*VALUES\b", body, re.IGNORECASE)
        if match:
            table = match.group(1).lower()
            cols = [c.strip() for c in match.group(2).split(",")]
            pk_cols = _REPLACE_PK_COLUMNS.get(table, (cols[0],))
            non_pk = [c for c in cols if c not in pk_cols]
            if non_pk:
                updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in non_pk)
                conflict = f"ON CONFLICT ({', '.join(pk_cols)}) DO UPDATE SET {updates}"
            else:
                conflict = f"ON CONFLICT ({', '.join(pk_cols)}) DO NOTHING"
            text_sql = f"INSERT INTO {body} {conflict}"
        else:
            text_sql = f"INSERT INTO {body} ON CONFLICT DO NOTHING"

    # Translate SQLite `rowid` references where used for ordering/pagination on Postgres tables.
    text_sql = re.sub(r"\bORDER BY\s+last_updated\s+DESC,\s*rowid\b", "ORDER BY last_updated DESC", text_sql, flags=re.IGNORECASE)
    text_sql = re.sub(r"\bORDER BY\s+rowid\b", "ORDER BY 1", text_sql, flags=re.IGNORECASE)
    text_sql = re.sub(r"\bCOALESCE\s*\(\s*MAX\s*\(\s*rowid\s*\)\s*,\s*0\s*\)", "COUNT(*)", text_sql, flags=re.IGNORECASE)
    text_sql = re.sub(r"\browid\s*>\s*\?", "1=1 AND ? >= 0", text_sql, flags=re.IGNORECASE)

    translated, _ = _replace_qmark_placeholders(text_sql)
    return translated


class PostgresRow:
    """Row wrapper supporting both mapping (`row['col']`) and sequence (`row[0]`) access."""

    def __init__(self, keys: list[str], values: tuple[Any, ...]) -> None:
        self._keys = keys
        self._values = values
        self._map = dict(zip(keys, values))

    def __getitem__(self, key: str | int) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return self._map[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self._map.get(key, default)

    def keys(self) -> list[str]:
        return list(self._keys)

    def __iter__(self) -> Iterator[str]:
        return iter(self._keys)

    def __len__(self) -> int:
        return len(self._values)

    def __repr__(self) -> str:
        return f"PostgresRow({self._map!r})"


class PostgresCursorAdapter:
    """Minimal cursor wrapper matching sqlite3.Cursor methods used across the codebase."""

    def __init__(self, rows: list[PostgresRow], rowcount: int = -1, lastrowid: int = 0) -> None:
        self._rows = rows
        self._pos = 0
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchone(self) -> PostgresRow | None:
        if self._pos >= len(self._rows):
            return None
        row = self._rows[self._pos]
        self._pos += 1
        return row

    def fetchall(self) -> list[PostgresRow]:
        rest = self._rows[self._pos:]
        self._pos = len(self._rows)
        return rest


class PostgresConnectionAdapter:
    """DB-API-like adapter over a pooled SQLAlchemy PostgreSQL Engine."""

    _is_postgres_adapter = True

    def __init__(self, engine: Any, database_url: str) -> None:
        self.engine = engine
        self.database_url = redact_database_url(database_url)
        self._tx_conn: Any = None
        self._savepoint_depth = 0
        self._lock = threading.RLock()

    @property
    def in_transaction(self) -> bool:
        return self._tx_conn is not None

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> PostgresCursorAdapter:
        from sqlalchemy import text

        translated = translate_sqlite_to_postgres(sql)
        returning_pk = False
        insert_match = re.match(r"^\s*INSERT\s+INTO\s+([a-zA-Z_][a-zA-Z0-9_]*)\b", translated, re.IGNORECASE)
        if insert_match and "RETURNING" not in translated.upper() and "ON CONFLICT" not in translated.upper():
            pk_col = _SERIAL_PK_COLUMNS.get(insert_match.group(1).lower())
            if pk_col:
                translated = f"{translated.rstrip(';')} RETURNING {pk_col}"
                returning_pk = True

        param_dict = {f"p{idx}": val for idx, val in enumerate(params or ())}
        stmt = text(translated)

        with self._lock:
            if self._tx_conn is not None:
                res = self._tx_conn.execute(stmt, param_dict)
                return self._wrap_result(res, returning_pk=returning_pk)
            with self.engine.begin() as conn:
                res = conn.execute(stmt, param_dict)
                return self._wrap_result(res, returning_pk=returning_pk)

    def _wrap_result(self, res: Any, *, returning_pk: bool = False) -> PostgresCursorAdapter:
        if returning_pk and res.returns_rows:
            row = res.fetchone()
            last_id = int(row[0]) if row and row[0] is not None else 0
            return PostgresCursorAdapter([], rowcount=1 if row else 0, lastrowid=last_id)
        if res.returns_rows:
            keys = list(res.keys())
            rows = [PostgresRow(keys, tuple(r)) for r in res.fetchall()]
            return PostgresCursorAdapter(rows, rowcount=len(rows))
        return PostgresCursorAdapter([], rowcount=res.rowcount or 0)

    def executescript(self, sql_script: str) -> None:
        from sqlalchemy import text

        with self._lock:
            with self.engine.begin() as conn:
                conn.exec_driver_sql(sql_script)

    def commit(self) -> None:
        with self._lock:
            if self._tx_conn is not None:
                self._tx_conn.commit()
                self._tx_conn.close()
                self._tx_conn = None
                self._savepoint_depth = 0

    def rollback(self) -> None:
        with self._lock:
            if self._tx_conn is not None:
                self._tx_conn.rollback()
                self._tx_conn.close()
                self._tx_conn = None
                self._savepoint_depth = 0

    def close(self) -> None:
        with self._lock:
            if self._tx_conn is not None:
                self._tx_conn.close()
                self._tx_conn = None
            self.engine.dispose()


def create_postgres_engine(
    database_url: str,
    *,
    pool_size: int | None = None,
    max_overflow: int | None = None,
) -> Any:
    """Create a pooled SQLAlchemy Engine for PostgreSQL with health pre-ping and SSL."""
    from sqlalchemy import create_engine

    normalized = normalize_database_url(database_url)
    eff_pool_size = pool_size if pool_size is not None else int(os.getenv("BUILDCYCLE_PG_POOL_SIZE", "5"))
    eff_overflow = max_overflow if max_overflow is not None else int(os.getenv("BUILDCYCLE_PG_MAX_OVERFLOW", "10"))
    return create_engine(
        normalized,
        pool_pre_ping=True,
        pool_size=eff_pool_size,
        max_overflow=eff_overflow,
        pool_recycle=1800,
    )


def connect_postgres(
    database_url: str,
    *,
    pool_size: int | None = None,
    max_overflow: int | None = None,
) -> PostgresConnectionAdapter:
    """Create a PostgresConnectionAdapter backed by a pooled SQLAlchemy Engine."""
    engine = create_postgres_engine(database_url, pool_size=pool_size, max_overflow=max_overflow)
    return PostgresConnectionAdapter(engine, database_url)


def _is_pg_adapter(conn: Any) -> bool:
    return isinstance(conn, PostgresConnectionAdapter) or bool(getattr(conn, "_is_postgres_adapter", False))


def connection_lock(conn: Any) -> threading.RLock:
    """Return a re-entrant lock bound to a specific database connection."""
    if _is_pg_adapter(conn):
        return conn._lock
    key = id(conn)
    with _LOCK_GUARD:
        lock = _CONN_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _CONN_LOCKS[key] = lock
        return lock


def release_connection_lock(conn: Any) -> None:
    """Remove any lock entry associated with a closed connection."""
    key = id(conn)
    with _LOCK_GUARD:
        _CONN_LOCKS.pop(key, None)


def connect_sqlite(db_path: str | Path) -> sqlite3.Connection:
    """Create a configured SQLite connection with foreign keys and WAL (for file DBs)."""
    if is_postgres_url(db_path):
        raise ValueError("Refusing to open a PostgreSQL URL with sqlite3.connect().")
    path_str = str(db_path)
    if path_str != ":memory:" and not path_str.startswith("file:"):
        Path(path_str).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path_str, timeout=30.0, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    if path_str != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


@contextmanager
def transaction(conn: Any, immediate: bool = False) -> Iterator[Any]:
    """Execute a block inside an explicit transaction (supports SQLite and PostgreSQL)."""
    if _is_pg_adapter(conn):
        with conn._lock:
            if conn._tx_conn is not None:
                conn._savepoint_depth += 1
                sp_name = f"sp_nested_{conn._savepoint_depth}"
                conn._tx_conn.exec_driver_sql(f"SAVEPOINT {sp_name};")
                try:
                    yield conn
                    conn._tx_conn.exec_driver_sql(f"RELEASE SAVEPOINT {sp_name};")
                except Exception:
                    conn._tx_conn.exec_driver_sql(f"ROLLBACK TO SAVEPOINT {sp_name};")
                    conn._tx_conn.exec_driver_sql(f"RELEASE SAVEPOINT {sp_name};")
                    raise
                finally:
                    conn._savepoint_depth -= 1
            else:
                conn._tx_conn = conn.engine.connect()
                conn._tx_conn.begin()
                try:
                    yield conn
                    conn._tx_conn.commit()
                except Exception:
                    conn._tx_conn.rollback()
                    raise
                finally:
                    conn._tx_conn.close()
                    conn._tx_conn = None
                    conn._savepoint_depth = 0
        return

    with connection_lock(conn):
        if conn.in_transaction:
            sp_name = "sp_nested"
            conn.execute(f"SAVEPOINT {sp_name};")
            try:
                yield conn
                conn.execute(f"RELEASE SAVEPOINT {sp_name};")
            except Exception:
                conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name};")
                conn.execute(f"RELEASE SAVEPOINT {sp_name};")
                raise
        else:
            begin_sql = "BEGIN IMMEDIATE;" if immediate else "BEGIN;"
            conn.execute(begin_sql)
            try:
                yield conn
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise


def open_database_connection(db_path: str | Path = ":memory:") -> Any:
    """Open a PostgreSQL or SQLite connection without silently falling back on invalid DATABASE_URL."""
    if isinstance(db_path, Path):
        return connect_sqlite(db_path)
    cleaned = clean_database_target(db_path)
    if is_postgres_url(cleaned):
        return connect_postgres(cleaned)
    env_url = clean_database_target(os.getenv("DATABASE_URL", ""))
    if env_url and cleaned == env_url:
        raise ValueError(
            "DATABASE_URL is configured but is not a valid PostgreSQL URL (expected postgres:// or postgresql://); "
            "refusing to fall back to SQLite."
        )
    return connect_sqlite(db_path)


# Ensure `app.database.connection` and `backend.app.database.connection` resolve
# to the exact same module object so `_CONN_LOCKS` and adapter classes are never split.
for _alias in ("app.database.connection", "backend.app.database.connection"):
    sys.modules.setdefault(_alias, sys.modules[__name__])
