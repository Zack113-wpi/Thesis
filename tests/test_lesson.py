"""T1: the lesson schema, the fixture case loaded through Merge, the mock lesson and its checks.

The fixture case (data/cases/pump_low_flow/reference_case.yaml) is loaded into a fresh capture.db
through Merge, so the mock lesson's record IDs are real and are read back through retrieval.
Every structural check is shown to pass on the mock lesson and to fail on a broken copy.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from capture.config import load_capture_config
from capture.fixtures import CaseFileError, load_case_file
from capture.merge import Merge
from capture.retrieval import CaptureReader
from capture.store import CaptureStore
from core.config import REPO_ROOT
from core.embeddings import HashingEmbedder
from tests.case_fixture import PUMP_RUN3, load_export
from tutor.cli import app
from tutor.lesson import Lesson, check_lesson, key_terms_in, load_lesson, save_lesson

CASE_FILE = REPO_ROOT / "data/cases/pump_low_flow/reference_case.yaml"
LESSON_FILE = REPO_ROOT / "data/lessons/pump_low_flow_mock.json"
LESSON = json.loads(LESSON_FILE.read_text(encoding="utf-8"))

OTHER_CASE = """
case_id: other-case
inputs:
  - kind: document
    text: A short unrelated account.
    records:
      - {temp_id: c1, item_type: reflection, content: Check the simple things first., source: expert_testimony}
