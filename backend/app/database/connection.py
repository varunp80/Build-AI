"""SQLite connection management with safe concurrency and transactional helpers."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

_LOCK_GUARD = threading.Lock()
_CONN_LOCKS: dict[int, threading.RLock] = {}


def connection_lock(conn: sqlite3.Connection) -> threading.RLock:
    """Return a re-entrant lock bound to a specific sqlite3.Connection."""
    key = id(conn)
    with _LOCK_GUARD:
        lock = _CONN_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _CONN_LOCKS[key] = lock
        return lock


def release_connection_lock(conn: sqlite3.Connection) -> None:
    """Remove any lock entry associated with a closed connection."""
    key = id(conn)
    with _LOCK_GUARD:
        _CONN_LOCKS.pop(key, None)


def connect_sqlite(db_path: str | Path) -> sqlite3.Connection:
    """Create a configured SQLite connection with foreign keys and WAL (for file DBs)."""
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
def transaction(conn: sqlite3.Connection, immediate: bool = False) -> Iterator[sqlite3.Connection]:
    """Execute a block inside an explicit SQLite transaction (supports nested savepoints)."""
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
