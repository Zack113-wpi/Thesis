"""Q63 (a): `capture restore-export` puts an exported case back into a new database."""

from __future__ import annotations

import copy
import json

import pytest
from typer.testing import CliRunner

import capture.cli as capture_cli
from capture.restore import RestoreError, read_export, restore_export, stored_rows
from capture.runtime import build_capture
from capture.store import CaptureStore
from capture.views import export_case, trace_text
from core.calllog import CallLogger
from core.config import REPO_ROOT
from core.embeddings import HashingEmbedder
from tests.capture_helpers import cand
from tests.fakes import FakeBackend
from tests.test_capture_loop import EXTRACTOR, SUMMARIZER, extraction, summary

P4 = REPO_ROOT / "data" / "cases" / "pump_low_flow" / "p4_e2e" / "capture_export.json"


@pytest.fixture(scope="module")
def p4() -> dict:
    return json.loads(P4.read_text(encoding="utf-8"))


@pytest.fixture
def store(tmp_path):
    s = CaptureStore.open(tmp_path / "capture.db")
    yield s
    s.conn.close()


def without_time(data: dict) -> dict:
    """As the export file holds it (enums as strings), without the export time."""
    return {k: v for k, v in json.loads(json.dumps(data)).items() if k != "exported_time"}


def test_a_restored_case_exports_exactly_as_it_was_exported(store, p4):
    result = restore_export(store, P4, HashingEmbedder())
    restored, exported = without_time(export_case(store, p4["case_id"])), without_time(p4)
    for r in exported["records"]:  # re-embedded with the embedder given
        assert r["embedding_model"] == "text-embedding-3-small"
        r["embedding_model"] = "hashing-256"
    assert restored == exported
    assert result.case_id == "pump-p101" and result.embedding_model == "hashing-256"
    assert result.exported_models == ["text-embedding-3-small"]
    assert result.skipped_relations == []
    assert result.counts == {
        "inputs": 22, "records": 80, "relations": 95, "status_events": result.counts["status_events"],
        "gaps": len(p4["gaps"]), "gap_events": sum(len(g["history"]) for g in p4["gaps"]),
        "questions": len(p4["questions"]), "summaries": len(p4["summaries"]),
        "vague_flags": 4, "proposals": 27, "merge_log": 310,
    }
    assert result.counts["status_events"] == sum(len(r["status_history"]) for r in p4["records"])


def test_new_ids_carry_on_after_the_restored_ones(store, p4):
    restore_export(store, p4, HashingEmbedder())
    assert store.next_id("R") == "R81"
    assert store.next_id("I") == "I23"
    assert store.next_id("Q") == f"Q{max(int(q['question_id'][1:]) for q in p4['questions']) + 1}"


def test_the_trace_reads_the_restored_proposals_and_merge_log(store, p4):
    restore_export(store, p4, HashingEmbedder())
    text = trace_text(store, CallLogger(store.conn), "R40")
    assert "LLM call(s) 37 are not in this database: the case was restored from an export" in text
    assert "pair_different" in text and '"llm_call_ids": [37]' in text


def test_capture_carries_on_with_a_restored_case(tmp_path, p4):
    db = tmp_path / "capture.db"
    seed = CaptureStore.open(db)
    restore_export(seed, p4, HashingEmbedder())
    seed.conn.close()

    backend = FakeBackend()
    backend.add(EXTRACTOR, extraction(cand("c1", "observation", "Seal flush line found partly blocked"))) \
        .add(SUMMARIZER, summary("Pump case, more."))
    app = build_capture(db, backend=backend, embedder=HashingEmbedder())
    result = app.pipeline.ingest("pump-p101", "Later, the seal flush line was found partly blocked.", "document")
    assert result.input_id == "I23"
    new = [r for r in app.store.get_case_records("pump-p101") if r.input_id == "I23"]
    assert [r.record_id for r in new] == ["R81"]
    assert app.store.get_summary("pump-p101", len(p4["summaries"]) + 1) is not None
    app.store.conn.close()


def test_a_database_that_holds_a_case_is_refused_and_left_as_it_was(store, p4):
    restore_export(store, p4, HashingEmbedder())
    before = stored_rows(store)
    with pytest.raises(RestoreError, match=r"not empty \(22 inputs, 80 records.*IDs would clash"):
        restore_export(store, p4, HashingEmbedder())
    assert stored_rows(store) == before


