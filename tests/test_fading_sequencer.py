"""T7: the case set, fading across sessions, stage ranges, the cross-case question and the case
sequencer, with its CLI (`tutor next`) and the multi-session simulations (`tutor sim-course`).

PLAN T7, done when: the case set loads with its cross-case links; fading sets each coach session's
support from the learner's last finished sessions (Q39, Q40); a session can run a range of a lesson's
stages, with a recap of the earlier ones and a partial close (Q36); the cross-case question opens a
differs_from pick (Q37); the sequencer picks anchor → differs_from → similar_to → return, with one
remedial case per missed turning point and no chains (Q35, Q38). Offline: the T7 case set is loaded
through Merge with the hashing embedder, the classifier and the simulated novice are scripted, and the
responder echoes its moves. The live runs are in the T7 report.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from capture import cli as capture_cli
from capture.config import load_capture_config
from capture.fixtures import CaseFileError, load_case_set
from capture.merge import Merge
from capture.retrieval import CaptureReader
from capture.runtime import build_capture
from capture.store import CaptureStore
from core.config import REPO_ROOT
from core.db import connect
from core.embeddings import HashingEmbedder
from core.model_config import load_models_config
from tests.fakes import FakeBackend
from tests.test_tutor_cli import echo_moves
from tests.test_tutor_core import _assert_clean, main_script, main_script_rest
from tests.test_tutor_modes import assessment_script
from tests.tutor_fixture import build_capture_db, ch, commit, out, request
from tutor import cli, templates, views
from tutor.config import load_tutor_config
from tutor.fading import fading_window, support_for
from tutor.gate import CROSS_CASE_QUESTION, EXPLAIN_REASONING, PARTIAL_CLOSE, LessonData
from tutor.learner_merge import LearnerMerge
from tutor.runtime import build_tutor
from tutor.schema import FadingTier, Mode, Phase, Support
from tutor.sequencer import CourseError, Sequencer, Step, load_course, start_pick
from tutor.session import TutorSession
from tutor.sim import AGENT as SIM
from tutor.sim import NO_MEMORY, remembered, run_course_sim
from tutor.sim_course_report import collect_course, format_course_report
from tutor.sim_report import run_metrics
from tutor.store import TutorStore

CASE_SET = REPO_ROOT / "data/cases/t7/case_set.yaml"
COURSE = REPO_ROOT / "data/courses/pump_low_flow.yaml"
LESSONS = REPO_ROOT / "data/lessons"
CLASSIFIER, RESPONDER, SUMMARIZER = "tutor.frame_classifier", "tutor.responder", "tutor.session_summarizer"
JUDGE = "tutor.leak_judge"

SUPPORTED = Support(start_hint_level=1, probes_before_hint=2, data_hints=True, tier=FadingTier.supported)
INDEPENDENT = Support(start_hint_level=0, probes_before_hint=3, open_probes=True, explain_reasoning=True,
                      tier=FadingTier.independent)


# ---------------------------------------------------------------------------
# fixtures and helpers
# ---------------------------------------------------------------------------


def build_t7_db(path: Path, case_set: Path = CASE_SET):
    store = CaptureStore.open(path)
    try:
        return load_case_set(store, Merge(store, HashingEmbedder(), load_capture_config().merge), case_set)
    finally:
        store.conn.close()


@pytest.fixture(scope="module")
def t7_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("t7") / "capture.db"
    build_t7_db(path)
    return path


@pytest.fixture(scope="module")
def reader(t7_db):
    r = CaptureReader(t7_db)
    yield r
    r.close()


@pytest.fixture(scope="module")
def course(reader):
    return load_course(COURSE, LESSONS, reader, allow_unreviewed=True)


@pytest.fixture(scope="module")
def mock(course):
    return course.lesson_for("pump-p101-ref")


@pytest.fixture(scope="module")
def cfg():
    return load_tutor_config()


@pytest.fixture
def store():
    return TutorStore(connect(":memory:"))


def lesson_of(course, lesson_id):
    return next(lesson for lesson in course.lessons if lesson.lesson_id == lesson_id)


def start(store, lesson, reader, cfg, mode=Mode.coach, support=None, learner="L1", **opts):
    return TutorSession.start(store, lesson, reader, cfg, learner, mode, support=support, **opts)


def run(sess, script):
    return [sess.step(message, output) for message, output in script]


def rendered(sess, result) -> str:
    return templates.render(result.decision, sess.data, sess.state)


def frame_and_commit(sess, hypothesis="The coupling is misaligned."):
    sess.step(hypothesis, out("frame", ch("new_hypothesis", hypothesis, cited=("b4",))))
    hid = [r for r in sess.store.records(sess.session_id) if r.record_type == "hypothesis"][-1].record_id
    return sess.step("I commit to that.", out("frame", commit(target=hid)))


def stage1_script(hyp="N1"):
    """The mock lesson's stage 1 through the reflection (P09): the core main script, the reframe,
    P10 and the reflection."""
    return main_script(hyp) + main_script_rest(hyp)[:3]


SUMMARY = ("It went from the coupling to not knowing the cause yet.", out("reflect"))


def single_stage_script(lesson):
    """A one-stage lesson start to end: frame, commit, the trigger check, reframe, reflection, summary."""
    trigger = next(c for c in lesson.stages[0].requestable_checks if c.is_trigger)
    return [
        ("Maybe it is the bearing.", out("frame", ch("new_hypothesis", "The bearing.", cited=("b1",)))),
        ("I commit to that.", out("frame", commit("The bearing.", target="N1"))),
        (f"Show me the {trigger.name}.", out("request_check", request(trigger.name))),
        ("Then it is not the bearing. I commit to something else.",
         out("reframe", ch("drop_hypothesis", "Not the bearing.", target="N1"), commit("Something else."),
             accounts="yes", match="frame_after", survival="reframe")),
        ("I would check that first next time.", out("reflect", ch("reflection", "Check that first."),
                                                     reflection="names_strategy")),
        SUMMARY,
    ]


def finished(store, lesson, learner, outcomes, mode=Mode.coach, ended=True, step=None, for_record="none"):
    """A session written directly: its turning-point outcomes ({stage_id: outcome}), ended or not, and
    optionally the sequencer's pick that started it."""
    merge = LearnerMerge.start(store, lesson, learner, mode, Support(start_hint_level=0, probes_before_hint=2))
    sid = merge.state.session_id
    for stage_id, outcome in outcomes.items():
        tp = next(s.turning_point_record_id for s in lesson.stages if s.stage_id == stage_id)
        store.add_tp_outcome(sid, stage_id, tp, outcome, 1, 0, 4, 1)
    if ended:
        store.save_state(merge.state.model_copy(update={"ended": True}))
    if step is not None:
        store.add_pick(learner_id=learner, session_id=sid, course_id="pump-low-flow", lesson_id=lesson.lesson_id,
                       case_id=lesson.case_id, step=step, start_stage=0, end_stage=None, cross_case=False,
                       for_record_id=for_record, reason="test", support_json="{}")
    return sid


