"""Export a capture or tutor database to CSV, one file per table, for analysis outside SQLite.

    python scripts/export_logs.py <db> <folder> [--full]

The database is opened read-only. Every table is written in rowid order, with a header row, as
UTF-8 CSV. JSON columns stay JSON text. Two kinds of column are left out:
- BLOB columns (the stored embeddings), always;
- in `llm_calls`, the prompt (`messages`) and the raw output (`raw_output`), unless `full` is set.
  The parsed output, tokens, latency and context are always written.

`_tables.csv` lists each table with its row count and the columns left out.
"""

from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass
from pathlib import Path

LEFT_OUT_UNLESS_FULL = {"llm_calls": ("messages", "raw_output")}
INDEX_FILE = "_tables.csv"


@dataclass
class TableExport:
    table: str
    rows: int
    columns: list[str]
    left_out: list[str]


def _blob_columns(conn: sqlite3.Connection, table: str, columns: list[str]) -> set[str]:
    """Columns declared BLOB, or holding a blob in any row (SQLite types are per value)."""
    declared = {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")') if "BLOB" in (r[2] or "").upper()}
    found = {c for c in columns if c not in declared and conn.execute(
        f'SELECT 1 FROM "{table}" WHERE typeof("{c}") = \'blob\' LIMIT 1').fetchone()}
    return declared | found


def export_db(db: str | Path, folder: str | Path, full: bool = False) -> list[TableExport]:
    """Write one CSV per table of `db` into `folder` (created if needed), plus `_tables.csv`."""
    db, folder = Path(db), Path(folder)
    if not db.exists():
        raise FileNotFoundError(f"No database at {db}.")
    folder.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(f"file:{db.resolve()}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        out = []
        for table in tables:
            columns = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
            drop = _blob_columns(conn, table, columns)
            if not full:
                drop |= set(LEFT_OUT_UNLESS_FULL.get(table, ())) & set(columns)
            keep = [c for c in columns if c not in drop]
            select = ", ".join(f'"{c}"' for c in keep) or "NULL"
            rows = conn.execute(f'SELECT {select} FROM "{table}" ORDER BY rowid').fetchall()
            with open(folder / f"{table}.csv", "w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(keep)
                w.writerows(rows)
            out.append(TableExport(table, len(rows), keep, [c for c in columns if c in drop]))
        with open(folder / INDEX_FILE, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["table", "rows", "columns_left_out"])
            w.writerows([t.table, t.rows, " ".join(t.left_out)] for t in out)
        return out
    finally:
        conn.close()
