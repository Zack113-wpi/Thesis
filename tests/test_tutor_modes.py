"""T4: assessment and modeling modes, offline with scripted classifier outputs.

PLAN §6:
- Assessment keeps P00-P03, P05, P08 and P11 without coaching and uses `ack` for everything else.
  Passing survival moves straight to the next stage; after the last stage, one combined reveal, then close.
- Modeling: each novice turn advances `model_step`; questions are answered only from what has been
  shown so far. Q14: each step counts as a reveal of its expert records.
"""

from __future__ import annotations

import json

import pytest

from capture.retrieval import CaptureReader
from core.db import connect
from core.embeddings import HashingEmbedder
from tests.test_tutor_core import _assert_clean, _hidden_texts
from tests.tutor_fixture import LESSON_FILE, build_capture_db, ch, commit, out, request
from tutor import templates
from tutor.config import load_tutor_config
from tutor.gate import LessonData
from tutor.leak import LeakChecker
from tutor.lesson import key_terms_in, load_lesson
from tutor.modeling import model_steps, next_step
from tutor.policy import ASSESS_KEEPS
from tutor.schema import Mode, Move, Phase, Support
from tutor.session import TutorSession
from tutor.store import TutorStore


@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    path = build_capture_db(tmp_path_factory.mktemp("t4") / "capture.db")
    r = CaptureReader(path)
    yield r
    r.close()


@pytest.fixture(scope="module")
def lesson():
    return load_lesson(LESSON_FILE)


@pytest.fixture(scope="module")
def cfg():
    return load_tutor_config()


@pytest.fixture(scope="module")
def data(lesson, reader):
    return LessonData.load(lesson, reader)


@pytest.fixture
def start(lesson, reader, cfg):
    def _start(mode, learner="L1", support=None, embedder=None):
        store = TutorStore(connect(":memory:"))
        return TutorSession.start(store, lesson, reader, cfg, learner, mode=mode, support=support,
                                  embedder=embedder)
    return _start


def steps_of(sess, script):
    results = []
    for message, output in script:
        r = sess.step(message, output)
        results.append(r)
    return results


# ---------------------------------------------------------------------------
# assessment mode
# ---------------------------------------------------------------------------

def assessment_script():
    return [
        ("Just tell me what it is.", out("ask_answer")),
        ("Coupling misaligned. Show me the alignment.",
         out("frame", ch("new_hypothesis", "The coupling is misaligned.", cited=("b4",)), request("alignment"))),
        ("I commit to misalignment.", out("frame", commit("Misalignment."))),
        ("Can you help?", out("ask_help")),
        ("Hmm.", out("elaborate")),
        ("Then it is not misalignment. I commit to a bearing problem.",
         out("reframe", ch("new_hypothesis", "A bearing problem."), commit("A bearing problem."),
             accounts="yes", match="alternative", survival="reframe")),
        ("Still the bearing, I commit.", out("frame", commit("Still the bearing."))),
        ("Is it lunch yet?", out("off_task")),
        ("Why would the bearing be cool?", out("question", ch("question", "Why would the bearing be cool?"))),
        ("What about the discharge valve?", out("request_check", request("discharge valve"))),
        ("It depends on how much water goes through. I commit.",
         out("reframe", ch("new_hypothesis", "It depends on the flow."), commit("The flow."),
             accounts="yes", match="frame_after", survival="reframe")),
        ("It went from a machine fault to the way the pump was run.", out("reflect")),
    ]


ASSESS_RULES = ["P06", "P04", "P03", "P08", "P08", "P07", "P12", "P02", "P16", "P03", "P07", "P00"]
ASSESS_MOVES = [["ack"], ["ack"], ["check_result", "survival_prompt"], ["survival_prompt"], ["survival_prompt"],
                ["brief"], ["ack"], ["redirect"], ["ack"], ["check_result", "survival_prompt"],
                ["reveal", "reveal", "close"], ["end"]]


def test_assessment_session_rules_and_moves(start):
    sess, first = start(Mode.assessment)
    assert (first.rule, first.moves) == ("P01", ["brief"])
    results = steps_of(sess, assessment_script())
    assert [r.rule for r in results] == ASSESS_RULES
    assert [r.moves for r in results] == ASSESS_MOVES
    assert sess.state.ended


