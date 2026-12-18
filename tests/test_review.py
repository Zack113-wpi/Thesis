"""P2: the reviewer flag for context released with a later check's answer, and the review sheet."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from capture.retrieval import CaptureReader, InputKind, RecordView
from capture.store import CaptureStore
from core.config import REPO_ROOT
from core.embeddings import HashingEmbedder
from tests.case_fixture import load_export
from tests.test_compiler import backend, compile_with
from tests.tutor_fixture import build_capture_db
from tutor.cli import app
from tutor.lesson import Lesson, ReleasedItem, load_lesson
from tutor.review import (
    find_compile_report,
    late_check_flags,
    local_compile_report,
    review_sheet,
    stage_start_flags,
)

T8_E2E = REPO_ROOT / "data" / "cases" / "pump_low_flow" / "t8_e2e"
T8_V2 = load_lesson(T8_E2E / "pump_p101_e2e.json")
MOCK = load_lesson(REPO_ROOT / "data" / "lessons" / "pump_low_flow_mock.json")


@pytest.fixture(scope="module")
def t8_db(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("t8_review") / "capture.db"
    store = CaptureStore.open(path)
    load_export(store, T8_E2E / "capture_export.json", HashingEmbedder())
    store.conn.close()
    return path


@pytest.fixture(scope="module")
def t8_records(t8_db) -> dict[str, RecordView]:
    with CaptureReader(t8_db) as r:
        return {v.record_id: v for v in r.get_timeline(T8_V2.case_id)}


@pytest.fixture(scope="module")
def ref_db(tmp_path_factory) -> Path:
    return build_capture_db(tmp_path_factory.mktemp("ref_review") / "capture.db")


@pytest.fixture(scope="module")
def ref_records(ref_db) -> dict[str, RecordView]:
    with CaptureReader(ref_db) as r:
        return {v.record_id: v for v in r.get_timeline(MOCK.case_id)}


def _item(rec: RecordView, item_id: str) -> ReleasedItem:
    return ReleasedItem(item_id=item_id, text=rec.content, source=rec.source, confidence=rec.confidence,
                        status=rec.status, source_record_id=rec.record_id)


def _t8_v1(records: dict[str, RecordView]) -> Lesson:
    """The T8 lesson as compiled: R24-R26 released at the stage start, not in the flow check (before Q49)."""
    stage = T8_V2.stages[0]
    flow = next(c for c in stage.requestable_checks if c.check_id == "s1-pump-flow-reading")
    checks = [c.model_copy(update={"more_source_record_ids": []}) if c is flow else c
              for c in stage.requestable_checks]
    start = [_item(records[r], f"s1-{n}") for n, r in enumerate(flow.more_source_record_ids, start=1)]
    stage = stage.model_copy(update={"released_at_start": start, "requestable_checks": checks})
    return T8_V2.model_copy(update={"stages": [stage]})


def test_the_t8_lesson_as_compiled_is_flagged_and_q49s_edit_is_not(t8_records):
    assert stage_start_flags(T8_V2, t8_records) == []
    flags = stage_start_flags(_t8_v1(t8_records), t8_records)
    assert [f.split(",")[0] for f in flags] == ["R24", "R25", "R26"]
    assert all("came from the same answer (I2) as check s1-pump-flow-reading (R28)" in f for f in flags)
    assert all(t8_records[r].input_kind == InputKind.answer for r in ("R24", "R28"))


def test_only_an_answer_counts_not_a_whole_document(t8_records):
    as_document = {rid: r.model_copy(update={"input_kind": InputKind.document}) for rid, r in t8_records.items()}
    assert stage_start_flags(_t8_v1(t8_records), as_document) == []


def _shared(records: dict[str, RecordView], rids: tuple[str, ...]) -> dict[str, RecordView]:
    """The records, with `rids` made to come from one answer, I99."""
    return {rid: (r.model_copy(update={"input_kind": InputKind.answer, "input_id": "I99"}) if rid in rids else r)
            for rid, r in records.items()}


def test_a_check_counts_only_while_the_novice_has_still_to_ask_for_it(ref_records):
    s1, s2 = MOCK.stages
    start_s2, s1_check, s2_check = s2.released_at_start[0].source_record_id, "R14", "R21"
    assert s1_check in s1.requestable_checks[0].source_record_ids and s2_check in s2.requestable_checks[0].source_record_ids
    # Stage s2's start item and a stage s1 check: s1's check could be asked for before s2 started.
    assert stage_start_flags(MOCK, _shared(ref_records, (start_s2, s1_check))) == []
    # ... and a check of its own stage could not.
    flags = stage_start_flags(MOCK, _shared(ref_records, (start_s2, s2_check)))
    assert len(flags) == 1 and flags[0].startswith(f"{start_s2}, released at stage s2's start")
    assert "check s2-valve (R21)" in flags[0]
    # A brief item counts against every stage's checks.
    brief = MOCK.brief.released[0].source_record_id
    flags = stage_start_flags(MOCK, _shared(ref_records, (brief, s2_check)))
    assert len(flags) == 1 and flags[0].startswith(f"{brief}, released at the brief")


def test_the_compiler_adds_the_flag_to_its_report(t8_db):
    result = compile_with(t8_db, backend(1), "pump-p101")
    starts = [i.source_record_id for i in result.lesson.stages[0].released_at_start]
    assert {"R24", "R25", "R26"} <= set(starts)
    flagged = [f for f in result.flags if "came from the same answer" in f]
    assert [f.split(",")[0] for f in flagged] == ["R24", "R25", "R26"]
    assert flagged == stage_start_flags(result.lesson, result.assignment.records)


def test_the_sheets_late_check_flags_are_the_compilers(ref_db):
    result = compile_with(ref_db, backend(2), "pump-p101-ref")
    compiler = [f for f in result.flags if "comes after turning point" in f]
    sheet = [f for s in result.lesson.stages for f in late_check_flags(s, result.assignment.records)]
    assert sheet == compiler and len(sheet) == 4


def test_the_review_sheet(ref_db):
    with CaptureReader(ref_db) as reader:
        text = review_sheet(MOCK, reader, "data/lessons/pump_low_flow_mock.json", "capture.db")
    assert text.startswith("# Review sheet: pump_low_flow_mock v1")
    for part in ("(NOT reviewed); case `pump-p101-ref`, read from `capture.db` (35 records).",
                 "No compile report found", "**Structural checks:** all pass.",
                 "**Released context from the same answer as a later check (P2):** none.",
                 "**Checks from after the turning point:** 4:", "- [ ] Nothing in the brief or at a stage start",
                 "## Brief (shown at the session start)", "## Stage s1", "## Stage s2",
                 "| s1-operating-conditions | **", "| s2-valve | **", "| yes |", "**Hints:**",
                 "## Closing and exclusions",
                 "`tutor lesson approve data/lessons/pump_low_flow_mock.json --capture-db capture.db`"):
        assert part in text, part
    assert text.count("| yes |") == len(MOCK.stages)


def test_a_sheet_for_a_case_not_in_the_database(t8_db):
    with CaptureReader(t8_db) as reader:
        text = review_sheet(MOCK, reader, "mock.json", "other.db")
    assert "(case NOT FOUND)" in text and "[unknown_case]" in text


def test_the_lesson_sheet_command(ref_db, tmp_path):
    out = tmp_path / "sheet.md"
    result = CliRunner().invoke(app, ["lesson", "sheet", "pump_p101_ref", "--capture-db", str(ref_db),
                                      "--out", str(out)])
    assert result.exit_code == 0, result.output
    text = out.read_text(encoding="utf-8")
    assert "Lesson file `data/lessons/pump_p101_ref.json`" in text
    assert f"read from `{ref_db.name}`" in text and str(tmp_path) not in text  # no local paths
    assert "Compile report: `reports/t6_compile_pump_p101_ref.md`" in text
    missing = CliRunner().invoke(app, ["lesson", "sheet", "pump_p101_ref", "--capture-db", str(tmp_path / "no.db")])
    assert missing.exit_code == 1


def test_find_compile_report():
    assert find_compile_report("pump_p101", REPO_ROOT / "reports") == "reports/t6_compile_pump_p101.md"
    assert find_compile_report("pump_p101_e2e", REPO_ROOT / "reports") == "reports/t8_compile_pump_p101_e2e.md"
    assert find_compile_report("pump_p101_handbuilt", REPO_ROOT / "reports") is None


def test_a_compile_report_next_to_the_lesson_comes_first(tmp_path):
    lesson = tmp_path / "pump_p101_e2e.json"
    assert local_compile_report(lesson, 3) is None
    (tmp_path / "compile_report.md").write_text("first compile")
    assert local_compile_report(lesson, 3) == tmp_path / "compile_report.md"
    (tmp_path / "compile_report_v3.md").write_text("after a follow-up")
    assert local_compile_report(lesson, 3) == tmp_path / "compile_report_v3.md"
