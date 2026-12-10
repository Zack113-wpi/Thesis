"""C7: the read-only retrieval API, tested on the C6 harness case (run 3).

The pump case is restored from `data/cases/pump_low_flow/captured_run3.json` with its
real IDs and statuses. Two small hand-built cases are added through Merge and linked to
it through `ProposalMerge.accept_links`, so `get_linked_cases` and `list_cases` have
something to compare.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import sqlite3
from pathlib import Path

import pytest
from pydantic import ValidationError

from capture.extractor import Confirmation
from capture.merge import Merge
from capture.proposals import LinkProposal, ProposalMerge
from capture.retrieval import (
    CaptureReader,
    RecordFilter,
    SearchUnavailableError,
    UnknownCaseError,
    UnknownRecordError,
)
from capture.schema import GapRule
from capture.store import CaptureStore
from capture.supervisor import Supervisor
from core.embeddings import HashingEmbedder
from core.render import render_record
from tests.capture_helpers import ask, cand, ingest
from tests.case_fixture import PUMP_RUN3, load_export

REPO = Path(__file__).resolve().parent.parent
PUMP = "pump-p101"
EXPORT = json.loads(PUMP_RUN3.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def db(tmp_path_factory) -> dict:
    """capture.db with the pump case and two linked cases; returns the path and the new IDs."""
    from capture.config import load_capture_config

    config = load_capture_config()
    path = tmp_path_factory.mktemp("c7") / "capture.db"
    store = CaptureStore.open(path)
    embedder = HashingEmbedder()
    load_export(store, PUMP_RUN3, embedder)
    merge = Merge(store, embedder, config.merge)
    links = ProposalMerge(store, Supervisor(store, config, embedder), config.questions)

    fan = ingest(store, merge, "fan-f2", [
        cand("c1", "observation", "Fan F-2 vibration rose at full load", raw_value="1.1 -> 3.0 mm/s"),
        cand("c2", "hypothesis", "Imbalance from dust build-up on the blades"),
        cand("c3", "turning_point", "Once the vibration tracked load rather than speed, imbalance was dropped"),
        cand("c4", "assumption", "The bearing was assumed to be fine", source="agent_inferred",
             status="needs_confirmation"),
    ]).created
    fan_tp, fan_assumption = fan[2], fan[3]
    qid = ask(store, "fan-f2", GapRule.needs_confirmation, fan_assumption)
    answer = store.add_input("fan-f2", "answer", "Yes, the bearing was fine.", question_id=qid)
    merge.confirm(answer, [Confirmation(record_id=fan_assumption, verdict="confirmed", note="yes")])

    valve = ingest(store, merge, "valve-v3", [
        cand("c1", "observation", "Control valve V-3 hunted around its setpoint"),
        cand("c2", "turning_point", "The hunting was read as a tuning problem, not a sticking valve",
             source="agent_inferred", status="needs_confirmation"),
    ]).created
    valve_tp = valve[1]

    fan_link = links.accept_links("fan-f2", [LinkProposal(
        source_record_id=fan_tp, type="differs_from", target_record_id="R40",
        reason="Both started as a mechanical fault; here load, not flow, was the cue.")],
        shown_case_ids=[PUMP], llm_call_id=0)
    pump_link = links.accept_links(PUMP, [LinkProposal(
        source_record_id="R40", type="similar_to", target_record_id=valve_tp,
        reason="Both dropped a mechanical explanation once the operating point was seen to matter.")],
        shown_case_ids=["valve-v3"], llm_call_id=0)
    assert fan_link.relation_ids and pump_link.relation_ids
    store.conn.close()
    return {"path": path, "fan_tp": fan_tp, "fan_assumption": fan_assumption, "valve_tp": valve_tp,
            "fan_link": fan_link.relation_ids[0], "pump_link": pump_link.relation_ids[0]}


@pytest.fixture
def reader(db):
    with CaptureReader(db["path"], embedder=HashingEmbedder()) as r:
        yield r


def _export_record(record_id: str) -> dict:
    return next(r for r in EXPORT["records"] if r["record_id"] == record_id)


# ---------------------------------------------------------------------------
# list_cases / get_case_summary
# ---------------------------------------------------------------------------


def test_list_cases_reports_completeness(reader):
    cases = {c.case_id: c for c in reader.list_cases()}
    assert list(cases) == ["fan-f2", PUMP, "valve-v3"]

    pump = cases[PUMP]
    assert (pump.record_count, pump.input_count) == (59, len(EXPORT["inputs"]) + 1)  # + the link proposal
    assert (pump.open_gaps, pump.asked_gaps, pump.answered_gaps) == (9, 0, 12)  # as in the run-3 report
    assert (pump.has_turning_points, pump.turning_point_count) == (True, 1)
    assert (pump.disputed_count, pump.needs_confirmation_count, pump.summary_version) == (16, 0, 11)

    valve = cases["valve-v3"]  # its only turning point still needs the expert's confirmation
    assert (valve.has_turning_points, valve.turning_point_count, valve.needs_confirmation_count) == (False, 1, 1)
    fan = cases["fan-f2"]  # one confirmation gap (made by the test helper, so never marked asked)
    assert (fan.open_gaps, fan.asked_gaps, fan.answered_gaps, fan.has_turning_points) == (1, 0, 0, True)


def test_case_summary_is_the_latest_version(reader):
    summary = reader.get_case_summary(PUMP)
    assert summary.version == 11 and summary.text == EXPORT["summary"]["text"]
    assert set(summary.cited_record_ids) <= {r["record_id"] for r in EXPORT["records"]}
    assert reader.get_case_summary("fan-f2") is None  # no summarizer in this test
    with pytest.raises(UnknownCaseError):
        reader.get_case_summary("no-such-case")


# ---------------------------------------------------------------------------
# get_timeline
# ---------------------------------------------------------------------------


def test_timeline_is_the_captured_case_in_sequence_order(reader):
    timeline = reader.get_timeline(PUMP)
    assert [r.record_id for r in timeline] == [r["record_id"] for r in EXPORT["records"]]
    assert [r.sequence for r in timeline] == sorted(r.sequence for r in timeline)
    for view in timeline:
        stored = _export_record(view.record_id)
        assert (view.content, view.raw_value, view.event_time, view.source, view.confidence, view.status) == (
            stored["content"], stored["raw_value"], stored["event_time"], stored["source"],
            stored["confidence"], stored["status"])
    r8 = next(r for r in timeline if r.record_id == "R8")
    assert r8.raw_value == "0.8 mm/s -> 2.4 mm/s over about three hours"


def test_timeline_filters(reader):
    hypotheses = reader.get_timeline(PUMP, item_types=["hypothesis"])
    assert hypotheses and {r.item_type for r in hypotheses} == {"hypothesis"}
    disputed = reader.get_timeline(PUMP, statuses=["disputed"])
    assert len(disputed) == 16
    assert all(re.match(r"(restates|near-duplicate of) R\d+", r.status_reason) for r in disputed)
    mixed = reader.get_timeline(PUMP, item_types=["observation", "action"], statuses=["active"])
    assert mixed and all(r.item_type in ("observation", "action") and r.status == "active" for r in mixed)
    assert reader.get_timeline(PUMP, sources=["agent_inferred"]) == []

    with pytest.raises(ValidationError):
        reader.get_timeline(PUMP, item_types=["hypotheses"])  # misspelt: raises, not an empty list
    with pytest.raises(ValidationError):
        reader.get_timeline(PUMP, statuses=[])
    with pytest.raises(TypeError):
        reader.get_timeline(PUMP, item_types="hypothesis")
    with pytest.raises(UnknownCaseError):
        reader.get_timeline("no-such-case")


def test_disputed_and_revised_records_carry_their_status_and_reason(reader):
    r30, r39, r48 = reader.get_records(["R30", "R39", "R48"])
    assert r30.status == "disputed" and r30.status_reason.startswith("restates R19 (pair checker:")
    assert r48.status == "disputed" and r48.status_reason == "near-duplicate of R23"
    assert r39.status == "revised"
    assert [(rel.type, rel.source_record_id) for rel in r39.referenced_by] == [("revises", "R40")]
    # Shown as the agents see records: source, confidence and status are always there.
    assert "· expert_testimony · confidence: unstated · disputed]" in render_record(1, r30)


def test_relations_are_given_in_both_directions(reader):
    r19, r26, r40 = reader.get_records(["R19", "R26", "R40"])
    assert ("alternative_to", "R19") in [(rel.type, rel.target_id) for rel in r26.relations]
    assert {"R26", "R27"} <= {rel.source_record_id for rel in r19.referenced_by if rel.type == "alternative_to"}
    answers = [rel for rel in r40.relations if rel.type == "answers"]
    assert [(rel.target_id, rel.target_kind) for rel in answers] == [("Q5", "question")]


# ---------------------------------------------------------------------------
# get_turning_points / get_records
# ---------------------------------------------------------------------------


def test_turning_points(reader, db):
    [tp] = reader.get_turning_points(PUMP)
    assert tp.record_id == "R40" and tp.frame_before.startswith("Fairly sure it was alignment")
    assert tp.frame_after == "Wasn't sure of anything for a while." and tp.trigger == "unknown"

    everywhere = reader.get_turning_points()
    assert [(r.case_id, r.record_id) for r in everywhere] == [
        ("fan-f2", db["fan_tp"]), (PUMP, "R40"), ("valve-v3", db["valve_tp"])]
    unconfirmed = reader.get_turning_points(filters={"statuses": ["needs_confirmation"]})
    assert [r.record_id for r in unconfirmed] == [db["valve_tp"]]
    assert [r.record_id for r in reader.get_turning_points(filters=RecordFilter(case_ids=("fan-f2",)))] == [
        db["fan_tp"]]

    with pytest.raises(ValueError):
        reader.get_turning_points(filters={"item_types": ["cue"]})
    with pytest.raises(ValueError):
        reader.get_turning_points(PUMP, filters={"case_ids": ["fan-f2"]})
    with pytest.raises(ValidationError):
        reader.get_turning_points(filters={"colour": ["red"]})


def test_get_records_keeps_the_order_asked_and_rejects_unknown_ids(reader, db):
    assert [r.record_id for r in reader.get_records(["R40", "R1", "R40"])] == ["R40", "R1", "R40"]
    assert reader.get_records([]) == []
    with pytest.raises(UnknownRecordError) as err:
        reader.get_records(["R1", "R999", "G1"])
    assert err.value.record_ids == ["R999", "G1"]

    [assumption] = reader.get_records([db["fan_assumption"]])
    assert (assumption.source, assumption.status, assumption.confirmed_by_expert) == (
        "agent_inferred", "active", True)
    assert "agent_inferred · confirmed by expert" in render_record(1, assumption,
                                                                   confirmed=assumption.confirmed_by_expert)
    assert not any(r.confirmed_by_expert for r in reader.get_timeline(PUMP))


# ---------------------------------------------------------------------------
# get_linked_cases
# ---------------------------------------------------------------------------


def test_linked_cases_in_both_directions_with_reasons(reader, db):
    links = reader.get_linked_cases(PUMP)
    assert [(link.relation, link.direction, link.record_id, link.other_case_id, link.other_record_id)
            for link in links] == [
        ("differs_from", "incoming", "R40", "fan-f2", db["fan_tp"]),
        ("similar_to", "outgoing", "R40", "valve-v3", db["valve_tp"]),
    ]
    assert links[0].reason.startswith("Both started as a mechanical fault")
    assert [link.relation_id for link in reader.get_linked_cases(PUMP, relation="similar_to")] == [db["pump_link"]]

    [fan] = reader.get_linked_cases("fan-f2")
    assert (fan.direction, fan.other_case_id, fan.relation_id) == ("outgoing", PUMP, db["fan_link"])
    with pytest.raises(ValueError):
        reader.get_linked_cases(PUMP, relation="supports")


# ---------------------------------------------------------------------------
# search_records
# ---------------------------------------------------------------------------


def test_search_ranks_by_similarity_and_applies_filters(reader):
    hits = reader.search_records("crackling noise from the suction side like gravel going through the casing")
    assert hits[0].record.record_id == "R57" and len(hits) == 10
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)

    alternatives = reader.search_records("a smaller impeller", filters={"item_types": ["alternative"]}, k=3)
    assert [h.record.record_id for h in alternatives][0] == "R26"
    assert all(h.record.item_type == "alternative" for h in alternatives)
    only_fan = reader.search_records("vibration", filters={"case_ids": ["fan-f2"]}, k=50)
    assert {h.record.case_id for h in only_fan} == {"fan-f2"}

    with pytest.raises(UnknownCaseError):
        reader.search_records("vibration", filters={"case_ids": ["no-such-case"]})
    with pytest.raises(ValueError):
        reader.search_records("   ")


def test_search_needs_an_embedder_of_the_stored_model(db):
    with CaptureReader(db["path"]) as no_embedder, pytest.raises(SearchUnavailableError):
        no_embedder.search_records("vibration")
    with CaptureReader(db["path"], embedder=HashingEmbedder(dim=128)) as other_model:
        with pytest.raises(SearchUnavailableError, match="hashing-256"):
            other_model.search_records("vibration")


# ---------------------------------------------------------------------------
# read-only
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("statement", [
    "INSERT INTO merge_log (input_id, record_id, decision, details, created_time) VALUES ('I1', 'R1', 'x', '{}', 'now')",
    "INSERT INTO status_events (record_id, status, reason, input_id, created_time) "
    "VALUES ('R30', 'active', 'tutor', 'I1', 'now')",
    "CREATE TABLE tutor_notes (note TEXT)",
    "DELETE FROM id_counters",
])
def test_writes_through_the_retrieval_connection_fail(reader, statement):
    with pytest.raises(sqlite3.OperationalError, match="readonly|read-only"):
        reader._conn.execute(statement)


def test_writes_fail_even_with_query_only_switched_off(reader):
    reader._conn.execute("PRAGMA query_only = OFF")  # mode=ro still refuses
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        reader._conn.execute("DELETE FROM id_counters")


def test_the_api_leaves_capture_db_byte_for_byte_unchanged(db):
    before = hashlib.sha256(db["path"].read_bytes()).hexdigest()
    with CaptureReader(db["path"], embedder=HashingEmbedder()) as r:
        r.list_cases()
        r.get_case_summary(PUMP)
        r.get_timeline(PUMP)
        r.get_turning_points()
        r.get_linked_cases(PUMP)
        r.search_records("vibration")
        r.get_records(["R1"])
    assert hashlib.sha256(db["path"].read_bytes()).hexdigest() == before


def test_reader_refuses_a_missing_or_foreign_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        CaptureReader(tmp_path / "missing.db")
    other = tmp_path / "tutor.db"
    sqlite3.connect(other).execute("CREATE TABLE sessions (id TEXT)").connection.commit()
    with pytest.raises(ValueError, match="not a capture database"):
        CaptureReader(other)
    assert not (tmp_path / "missing.db").exists()  # mode=ro never creates the file


def test_views_are_frozen(reader):
    [r1] = reader.get_records(["R1"])
    with pytest.raises(ValidationError):
        r1.status = "active"


# ---------------------------------------------------------------------------
# import boundary: the tutor reads capture data only through capture.retrieval
# ---------------------------------------------------------------------------

ALLOWED = "capture.retrieval"


def _docstrings(tree: ast.AST) -> set[int]:
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                out.add(id(first.value))
    return out


def boundary_violations(source: str) -> list[str]:
    """Imports of capture modules other than capture.retrieval, and strings that name capture.db
    or a capture module (an importlib or sqlite3 back door). Docstrings may mention them."""
    tree = ast.parse(source)
    skip = _docstrings(tree)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [f"line {node.lineno}: import {a.name}" for a in node.names
                    if (a.name == "capture" or a.name.startswith("capture.")) and a.name != ALLOWED]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                if "capture" in module.split("."):
                    out.append(f"line {node.lineno}: relative import of {module}")
            elif module == "capture":
                out += [f"line {node.lineno}: from capture import {a.name}" for a in node.names if a.name != "retrieval"]
            elif module.startswith("capture.") and module != ALLOWED:
                out.append(f"line {node.lineno}: from {module} import ...")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
            if "capture.db" in node.value:
                out.append(f"line {node.lineno}: names capture.db")
            elif re.fullmatch(r"capture(\.\w+)+", node.value) and node.value != ALLOWED:
                out.append(f"line {node.lineno}: names module {node.value}")
    return out


def test_tutor_modules_respect_the_boundary():
    files = sorted((REPO / "tutor").rglob("*.py"))
    assert files, "tutor/ has no Python files"
    found = {str(f.relative_to(REPO)): boundary_violations(f.read_text(encoding="utf-8")) for f in files}
    assert {f: v for f, v in found.items() if v} == {}


@pytest.mark.parametrize("source", [
    "import capture.store",
    "import capture",
    "from capture.schema import ItemType",
    "from capture import store",
    "from capture import retrieval, merge",
    "from ..capture import store",
    "import importlib\nimportlib.import_module('capture.store')",
    "import sqlite3\nsqlite3.connect('data/db/capture.db')",
    "PATH = 'capture.db'",
])
def test_the_boundary_check_catches_back_doors(source):
    assert boundary_violations(source)


@pytest.mark.parametrize("source", [
    "from capture.retrieval import CaptureReader, ItemType",
    "from capture import retrieval",
    "import capture.retrieval as retrieval",
    '"""Reads capture.db through capture.retrieval only."""',
    "import sqlite3\nsqlite3.connect('data/db/tutor.db')",
])
def test_the_boundary_check_allows_the_retrieval_module(source):
    assert boundary_violations(source) == []


# ---------------------------------------------------------------------------
# live: search with the real embedding model
# ---------------------------------------------------------------------------


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")
def test_live_search_finds_records_by_meaning(tmp_path):
    from core.config import load_env
    from core.embeddings import OpenAIEmbedder
    from core.model_config import load_models_config

    load_env()
    embedder = OpenAIEmbedder(load_models_config())  # no call log: nothing is written for the query
    path = tmp_path / "capture.db"
    store = CaptureStore.open(path)
    load_export(store, PUMP_RUN3, embedder)
    store.conn.close()
    with CaptureReader(path, embedder=embedder) as r:
        hits = r.search_records("the pump sounded like it had stones in it", k=3)
        alternatives = r.search_records("other ways to fix it for good", filters={"item_types": ["alternative"]}, k=2)
    assert "R57" in [h.record.record_id for h in hits]
    assert {h.record.record_id for h in alternatives} == {"R26", "R27"}