def test_assessment_never_coaches(start):
    """No hint, probe, deflection, reflect prompt or prompt_commit; hint levels stay at 0; only the
    kept rules produce anything but ack."""
    sess, _ = start(Mode.assessment, support=Support(start_hint_level=2, probes_before_hint=1))
    assert sess.state.hint_level == {"s1": 0, "s2": 0}  # no hints in assessment, whatever the support says
    results = steps_of(sess, assessment_script())
    coaching = {"hint", "probe", "deflect_probe", "reflect_prompt", "prompt_commit"}
    for r in results:
        assert not coaching & set(r.moves), (r.rule, r.moves)
        if r.rule not in ASSESS_KEEPS and r.rule != "P07":
            assert r.moves == ["ack"]
    log = sess.store.state_log(sess.session_id)
    assert not [x for x in log if x["field"] == "hint_level" and x["cause"] != "start"]


def test_assessment_help_and_unproductive_turns_get_ack_only(start):
    sess, _ = start(Mode.assessment, support=Support(start_hint_level=0, probes_before_hint=1))
    script = [
        ("The coupling is misaligned.", out("frame", ch("new_hypothesis", "The coupling is misaligned."))),
        ("I commit.", out("frame", commit())),
        ("Can you give me a hint?", out("ask_help")),
        ("Just tell me.", out("ask_answer")),
        ("Hmm.", out("elaborate")),
        ("Not sure.", out("elaborate")),
    ] + [("Hmm.", out("elaborate"))] * 5
    results = steps_of(sess, script)
    # an ack resets nothing, so after the two requests for help every unproductive turn matches P14
    assert [r.rule for r in results] == ["P11", "P12", "P13", "P13"] + ["P14"] * 7
    assert all(r.moves == ["ack"] for r in results[1:])
    assert results[2].decision.moves[0].params == {"expecting": "checks", "declined": True, "held_requests": []}
    assert results[4].decision.moves[0].params["declined"] is False
    assert sess.state.hint_level["s1"] == 0 and sess.state.phase == Phase.investigate
    assert not sess.state.trigger_seen  # a stuck novice is never given the trigger


def test_assessment_turn_limit_ends_a_stuck_stage_as_missed(start, cfg):
    """Q25 (A01): after assessment_turns_per_stage novice turns in a stage without the trigger check,
    the stage ends and is scored; after the last stage, the combined reveal and the close."""
    assert cfg.assessment_turns_per_stage == 12
    sess, _ = start(Mode.assessment)
    stuck = [("The coupling is misaligned. I commit.", out("frame", ch("new_hypothesis", "Misalignment."), commit()))]
    stuck += [("Show me the bearing temperature.", out("request_check", request("bearing temperature")))]
    stuck += [("Hmm.", out("elaborate"))] * 10
    results = steps_of(sess, stuck)
    rules = [r.rule for r in results]
    assert rules[:2] == ["P12", "P05"] and rules[-1] == "A01"
    assert set(rules[2:-1]) <= {"P14", "P15", "P17"} and all(r.moves == ["ack"] for r in results[2:-1])
    end = results[-1]
    assert end.moves == ["ack", "brief"] and end.decision.moves[0].params["time_up"] is True
    assert end.decision.inputs["turns_in_stage"] == 12
    assert sess.state.stage_id == "s2" and sess.state.phase == Phase.frame
    row = sess.store.tp_outcomes(sess.session_id)[0]
    assert (row["stage_id"], row["outcome"], row["reveal_turn"]) == ("s1", "missed", 12)
    assert templates.render(end.decision, sess.data, sess.state).startswith("That's the time for this part")
    assert "the time for this part of the case is up" in end.context.text

    # stage 2 counts from its own start (turn 12): turn 24 ends it, with the combined reveal
    results = steps_of(sess, [("Hmm.", out("elaborate"))] * 12)
    assert [r.rule for r in results] == ["P11"] * 11 + ["A01"]
    assert results[-1].moves == ["ack", "reveal", "reveal", "close"]
    assert sess.state.revealed_stages == ["s1", "s2"] and sess.state.phase == Phase.close
    assert [r["outcome"] for r in sess.store.tp_outcomes(sess.session_id)] == ["missed", "missed"]


def test_assessment_turn_limit_lets_the_trigger_through(start):
    """At the limit, a request for the trigger check still gets its result and the survival question."""
    sess, _ = start(Mode.assessment)
    script = [("Misalignment. I commit.", out("frame", ch("new_hypothesis", "Misalignment."), commit()))]
    script += [("Hmm.", out("elaborate"))] * 10
    script += [("Show me the alignment check.", out("request_check", request("alignment")))]
    results = steps_of(sess, script)
    assert results[-1].rule == "P03" and sess.state.phase == Phase.survival
    r = sess.step("I keep it, I commit.", out("preserve", commit(), survival="preserve"))
    assert r.rule == "P07"  # survival is not limited