class Backend(FakeBackend):
    """The classifier and the simulated novice read from their lists, then fall back to `elaborate`
    and "Hmm."; the responder echoes its moves; the summarizer and the leak judge always succeed."""

    def __init__(self, outputs=(), messages=()):
        super().__init__()
        self.outputs, self.messages = list(outputs), list(messages)
        self.DEFAULTS = {
            **FakeBackend.DEFAULTS, RESPONDER: echo_moves,
            SUMMARIZER: {"summary": "The novice is working.", "cited_record_ids": []},
            JUDGE: {"reveals": False, "explanation": "Nothing held back is named."},
            CLASSIFIER: lambda m: self.outputs.pop(0) if self.outputs else out("elaborate"),
            SIM: lambda m: {"message": self.messages.pop(0) if self.messages else "Hmm."}}


def app_for(tutor_db, capture_db, backend=None):
    return build_tutor(tutor_db, capture_db, backend=backend or Backend(), embedder=HashingEmbedder())


# ---------------------------------------------------------------------------
# the case set (Q33, Q34)
# ---------------------------------------------------------------------------


def test_the_case_set_loads_in_order_with_its_links(t7_db, reader):
    cases = {c.case_id: c for c in reader.list_cases()}
    assert set(cases) == {"pump-p101-ref", "pump-b7-misalignment", "fan-ct3-imbalance", "pump-p102-bearing",
                          "pump-cw2-offcurve"}
    ids = {cid: [r.record_id for r in reader.get_timeline(cid)] for cid in cases}
    assert (ids["pump-p101-ref"][0], ids["pump-cw2-offcurve"][-1]) == ("R1", "R110")
    links = {(lk.record_id, lk.relation.value, lk.other_record_id): lk
             for lk in reader.get_linked_cases("pump-p101-ref")}
    assert set(links) == {("R16", "differs_from", "R52"), ("R16", "similar_to", "R71"),
                          ("R16", "similar_to", "R87"), ("R23", "similar_to", "R104")}
    assert all(lk.direction == "incoming" and lk.reason for lk in links.values())
    assert "out of tolerance" in links[("R16", "differs_from", "R52")].reason
    # one input per source case, a document with the links; a relation_added merge-log entry per link
    conn = sqlite3.connect(t7_db)
    rows = conn.execute("SELECT case_id, kind, source_path FROM inputs WHERE source_path LIKE '%case_set%'").fetchall()
    assert rows == [(c, "document", "data/cases/t7/case_set.yaml") for c in
                    ("pump-b7-misalignment", "fan-ct3-imbalance", "pump-p102-bearing", "pump-cw2-offcurve")]
    assert conn.execute("SELECT COUNT(*) FROM merge_log WHERE decision = 'relation_added' "
                        "AND details LIKE '%case set%'").fetchone()[0] == 4
    conn.close()


def _set_file(tmp_path, links, cases=("data/cases/pump_low_flow/reference_case.yaml",
                                      "data/cases/t7/pump_b7_misalignment.yaml")) -> Path:
    path = tmp_path / "set.yaml"
    path.write_text(yaml.safe_dump({"cases": list(cases), "links": links}, sort_keys=False), encoding="utf-8")
    return path


def _link(src=("pump-b7-misalignment", "b17"), type_="differs_from", tgt=("pump-p101-ref", "c16"), reason="Because."):
    return {"source": {"case": src[0], "temp_id": src[1]}, "type": type_,
            "target": {"case": tgt[0], "temp_id": tgt[1]}, "reason": reason}


@pytest.mark.parametrize("links, message", [
    ([_link(type_="supports")], "not similar_to or differs_from"),
    ([{k: v for k, v in _link().items() if k != "reason"}], "needs source and target"),
    ([_link(reason="   ")], "blank reason"),
    ([_link(tgt=("pump-p101-ref", "c1"))], "both ends must be turning points"),
    ([_link(src=("pump-p101-ref", "c23"))], "must point to another case"),
    ([_link(), _link()], "listed twice"),
    ([_link(src=("pump-b7-misalignment", "b99"))], "has no temp_id"),
    ([_link(tgt=("fan-ct3-imbalance", "f13"))], "is not in this set"),
])
def test_a_bad_link_is_an_error_in_the_file(tmp_path, links, message):
    with pytest.raises(CaseFileError, match=message):
        build_t7_db(tmp_path / "capture.db", _set_file(tmp_path, links))


def test_capture_load_case_set_command(tmp_path, monkeypatch):
    db = tmp_path / "capture.db"
    monkeypatch.setattr(capture_cli, "_build", lambda path: build_capture(db, backend=FakeBackend(),
                                                                        embedder=HashingEmbedder()))
    result = CliRunner().invoke(capture_cli.app, ["load-case-set", str(CASE_SET), "--db", str(db)])
    assert result.exit_code == 0, result.output
    assert "Loaded case pump-p101-ref: 35 records (R1–R35)." in result.output
    assert "Loaded case pump-cw2-offcurve: 19 records (R92–R110)." in result.output
    assert "Added 4 cross-case link(s)." in result.output
    bad = _set_file(tmp_path, [_link(reason=" ")])
    monkeypatch.setattr(capture_cli, "_build", lambda path: build_capture(tmp_path / "other.db", backend=FakeBackend(),
                                                                        embedder=HashingEmbedder()))
    result = CliRunner().invoke(capture_cli.app, ["load-case-set", str(bad), "--db", str(tmp_path / "other.db")])
    assert result.exit_code == 1 and "blank reason" in result.output


# ---------------------------------------------------------------------------
# fading (Q39, Q40)
# ---------------------------------------------------------------------------


def test_a_new_learner_gets_the_default_support(store, cfg):
    s = support_for(store, "L1", cfg)
    assert (s.tier, s.start_hint_level, s.probes_before_hint) == (FadingTier.default, 0, cfg.probes_before_hint)
    assert not (s.data_hints or s.open_probes or s.explain_reasoning)
    assert s.basis == "no finished sessions with a turning-point outcome yet"