@pytest.mark.parametrize(("content", "message"), [
    ("not json", r"Can't read .* as JSON"),
    ("[1, 2]", r"not a capture export \(expected a JSON object\)"),
    ('{"case_id": "x", "records": []}', r"not a capture export: no inputs, gaps, questions, summaries"),
])
def test_a_file_that_is_not_an_export_is_refused(tmp_path, content, message):
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(RestoreError, match=message):
        read_export(path)


def test_an_export_without_records_or_with_two_cases_is_refused(store, p4):
    empty = {**p4, "records": []}
    with pytest.raises(RestoreError, match="has no records"):
        restore_export(store, empty, HashingEmbedder())
    mixed = copy.deepcopy(p4)
    mixed["records"][3]["case_id"] = "other-case"
    with pytest.raises(RestoreError, match="mixes cases: 'pump-p101' and 'other-case'"):
        restore_export(store, mixed, HashingEmbedder())
    assert stored_rows(store) == {}


def test_rows_that_do_not_fit_together_write_nothing(store, p4):
    broken = copy.deepcopy(p4)
    broken["records"][5]["input_id"] = "I999"  # no such input
    with pytest.raises(RestoreError, match="don't fit together .*nothing was written"):
        restore_export(store, broken, HashingEmbedder())
    assert stored_rows(store) == {}
    missing = copy.deepcopy(p4)
    del missing["records"][0]["content"]
    with pytest.raises(RestoreError, match="missing a field"):
        restore_export(store, missing, HashingEmbedder())
    assert stored_rows(store) == {}


def test_a_relation_to_a_record_outside_the_export_is_skipped_and_reported(store, p4):
    data = copy.deepcopy(p4)
    rel = next(rel for r in data["records"] for rel in r["relations"] if rel["target_kind"] == "record")
    rel["target_id"] = "R999"
    result = restore_export(store, data, HashingEmbedder())
    assert result.skipped_relations == [f"{rel['relation_id']} ({rel['source_record_id']} -> R999)"]
    assert result.counts["relations"] == 94
    held = store.conn.execute("SELECT COUNT(*) FROM relations WHERE relation_id = ?", (rel["relation_id"],))
    assert held.fetchone()[0] == 0
    assert store.next_id("L") == f"L{max(int(x['relation_id'][1:]) for r in p4['records'] for x in r['relations']) + 1}"


def test_records_are_embedded_once_with_the_case_as_context(store, p4):
    seen = []

    class Recording(HashingEmbedder):
        def embed(self, texts, context=None):
            seen.append((len(texts), context))
            return super().embed(texts, context)

    restore_export(store, p4, Recording())
    assert seen == [(80, {"case_id": "pump-p101", "purpose": "restore-export"})]
    assert store.embedding_models("pump-p101") == {"hashing-256"}


def test_the_cli_restores_into_a_new_database_and_refuses_a_second_time(tmp_path, monkeypatch):
    db = tmp_path / "restored.db"
    apps = []

    def build(path):
        apps.append(build_capture(path, backend=FakeBackend(), embedder=HashingEmbedder()))
        return apps[-1]

    monkeypatch.setattr(capture_cli, "_build", build)
    runner = CliRunner()
    first = runner.invoke(capture_cli.app, ["restore-export", str(P4), "--db", str(db)])
    assert first.exit_code == 0, first.output
    assert f"Restored case pump-p101 into {db}:" in first.output
    assert "80 records, 95 relations, 22 inputs" in first.output
    assert "4 vague flags, 27 proposals, 310 merge-log rows" in first.output
    assert ("records embedded with hashing-256 (the export's were embedded with text-embedding-3-small)"
            in first.output)

    again = runner.invoke(capture_cli.app, ["restore-export", str(P4), "--db", str(db)])
    assert again.exit_code == 1 and "The database is not empty" in again.output

    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    refused = runner.invoke(capture_cli.app, ["restore-export", str(bad), "--db", str(tmp_path / "other.db")])
    assert refused.exit_code == 1 and "not a capture export" in refused.output
    assert len(apps) == 2  # a bad file is refused before any database is opened
    for app in apps:
        app.store.conn.close()