def test_assessment_stage_end_keeps_a_result_asked_for_on_the_same_turn(start, lesson, data):
    """Q26 (b): passing survival with a check request ends the stage and still gives the result."""
    sess, _ = start(Mode.assessment)
    steps_of(sess, assessment_script()[1:3])
    assert sess.state.phase == Phase.survival
    r = sess.step("Not misalignment. I commit to a bearing problem. And the spectrum?",
                  out("reframe", ch("new_hypothesis", "A bearing problem."), commit("A bearing problem."),
                      request("spectrum"), accounts="yes", match="alternative", survival="reframe"))
    assert (r.rule, r.moves) == ("P07", ["check_result", "brief"]) and sess.state.stage_id == "s2"
    result = next(c.result_text for c in lesson.stages[0].requestable_checks if c.check_id == "s1-spectrum")
    assert any(rec.content == result for rec in sess.store.records(sess.session_id)
               if rec.record_type == "check_result")
    assert templates.render(r.decision, data, sess.state).strip()


def test_assessment_holds_an_early_check_until_the_commit(start):
    sess, _ = start(Mode.assessment)
    r = sess.step("Show me the bearing temperature.", out("request_check", request("bearing temperature")))
    assert (r.rule, r.moves) == ("P04", ["ack"])
    params = r.decision.moves[0].params
    assert params["expecting"] == "commitment" and [h["query"] for h in params["held_requests"]] == [
        "bearing temperature"]
    assert sess.state.held_request_ids
    r = sess.step("Misalignment, I commit.", out("frame", ch("new_hypothesis", "Misalignment."), commit()))
    assert (r.rule, r.moves) == ("P05", ["check_result"])
    assert sess.state.check_requests == ["s1-bearing-temperature"] and not sess.state.held_request_ids


def test_assessment_scores_each_stage_and_reveals_once_at_the_end(start, lesson):
    sess, _ = start(Mode.assessment)
    results = steps_of(sess, assessment_script())
    sid = sess.session_id
    rows = {r["stage_id"]: r for r in sess.store.tp_outcomes(sid)}
    assert {k: (v["outcome"], v["reframe_turn"], v["reveal_turn"]) for k, v in rows.items()} == {
        "s1": ("reached_unprompted", 6, 6), "s2": ("reached_unprompted", 11, 11)}
    log = sess.store.state_log(sid)
    revealed = [x for x in log if x["field"] == "revealed_stages" and x["cause"] != "start"]
    assert len(revealed) == 1 and revealed[0]["turn"] == 11 and json.loads(revealed[0]["new_value"]) == ["s1", "s2"]
    final = results[-2].decision
    held = [rid for s in lesson.stages for rid in s.held_back_record_ids]
    assert [m.params["stage_id"] for m in final.moves[:2]] == ["s1", "s2"]
    assert set(held) <= set(sess.state.released_ids)
    assert sess.state.phase == Phase.close or sess.state.ended


def test_assessment_contexts_hold_nothing_held_back_before_the_final_reveal(start, data):
    sess, first = start(Mode.assessment)
    results = [first, *steps_of(sess, assessment_script())]
    stage_index = 0
    for r in results:
        if Move.reveal.value in r.moves or r.moves == ["end"]:
            continue
        if r.decision.next_stage:
            stage_index += 1
        _assert_clean(r.context.text, data, stage_index, -1, f"turn {r.turn} {r.rule}")
        assert r.context.text.startswith("## Mode\nAssessment")


def test_assessment_templates_render_every_turn(start, data):
    sess, first = start(Mode.assessment)
    for r in [first, *steps_of(sess, assessment_script())]:
        text = templates.render(r.decision, data, sess.state)
        assert text.strip()
    ack = templates.render(steps_of(*start(Mode.assessment)[:1], [("Tell me.", out("ask_answer"))])[0].decision,
                           data, sess.state)
    assert ack.startswith("I can't help with that during the assessment.")


# ---------------------------------------------------------------------------
# modeling mode
# ---------------------------------------------------------------------------

