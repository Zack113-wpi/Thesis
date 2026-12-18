"""T6: the lesson compiler. Step 1, the assignment rules in code (`tutor/assignment.py`).

The reference case (pump-p101-ref) is compared with the hand-built mock lesson, and the C6 case
(pump-p101, harness run 3) with its hand-built lesson. The differences are the ones the T6 proposal
listed (`reports/t6_proposal_2026-12-16.md`).
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest
from typer.testing import CliRunner

from capture.retrieval import (
    CaptureReader,
    Confidence,
    InputKind,
    ItemType,
    RecordView,
    RelationType,
    RelationView,
    Source,
    Status,
    TargetKind,
)
from capture.store import CaptureStore
from core.config import REPO_ROOT
from core.embeddings import HashingEmbedder
from tests.case_fixture import c6_database, load_export
from tests.fakes import FakeBackend
from tests.tutor_fixture import build_capture_db
from tutor.assignment import Assignment, NoTurningPoints, assign
from tutor.cli import app
from tutor.compiler import (
    ADDS_DETAIL,
    STAGE_AGENT,
    TERMS_AGENT,
    TEXTS_AGENT,
    CompileError,
    CompileResult,
    LessonCompiler,
    contains_value,
    format_compile_report,
    has_value,
)
from tutor.config import load_tutor_config
from tutor.lesson import check_lesson, load_lesson, save_lesson
from tutor.lesson_diff import diff_lessons
from tutor.runtime import build_tutor

MOCK_LESSON = load_lesson(REPO_ROOT / "data/lessons/pump_low_flow_mock.json")
C6_LESSON = load_lesson(REPO_ROOT / "data/lessons/pump_p101_handbuilt.json")


@pytest.fixture(scope="module")
def ref_reader(tmp_path_factory):
    with CaptureReader(build_capture_db(tmp_path_factory.mktemp("ref") / "capture.db")) as r:
        yield r


@pytest.fixture(scope="module")
def c6_reader(tmp_path_factory):
    with CaptureReader(c6_database(tmp_path_factory.mktemp("c6") / "capture.db")) as r:
        yield r


@pytest.fixture(scope="module")
def ref(ref_reader) -> Assignment:
    return assign("pump-p101-ref", ref_reader.get_timeline("pump-p101-ref"))


@pytest.fixture(scope="module")
def c6(c6_reader) -> Assignment:
    return assign("pump-p101", c6_reader.get_timeline("pump-p101"))


def _differences(a: Assignment, placements: dict) -> dict[str, tuple]:
    return {rid: ((p.kind, p.stage), placements.get(rid)) for rid, p in a.placements.items()
            if (p.kind, p.stage) != placements.get(rid)}


# ---------------------------------------------------------------------------
# The reference case against the mock lesson
# ---------------------------------------------------------------------------


def test_every_reference_record_is_placed_once(ref, ref_reader):
    assert list(ref.placements) == [r.record_id for r in ref_reader.get_timeline("pump-p101-ref")]
    assert set(ref.placements) == set(MOCK_LESSON.placements())


def test_the_rules_agree_with_the_mock_lesson_except_three_records(ref):
    assert _differences(ref, MOCK_LESSON.placements()) == {
        "R5": (("brief", None), ("check", 0)),  # an early observation: the rules put it in the brief
        "R19": (("held", 1), ("held", 0)),  # evidence after turning point R16: the rules hold it in stage 2
        "R25": (("check", 1), ("check", 0)),  # linked to a stage-2 hypothesis, so a stage-2 check
    }


def test_the_reference_trigger_checks_are_the_mock_lessons(ref):
    found = [(c.stage, c.record_ids) for c in ref.checks if c.is_trigger]
    mock = [(k, check.source_record_ids) for k, s in enumerate(MOCK_LESSON.stages)
            for check in s.requestable_checks if check.is_trigger]
    assert found == mock == [(0, ["R14"]), (1, ["R21"])]
    assert ref.notes == []


# ---------------------------------------------------------------------------
# The C6 case against its hand-built lesson
# ---------------------------------------------------------------------------


def test_c6_counts_are_the_proposals(c6):
    assert Counter(p.kind for p in c6.placements.values()) == {
        "held": 21, "excluded": 16, "brief": 10, "check": 6, "closing": 4, "start": 2}


def test_c6_checks_group_observations_under_the_action_that_led_to_them(c6):
    assert [(c.action_id, c.record_ids) for c in c6.checks] == [
        ("R56", ["R57"]), (None, ["R58"]), ("R13", ["R14", "R15"]), ("R23", ["R24"]), ("R17", ["R18"])]
    assert {c.stage for c in c6.checks} == {0}


def test_an_excluded_action_never_names_a_check(c6):
    led_to_r18 = {rel.source_record_id for rel in c6.records["R18"].referenced_by if rel.type == RelationType.led_to}
    excluded = {rid for rid in led_to_r18 if c6.placements[rid].kind == "excluded"}
    assert excluded, "the C6 case has an excluded action that led to R18"
    assert next(c for c in c6.checks if "R18" in c.record_ids).action_id == "R17"


def test_c6_restatements_are_excluded_with_their_status_reason(c6):
    for rid in c6.ids("excluded"):
        assert c6.placements[rid].reason == c6.records[rid].status_reason
        assert c6.placements[rid].reason.startswith(("restates ", "near-duplicate of "))
    assert {"R47", "R48"} <= set(c6.ids("excluded"))  # the near-duplicates


def test_c6_has_no_trigger_check_and_says_the_llm_proposes_one(c6):
    assert not any(c.is_trigger for c in c6.checks)
    assert c6.notes == ["stage 1: turning point R40 has no known trigger; the LLM proposes it (Q30)"]
    assert not c6.trigger_known(0)


def test_the_rules_differ_from_the_hand_built_c6_lesson_where_the_proposal_said(c6):
    assert _differences(c6, C6_LESSON.placements()) == {
        "R58": (("check", 0), ("held", 0)),  # interpretation: the LLM may answer "no neutral content"
        "R24": (("check", 0), ("held", 0)),  # after the turning point; by hand, held back
        "R18": (("check", 0), ("held", 0)),
        "R31": (("excluded", None), ("check", 0)),  # a restatement the hand-built lesson uses (Q20)
        "R35": (("start", 0), ("brief", None)),  # later situation; with one stage, start and brief are alike
        "R36": (("start", 0), ("brief", None)),
    }


def test_hold_back_shrinks_a_check_and_drops_it_when_empty(c6_reader):
    a = assign("pump-p101", c6_reader.get_timeline("pump-p101"))
    a.hold_back("R58", "no neutral content")
    assert a.placements["R58"].kind == "held" and a.placements["R58"].reason == "no neutral content"
    assert all("R58" not in c.record_ids for c in a.checks) and len(a.checks) == 4
    a.hold_back("R15", "no neutral content")
    assert next(c for c in a.checks if c.action_id == "R13").record_ids == ["R14"]


# ---------------------------------------------------------------------------
# Rules on small made-up timelines
# ---------------------------------------------------------------------------


def _timeline(spec: list[tuple], links: list[tuple[str, RelationType, str]] = ()) -> list[RecordView]:
    """spec: (record_id, item_type, sequence[, trigger[, status, status_reason]])."""
    out: dict[str, list] = {s[0]: [] for s in spec}
    back: dict[str, list] = {s[0]: [] for s in spec}
    for n, (src, kind, tgt) in enumerate(links, start=1):
        rel = RelationView(relation_id=f"L{n}", type=kind, source_record_id=src, target_id=tgt,
                           target_kind=TargetKind.record, note="")
        out[src].append(rel)
        back[tgt].append(rel)
    views = []
    for rid, t, seq, *rest in spec:
        trigger = rest[0] if rest else "n/a"
        status, reason = (rest[1], rest[2]) if len(rest) > 1 else (Status.active, "initial")
        views.append(RecordView(
            record_id=rid, case_id="c", input_id="I1", input_kind=InputKind.document, item_type=t, content=f"{rid} text", raw_value="none",
            event_time="unknown", recorded_time="t", sequence=seq, source=Source.documented,
            confidence=Confidence.high, status=status, status_reason=reason, confirmed_by_expert=False,
            context_tags=(), frame_before="n/a", trigger=trigger, frame_after="n/a", behavior_change="n/a",
            relations=tuple(out[rid]), referenced_by=tuple(back[rid])))
    return views


T = ItemType


def test_a_case_without_turning_points_cannot_compile():
    with pytest.raises(NoTurningPoints):
        assign("c", _timeline([("R1", T.situation, 1), ("R2", T.outcome, 2)]))


def test_a_restated_or_retold_turning_point_makes_no_stage_of_its_own():
    # T8 (C6 harness run 4): R4 was told, then told again as R6, which revises it; a restatement (R7) is excluded.
    tl = _timeline(
        [("R1", T.hypothesis, 1), ("R2", T.cue, 2), ("R3", T.hypothesis, 3), ("R4", T.turning_point, 4, "R2",
         Status.revised, "revised by R6"), ("R5", T.decision, 5), ("R6", T.turning_point, 6, "R2"),
         ("R7", T.turning_point, 7, "R2", Status.disputed, "restates R6 (pair checker: same)")],
        [("R6", RelationType.revises, "R4")])
    a = assign("c", tl)
    assert [tp.record_id for tp in a.turning_points] == ["R6"]
    assert a.placements["R4"].kind == "held" and a.placements["R7"].kind == "excluded"
    # With the reviser itself a restatement, the revised turning point keeps its stage.
    tl = _timeline([("R1", T.cue, 1), ("R2", T.turning_point, 2, "R1", Status.revised, "revised by R3"),
                    ("R3", T.turning_point, 3, "R1", Status.disputed, "restates R1 (pair checker: same)")],
                   [("R3", RelationType.revises, "R2")])
    assert [tp.record_id for tp in assign("c", tl).turning_points] == ["R2"]
    with pytest.raises(NoTurningPoints, match="no turning points that can make a stage"):
        assign("c", _timeline([("R1", T.cue, 1), ("R2", T.turning_point, 2, "R1", Status.disputed, "restates R9")]))


def test_an_observation_linked_to_a_later_stage_waits_for_that_stage():
    tl = _timeline(
        [("R1", T.situation, 1), ("R2", T.hypothesis, 2), ("R3", T.observation, 3), ("R4", T.observation, 4),
         ("R5", T.cue, 5), ("R6", T.turning_point, 6, "R5"), ("R7", T.hypothesis, 7), ("R8", T.cue, 8),
         ("R9", T.turning_point, 9, "R8"), ("R10", T.decision, 10), ("R11", T.observation, 11)],
        [("R3", RelationType.supports, "R7"), ("R4", RelationType.triggered, "R8"),
         ("R5", RelationType.triggered, "R6")])
    a = assign("c", tl)
    assert a.placements["R1"].kind == "brief"
    assert (a.placements["R3"].kind, a.placements["R3"].stage) == ("check", 1)  # supports a stage-2 hypothesis
    assert (a.placements["R4"].kind, a.placements["R4"].stage) == ("check", 1)  # linked to stage 2's trigger cue
    assert (a.placements["R11"].kind, a.placements["R11"].stage) == ("held", 1)  # after the stage's decision
    assert [c.record_ids for c in a.checks if c.is_trigger] == [["R4"]]
    assert a.notes == ["stage 1: no check of the stage is the trigger cue R5 or linked to it"]


def test_a_decision_before_the_trigger_cue_does_not_end_the_stages_checks():
    # Q58 (a): P4's follow-up round added a decision (no bearing change) before the trigger cue.
    spec = [("R1", T.situation, 1), ("R2", T.hypothesis, 2), ("R3", T.observation, 3), ("R4", T.decision, 4),
            ("R5", T.observation, 5), ("R6", T.cue, 6), ("R7", T.observation, 7), ("R8", T.turning_point, 8, "R6"),
            ("R9", T.decision, 9), ("R10", T.observation, 10)]
    links = [("R7", RelationType.triggered, "R6")]
    a = assign("c", _timeline(spec, links))
    assert [(rid, a.placements[rid].kind) for rid in ("R3", "R5", "R7", "R10")] == [
        ("R3", "check"), ("R5", "check"), ("R7", "check"), ("R10", "held")]
    assert [c.record_ids for c in a.checks if c.is_trigger] == [["R7"]]
    assert a.placements["R10"].reason == "observation after its stage's decision"
    # With the trigger unknown, any decision of the stage ends its checks, as before.
    unknown = [(*r[:3], "unknown") if r[0] == "R8" else r for r in spec]
    a = assign("c", _timeline(unknown, links))
    assert [(rid, a.placements[rid].kind) for rid in ("R3", "R5", "R7")] == [
        ("R3", "check"), ("R5", "held"), ("R7", "held")]


def test_the_follow_up_cases_early_decision_keeps_the_trigger_check(tmp_path):
    """Q58 (a) on the real case: P4's follow-up round on T8's run added R80 (no bearing change) before
    the trigger cue R31. The stage keeps its later checks, the valve check (R47) among them."""
    store = CaptureStore.open(tmp_path / "capture.db")
    load_export(store, REPO_ROOT / "data/cases/pump_low_flow/p4_e2e/capture_export.json", HashingEmbedder())
    store.conn.close()
    with CaptureReader(tmp_path / "capture.db") as reader:
        a = assign("pump-p101", reader.get_timeline("pump-p101"))
    assert [c.record_ids for c in a.checks] == [["R14", "R15"], ["R78"], ["R79"], ["R28"], ["R18"], ["R54"], ["R47"]]
    assert {rid: a.placements[rid].kind for rid in ("R24", "R77", "R80")} == {
        "R24": "start", "R77": "held", "R80": "held"}
    # The reviewed v3 (T8's two edits repeated: R18 held back, R24-R26 in the flow check) passes too.
    with CaptureReader(tmp_path / "capture.db") as reader:
        assert check_lesson(load_lesson(REPO_ROOT / "data/cases/pump_low_flow/p4_e2e/pump_p101_e2e.json"), reader) == []


def test_a_grouped_check_takes_its_latest_members_stage():
    tl = _timeline(
        [("R1", T.hypothesis, 1), ("R2", T.action, 2), ("R3", T.observation, 3), ("R4", T.observation, 4),
         ("R5", T.cue, 5), ("R6", T.turning_point, 6, "R5"), ("R7", T.alternative, 7), ("R8", T.cue, 8),
         ("R9", T.turning_point, 9, "R8")],
        [("R2", RelationType.led_to, "R3"), ("R2", RelationType.led_to, "R4"), ("R4", RelationType.differs_from, "R7"),
         ("R3", RelationType.triggered, "R5")])
    a = assign("c", tl)
    assert [(c.action_id, c.record_ids, c.stage) for c in a.checks] == [("R2", ["R3", "R4"], 1)]
    assert a.placements["R3"].stage == a.placements["R4"].stage == 1
    assert a.placements["R2"].kind == "held"  # the action itself stays held back; it only names the check


def test_assumptions_and_problem_formulations_are_held_back():
    tl = _timeline([("R1", T.situation, 1), ("R2", T.problem_formulation, 2), ("R3", T.assumption, 3),
                    ("R4", T.hypothesis, 4), ("R5", T.turning_point, 5, "unknown"), ("R6", T.reflection, 6)])
    a = assign("c", tl)
    assert [(rid, p.kind) for rid, p in a.placements.items()] == [
        ("R1", "brief"), ("R2", "held"), ("R3", "held"), ("R4", "held"), ("R5", "held"), ("R6", "closing")]


def test_a_disputed_record_that_is_not_a_restatement_is_placed_by_its_type():
    tl = _timeline([("R1", T.situation, 1), ("R2", T.observation, 2, "n/a", Status.disputed, "contradicted by R3"),
                    ("R3", T.hypothesis, 3), ("R4", T.turning_point, 4, "unknown")])
    assert assign("c", tl).placements["R2"].kind == "brief"


# ---------------------------------------------------------------------------
# The compiler, offline: scripted LLM drafts that follow the prompts' rules
# ---------------------------------------------------------------------------

_LINE = r"(R\d+) \(([a-z_]+)(?: · raw value: (.*?))?\): (.*)$"
FAKE_TERMS = ["recirculation", "impeller", "pump curve", "coupling"]  # "coupling" is in the brief: dropped


def _prompt(messages) -> str:
    return next(m["content"] for m in messages if m["role"] == "user")


def _with_value(content: str, raw: str) -> str:
    return content if not raw or raw in content else f"{content} ({raw})"


def fake_texts(interpretive=(), mutate=None):
    def respond(messages):
        items_part, checks_part = _prompt(messages).split("\nChecks:\n")
        checks_part = checks_part.split("\nAliases per check")[0]
        items = [{"key": rid, "neutral": rid not in interpretive,
                  "text": "" if rid in interpretive else _with_value(content, raw)}
                 for rid, _, raw, content in re.findall(rf"^- {_LINE}", items_part, re.MULTILINE)]
        checks = []
        for block in re.split(r"^(?=C\d+:)", checks_part, flags=re.MULTILINE):
            m = re.match(r"(C\d+):", block)
            if not m:
                continue
            n = m.group(1)[1:]
            obs = re.findall(rf"^  observation {_LINE}", block, re.MULTILINE)
            kept = [(raw, content) for rid, _, raw, content in obs if rid not in interpretive]
            checks.append({
                "key": m.group(1), "name": f"Check {n}" if kept else "",
                "aliases": [f"check {n} alias {i}" for i in (1, 2, 3)] if kept else [],
                "result_text": (f"Check {n}: " + "; ".join(_with_value(c, r) for r, c in kept)) if kept else "",
                "interpretive_record_ids": [rid for rid, *_ in obs if rid in interpretive]})
        out = {"items": items, "checks": checks}
        if mutate:
            mutate(out)
        return out
    return respond


def fake_stage(new_explanation=True, mutate=None):
    def respond(messages):
        user = _prompt(messages)
        trigger = user.split("\nTrigger:\n")[1].split("\n\nThis stage's checks")[0]
        own = user.split("This stage's checks")[1].split("\n\nEverything else")[0]
        names = dict(re.findall(r"^- (\S+) \(([^;]+); also: ", own, re.MULTILINE))
        given_record = re.search(r"Given\. Record (R\d+)", trigger)
        given_check = re.search(r"Trigger check: (\S+) \(", trigger)
        record = given_record.group(1) if given_record else re.findall(r"^- (R\d+) ", trigger, re.MULTILINE)[-1]
        check_id = given_check.group(1) if given_check else next(iter(names))
        out = {
            "frame_before": "It was the first suspect, fairly sure.",
            "frame_after": "Not the first suspect; another cause." if new_explanation else "Not the first suspect.",
            "frame_after_names_new_explanation": new_explanation,
            "behavior_change": "Stopped and looked elsewhere.",
            "acceptable_alternative_frames": ["Another cause altogether"],
            "survival_question": f"The {names[check_id]} result is in. Does your explanation still hold?",
            "hint_1": "Which single check would confirm or rule out your idea?",
            "hint_2": "What would you expect to see if you are right, and what if it shows nothing?",
            "hint_3": f"Look at the {names[check_id]}.",
            "trigger_record_id": record, "trigger_check_id": check_id,
            "trigger_reason": "" if given_check else "It is the last result before the expert changed their mind."}
        if mutate:
            mutate(out)
        return out
    return respond


def backend(stages: int, texts=None, stage=None, terms=None) -> FakeBackend:
    return FakeBackend({
        TEXTS_AGENT: texts or [fake_texts()],
        TERMS_AGENT: terms or [{"key_terms": FAKE_TERMS}],
        STAGE_AGENT: stage or [fake_stage() for _ in range(stages)]})


@pytest.fixture(scope="module")
def ref_db(tmp_path_factory) -> Path:
    return build_capture_db(tmp_path_factory.mktemp("ref_compile") / "capture.db")


@pytest.fixture(scope="module")
def c6_db(tmp_path_factory) -> Path:
    return c6_database(tmp_path_factory.mktemp("c6_compile") / "capture.db")


def compile_with(db: Path, fake: FakeBackend, case_id: str) -> CompileResult:
    app = build_tutor(":memory:", db, backend=fake, embedder=HashingEmbedder())
    return LessonCompiler(app.llm, app.reader, app.config, app.embedder).compile(case_id)


def test_the_reference_case_compiles_to_a_lesson_that_passes_its_checks(ref_db, ref):
    fake = backend(2)
    result = compile_with(ref_db, fake, "pump-p101-ref")
    L = result.lesson
    assert result.problems == []
    assert (L.lesson_id, L.case_id, L.version, L.reviewed) == ("pump_p101_ref", "pump-p101-ref", 1, False)
    assert [len(fake.calls_for(a)) for a in (TEXTS_AGENT, TERMS_AGENT, STAGE_AGENT)] == [1, 1, 2]
    assert L.placements() == {rid: (p.kind, p.stage) for rid, p in ref.placements.items()}
    assert [s.turning_point_record_id for s in L.stages] == ["R16", "R23"]
    assert [s.rubric.trigger_record_id for s in L.stages] == ["R15", "R22"]
    assert [[c.source_record_ids for c in s.requestable_checks if c.is_trigger] for s in L.stages] == [[["R14"]], [["R21"]]]
    assert [i.item_id for i in L.brief.released] == [f"b{n}" for n in range(1, len(L.brief.released) + 1)]
    assert all(c.check_id.startswith(f"{s.stage_id}-check-") for s in L.stages for c in s.requestable_checks)
    assert L.key_terms == ["recirculation", "impeller", "pump curve"]
    assert result.dropped_terms[0][0] == "coupling"
    assert any(f.startswith('Key term "coupling" dropped') for f in result.flags)
    assert not any("Q30" in f or "Q27" in f for f in result.flags)
    assert [f.split(" (")[1].split(")")[0] for f in result.flags if "comes after turning point" in f] == ["R17", "R18", "R25", "R27"]


def test_released_texts_keep_raw_values_and_tags(ref_db, ref_reader):
    L = compile_with(ref_db, backend(2), "pump-p101-ref").lesson
    records = {r.record_id: r for r in ref_reader.get_timeline("pump-p101-ref")}
    items = [*L.brief.released, *(i for s in L.stages for i in s.released_at_start)]
    for i in items:
        r = records[i.source_record_id]
        assert (i.source, i.confidence, i.status) == (r.source, r.confidence, r.status)
        assert not has_value(r.raw_value) or contains_value(i.text, r.raw_value)
    assert any(has_value(records[i.source_record_id].raw_value) for i in items)


def test_the_compiled_lesson_saves_checks_and_reports(ref_db, ref_reader, tmp_path):
    result = compile_with(ref_db, backend(2), "pump-p101-ref")
    path = tmp_path / "pump_p101_ref.json"
    save_lesson(result.lesson, path)
    assert check_lesson(load_lesson(path), ref_reader) == []
    report = format_compile_report(result, str(path))
    assert report.startswith("# Compile report: pump_p101_ref")
    for heading in ("## For the reviewer", "## Structural checks", "## Similar to held-back records",
                    "## Key terms", "## Assignment", "## Drafts", "### Stage s1", "### Stage s2", "### Closing"):
        assert heading in report
    assert all(f"| {rid} |" in report for rid in result.assignment.placements)


def test_c6_compiles_with_a_proposed_trigger_and_flags_for_the_reviewer(c6_db):
    fake = backend(1, texts=[fake_texts(interpretive={"R58"})], stage=[fake_stage(new_explanation=False)])
    result = compile_with(c6_db, fake, "pump-p101")
    L, a = result.lesson, result.assignment
    assert result.problems == []
    assert L.lesson_id == "pump_p101" and len(L.stages) == 1
    assert L.placements()["R58"] == ("held", 0)  # no neutral content: held back, its check gone
    assert len(L.stages[0].requestable_checks) == 4
    assert L.stages[0].rubric.trigger_record_id == "R16"
    flags = "\n".join(result.flags)
    assert "R58 held back from check" in flags
    assert "trigger is unknown, so the LLM proposed it (Q30): trigger R16 (evidence)" in flags
    assert "the frame after names no new explanation (Q27 c)" in flags
    late = [f for f in result.flags if "comes after turning point R40" in f]
    assert [f.split(" (")[1].split(")")[0] for f in late] == ["R24", "R18"]
    adds = [r for r in a.ids("excluded") if ADDS_DETAIL.search(a.placements[r].reason)]
    assert len(adds) == 9 and all(f"{r} excluded, but the pair checker's note says it adds something" in flags
                                  for r in adds)
    assert len(L.excluded) == 16 and all(e.reason == a.records[e.record_id].status_reason for e in L.excluded)
    assert "Unknown: the case does not record what changed the expert's mind" in _prompt(
        fake.calls_for(STAGE_AGENT)[0]["messages"])
    naming = {c.action_id for c in a.checks if c.action_id}
    assert naming == {"R56", "R13", "R23", "R17"} and not naming & {h.record_id for h in result.similarity}


def test_a_missing_raw_value_is_sent_back_once(ref_db):
    def drop_values(out):
        for item in out["items"]:
            item["text"] = "A plain fact."

    fake = backend(2, texts=[fake_texts(mutate=drop_values), fake_texts()])
    result = compile_with(ref_db, fake, "pump-p101-ref")
    assert result.problems == []
    calls = fake.calls_for(TEXTS_AGENT)
    assert len(calls) == 2
    assert "must contain the raw value" in calls[1]["messages"][-1]["content"]


def test_a_draft_that_fails_twice_stops_the_compile(ref_db):
    def blank_name(out):
        out["checks"][0]["name"] = ""

    fake = backend(2, texts=[fake_texts(mutate=blank_name), fake_texts(mutate=blank_name)])
    with pytest.raises(CompileError) as e:
        compile_with(ref_db, fake, "pump-p101-ref")
    assert "check C1: name and result_text must not be empty" in e.value.problems
    assert fake.calls_for(STAGE_AGENT) == []


def test_check_names_and_aliases_are_checked(ref_db):
    def share_alias(out):
        out["checks"][1]["aliases"] = [out["checks"][0]["aliases"][0], "x", "y"]
        out["checks"][2]["aliases"] = ["only one"]
        out["checks"][3]["interpretive_record_ids"] = ["R1"]

    fake = backend(2, texts=[fake_texts(mutate=share_alias), fake_texts()])
    compile_with(ref_db, fake, "pump-p101-ref")
    rejected = fake.calls_for(TEXTS_AGENT)[1]["messages"][-1]["content"]
    assert 'checks C1 and C2 both use "check 1 alias 1"' in rejected
    assert "check C3: give 3 to 8 aliases, not 1" in rejected
    assert "check C4: interpretive_record_ids ['R1'] are not this check's records" in rejected


def test_stage_drafts_are_held_to_the_trigger_hints_and_key_terms(ref_db):
    def bad(out):
        out["trigger_record_id"] = "R14"
        out["hint_3"] = "Think again about what you have seen."
        out["hint_1"] = f"Is it recirculation? Try the {out['survival_question'].split(' result')[0][4:]}."
        out["acceptable_alternative_frames"] = ["a", "b", "c", "d"]

    fake = backend(2, stage=[fake_stage(mutate=bad), fake_stage(), fake_stage()])
    result = compile_with(ref_db, fake, "pump-p101-ref")
    assert result.problems == []
    rejected = fake.calls_for(STAGE_AGENT)[1]["messages"][-1]["content"]
    assert "trigger_record_id must be the given trigger R15" in rejected
    assert "hint_3 must point to the trigger check by name" in rejected
    assert "hint_1 names the trigger check; only hint_3 may" in rejected
    assert "hint_1 uses key terms ['recirculation']" in rejected
    assert "acceptable_alternative_frames: at most 3, none empty" in rejected


def test_an_unknown_trigger_must_be_a_candidate_of_the_stage(c6_db):
    def outside(out):
        out["trigger_record_id"] = "R24"  # after the turning point
        out["trigger_reason"] = ""

    fake = backend(1, stage=[fake_stage(mutate=outside), fake_stage()])
    compile_with(c6_db, fake, "pump-p101")
    rejected = fake.calls_for(STAGE_AGENT)[1]["messages"][-1]["content"]
    assert "trigger_record_id must be one of the candidates" in rejected and "'R16'" in rejected
    assert "trigger_reason: say in one sentence why" in rejected


def test_similarity_hits_point_at_held_back_records_of_the_same_or_later_stages(ref_db):
    result = compile_with(ref_db, backend(2), "pump-p101-ref")
    held = {rid: k for k, s in enumerate(result.lesson.stages) for rid in s.held_back_record_ids}
    for hit in result.similarity:
        stage = 0 if hit.where.startswith(("brief", "s1", "check s1")) else 1
        assert held[hit.record_id] >= stage and hit.score >= result.threshold


# ---------------------------------------------------------------------------
# tutor compile, tutor lesson diff
# ---------------------------------------------------------------------------


@pytest.fixture
def cli_env(monkeypatch, tmp_path, ref_db):
    from tutor import cli

    lessons = tmp_path / "lessons"
    lessons.mkdir()
    cfg = load_tutor_config().model_copy(update={"lessons_dir": str(lessons), "capture_db": str(ref_db)})
    monkeypatch.setattr(cli, "load_tutor_config", lambda: cfg)
    fakes: list[FakeBackend] = []

    def build(tutor_db, capture_db, fake_factory=lambda: backend(2)):
        fakes.append(fake_factory())
        return build_tutor(tmp_path / "tutor.db", capture_db or ref_db, backend=fakes[-1], embedder=HashingEmbedder())

    monkeypatch.setattr(cli, "_build", build)
    return {"lessons": lessons, "fakes": fakes, "cli": cli, "tmp": tmp_path}


def test_cli_compile_writes_an_unreviewed_lesson_that_can_be_approved(cli_env):
    runner, lessons = CliRunner(), cli_env["lessons"]
    report = cli_env["tmp"] / "report.md"
    r = runner.invoke(app, ["compile", "--case", "pump-p101-ref", "--report", str(report)])
    assert r.exit_code == 0, r.output
    path = lessons / "pump_p101_ref.json"
    assert load_lesson(path).reviewed is False
    assert "pump_p101_ref v1 written to" in r.output and "0 structural problem(s)" in r.output
    assert report.read_text(encoding="utf-8").startswith("# Compile report: pump_p101_ref")
    again = runner.invoke(app, ["compile", "--case", "pump-p101-ref"])
    assert again.exit_code == 1 and "exists. Use --force" in again.output
    forced = runner.invoke(app, ["compile", "--case", "pump-p101-ref", "--force", "--lesson-id", "other_id"])
    assert forced.exit_code == 0 and (lessons / "other_id.json").exists()
    assert runner.invoke(app, ["lesson", "check", "pump_p101_ref"]).exit_code == 0
    approved = runner.invoke(app, ["lesson", "approve", "pump_p101_ref"])
    assert approved.exit_code == 0 and load_lesson(path).reviewed is True


def test_cli_compile_writes_nothing_when_a_draft_fails(cli_env, monkeypatch):
    cli, fakes = cli_env["cli"], cli_env["fakes"]
    blank = fake_texts(mutate=lambda out: out["checks"][0].update(name=""))
    original = cli._build
    monkeypatch.setattr(cli, "_build", lambda t, c: original(t, c, lambda: backend(2, texts=[blank, blank])))
    r = CliRunner().invoke(app, ["compile", "--case", "pump-p101-ref"])
    assert r.exit_code == 1 and "Compile stopped, nothing written" in r.output
    assert list(cli_env["lessons"].iterdir()) == []
    assert len(fakes[-1].calls_for(TEXTS_AGENT)) == 2
    unknown = CliRunner().invoke(app, ["compile", "--case", "no-such-case"])
    assert unknown.exit_code == 1 and "No case 'no-such-case'" in unknown.output


def test_lesson_diff_compares_record_by_record(ref_reader, tmp_path):
    records = {r.record_id: r for r in ref_reader.get_timeline("pump-p101-ref")}
    same = diff_lessons(MOCK_LESSON, MOCK_LESSON, records)
    assert "35 of 35 records are placed alike" in same
    moved = MOCK_LESSON.model_copy(deep=True)
    moved.lesson_id = "moved"
    check = next(c for c in moved.stages[0].requestable_checks if c.source_record_id == "R5")
    moved.stages[0].requestable_checks.remove(check)
    moved.stages[0].held_back_record_ids.append("R5")
    moved.key_terms = [*moved.key_terms[1:], "new term"]
    text = diff_lessons(MOCK_LESSON, moved, records)
    assert "34 of 35 records are placed alike" in text
    assert f"| R5 | observation | s1 check {check.check_id} | s1 held |" in text
    assert f"| {check.check_id} (R5) | - |" in text
    assert f"- Only in A: {MOCK_LESSON.key_terms[0]}" in text and "- Only in B: new term" in text
    other = MOCK_LESSON.model_copy(update={"case_id": "other-case"})
    assert "for different cases" in diff_lessons(MOCK_LESSON, other)


def test_cli_lesson_diff_writes_markdown(c6_db, tmp_path):
    out = tmp_path / "diff.md"
    r = CliRunner().invoke(app, ["lesson", "diff", str(REPO_ROOT / "data/lessons/pump_p101_handbuilt.json"),
                                 str(REPO_ROOT / "data/lessons/pump_p101_handbuilt.json"), "--capture-db", str(c6_db),
                                 "--out", str(out)])
    assert r.exit_code == 0, r.output
    assert "59 of 59 records are placed alike" in out.read_text(encoding="utf-8")


def test_a_note_that_says_the_record_adds_nothing_is_not_flagged_as_adding_a_detail():
    adds = ["the new record adds that it was at 09:00.", "The new record adds the date, 1 March.",
            "the new record adds when it ran."]
    nothing = ["the new record adds no detail.", "The new record adds nothing.", "it does not add a time.",
               "the new record doesn't add anything.", "the earlier record additionally gives the readings."]
    assert all(ADDS_DETAIL.search(n) for n in adds) and not any(ADDS_DETAIL.search(n) for n in nothing)