def _sessions(store, course, learner, per_session):
    """One finished coach session per entry: the mock lesson for two outcomes, B for one."""
    mock, b7 = course.lesson_for("pump-p101-ref"), course.lesson_for("pump-b7-misalignment")
    sids = []
    for outcomes in per_session:
        lesson = mock if len(outcomes) == 2 else b7
        sids.append(finished(store, lesson, learner, dict(zip(("s1", "s2"), outcomes, strict=False))))
    return sids


@pytest.mark.parametrize("per_session, tier", [
    ([["missed"], ["missed"]], FadingTier.supported),
    ([["missed", "reached_unprompted"], ["missed"]], FadingTier.supported),  # 2 of 3
    ([["missed"], ["reached_unprompted"]], FadingTier.default),  # half is not a majority
    ([["reached_unprompted"], ["reached_unprompted"]], FadingTier.independent),
    ([["reached_unprompted", "reached_unprompted"], ["reached_with_help"]], FadingTier.independent),
    ([["reached_unprompted"], ["reached_with_help"]], FadingTier.default),  # with help counts for neither
    ([["missed"], ["reached_with_help"]], FadingTier.default),
    ([["reached_with_help"], ["reached_with_help"]], FadingTier.default),
])
def test_the_tier_is_a_strict_majority_of_the_window(store, course, cfg, per_session, tier):
    _sessions(store, course, "L1", per_session)
    s = support_for(store, "L1", cfg)
    assert s.tier == tier
    if tier == FadingTier.supported:
        assert (s.start_hint_level, s.probes_before_hint, s.data_hints) == (1, cfg.probes_before_hint, True)
        assert not (s.open_probes or s.explain_reasoning)
    elif tier == FadingTier.independent:
        assert (s.start_hint_level, s.probes_before_hint) == (0, cfg.probes_before_hint + 1)
        assert s.open_probes and s.explain_reasoning and not s.data_hints
    else:
        assert (s.start_hint_level, s.probes_before_hint) == (0, cfg.probes_before_hint)
        assert not (s.data_hints or s.open_probes or s.explain_reasoning)


def test_the_window_is_the_last_two_finished_scored_sessions(store, course, cfg):
    mock, b7 = course.lesson_for("pump-p101-ref"), course.lesson_for("pump-b7-misalignment")
    _sessions(store, course, "L1", [["missed"], ["missed"]])
    keep = [finished(store, b7, "L1", {"s1": "reached_unprompted"}),
            finished(store, b7, "L1", {"s1": "reached_unprompted"}, mode=Mode.assessment)]
    finished(store, mock, "L1", {"s1": "missed"}, mode=Mode.model)  # modeling: the novice isn't solving
    finished(store, b7, "L1", {"s1": "missed"}, ended=False)  # not finished
    finished(store, b7, "L1", {})  # finished, nothing scored
    finished(store, b7, "L2", {"s1": "missed"})  # another learner
    w = fading_window(store, "L1", cfg)
    assert w.session_ids == keep and w.outcomes == ["reached_unprompted"] * 2
    s = support_for(store, "L1", cfg)
    assert s.tier == FadingTier.independent
    assert s.basis == (f"last 2 session(s) ({', '.join(keep)}): 2 turning point(s), 0 missed, "
                       "2 reached unprompted, 0 reached with help")


def test_tiers_are_set_afresh_each_session(store, course, cfg):
    """Two independent windows in a row still give probes_before_hint + 1, not + 2; misses after them
    give the supported tier at once."""
    _sessions(store, course, "L1", [["reached_unprompted"]] * 4)
    assert support_for(store, "L1", cfg).probes_before_hint == cfg.probes_before_hint + 1
    _sessions(store, course, "L1", [["missed"], ["missed"]])
    assert support_for(store, "L1", cfg).tier == FadingTier.supported


# ---------------------------------------------------------------------------
# the starting hint and data hints (Q40 1a, 2)
# ---------------------------------------------------------------------------


def test_the_supported_tier_gives_the_starting_hint_after_the_commit(store, mock, reader, cfg):
    sess, first = start(store, mock, reader, cfg, support=SUPPORTED)
    hint_1 = mock.stages[0].hint_ladder.text(1)
    assert first.moves == ["brief"] and hint_1 not in first.context.text  # no hint before the commit (Q15)
    r = frame_and_commit(sess)
    assert (r.rule, r.moves) == ("P12", ["hint", "probe"])
    hint = r.decision.moves[0].params
    # The earliest stage-1 check in timeline order that isn't the trigger: operating conditions (R5).
    assert hint == {"level": 1, "text": hint_1, "starting": True, "released_check_id": "s1-operating-conditions"}
    assert "s1-operating-conditions" in sess.state.released_ids
    assert sess.state.hint_level["s1"] == 1  # the level does not change
    assert "Give this hint now, after their commitment (hint level 1)" in r.context.text
    assert sess.data.checks["s1-operating-conditions"].result_text in r.context.text
    # The next hint is level 2, without data; the starting hint is not given again.
    r = sess.step("Can you help?", out("ask_help"))
    assert (r.rule, r.moves) == ("P13", ["hint"]) and sess.state.hint_level["s1"] == 2
    assert r.decision.moves[0].params == {"level": 2, "text": mock.stages[0].hint_ladder.text(2)}
    r = sess.step("Hmm.", out("elaborate"))
    assert "hint" not in r.moves


def test_the_starting_hint_follows_a_held_result_and_skips_it(store, mock, reader, cfg):
    """P05 at the commit: the held result goes out, then the starting hint, whose data is the next
    unseen check (listen, R12), not the one released in the same turn."""
    sess, _ = start(store, mock, reader, cfg, support=SUPPORTED)
    sess.step("Misaligned? Show me the operating conditions.",
              out("frame", ch("new_hypothesis", "The coupling is misaligned.", cited=("b4",)),
                  request("operating conditions", target="N1")))
    r = sess.step("I commit to that.", out("frame", commit(target="N1")))
    assert (r.rule, r.moves) == ("P05", ["check_result", "hint"])
    assert r.decision.moves[-1].params["released_check_id"] == "s1-listen"
    assert {"s1-operating-conditions", "s1-listen"} <= set(sess.state.released_ids)
    assert sess.state.phase == Phase.investigate


def test_without_data_hints_the_starting_hint_releases_nothing(store, mock, reader, cfg):
    sess, _ = start(store, mock, reader, cfg, support=Support(start_hint_level=2, probes_before_hint=2))
    r = frame_and_commit(sess)
    assert r.moves == ["hint", "probe"]
    assert r.decision.moves[0].params == {"level": 2, "text": mock.stages[0].hint_ladder.text(2), "starting": True}
    released = set(sess.state.released_ids)
    assert not released & {c.check_id for c in mock.stages[0].requestable_checks}