EXPECTED_STEPS = [
    ("s1", ("R5", "R9", "R10", "R11")),
    ("s1", ("R12", "R13", "R14", "R15")),
    ("s1", ("R16",)),
    ("s2", ("R17", "R18", "R19", "R20", "R21", "R22")),
    ("s2", ("R23",)),
    ("s2", ("R24", "R25", "R26")),
    ("s2", ("R27", "R28", "R29", "R30", "R31")),
    ("s2", ("R32",)),
]


def test_model_steps_cover_the_case_in_timeline_order(data, lesson):
    steps = model_steps(data)
    assert [(s.stage_id, s.record_ids) for s in steps] == EXPECTED_STEPS
    assert [s.number for s in steps] == list(range(1, 9))
    # every lesson ID outside the brief and the closing is in exactly one step
    ids = [i for s in steps for i in s.ids]
    brief = {i.item_id for i in lesson.brief.released}
    expected = ({c.check_id for st in lesson.stages for c in st.requestable_checks}
                | {i.item_id for st in lesson.stages for i in st.released_at_start}
                | {r for st in lesson.stages for r in st.held_back_record_ids}) - brief
    assert len(ids) == len(set(ids)) and set(ids) == expected
    # each step ends with an action, decision, cue or turning point (the last one may not)
    for s in steps[:-1]:
        assert data.records[s.record_ids[-1]].item_type.value in {"action", "decision", "cue", "turning_point"}
    # the turning points are steps of their own stage
    assert next(s for s in steps if "R16" in s.record_ids).stage_id == "s1"
    assert next(s for s in steps if "R23" in s.record_ids).stage_id == "s2"
    assert next_step(steps, []) == steps[0]
    assert next_step(steps, ids) is None


def model_script():
    return [
        ("Go on.", out("elaborate")),
        ("What did the alignment show?", out("question", ch("question", "What did the alignment show?"))),
        ("Show me the alignment check.", out("request_check", request("alignment"))),
        ("Is it lunch yet?", out("off_task")),
        ("Show me the discharge valve.", out("request_check", request("discharge valve"))),
    ] + [("OK.", out("elaborate"))] * 4 + [
        ("It went from a machine fault to the way the pump was run.", out("reflect")),
    ]


MODEL_RULES = ["P17", "P16", "P05", "P02", "P05", "P17", "P17", "P17", "P17", "P00"]


def test_model_go_on_labelled_off_task_still_advances(start):
    """Live run 1: the classifier labels "Go on." off task; the walkthrough must not stall."""
    sess, _ = start(Mode.model)
    results = steps_of(sess, [("Go on.", out("off_task"))] * 9)
    assert [r.rule for r in results] == ["P02"] * 9
    assert [r.moves for r in results] == [["model_step"]] * 8 + [["close"]]
    assert sess.state.phase == Phase.close


def test_model_session_rules_and_steps(start):
    sess, first = start(Mode.model)
    assert (first.rule, first.moves) == ("P01", ["brief"])
    assert first.decision.moves[0].params["walkthrough_steps"] == 8 and "menu" not in first.decision.moves[0].params
    assert sess.state.phase == Phase.reveal
    results = steps_of(sess, model_script())
    assert [r.rule for r in results] == MODEL_RULES
    step_numbers = [m.params["step"] for r in results for m in r.decision.moves if m.move == Move.model_step]
    assert step_numbers == list(range(1, 9))  # every turn advances, the off-task one too
    assert results[3].moves == ["model_step"] and results[3].decision.moves[0].params["step"] == 4
    assert results[4].moves == ["check_result", "model_step"]  # step 4 showed the valve
    assert results[-2].moves == ["close"] and results[-1].moves == ["end"]
    assert sess.state.ended
    # stage 2 starts with the step that crosses the first turning point
    log = [x for x in sess.store.state_log(sess.session_id) if x["field"] == "stage_id" and x["cause"] != "start"]
    assert [(x["turn"], json.loads(x["new_value"])) for x in log] == [(4, "s2")]
    assert sess.state.tp_outcomes == {} and sess.state.revealed_stages == []


def test_model_question_is_answered_from_what_has_been_shown(start):
    sess, _ = start(Mode.model)
    steps_of(sess, model_script()[:1])
    r = sess.step("What did the alignment show?", out("question", ch("question", "What did the alignment show?")))
    params = r.decision.moves[0].params
    assert params["question"] is True and params["question_ids"]
    assert "First answer the novice's question, using only the items and records in 'Released so far'" \
        in r.context.text
    assert '"What did the alignment show?"' in r.context.text
    assert not [i for i in sess.merge.ledger.items() if i.kind.value == "deflected_question"]