"""


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def capture_db(tmp_path_factory) -> dict:
    tmp = tmp_path_factory.mktemp("t1")
    path = tmp / "capture.db"
    store = CaptureStore.open(path)
    merge = Merge(store, HashingEmbedder(), load_capture_config().merge)
    loaded = load_case_file(store, merge, CASE_FILE)
    other = load_case_file(store, merge, _write(tmp, "other.yaml", OTHER_CASE))
    store.conn.close()
    return {"path": path, "loaded": loaded, "other_record": other.temp_ids["c1"]}


@pytest.fixture
def reader(capture_db):
    with CaptureReader(capture_db["path"]) as r:
        yield r


def _codes(lesson_dict: dict, reader: CaptureReader) -> set[str]:
    return {p.code for p in check_lesson(Lesson.model_validate(lesson_dict), reader)}


# ---------------------------------------------------------------------------
# The fixture case, through Merge
# ---------------------------------------------------------------------------


def test_fixture_case_loads_through_merge_with_the_ids_the_lesson_uses(capture_db, reader):
    loaded = capture_db["loaded"]
    assert loaded.case_id == "pump-p101-ref" and len(loaded.input_ids) == 1
    assert loaded.temp_ids == {f"c{n}": f"R{n}" for n in range(1, 36)}
    timeline = reader.get_timeline("pump-p101-ref")
    assert [r.record_id for r in timeline] == [f"R{n}" for n in range(1, 36)]  # file order is time order
    assert {r.status for r in timeline} == {"active"}
    tp1, tp2 = reader.get_records(["R16", "R23"])
    assert (tp1.trigger, tp2.trigger) == ("R15", "R22")
    assert [rel.source_record_id for rel in tp1.referenced_by if rel.type == "triggered"] == ["R15"]
    assert LESSON["case_id"] == loaded.case_id


def test_loading_a_case_twice_fails(capture_db):
    store = CaptureStore.open(capture_db["path"])
    with pytest.raises(CaseFileError, match="already in this database"):
        load_case_file(store, Merge(store, HashingEmbedder(), load_capture_config().merge), CASE_FILE)
    store.conn.close()


@pytest.mark.parametrize("records, message", [
    ("- {temp_id: c1, item_type: hypothesis, content: Worn impeller,"
     " relations: [{type: supports, target: R999, note: x}]}", "relation_dropped"),
    ("- {temp_id: c1, item_type: turning_point, content: Changed view, trigger: c9,"
     " frame_before: a, frame_after: b, behavior_change: c}", "trigger_unresolved"),
    ("- {temp_id: c1, item_type: observation, content: Pressure fell}\n"
     "      - {temp_id: c2, item_type: observation, content: Pressure fell}", "disputed"),
    ("- {temp_id: c1, item_type: hypothesis, content: '  '}", "rejected"),
    ("- {temp_id: c1, item_type: hypothesis, content: Worn impeller, raw_value: 5 bar}", "coerced"),
    ("- {temp_id: c1, item_type: guess, content: Worn impeller}", "unknown item_type 'guess'"),
])
def test_case_files_merge_would_change_are_refused(tmp_path, store, merge, records, message):
    records = records.replace("{temp_id", "{source: expert_testimony, temp_id")
    text = f"case_id: broken\ninputs:\n  - kind: document\n    text: t\n    records:\n      {records}\n"
    with pytest.raises(CaseFileError, match=message):
        load_case_file(store, merge, _write(tmp_path, "broken.yaml", text))


def test_malformed_case_files_are_refused(tmp_path, store, merge):
    with pytest.raises(CaseFileError, match="case_id and inputs"):
        load_case_file(store, merge, _write(tmp_path, "a.yaml", "inputs: []\n"))
    with pytest.raises(CaseFileError, match="one of text / text_file"):
        load_case_file(store, merge, _write(tmp_path, "b.yaml",
                                            "case_id: x\ninputs:\n  - kind: document\n    records: [{temp_id: c1}]\n"))


# ---------------------------------------------------------------------------
# The mock lesson
# ---------------------------------------------------------------------------


def test_mock_lesson_passes_every_check(reader):
    lesson = load_lesson(LESSON_FILE)
    assert check_lesson(lesson, reader) == []
    assert 2 <= len(lesson.stages) <= 3 and not lesson.reviewed
    assert [sum(c.is_trigger for c in s.requestable_checks) for s in lesson.stages] == [1, 1]


def test_mock_lesson_places_every_record_of_the_case(reader):
    """Every record is released, requestable, held back or in the closing (the T6 compiler rule)."""
    lesson = load_lesson(LESSON_FILE)
    case_ids = {r.record_id for r in reader.get_timeline(lesson.case_id)}
    assert lesson.referenced_record_ids() == case_ids


def test_lesson_round_trips_with_the_spec_field_names(tmp_path):
    lesson = load_lesson(LESSON_FILE)
    out = tmp_path / "pump_low_flow_mock.json"
    save_lesson(lesson, out)
    assert load_lesson(out) == lesson
    assert json.loads(out.read_text(encoding="utf-8")) == LESSON
    assert list(LESSON["stages"][0]["hint_ladder"]) == ["1", "2", "3"]


def test_saving_a_lesson_makes_a_new_lessons_folder(tmp_path):
    lesson = load_lesson(LESSON_FILE)
    out = tmp_path / "new_system" / "lessons" / "pump_low_flow_mock.json"
    save_lesson(lesson, out)
    assert load_lesson(out) == lesson


def test_lesson_file_must_be_named_after_its_lesson_id(tmp_path):
    other = tmp_path / "another_name.json"
    other.write_text(LESSON_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ValueError, match="name it pump_low_flow_mock.json"):
        load_lesson(other)


# ---------------------------------------------------------------------------
# Broken copies: each fails its check
# ---------------------------------------------------------------------------


def _stage(d: dict, stage_id: str) -> dict:
    return next(s for s in d["stages"] if s["stage_id"] == stage_id)


def _check(d: dict, check_id: str) -> dict:
    return next(c for s in d["stages"] for c in s["requestable_checks"] if c["check_id"] == check_id)


def no_trigger(d):
    _check(d, "s1-alignment")["is_trigger"] = False


def two_triggers(d):
    stage = _stage(d, "s2")
    stage["requestable_checks"].append({**_check(d, "s2-valve"), "check_id": "s2-valve-again", "name": "Valve again"})


def key_term_in_hint(d):
    _stage(d, "s2")["hint_ladder"]["1"] += " Think about recirculation."


def key_term_in_result_with_a_hyphen(d):
    _check(d, "s2-throttle-test")["result_text"] += " The minimum-flow setpoint was 30 %."


def key_term_in_check_name(d):
    _check(d, "s1-flow")["name"] = "Operating point on the pump curve"


def key_term_in_brief(d):
    d["brief"]["released"][0]["text"] += " Hydraulic design by the OEM."


def key_term_in_survival_question(d):
    _stage(d, "s1")["rubric"]["survival_question"] = "Could this be a low-flow problem?"


def unknown_case(d):
    d["case_id"] = "no-such-case"


def unknown_held_back_record(d):
    _stage(d, "s1")["held_back_record_ids"].append("R999")


def unknown_closing_record(d):
    d["closing"]["reflection_ids"].append("R998")


def record_of_another_case(d, other_record="R36"):
    d["brief"]["released"][0]["source_record_id"] = other_record
    d["excluded"] = [{"record_id": "R1", "reason": "its item now points elsewhere"}]  # keep R1 accounted for


def duplicate_check_id(d):
    _check(d, "s2-throttle-test")["check_id"] = "s1-alignment"


def duplicate_item_id(d):
    _stage(d, "s2")["released_at_start"][0]["item_id"] = "b1"


def closing_id_of_the_wrong_type(d):
    d["closing"]["outcome_ids"] = ["R33", "R34"]  # R34 is a reflection


def turning_point_of_the_wrong_type(d):
    _stage(d, "s1")["turning_point_record_id"] = "R9"  # a hypothesis
    _stage(d, "s1")["held_back_record_ids"].append("R9")


def rubric_trigger_not_the_turning_points(d):
    _stage(d, "s1")["rubric"]["trigger_record_id"] = "R22"


def trigger_check_unrelated_to_the_cue(d):
    _check(d, "s1-alignment")["is_trigger"] = False
    _check(d, "s1-bearing-temperature")["is_trigger"] = True


def turning_point_not_held_back(d):
    _stage(d, "s1")["held_back_record_ids"].remove("R16")


def held_back_record_released_as_a_check(d):
    _stage(d, "s1")["held_back_record_ids"].append("R25")  # also the source of check s1-flow


def later_stage_record_released_early(d):
    _stage(d, "s2")["held_back_record_ids"].append("R3")  # the brief's coupling history


def wrong_source_tag(d):
    d["brief"]["released"][3]["source"] = "expert_testimony"


def wrong_status_tag(d):
    d["brief"]["released"][0]["status"] = "disputed"


def wrong_check_confidence(d):
    _check(d, "s1-alignment")["confidence"] = "high"


def stages_out_of_order(d):
    d["stages"].reverse()


def record_left_out(d):
    _stage(d, "s1")["held_back_record_ids"].remove("R19")


def excluded_record_also_used(d):
    d["excluded"] = [{"record_id": "R33", "reason": "not needed"}]  # also the closing outcome


def record_excluded_twice(d):
    _stage(d, "s1")["held_back_record_ids"].remove("R19")
    d["excluded"] = [{"record_id": "R19", "reason": "a"}, {"record_id": "R19", "reason": "b"}]


BROKEN = [
    (no_trigger, "trigger_count"),
    (two_triggers, "trigger_count"),
    (key_term_in_hint, "key_term"),
    (key_term_in_result_with_a_hyphen, "key_term"),
    (key_term_in_check_name, "key_term"),
    (key_term_in_brief, "key_term"),
    (key_term_in_survival_question, "key_term"),
    (unknown_case, "unknown_case"),
    (unknown_held_back_record, "unknown_record"),
    (unknown_closing_record, "unknown_record"),
    (record_of_another_case, "unknown_record"),
    (duplicate_check_id, "duplicate_id"),
    (duplicate_item_id, "duplicate_id"),
    (closing_id_of_the_wrong_type, "wrong_type"),
    (turning_point_of_the_wrong_type, "wrong_type"),
    (rubric_trigger_not_the_turning_points, "trigger_mismatch"),
    (trigger_check_unrelated_to_the_cue, "trigger_mismatch"),
    (turning_point_not_held_back, "turning_point_not_held_back"),
    (held_back_record_released_as_a_check, "released_too_early"),
    (later_stage_record_released_early, "released_too_early"),
    (wrong_source_tag, "tags_mismatch"),
    (wrong_status_tag, "tags_mismatch"),
    (wrong_check_confidence, "tags_mismatch"),
    (stages_out_of_order, "stage_order"),
    (record_left_out, "unassigned_record"),
    (excluded_record_also_used, "excluded_used"),
    (record_excluded_twice, "duplicate_id"),
]


@pytest.mark.parametrize("breaker, code", BROKEN, ids=[b.__name__ for b, _ in BROKEN])
def test_a_broken_copy_fails_its_check_and_only_that_check(reader, capture_db, breaker, code):
    broken = copy.deepcopy(LESSON)
    if breaker is record_of_another_case:
        breaker(broken, capture_db["other_record"])
    else:
        breaker(broken)
    assert _codes(broken, reader) == {code}


# ---------------------------------------------------------------------------
# Q30 and Q29 on the C6 case (pump-p101: one turning point, trigger unknown) and its hand-built lesson
# ---------------------------------------------------------------------------

C6_LESSON_FILE = REPO_ROOT / "data/lessons/pump_p101_handbuilt.json"
C6_LESSON = json.loads(C6_LESSON_FILE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def c6_reader(tmp_path_factory):
    path = tmp_path_factory.mktemp("c6") / "capture.db"
    store = CaptureStore.open(path)
    load_export(store, PUMP_RUN3, HashingEmbedder())
    store.conn.close()
    r = CaptureReader(path)
    yield r
    r.close()


def trigger_after_the_turning_point(d):
    d["stages"][0]["rubric"]["trigger_record_id"] = "R24"  # the valve observation, after R40


def trigger_of_a_type_not_allowed(d):
    d["stages"][0]["rubric"]["trigger_record_id"] = "R11"  # a hypothesis


C6_BROKEN = [(trigger_after_the_turning_point, "trigger_position"), (trigger_of_a_type_not_allowed, "wrong_type")]


def test_the_hand_built_c6_lesson_passes_with_a_proposed_trigger(c6_reader):
    lesson = Lesson.model_validate(C6_LESSON)
    [tp] = c6_reader.get_turning_points("pump-p101")
    assert tp.trigger == "unknown" and lesson.stages[0].rubric.trigger_record_id == "R16"  # evidence, Q30
    assert check_lesson(lesson, c6_reader) == []
    assert len(lesson.referenced_record_ids()) + len(lesson.excluded) == 59


@pytest.mark.parametrize("breaker, code", C6_BROKEN, ids=[b.__name__ for b, _ in C6_BROKEN])
def test_a_broken_c6_copy_fails_its_check(c6_reader, breaker, code):
    broken = copy.deepcopy(C6_LESSON)
    breaker(broken)
    assert {p.code for p in check_lesson(Lesson.model_validate(broken), c6_reader)} == {code}


def test_a_known_trigger_still_needs_a_cue(reader):
    broken = copy.deepcopy(LESSON)
    _stage(broken, "s1")["rubric"]["trigger_record_id"] = "R14"  # an observation; R16's trigger is R15
    assert _codes(broken, reader) == {"wrong_type", "trigger_mismatch"}


def test_every_check_code_has_a_broken_copy():
    import tutor.lesson as module

    documented = {line.split("`")[1] for line in module.__doc__.splitlines() if line.startswith("| `")}
    assert documented == {code for _, code in BROKEN + C6_BROKEN}


def test_problems_say_where_and_what(reader, capture_db):
    broken = copy.deepcopy(LESSON)
    record_of_another_case(broken, capture_db["other_record"])
    key_term_in_hint(broken)
    messages = [str(p) for p in check_lesson(Lesson.model_validate(broken), reader)]
    assert f"[unknown_record] brief · item b1: {capture_db['other_record']} is not a record of case " \
           "'pump-p101-ref' (it is a record of case 'other-case')" in messages
    assert any(m.startswith("[key_term] stage s2 · hint 1: key term 'recirculation'") for m in messages)


@pytest.mark.parametrize("breaker", [
    lambda d: d["brief"]["released"][0].update(text="   "),  # blank
    lambda d: d.update(colour="blue"),  # unknown field
    lambda d: _stage(d, "s1")["hint_ladder"].pop("3"),  # missing hint level
    lambda d: d["brief"]["released"][0].update(source="hearsay"),  # not a source tag
    lambda d: d.update(stages=[]),  # no stage
    lambda d: d.update(version=0),
])
def test_the_schema_rejects_malformed_lessons(breaker):
    broken = copy.deepcopy(LESSON)
    breaker(broken)
    with pytest.raises(ValidationError):
        Lesson.model_validate(broken)


# ---------------------------------------------------------------------------
# Key-term matching
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("text, found", [
    ("The Minimum-flow setpoint", ["minimum flow"]),
    ("minimum  flow", ["minimum flow"]),
    ("Two recirculations", ["recirculation"]),
    ("It is a BEP issue", ["BEP"]),
    ("BEPx and hydraulically", []),  # whole words only
    ("Throttled back for days; low demand", []),
])
def test_key_terms_match_whole_words_ignoring_case_and_hyphens(text, found):
    assert key_terms_in(text, ["minimum flow", "recirculation", "BEP", "hydraulic"]) == found


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_cli_checks_a_lesson(capture_db, tmp_path):
    runner = CliRunner()
    ok = runner.invoke(app, ["lesson", "check", str(LESSON_FILE), "--capture-db", str(capture_db["path"])])
    assert ok.exit_code == 0, ok.output
    assert "pump_low_flow_mock v1 (NOT reviewed): 2 stages, 8 checks, 35 records" in ok.output

    broken = copy.deepcopy(LESSON)
    no_trigger(broken)
    path = _write(tmp_path, "pump_low_flow_mock.json", json.dumps(broken))
    bad = runner.invoke(app, ["lesson", "check", str(path), "--capture-db", str(capture_db["path"])])
    assert bad.exit_code == 1 and "[trigger_count] stage s1" in bad.output


def test_cli_approve_sets_reviewed_only_when_the_checks_pass(capture_db, tmp_path):
    runner = CliRunner()
    db = ["--capture-db", str(capture_db["path"])]
    broken = copy.deepcopy(LESSON)
    no_trigger(broken)
    path = _write(tmp_path, "pump_low_flow_mock.json", json.dumps(broken))
    bad = runner.invoke(app, ["lesson", "approve", str(path), *db])
    assert bad.exit_code == 1 and "[trigger_count] stage s1" in bad.output and "not approved" in bad.output
    assert load_lesson(path).reviewed is False

    path.write_text(LESSON_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    ok = runner.invoke(app, ["lesson", "approve", str(path), *db])
    assert ok.exit_code == 0, ok.output
    assert "pump_low_flow_mock v1 approved" in ok.output
    approved = load_lesson(path)
    assert approved.reviewed is True
    assert approved.model_copy(update={"reviewed": False}) == load_lesson(LESSON_FILE)  # nothing else changed
    again = runner.invoke(app, ["lesson", "approve", str(path), *db])
    assert again.exit_code == 0 and "already reviewed" in again.output


# ---------------------------------------------------------------------------
# live: the fixture with real embeddings (Merge's near-duplicate check uses them)
# ---------------------------------------------------------------------------


@pytest.mark.live
@pytest.mark.skipif(not __import__("os").environ.get("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")
def test_live_fixture_loads_with_real_embeddings_and_the_lesson_passes(tmp_path):
    """About $0.001: one embedding call and one summary."""
    from capture.runtime import build_capture

    capture = build_capture(tmp_path / "capture.db")
    loaded = load_case_file(capture.store, capture.merge, CASE_FILE)
    assert loaded.temp_ids == {f"c{n}": f"R{n}" for n in range(1, 36)}
    with CaptureReader(tmp_path / "capture.db") as reader:
        assert check_lesson(load_lesson(LESSON_FILE), reader) == []
        assert reader.get_case_summary("pump-p101-ref") is not None


T8_E2E = REPO_ROOT / "data/cases/pump_low_flow/t8_e2e"


@pytest.fixture(scope="module")
def t8_reader(tmp_path_factory):
    path = tmp_path_factory.mktemp("t8") / "capture.db"
    store = CaptureStore.open(path)
    load_export(store, T8_E2E / "capture_export.json", HashingEmbedder())
    store.conn.close()
    r = CaptureReader(path)
    yield r
    r.close()


def test_with_no_check_linked_to_the_trigger_cue_any_check_of_the_stage_may_be_the_trigger(t8_reader):
    """Q48 (a): the T8 end-to-end lesson. R32's trigger cue R31 is linked to none of the stage's checks;
    the compiler's LLM chose the valve check (R47), and the structural checks accept it."""
    lesson = load_lesson(T8_E2E / "pump_p101_e2e.json")
    [stage] = lesson.stages
    [tp] = t8_reader.get_turning_points("pump-p101")
    assert tp.trigger == stage.rubric.trigger_record_id == "R31"
    assert [c.source_record_id for c in stage.requestable_checks if c.is_trigger] == ["R47"]
    assert check_lesson(lesson, t8_reader) == []
    other = copy.deepcopy(lesson)  # any other of the stage's checks is accepted too
    for c in other.stages[0].requestable_checks:
        c.is_trigger = c.source_record_id == "R28"
    assert check_lesson(other, t8_reader) == []
    broken = copy.deepcopy(lesson)  # the rubric trigger must still be the turning point's own
    broken.stages[0].rubric.trigger_record_id = "R48"
    assert {p.code for p in check_lesson(broken, t8_reader)} == {"trigger_mismatch"}