def test_a_level_one_hint_with_data_hints_releases_the_earliest_unseen_check(store, mock, reader, cfg):
    sess, _ = start(store, mock, reader, cfg, support=Support(start_hint_level=0, probes_before_hint=2,
                                                              data_hints=True))
    assert frame_and_commit(sess).moves == ["probe"]  # level 0: no starting hint
    sess.step("Show me the operating conditions.", out("request_check", request("operating conditions")))
    r = sess.step("Can you help?", out("ask_help"))
    assert (r.rule, r.moves) == ("P13", ["hint"])
    assert r.decision.moves[0].params["released_check_id"] == "s1-listen"
    assert "s1-listen" in sess.state.released_ids


def test_each_stage_gives_its_own_starting_hint(store, mock, reader, cfg):
    """From stage 2 (a range start), the starting hint's data is stage 2's own non-trigger check."""
    sess, _ = start(store, mock, reader, cfg, support=SUPPORTED, start_stage=1)
    r = frame_and_commit(sess, "A bearing problem.")
    assert r.moves == ["hint", "probe"]
    assert r.decision.moves[0].params["released_check_id"] == "s2-throttle-test"
    assert r.decision.moves[0].params["text"] == mock.stages[1].hint_ladder.text(1)


@pytest.mark.parametrize("mode", [Mode.assessment, Mode.model])
def test_no_fading_outside_coach_mode(store, mock, reader, cfg, mode):
    for support in (SUPPORTED, INDEPENDENT):
        sess, first = start(store, mock, reader, cfg, mode=mode, support=support)
        s = sess.state.support
        assert (s.tier, s.start_hint_level, s.data_hints, s.open_probes, s.explain_reasoning) == (
            FadingTier.default, 0, False, False, False)
        assert s.probes_before_hint == support.probes_before_hint
        assert "explain_reasoning" not in first.decision.moves[-1].params


# ---------------------------------------------------------------------------
# the independent tier (Q40 3, 4)
# ---------------------------------------------------------------------------


def test_the_independent_tier_asks_for_reasoning_and_probes_openly(store, mock, reader, cfg):
    sess, first = start(store, mock, reader, cfg, support=INDEPENDENT)
    assert first.decision.moves[0].params["explain_reasoning"] is True
    assert f'Tell them, as written: "{EXPLAIN_REASONING}"' in first.context.text
    assert EXPLAIN_REASONING in rendered(sess, first)
    r = frame_and_commit(sess)
    assert (r.rule, r.moves) == ("P12", ["probe"]) and r.decision.moves[0].params["focus"] == "open"
    assert "Do not point at any item, check or part of the system" in r.context.text
    assert rendered(sess, r) == "Where are you going with this?"
    # The default tier keeps the first-check probe.
    other, _ = start(store, mock, reader, cfg, learner="L2")
    r = frame_and_commit(other)
    assert "What will you check first" in rendered(other, r) and "Do not point" not in r.context.text


def test_the_next_stage_brief_repeats_the_reasoning_line(store, mock, reader, cfg):
    sess, _ = start(store, mock, reader, cfg, support=INDEPENDENT)
    results = run(sess, stage1_script())
    last = results[-1]
    assert (last.rule, last.moves) == ("P09", ["brief"])
    assert last.decision.moves[0].params["explain_reasoning"] is True
    assert EXPLAIN_REASONING in last.context.text


# ---------------------------------------------------------------------------
# stage ranges (Q36)
# ---------------------------------------------------------------------------


def test_a_session_from_stage_two_recaps_stage_one_first(store, mock, reader, cfg):
    """The return visit: the anchor session ran stage 1 only; the next session of the lesson starts at
    stage 2 with a recap of what the learner saw: the brief, stage 1's reveal, and the two check results
    they got (bearing temperature, asked for; alignment, the trigger). Other stage-1 checks stay on the
    menu, unreleased."""
    first_visit, _ = start(store, mock, reader, cfg, end_stage=0)
    run(first_visit, stage1_script() + [SUMMARY])
    assert first_visit.state.ended
    sess, first = start(store, mock, reader, cfg, start_stage=1)
    assert (first.rule, first.moves) == ("P01", ["recap", "brief"])
    recap, brief = (m.params for m in first.decision.moves)
    s1, s2 = mock.stages
    assert recap["stage_ids"] == ["s1"]
    assert recap["item_ids"] == [i.item_id for i in mock.brief.released] + [i.item_id for i in s1.released_at_start]
    assert recap["check_ids"] == ["s1-alignment", "s1-bearing-temperature"]  # timeline order: R14, R17
    assert recap["record_ids"] == list(s1.held_back_record_ids)
    assert (brief["stage_id"], brief["item_ids"]) == ("s2", ["s2-1"])
    assert brief["menu"] == [c.name for c in (*s1.requestable_checks, *s2.requestable_checks)]
    st = sess.state
    assert (st.stage_index, st.stage_id, st.phase, st.start_stage, st.end_stage) == (1, "s2", Phase.frame, 1, None)
    assert st.revealed_stages == ["s1"] and st.tp_outcomes == {}
    assert set(recap["item_ids"] + recap["check_ids"] + recap["record_ids"] + ["s2-1"]) <= set(st.released_ids)
    data = LessonData.load(mock, reader)
    unseen = data.checks["s1-operating-conditions"]
    assert unseen.check_id not in st.released_ids and unseen.result_text not in first.context.text
    # Stage 1 in full, nothing of stage 2 held back, no key term: in the context and in the template text.
    for rid in s1.held_back_record_ids:
        assert data.records[rid].content in first.context.text
    for c in recap["check_ids"]:
        assert data.checks[c].result_text in first.context.text
    _assert_clean(first.context.text, data, 1, 0, "recap context")
    text = rendered(sess, first)
    assert text.startswith("Where we left this case last time:")
    _assert_clean(text, data, 1, 0, "recap template")
    # The unseen check can still be asked for, and gets its result.
    frame_and_commit(sess, "A bearing problem.")
    r = sess.step("Can I see the operating conditions?", out("request_check", request("operating conditions")))
    assert (r.rule, r.moves) == ("P05", ["check_result"]) and unseen.check_id in sess.state.released_ids


def test_a_recap_without_an_earlier_visit_has_no_check_results(store, mock, reader, cfg):
    _, first = start(store, mock, reader, cfg, start_stage=1, learner="L9")
    assert first.decision.moves[0].params["check_ids"] == []