def test_model_checks_answer_only_what_the_walkthrough_has_shown(start):
    sess, _ = start(Mode.model)
    r = sess.step("Show me the alignment check.", out("request_check", request("alignment")))
    assert (r.rule, r.moves) == ("P05", ["not_recorded", "model_step"])
    assert r.decision.moves[0].params["replies"][0]["kind"] == "not_available"
    early = sess.store.early_requests(sess.session_id)
    assert [(e["check_id"], e["available_in_stage"]) for e in early] == [("s1-alignment", "s1")]
    sess.step("Go on.", out("elaborate"))  # step 2 shows the alignment check
    r = sess.step("Show me the alignment check again.", out("request_check", request("alignment")))
    assert r.moves == ["check_result", "model_step"]
    assert r.decision.moves[0].params["replies"][0]["kind"] == "result"
    # live run 2: the step that showed the check closes the early request in the ledger
    requests = [i for i in sess.merge.ledger.items() if i.kind.value == "check_request"]
    assert requests[0].closed and requests[0].closed_turn == 2
    assert requests[0].close_reason == "result for s1-alignment returned"
    assert not sess.merge.ledger.open_items()


def test_model_step_contexts_show_this_step_and_nothing_later(start, data):
    sess, first = start(Mode.model)
    results = [first, *steps_of(sess, [("OK.", out("elaborate"))] * 8)]
    steps = model_steps(data)
    for k, r in enumerate(results[1:]):
        step = steps[k]
        text = r.context.text
        assert text.startswith("## Mode\nModeling")
        for rid in step.record_ids:
            r_ = data.records[rid]
            shown = (data.checks[step.ids[step.record_ids.index(rid)]].result_text
                     if rid not in {i for s in data.lesson.stages for i in s.held_back_record_ids}
                     and rid in {c.source_record_id for c in data.checks.values()} else None)
            assert (shown or r_.content) in text or any(data.items[i].text in text for i in step.ids
                                                        if i in data.items), (k, rid)
        here = " ".join(templates._shown_text(data, i) for i in step.ids)
        here += " ".join(f"{data.records[rid].frame_after} {data.records[rid].frame_before}"
                         for rid in step.record_ids)
        for later in steps[k + 1:]:
            for rid in later.record_ids:
                if data.records[rid].content in here:  # R24 is R23's frame after, told at the turning point
                    continue
                assert data.records[rid].content not in text, (k + 1, rid)
                for i in later.ids:
                    if i in data.checks:
                        assert data.checks[i].result_text not in text, (k + 1, i)
        assert set(step.ids) <= set(sess.store.load_state(sess.session_id).released_ids)
    # Q14: the walkthrough's records count as released
    assert r.context.record_ids  # the last step shows R32


def test_leak_checker_skips_records_the_walkthrough_has_shown(data, cfg):
    """Q14: a record a step has shown stops being a target; the others stay targets. (R9's text is
    also the frame before of the turning point R16, not shown yet; in a session R9's line in the
    released list makes that sentence exempt.)"""
    checker = LeakChecker(data, HashingEmbedder(), cfg.leak_threshold)
    r9 = data.records["R9"].content
    r13 = data.records["R13"].content
    before = checker.check_many([r9, r13], [], [])
    assert "R9" in {h.target for h in before[0].hits} and "R13" in {h.target for h in before[1].hits}
    after = checker.check_many([r9, r13], [], [], released=["R9", "R10", "R11"])
    assert "R9" not in {h.target for h in after[0].hits}
    assert "R13" in {h.target for h in after[1].hits}
    in_session = checker.check(r9, [], [f"[R9 · hypothesis] {r9}"], released=["R9", "R10", "R11"])
    assert not in_session.blocked


def test_model_templates_render_every_turn(start, data):
    sess, first = start(Mode.model)
    for r in [first, *steps_of(sess, model_script())]:
        assert templates.render(r.decision, data, sess.state).strip()
    sess, _ = start(Mode.model)
    r = sess.step("What is this?", out("question", ch("question", "What is this?")))
    text = templates.render(r.decision, data, sess.state)
    assert text.startswith("I can only go by what the case shows") and "Step 1 of 8" in text


def test_hidden_texts_helper_matches_the_assessment_reveal(data):
    """The combined reveal is the only context with held-back text in it."""
    assert _hidden_texts(data, 0) and _hidden_texts(data, 1)
    assert key_terms_in(" ".join(_hidden_texts(data, 1)), data.lesson.key_terms)
