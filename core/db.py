"""SQLite helpers shared by capture.db and tutor.db."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def connect(path: str | Path, read_only: bool = False) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys on and dict-like rows.

    `read_only=True` opens the file with mode=ro, so any write raises an error.
    Use ":memory:" for an in-memory database (tests).
    """
    if str(path) == ":memory:":
        if read_only:
            raise ValueError("an in-memory database cannot be opened read-only")
        conn = sqlite3.connect(":memory:")
    else:
        p = Path(path)
        if read_only:
            conn = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def append_only_triggers(table: str) -> str:
    """SQL that makes `table` append-only: any UPDATE or DELETE aborts."""
    return f"""
CREATE TRIGGER IF NOT EXISTS {table}_no_update BEFORE UPDATE ON {table}
BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END;
CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table}
BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END;
"""


def now_iso() -> str:
    """Current UTC time as an ISO 8601 string (millisecond precision)."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")