def test_a_session_from_stage_two_scores_only_stage_two(store, mock, reader, cfg):
    sess, _ = start(store, mock, reader, cfg, start_stage=1)
    script = [
        ("Maybe a bearing problem.", out("frame", ch("new_hypothesis", "A bearing problem.", cited=("b4",)))),
        ("I commit to that.", out("frame", commit("A bearing problem.", target="N1"))),
        ("What about the discharge valve?", out("request_check", request("discharge valve"))),
        *main_script_rest("N1")[5:7],  # the reframe to the flow, the reflection
        SUMMARY,
    ]
    assert [r.rule for r in run(sess, script)] == ["P11", "P12", "P03", "P07", "P09", "P00"]
    assert sess.state.ended and sess.state.revealed_stages == ["s1", "s2"]
    assert [o["stage_id"] for o in store.tp_outcomes(sess.session_id)] == ["s2"]
    c = mock.closing
    assert set(c.outcome_ids + c.reflection_ids) <= set(sess.state.released_ids)  # the full close


def test_a_session_that_stops_after_stage_one_closes_partially(store, mock, reader, cfg):
    sess, first = start(store, mock, reader, cfg, end_stage=0)
    assert first.moves == ["brief"] and sess.state.end_stage == 0
    last = run(sess, stage1_script())[-1]
    assert (last.rule, last.moves) == ("P09", ["close"])
    assert last.decision.moves[0].params == {"outcome_ids": [], "open_question_ids": [], "reflection_ids": [],
                                             "partial": True}
    assert sess.state.phase == Phase.close and sess.state.stage_index == 0
    data = LessonData.load(mock, reader)
    c = mock.closing
    assert not set(c.outcome_ids + c.reflection_ids + ["s2-1"]) & set(sess.state.released_ids)
    assert PARTIAL_CLOSE in last.context.text and PARTIAL_CLOSE in rendered(sess, last)
    for rid in c.outcome_ids + c.reflection_ids:
        assert data.records[rid].content not in last.context.text
    _assert_clean(last.context.text, data, 0, 0, "partial close")
    _assert_clean(rendered(sess, last), data, 0, 0, "partial close template")
    r = sess.step(*SUMMARY)
    assert r.rule == "P00" and sess.state.ended
    assert [o["stage_id"] for o in store.tp_outcomes(sess.session_id)] == ["s1"]


def test_the_last_stage_as_end_stage_is_the_whole_lesson(store, mock, reader, cfg):
    sess, _ = start(store, mock, reader, cfg, end_stage=1)
    assert sess.state.end_stage is None


def test_an_assessment_range_reveals_only_its_stages(store, mock, reader, cfg):
    sess, first = start(store, mock, reader, cfg, mode=Mode.assessment, end_stage=0)
    assert first.moves == ["brief"]
    results = run(sess, assessment_script()[:6])
    last = results[-1]
    assert (last.rule, last.moves) == ("P07", ["reveal", "close"])
    reveal, close = (m.params for m in last.decision.moves)
    assert (reveal["stage_id"], reveal["part"], reveal["parts"]) == ("s1", 1, 1)
    assert close["partial"] and sess.state.revealed_stages == ["s1"]
    assert sess.step(*SUMMARY).rule == "P00"
    assert [o["stage_id"] for o in store.tp_outcomes(sess.session_id)] == ["s1"]

    sess, first = start(store, mock, reader, cfg, mode=Mode.assessment, start_stage=1, learner="L2")
    assert first.moves == ["recap", "brief"]
    frame_and_commit(sess, "A bearing problem.")
    last = run(sess, assessment_script()[9:11])[-1]
    assert (last.rule, last.moves) == ("P07", ["reveal", "close"])
    assert last.decision.moves[0].params["stage_id"] == "s2" and last.decision.moves[0].params["parts"] == 1
    assert "partial" not in last.decision.moves[1].params
    assert [o["stage_id"] for o in store.tp_outcomes(sess.session_id)] == ["s2"]


@pytest.mark.parametrize("start_stage, end_stage", [(2, None), (-1, None), (1, 0), (0, 2)])
def test_a_range_outside_the_lesson_is_refused(store, mock, reader, cfg, start_stage, end_stage):
    with pytest.raises(ValueError, match="stage range"):
        start(store, mock, reader, cfg, start_stage=start_stage, end_stage=end_stage)
    assert store.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


def test_modeling_mode_refuses_a_partial_range(store, mock, reader, cfg):
    for opts in ({"start_stage": 1}, {"end_stage": 0}):
        with pytest.raises(ValueError, match="modeling mode runs the whole lesson"):
            start(store, mock, reader, cfg, mode=Mode.model, **opts)
    sess, _ = start(store, mock, reader, cfg, mode=Mode.model, end_stage=1)  # the whole lesson is fine
    assert sess.state.end_stage is None


def test_run_metrics_mark_stages_outside_the_range(tmp_path, t7_db, course, mock):
    app = app_for(tmp_path / "tutor.db", t7_db, Backend())
    sess, _ = app.start(mock, "L1", start_stage=1)
    run_id = app.store.add_sim_run(session_id=sess.session_id, persona="reasonable", run_index=1, mode="coach",
                                   max_turns=5, stop_reason="max_turns", novice_turns=0, classifier_failures=0,
                                   first_call_id=0, last_call_id=app.store.last_call_id())
    row = next(r for r in app.store.sim_runs() if r["run_id"] == run_id)
    metrics = run_metrics(app.store, mock, row, load_models_config())
    assert [(s.stage_id, s.outcome) for s in metrics.stages] == [("s1", "not_in_range"), ("s2", "cut_off")]


def test_tutor_state_shows_the_range_and_the_support(store, mock, reader, cfg):
    sess, _ = start(store, mock, reader, cfg, support=SUPPORTED, start_stage=1, cross_case=True)
    text = views.state_view(store, sess.session_id, 3)
    assert ("support: tier supported, start level 1, probes before hint 2 (data hints)" in text
            and "stages 2 to the end · opened with the cross-case question" in text)
    sess, _ = start(store, mock, reader, cfg, end_stage=0, learner="L2")
    assert "stages 1 to 1\n" in views.state_view(store, sess.session_id, 3)


# ---------------------------------------------------------------------------
# the cross-case question (Q37)
# ---------------------------------------------------------------------------


