"""P1: the CSV export of a database (core/export.py, scripts/export_logs.py)."""

from __future__ import annotations

import csv
import importlib.util
import sqlite3
from pathlib import Path

import pytest

from capture.store import CaptureStore
from core.calllog import CallLogger
from core.embeddings import HashingEmbedder
from core.export import INDEX_FILE, export_db
from tests.case_fixture import PUMP_RUN3, load_export
from tutor.store import TutorStore

REPO = Path(__file__).resolve().parent.parent


def _log_call(conn: sqlite3.Connection, agent: str) -> None:
    CallLogger(conn).log(
        agent=agent, model="m", base_url="https://example.invalid/v1", prompt_file="prompts/x.md",
        prompt_sha="abc", messages=[{"role": "user", "content": 'a prompt, with "quotes"\nand a new line'}],
        raw_output='{"labels": ["x"]}', parsed_output={"labels": ["x"]}, status="ok", error="",
        attempt=1, input_tokens=10, cached_tokens=0, output_tokens=5, reasoning_tokens=0, latency_ms=7,
        context={"session_id": "S1"})


@pytest.fixture(scope="module")
def capture_db(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("export") / "capture.db"
    store = CaptureStore.open(path)
    load_export(store, PUMP_RUN3, HashingEmbedder())
    _log_call(store.conn, "capture.extractor")
    store.conn.close()
    return path


def _read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _db_rows(db: Path, table: str, columns: list[str]) -> list[list[str]]:
    conn = sqlite3.connect(db)
    try:
        select = ", ".join(f'"{c}"' for c in columns)
        return [["" if v is None else str(v) for v in r]
                for r in conn.execute(f'SELECT {select} FROM "{table}" ORDER BY rowid')]
    finally:
        conn.close()


def test_every_table_is_written_with_its_rows_and_values(capture_db, tmp_path):
    tables = export_db(capture_db, tmp_path / "out")
    conn = sqlite3.connect(capture_db)
    names = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}
    conn.close()
    assert {t.table for t in tables} == names
    assert {p.stem for p in (tmp_path / "out").glob("*.csv")} == names | {INDEX_FILE[:-4]}
    for t in tables:
        rows = _read(tmp_path / "out" / f"{t.table}.csv")
        assert len(rows) == t.rows
        assert [list(r.values()) for r in rows] == _db_rows(capture_db, t.table, t.columns), t.table
    assert next(t for t in tables if t.table == "records").rows == len(_db_rows(capture_db, "records", ["record_id"])) > 0


def test_embeddings_are_never_written_and_the_index_says_so(capture_db, tmp_path):
    tables = {t.table: t for t in export_db(capture_db, tmp_path / "out", full=True)}
    assert "embedding" in tables["records"].left_out
    header = list(_read(tmp_path / "out" / "records.csv")[0])
    assert "embedding" not in header and "record_id" in header and "raw_value" in header
    index = {r["table"]: r for r in _read(tmp_path / "out" / INDEX_FILE)}
    assert index["records"]["columns_left_out"] == "embedding"
    assert index["records"]["rows"] == str(tables["records"].rows)


def test_prompts_and_raw_outputs_only_with_full(capture_db, tmp_path):
    short = {t.table: t for t in export_db(capture_db, tmp_path / "short")}["llm_calls"]
    assert short.left_out == ["messages", "raw_output"]
    row = _read(tmp_path / "short" / "llm_calls.csv")[-1]
    assert "messages" not in row and row["parsed_output"] == '{"labels": ["x"]}' and row["input_tokens"] == "10"

    full = {t.table: t for t in export_db(capture_db, tmp_path / "full", full=True)}["llm_calls"]
    assert full.left_out == []
    row = _read(tmp_path / "full" / "llm_calls.csv")[-1]
    assert row["raw_output"] == '{"labels": ["x"]}' and 'with \\"quotes\\"\\nand a new line' in row["messages"]


def test_a_tutor_database_exports_too(tmp_path):
    store = TutorStore.open(tmp_path / "tutor.db")
    _log_call(store.conn, "tutor.frame_classifier")
    store.conn.close()
    tables = {t.table: t for t in export_db(tmp_path / "tutor.db", tmp_path / "out")}
    assert {"sessions", "turns", "policy_decisions", "tp_outcomes", "llm_calls"} <= set(tables)
    assert tables["sessions"].rows == 0 and _read(tmp_path / "out" / "sessions.csv") == []
    assert tables["llm_calls"].rows == 1


def test_the_database_is_opened_read_only(capture_db, tmp_path):
    before = capture_db.read_bytes()
    export_db(capture_db, tmp_path / "out")
    assert capture_db.read_bytes() == before
    with pytest.raises(FileNotFoundError):
        export_db(tmp_path / "missing.db", tmp_path / "out2")


def test_the_script(capture_db, tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("export_logs", REPO / "scripts" / "export_logs.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert script.main([]) == 2
    assert script.main([str(tmp_path / "missing.db"), str(tmp_path / "x")]) == 1
    assert script.main([str(capture_db), str(tmp_path / "out"), "--full"]) == 0
    assert "Wrote" in capsys.readouterr().out
    assert "messages" in _read(tmp_path / "out" / "llm_calls.csv")[0]