def test_the_cross_case_question_opens_the_brief(store, course, reader, cfg):
    b7 = course.lesson_for("pump-b7-misalignment")
    sess, first = start(store, b7, reader, cfg, cross_case=True)
    assert sess.state.cross_case and first.decision.moves[0].params["cross_case"] is True
    ctx = first.context.text
    assert f'Then ask this question, as written, and nothing else: "{CROSS_CASE_QUESTION}"' in ctx
    assert "Do not say which earlier case" in ctx and "Then ask for the problem" not in ctx
    text = rendered(sess, first)
    assert text.endswith(CROSS_CASE_QUESTION) and "What do you think the problem is" not in text
    # Nothing of the earlier case reaches the context, and nothing held back of this one.
    for record in reader.get_timeline("pump-p101-ref"):
        assert record.content not in ctx
    _assert_clean(ctx, LessonData.load(b7, reader), 0, -1, "cross-case brief")
    plain, first = start(store, b7, reader, cfg, learner="L2")
    assert CROSS_CASE_QUESTION not in first.context.text and "What do you think the problem is" in rendered(plain, first)


# ---------------------------------------------------------------------------
# the course and the sequencer (Q35, Q38)
# ---------------------------------------------------------------------------


def _course_file(tmp_path, lessons, **extra) -> Path:
    path = tmp_path / "course.yaml"
    path.write_text(yaml.safe_dump({"course_id": "c", "title": "C", "lessons": lessons, **extra}), encoding="utf-8")
    return path


def test_a_course_refuses_unreviewed_lessons(reader):
    with pytest.raises(CourseError, match="lesson pump_low_flow_mock has not been reviewed: approve it"):
        load_course(COURSE, LESSONS, reader)


@pytest.mark.parametrize("lessons, extra, message", [
    (["pump_low_flow_mock", "pump_low_flow_mock"], {}, "two lessons for case pump-p101-ref"),
    (["no_such_lesson"], {}, "no lesson file"),
    ([], {}, "expected course_id, title and a list of lessons"),
    (["pump_low_flow_mock"], {"extra": 1}, "expected course_id"),
])
def test_bad_course_files_are_refused(tmp_path, reader, lessons, extra, message):
    with pytest.raises(CourseError, match=message):
        load_course(_course_file(tmp_path, lessons, **extra), LESSONS, reader, allow_unreviewed=True)


def test_a_course_needs_its_cases_and_sound_lessons(tmp_path, reader):
    ref_only = CaptureReader(build_capture_db(tmp_path / "ref.db"))
    try:
        with pytest.raises(CourseError, match="case pump-b7-misalignment is not in the capture database"):
            load_course(COURSE, LESSONS, ref_only, allow_unreviewed=True)
    finally:
        ref_only.close()
    lessons = tmp_path / "lessons"
    lessons.mkdir()
    data = json.loads((LESSONS / "pump_b7_misalignment.json").read_text(encoding="utf-8"))
    data["stages"][0]["held_back_record_ids"].append("R999")
    (lessons / "pump_b7_misalignment.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(CourseError, match="fails .* structural check"):
        load_course(_course_file(tmp_path, ["pump_b7_misalignment"]), lessons, reader, allow_unreviewed=True)


def test_the_plan_comes_from_the_links(course, reader, store, cfg):
    seq = Sequencer(course, reader, store, cfg)
    assert len(seq.concepts) == 1
    c = seq.concepts[0]
    assert c.case_ids == course.case_ids
    assert (c.anchor.case_id, c.anchor.record_id, c.anchor.stage_index, c.anchor.links) == ("pump-p101-ref", "R16",
                                                                                           0, 3)
    assert [(s.step, s.lesson_id, s.start_stage, s.end_stage, s.record_id) for s in c.plan] == [
        (Step.anchor, "pump_low_flow_mock", 0, 0, "R16"),
        (Step.differs_from, "pump_b7_misalignment", 0, None, "R52"),
        (Step.similar_to, "fan_ct3_imbalance", 0, None, "R71"),  # the fan: less tag overlap than P-102
        (Step.return_, "pump_low_flow_mock", 1, None, "R23"),
    ]
    assert seq.anchor_problems(reader.get_records(["R16"])[0]) == []
    assert seq.anchor_problems(reader.get_records(["R23"])[0]) == [
        "trigger record R22 is not documented or verified evidence, and no such record supports it"]
    text = seq.explain()
    assert "Anchor: R16 in pump-p101-ref" in text and "R23 (pump-p101-ref) can't be the anchor" in text
    assert "4. return: pump_low_flow_mock, stage 2 to end (turning point R23)" in text


def test_unlinked_cases_are_concepts_of_their_own(tmp_path, reader, store, cfg):
    """B and C link only to the reference case: without it, two one-case concepts, taken in pool order."""
    two = load_course(_course_file(tmp_path, ["pump_b7_misalignment", "fan_ct3_imbalance"]), LESSONS, reader,
                      allow_unreviewed=True)
    seq = Sequencer(two, reader, store, cfg)
    assert [c.case_ids for c in seq.concepts] == [["pump-b7-misalignment"], ["fan-ct3-imbalance"]]
    first = seq.concepts[0]
    assert [(s.step, s.end_stage) for s in first.plan] == [(Step.anchor, None)]
    assert any("no return step" in n for n in first.notes)
    assert any("differs_from R52" in n for n in first.notes)
    pick = seq.next("L1").pick
    assert (pick.step, pick.lesson.lesson_id) == (Step.anchor, "pump_b7_misalignment")
    finished(store, pick.lesson, "L1", {"s1": "reached_unprompted"})
    assert seq.next("L1").pick.lesson.lesson_id == "fan_ct3_imbalance"


def test_next_follows_the_plan_with_fading(course, reader, store, cfg):
    seq = Sequencer(course, reader, store, cfg)
    mock, b7, fan = (course.lesson_for(c) for c in ("pump-p101-ref", "pump-b7-misalignment", "fan-ct3-imbalance"))
    pick = seq.next("L1").pick
    assert (pick.step, pick.lesson.lesson_id, pick.start_stage, pick.end_stage, pick.cross_case) == (
        Step.anchor, "pump_low_flow_mock", 0, 0, False)
    assert (pick.stages_text(), pick.support.tier, pick.for_record_id) == ("stage 1", FadingTier.default, "none")
    finished(store, mock, "L1", {"s1": "reached_unprompted"}, step="anchor")
    pick = seq.next("L1").pick
    assert (pick.step, pick.lesson.lesson_id, pick.cross_case, pick.stages_text()) == (
        Step.differs_from, "pump_b7_misalignment", True, "whole lesson")
    assert pick.support.tier == FadingTier.independent  # 1 of 1 reached unprompted
    finished(store, b7, "L1", {"s1": "reached_with_help"}, step="differs_from")
    pick = seq.next("L1").pick
    assert (pick.step, pick.lesson.lesson_id, pick.cross_case) == (Step.similar_to, "fan_ct3_imbalance", False)
    assert pick.support.tier == FadingTier.default
    finished(store, fan, "L1", {"s1": "reached_with_help"}, step="similar_to")
    pick = seq.next("L1").pick
    assert (pick.step, pick.lesson.lesson_id, pick.start_stage, pick.end_stage, pick.stages_text()) == (
        Step.return_, "pump_low_flow_mock", 1, None, "stage 2")
    finished(store, mock, "L1", {"s2": "reached_unprompted"}, step="return")
    result = seq.next("L1")
    assert result.pick is None
    assert result.notes == [("Every concept in the course is done. Not used: pump_p102_bearing, pump_cw2_offcurve "
                             "(tutor run can still run them).")]


def test_a_missed_anchor_gets_one_remedial_case_and_no_chain(course, reader, store, cfg):
    seq = Sequencer(course, reader, store, cfg)
    mock, p102 = course.lesson_for("pump-p101-ref"), course.lesson_for("pump-p102-bearing")
    finished(store, mock, "L1", {"s1": "missed"}, step="anchor")
    pick = seq.next("L1").pick
    # R16's similar cases are the fan (in the plan) and P-102 (not): P-102 first.
    assert (pick.step, pick.lesson.lesson_id, pick.for_record_id) == (Step.remedial, "pump_p102_bearing", "R16")
    assert "R87 similar_to R16" in pick.reason and pick.support.tier == FadingTier.supported
    assert pick.support.start_hint_level == 1 and pick.support.data_hints
    # The remedial session's turning point is missed too: no remedial for it, on with the plan.
    finished(store, p102, "L1", {"s1": "missed"}, step="remedial", for_record="R16")
    result = seq.next("L1")
    assert result.pick.step == Step.differs_from
    assert result.notes == ["R87 missed in a remedial session (S2); remedial cases don't chain."]
    # The anchor lesson run again outside the sequencer, both missed: R16 had its remedial case; R23
    # gets CW-2 (similar_to R23).
    finished(store, mock, "L1", {"s1": "missed", "s2": "missed"})
    result = seq.next("L1")
    assert (result.pick.step, result.pick.lesson.lesson_id, result.pick.for_record_id) == (
        Step.remedial, "pump_cw2_offcurve", "R23")
    assert result.notes == ["R16 was missed, but it already had its remedial case."]


def test_the_remedial_case_skips_cases_done(course, reader, store, cfg):
    seq = Sequencer(course, reader, store, cfg)
    finished(store, course.lesson_for("pump-p102-bearing"), "L1", {"s1": "reached_unprompted"})  # via tutor run
    finished(store, course.lesson_for("pump-p101-ref"), "L1", {"s1": "missed"}, step="anchor")
    pick = seq.next("L1").pick
    assert (pick.step, pick.lesson.lesson_id) == (Step.remedial, "fan_ct3_imbalance")


def test_a_missed_turning_point_without_a_similar_case_goes_on(course, reader, store, cfg):
    seq = Sequencer(course, reader, store, cfg)
    finished(store, course.lesson_for("pump-p101-ref"), "L1", {"s1": "reached_unprompted"}, step="anchor")
    finished(store, course.lesson_for("pump-b7-misalignment"), "L1", {"s1": "missed"}, step="differs_from")
    result = seq.next("L1")
    assert result.pick.step == Step.similar_to
    assert result.notes == ["R52 was missed, and no case not yet done has a turning point similar_to it."]


def test_unfinished_and_modeling_sessions_do_not_count(course, reader, store, cfg):
    seq = Sequencer(course, reader, store, cfg)
    mock = course.lesson_for("pump-p101-ref")
    finished(store, mock, "L1", {"s1": "reached_unprompted"}, ended=False, step="anchor")
    finished(store, mock, "L1", {"s1": "missed", "s2": "missed"}, mode=Mode.model)
    result = seq.next("L1")
    assert result.pick.step == Step.anchor and result.notes == []


def test_assessment_picks_have_no_fading(course, reader, store, cfg):
    seq = Sequencer(course, reader, store, cfg)
    finished(store, course.lesson_for("pump-p101-ref"), "L1", {"s1": "missed"}, step="anchor")
    pick = seq.next("L1", Mode.assessment).pick
    assert pick.step == Step.remedial
    assert (pick.support.tier, pick.support.start_hint_level, pick.support.data_hints) == (FadingTier.default, 0, False)


def test_start_pick_starts_the_range_and_records_the_pick(tmp_path, t7_db, course):
    app = app_for(tmp_path / "tutor.db", t7_db)
    seq = Sequencer(course, app.reader, app.store, app.config)
    pick = seq.next("L1").pick
    session, result = start_pick(app, course, pick, "L1")
    assert result.moves == ["brief"] and session.state.end_stage == 0
    row = app.store.pick_for_session(session.session_id)
    assert {k: row[k] for k in ("learner_id", "course_id", "lesson_id", "case_id", "step", "start_stage",
                                "end_stage", "cross_case", "for_record_id")} == {
        "learner_id": "L1", "course_id": "pump-low-flow", "lesson_id": "pump_low_flow_mock",
        "case_id": "pump-p101-ref", "step": "anchor", "start_stage": 0, "end_stage": 0, "cross_case": 0,
        "for_record_id": "none"}
    assert json.loads(row["support_json"])["tier"] == "default" and row["reason"] == pick.reason
    # Not finished: the anchor is picked again.
    assert seq.next("L1").pick.step == Step.anchor
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        app.store.conn.execute("UPDATE sequencer_picks SET step = 'return'")


# ---------------------------------------------------------------------------
# the CLI: tutor run's fading line, tutor next
# ---------------------------------------------------------------------------


def _patch_build(monkeypatch, tutor_db, capture_db, backend):
    monkeypatch.setattr(cli, "_build", lambda t, c: build_tutor(tutor_db, capture_db, backend=backend,
                                                                embedder=HashingEmbedder()))


def test_tutor_run_prints_the_fading_support(tmp_path, monkeypatch, t7_db):
    _patch_build(monkeypatch, tmp_path / "tutor.db", t7_db, Backend())
    runner = CliRunner()
    args = ["run", "--lesson", "pump_low_flow_mock", "--learner", "L1", "--allow-unreviewed"]
    result = runner.invoke(cli.app, args, input="")
    assert result.exit_code == 0, result.output
    assert ("Support (fading): tier default, start at hint level 0, probes before a hint 2. "
            "Basis: no finished sessions with a turning-point outcome yet.") in result.output
    result = runner.invoke(cli.app, [*args, "--no-fading"], input="")
    assert result.exit_code == 0 and "Support (fading)" not in result.output


def test_tutor_next_dry_run_refusals_and_a_session(tmp_path, monkeypatch, t7_db):
    tutor_db = tmp_path / "tutor.db"
    script = stage1_script() + [SUMMARY]
    backend = Backend([o for _, o in script])
    _patch_build(monkeypatch, tutor_db, t7_db, backend)
    runner = CliRunner()
    args = ["next", "--learner", "L1", "--allow-unreviewed"]
    result = runner.invoke(cli.app, ["next", "--learner", "L1"])
    assert result.exit_code == 1 and "has not been reviewed" in result.output
    result = runner.invoke(cli.app, [*args, "--mode", "model"])
    assert result.exit_code == 1 and "tutor next runs coach or assessment sessions" in result.output
    result = runner.invoke(cli.app, [*args, "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "Course pump-low-flow (Pump vibration and low flow): 5 lesson(s)." in result.output
    assert ("Next for learner L1: pump_low_flow_mock (case pump-p101-ref), stage 1, coach mode. Step: anchor."
            in result.output)
    assert "Support: tier default; start at hint level 0; probes before a hint 2." in result.output
    assert TutorStore.open(tutor_db).conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    # The anchor session, stage 1 only, from scripted stdin.
    result = runner.invoke(cli.app, args, input="".join(m + "\n" for m, _ in script))
    assert result.exit_code == 0, result.output
    store = TutorStore.open(tutor_db)
    sid = store.conn.execute("SELECT session_id FROM sessions").fetchone()[0]
    assert store.load_state(sid).ended and store.pick_for_session(sid)["step"] == "anchor"
    assert [o["stage_id"] for o in store.tp_outcomes(sid)] == ["s1"]
    result = runner.invoke(cli.app, [*args, "--dry-run"])
    assert ("Step: differs_from (opens with the cross-case question)." in result.output
            and "pump_b7_misalignment (case pump-b7-misalignment), whole lesson" in result.output)
    assert "Support: tier independent;" in result.output  # 1 of 1 reached unprompted
    assert "open probes; asked to explain their reasoning." in result.output


# ---------------------------------------------------------------------------
# multi-session simulations with memory (Q41) and their report
# ---------------------------------------------------------------------------


def _course_sim(tmp_path, t7_db, course, memory=True):
    script = stage1_script() + [SUMMARY]
    backend = Backend([o for _, o in script], [m for m, _ in script])
    app = app_for(tmp_path / "tutor.db", t7_db, backend)
    picks = []
    runs = run_course_sim(app, course, "reasonable", 1, memory=memory, max_sessions=2, max_turns=len(script),
                          on_pick=picks.append)
    return app, backend, runs, picks


def test_a_course_sim_runs_sessions_through_the_sequencer_with_memory(tmp_path, t7_db, course):
    app, backend, runs, picks = _course_sim(tmp_path, t7_db, course)
    assert [p.step for p in picks] == [Step.anchor, Step.differs_from]
    assert [(r.stop_reason, r.novice_turns) for r in runs] == [("ended", 13), ("max_turns", 13)]
    learner = "sim7-reasonable-1"
    assert [p["step"] for p in app.store.picks(learner)] == ["anchor", "differs_from"]
    assert [p["end_stage"] for p in app.store.picks(learner)] == [0, -1]
    memory = remembered(app.store, learner)
    assert memory.startswith("Earlier case 1:\n[") and "reveal" in memory and "Earlier case 2" not in memory
    calls = backend.calls_for(SIM)
    first, second = calls[:13], calls[13:]
    def system(c):
        return c["messages"][0]["content"]
    assert all(NO_MEMORY in system(c) for c in first)
    assert all(memory in system(c) and NO_MEMORY not in system(c) for c in second)


def test_a_course_sim_without_memory_starts_blank(tmp_path, t7_db, course):
    _, backend, _, _ = _course_sim(tmp_path, t7_db, course, memory=False)
    assert all(NO_MEMORY in c["messages"][0]["content"] for c in backend.calls_for(SIM))


def test_the_course_report(tmp_path, t7_db, course):
    app, _, _, _ = _course_sim(tmp_path, t7_db, course)
    app.store.conn.close()
    rows = collect_course([tmp_path / "tutor.db"], load_models_config(), str(LESSONS))
    assert [(r.number, r.step, r.lesson_id, r.stages, r.cross_case) for r in rows] == [
        (1, "anchor", "pump_low_flow_mock", "stage 1", False),
        (2, "differs_from", "pump_b7_misalignment", "whole", True)]
    assert [o[:2] for o in rows[0].outcomes] == [("s1", "reached_unprompted")]  # stage 2: outside the range
    assert rows[1].outcomes == [("s1", "cut_off", rows[1].outcomes[0][2])]
    text = format_course_report(rows, ["# Test"])
    for heading in ("## Summary", "## Starting support by session", "## Outcomes by plan step",
                    "## Outcomes by starting tier", "## Each learner's sessions", "### sim7-reasonable-1"):
        assert heading in text
    assert "| anchor | 1 |" in text and "pump_b7_misalignment (whole) · cross-case question" in text
    assert "- 1 simulated learner(s), 2 session(s). Steps: anchor 1, differs_from 1." in text


def test_cli_sim_course_and_its_report(tmp_path, monkeypatch, t7_db):
    tutor_db = tmp_path / "tutor.db"
    script = stage1_script() + [SUMMARY]
    _patch_build(monkeypatch, tutor_db, t7_db, Backend([o for _, o in script], [m for m, _ in script]))
    runner = CliRunner()
    result = runner.invoke(cli.app, ["sim-course", "--persona", "nobody", "--allow-unreviewed"])
    assert result.exit_code == 1 and "Unknown persona 'nobody'" in result.output
    result = runner.invoke(cli.app, ["sim-course", "--persona", "reasonable", "--max-sessions", "2",
                                     "--max-turns", "13", "--allow-unreviewed", "--quiet"])
    assert result.exit_code == 0, result.output
    assert "== learner sim7-reasonable-1" in result.output
    assert "-- anchor: pump_low_flow_mock (stage 1), tier default, start level 0" in result.output
    assert "-- differs_from: pump_b7_misalignment (whole lesson)" in result.output
    report = tmp_path / "report.md"
    result = runner.invoke(cli.app, ["sim-course-report", "--tutor-db", str(tutor_db), "--out", str(report)])
    assert result.exit_code == 0, result.output
    text = report.read_text(encoding="utf-8")
    assert text.startswith("# T7 multi-session simulations") and "fading_window_sessions 2" in text
    empty = tmp_path / "empty.db"
    TutorStore.open(empty).conn.close()
    result = runner.invoke(cli.app, ["sim-course-report", "--tutor-db", str(empty)])
    assert result.exit_code == 1 and "No sequencer-picked sim sessions" in result.output
