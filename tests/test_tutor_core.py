"""T2: the tutor's code core with scripted classifier outputs (no LLM).

Covers, on the T1 mock lesson and its fixture case:
- moves and rule IDs over scripted sessions, and every rule P00-P17 firing;
- hint escalation (P13, P14, P15), no skipped level, the jump to the reveal;
- request handler replies: result, menu, "not recorded" (logged to unmatched_requests) and
  "not available" for a later stage's check (Q12, logged apart);
- the ledger opening and closing all five kinds of item;
- contradiction flags;
- commit before reveal: ask_answer before a commit gives prompt_commit (P06); no reveal before
  the frame is committed and the survival question is answered and committed;
- the disclosure gate: no held-back record text, rubric, later-stage content or key term in the
  context of any non-reveal move;
- turning-point outcomes (Q8);
- every learner-state change in learner_state_log (the snapshot is rebuilt from the log).
"""

from __future__ import annotations

import copy
import json
import random
import sqlite3

import pytest
from pydantic import ValidationError

from capture.retrieval import CaptureReader, Status
from core.db import connect
from tests.tutor_fixture import (
    LESSON_FILE,
    StubEmbedder,
    build_capture_db,
    ch,
    commit,
    out,
    request,
)
from tutor import templates
from tutor.config import load_tutor_config
from tutor.gate import LessonData, build_context
from tutor.handler import RequestHandler, normalize_query
from tutor.learner_merge import NOT_RECORDED_TEXT, SessionEnded, tp_outcome
from tutor.lesson import Lesson, key_terms_in, load_lesson
from tutor.schema import (
    HINT_REVEAL,
    ClassifierOutput,
    LearnerState,
    Move,
    NoviceRecordType,
    NoviceStatus,
    Phase,
    ReplyKind,
    Rule,
    Support,
    TPOutcome,
)
from tutor.session import TutorSession
from tutor.store import TutorStore
from tutor.turn import Decision, MoveStep

# ---------------------------------------------------------------------------
# fixtures and helpers
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    path = build_capture_db(tmp_path_factory.mktemp("t2") / "capture.db")
    r = CaptureReader(path)
    yield r
    r.close()


@pytest.fixture(scope="module")
def lesson() -> Lesson:
    return load_lesson(LESSON_FILE)


@pytest.fixture(scope="module")
def cfg():
    return load_tutor_config()


@pytest.fixture
def store() -> TutorStore:
    return TutorStore(connect(":memory:"))


@pytest.fixture
def start(store, lesson, reader, cfg):
    def _start(embedder=None, lesson_=None, support=None):
        return TutorSession.start(store, lesson_ or lesson, reader, cfg, "L1", embedder=embedder, support=support)
    return _start


def records(sess, record_type: str | None = None):
    return [r for r in sess.store.records(sess.session_id) if record_type is None or r.record_type == record_type]


def last_id(sess, record_type: str) -> str:
    return records(sess, record_type)[-1].record_id


def items(sess, kind: str):
    return [i for i in sess.merge.ledger.items() if i.kind == kind]


def frame_and_commit(sess, hypothesis: str = "The new coupling is misaligned.") -> str:
    """Frame phase → investigate (P12). Returns the hypothesis ID."""
    sess.step(hypothesis, out("frame", ch("new_hypothesis", hypothesis, cited=("b4",))))
    hid = last_id(sess, "hypothesis")
    r = sess.step("I commit to that.", out("frame", commit(target=hid)))
    assert r.rule == "P12" and sess.state.phase == Phase.investigate
    return hid


def run(sess, script):
    """Run (message, output) pairs; return [(rule, moves)]."""
    results = []
    for message, output in script:
        r = sess.step(message, output)
        results.append((r.rule, r.moves))
    return results


# The main scripted session: both stages, every coach-mode phase.
def main_script(hyp: str = "N1") -> list[tuple[str, ClassifierOutput]]:
    return [
        ("Not sure what is going on.", out("elaborate")),
        ("Just tell me what it is.", out("ask_answer")),
        ("Maybe the coupling is misaligned. Can I see the bearing temperature?",
         out("frame", ch("new_hypothesis", "The coupling is misaligned.", cited=("b4",)),
             request("bearing temperature", target=hyp))),
        ("I commit to misalignment.", out("frame", commit("Misalignment.", target=hyp))),
        ("Is it lunch yet?", out("off_task")),
        ("Why would the bearing be cool?", out("question", ch("question", "Why would the bearing be cool?"))),
        ("Hmm.", out("elaborate")),
        ("Let me see the alignment check.", out("request_check", request("alignment", target=hyp))),
        ("I think my idea survives.", out("preserve", survival="preserve")),
    ]


def main_script_rest(hyp: str) -> list[tuple[str, ClassifierOutput]]:
    return [
        ("Then it is not misalignment. I commit to a bearing problem.",
         out("reframe", ch("drop_hypothesis", "Not misalignment.", target=hyp),
             ch("new_hypothesis", "A bearing problem."), commit("A bearing problem."),
             accounts="yes", match="alternative", survival="reframe")),
        ("OK.", out("elaborate")),
        ("I should have checked the alignment first.",
         out("reflect", ch("reflection", "Check the alignment first."), reflection="names_strategy")),
        ("Still the bearing, I commit.", out("frame", commit("Still the bearing."))),
        ("What about the discharge valve?", out("request_check", request("discharge valve"))),
        ("So it depends on how much water goes through the pump. I commit to that.",
         out("reframe", ch("new_hypothesis", "It depends on how much water goes through the pump."),
             commit("It depends on the water going through."), accounts="yes", match="frame_after",
             survival="reframe")),
        ("I would watch the water going through earlier.",
         out("reflect", ch("reflection", "Watch the throughput earlier."), reflection="names_cue")),
        ("It went from a machine fault to the way the pump was run.", out("reflect")),
    ]


MAIN_RULES = ["P11", "P06", "P04", "P05", "P02", "P16", "P14", "P03", "P08",
              "P07", "P10", "P09", "P12", "P03", "P07", "P09", "P00"]


def run_main(sess) -> list[tuple[str, list[str]]]:
    results = run(sess, main_script())
    hyp = records(sess, "hypothesis")[0].record_id
    return results + run(sess, main_script_rest(hyp))


# The hint script: P15, P13, P17, P14 and a reveal after hint level 3.
def run_hints(sess) -> list[tuple[str, list[str]]]:
    frame_and_commit(sess)
    script = [(f"Show me the {q}.", out("request_check", request(q)))
              for q in ("bearing temperature", "spectrum", "listen", "operating conditions", "flow")]
    script += [
        ("Maybe the bearing is failing.", out("elaborate", ch("new_hypothesis", "The bearing is failing."))),
        ("Can you help?", out("ask_help")),
        ("Hmm.", out("elaborate")),
        ("Not sure.", out("elaborate")),
        ("Then the cause is not the coupling. I commit to that.",
         out("reframe", commit("Not the coupling."), accounts="yes", match="frame_after", survival="reframe")),
    ]
    return run(sess, script)


HINT_RULES = ["P05"] * 5 + ["P15", "P13", "P17", "P14", "P07"]


# ---------------------------------------------------------------------------
# classifier output schema (Q9 stance) and storage
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("change, message", [
    (ch("check_request", "x"), "needs a check_query"),
    (ch("new_hypothesis", "x", query="flow"), "check_query must be 'none'"),
    (ch("evidence_cited", "x"), "needs a stance"),
    (ch("commitment", "x", stance="supports"), "stance must be 'n/a'"),
    (ch("revise_hypothesis", "x"), "needs the target_record_id"),
    (ch("drop_hypothesis", "x"), "needs the target_record_id"),
    (ch("new_hypothesis", "  "), "at least 1 character"),
])
def test_classifier_output_is_validated(change, message):
    with pytest.raises(ValidationError, match=message):
        out("frame", change)


def test_classifier_output_rejects_unknown_values():
    with pytest.raises(ValidationError):
        out("guess")
    with pytest.raises(ValidationError):
        out("frame", accounts="maybe")


def test_tutor_tables_are_append_only(start):
    sess, _ = start()
    frame_and_commit(sess)
    conn = sess.store.conn
    for sql in ("UPDATE novice_records SET content = 'x'", "DELETE FROM novice_status_events",
                "UPDATE learner_state_log SET cause = 'x'", "DELETE FROM policy_decisions",
                "UPDATE ledger_events SET reason = 'x'", "DELETE FROM turns"):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(sql)


# ---------------------------------------------------------------------------
# moves and rule IDs over scripted sessions
# ---------------------------------------------------------------------------


def test_session_start_gives_the_brief_and_menu(start, lesson):
    sess, r = start()
    assert (r.turn, r.rule, r.moves) == (0, "P01", ["brief"])
    assert sess.state.phase == Phase.frame
    menu = r.decision.moves[0].params["menu"]
    assert menu == [c.name for c in lesson.stages[0].requestable_checks]  # stage 1's checks only (Q12)
    assert sess.state.released_ids == [i.item_id for i in lesson.brief.released]


def test_main_scripted_session_moves_and_rules(start):
    sess, _ = start()
    results = run_main(sess)
    assert [r for r, _ in results] == MAIN_RULES
    assert [m for _, m in results] == [
        ["prompt_frame"], ["prompt_commit"], ["prompt_commit"], ["check_result"], ["redirect"], ["deflect_probe"],
        ["hint"], ["check_result", "survival_prompt"], ["survival_prompt"], ["reveal"], ["reflect_prompt"],
        ["brief"], ["probe"], ["check_result", "survival_prompt"], ["reveal"], ["close"], ["end"]]
    assert sess.state.ended and sess.state.phase == Phase.close
    decisions = sess.store.decisions(sess.session_id)
    assert [d["rule_id"] for d in decisions] == ["P01"] + MAIN_RULES  # every turn logged with its rule
    assert all(json.loads(d["inputs_json"])["phase"] for d in decisions)


def test_hint_scripted_session_moves_and_rules(start):
    sess, _ = start()
    assert [r for r, _ in run_hints(sess)] == HINT_RULES


def test_every_rule_fires_in_the_scripted_sessions(start, store, lesson, reader, cfg):
    sess, _ = start()
    seen = {"P01", "P12"} | {r for r, _ in run_main(sess)}
    other, _ = TutorSession.start(store, lesson, reader, cfg, "L2")
    seen |= {r for r, _ in run_hints(other)}
    assert seen == {r.value for r in Rule} - {Rule.A01.value}  # A01 is assessment mode's own row (Q25)


def test_off_task_redirects_without_counting(start):
    sess, _ = start()
    frame_and_commit(sess)
    before = (sess.state.unproductive_count, sess.state.investigate_turns, sess.state.hint_level["s1"])
    for _ in range(4):
        r = sess.step("Nice weather.", out("off_task"))
        assert (r.rule, r.moves) == ("P02", ["redirect"])
    assert (sess.state.unproductive_count, sess.state.investigate_turns, sess.state.hint_level["s1"]) == before


def test_prompt_frame_asks_for_what_is_missing(start):
    sess, _ = start()
    r = sess.step("Hello.", out("elaborate"))
    assert r.decision.moves[0].params["missing"] == ["problem", "explanation", "first_check", "commitment"]
    r = sess.step("The coupling is misaligned.", out("frame", ch("new_hypothesis", "The coupling is misaligned.")))
    assert r.decision.moves[0].params["missing"] == ["first_check", "commitment"]


def test_ended_session_refuses_more_turns(start):
    sess, _ = start()
    run_main(sess)
    with pytest.raises(SessionEnded):
        sess.step("One more thing.", out("elaborate"))


def test_closing_summary_is_stored_as_a_reflection(start):
    sess, _ = start()
    run_main(sess)
    last = records(sess, "reflection")[-1]
    assert last.content == "It went from a machine fault to the way the pump was run."
    assert any(row["decision"] == "closing_summary" for row in sess.store.merge_log(sess.session_id))


# ---------------------------------------------------------------------------
# hint escalation
# ---------------------------------------------------------------------------


def _levels(sess, steps):
    levels = []
    for message, output in steps:
        r = sess.step(message, output)
        levels.append((r.rule, sess.state.hint_level["s1"]))
    return levels


def test_two_unproductive_turns_raise_the_hint_one_level(start):
    sess, _ = start()
    frame_and_commit(sess)
    levels = _levels(sess, [("Hmm.", out("elaborate"))] * 6)
    assert levels == [("P17", 0), ("P14", 1), ("P17", 1), ("P14", 2), ("P17", 2), ("P14", 3)]
    assert sess.state.phase == Phase.survival and sess.state.trigger_seen  # level 3 released the trigger check
    assert "s1-alignment" in sess.state.released_ids


def test_a_productive_turn_resets_the_unproductive_count(start):
    sess, _ = start()
    frame_and_commit(sess)
    levels = _levels(sess, [("Hmm.", out("elaborate")),
                            ("Maybe the bearing.", out("elaborate", ch("new_hypothesis", "The bearing."))),
                            ("Hmm.", out("elaborate")),
                            ("I use the alarm time.", out("elaborate", ch("evidence_cited", "the alarm time", cited=("b6",),
                                                                          stance="supports", target="N1"))),
                            ("Hmm.", out("elaborate"))])
    assert levels == [("P17", 0), ("P17", 0), ("P17", 0), ("P17", 0), ("P17", 0)]


def test_citing_an_item_again_is_not_productive(start):
    sess, _ = start()
    frame_and_commit(sess)  # cites b4
    levels = _levels(sess, [("The coupling again.", out("elaborate", ch("evidence_cited", "coupling", cited=("b4",),
                                                                          stance="supports", target="N1")))] * 2)
    assert levels == [("P17", 0), ("P14", 1)]


def test_help_on_a_committed_frame_raises_the_hint_one_level(start, lesson):
    sess, _ = start()
    frame_and_commit(sess)
    hints = []
    for _ in range(3):
        r = sess.step("Help?", out("ask_help"))
        hints.append((r.rule, r.decision.moves[0].params["level"], r.decision.moves[0].params["text"]))
    ladder = lesson.stages[0].hint_ladder
    assert hints == [("P13", 1, ladder.text(1)), ("P13", 2, ladder.text(2)), ("P13", 3, ladder.text(3))]
    assert r.moves == ["hint", "survival_prompt"] and sess.state.phase == Phase.survival


def test_no_hints_before_the_commit(start):
    sess, _ = start()
    for _ in range(5):
        r = sess.step("Help?", out("ask_help"))
        assert r.rule == "P11" and r.moves == ["prompt_frame"]  # Q15
    assert sess.state.hint_level["s1"] == 0


def test_the_six_turn_ladder_starts_at_level_one(start, cfg):
    sess, _ = start()
    results = run_hints(sess)
    assert cfg.turns_before_ladder == 6
    rule, moves = results[5]
    assert (rule, moves) == ("P15", ["hint"])
    p15 = [d for d in sess.store.decisions(sess.session_id) if d["rule_id"] == "P15"]
    assert json.loads(p15[0]["inputs_json"])["investigate_turns"] == 6
    assert json.loads(p15[0]["moves_json"])[0]["params"]["level"] == 1


def _hypothesis(i: int):
    return (f"Maybe it is cause {i}.", out("elaborate", ch("new_hypothesis", f"Cause {i}.")))


def test_the_ladder_repeats_every_six_investigate_turns(start, cfg):
    """Q22 (b): P15 raises the level again every turns_before_ladder investigate turns since the last
    hint, up to 3, where the trigger is released."""
    sess, _ = start()
    frame_and_commit(sess)
    checks = ("bearing temperature", "spectrum", "listen", "operating conditions", "flow")
    script = []
    for i in range(18):
        script.append((f"Show me the {checks[i // 2 % 5]}.", out("request_check", request(checks[i // 2 % 5])))
                      if i % 2 == 0 else _hypothesis(i))
    results = run(sess, script)
    p15 = [(i, m) for i, (r, m) in enumerate(results) if r == "P15"]
    assert [i for i, _ in p15] == [5, 11, 17] and cfg.turns_before_ladder == 6
    assert p15[-1][1] == ["hint", "survival_prompt"] and sess.state.phase == Phase.survival
    rows = [d for d in sess.store.decisions(sess.session_id) if d["rule_id"] == "P15"]
    levels = [json.loads(d["moves_json"])[0]["params"]["level"] for d in rows]
    since = [json.loads(d["inputs_json"])["investigate_turns_since_hint"] for d in rows]
    assert levels == [1, 2, 3] and since == [6, 6, 6]


def test_the_ladder_counts_from_any_hint(start):
    """A P13 hint restarts the P15 count."""
    sess, _ = start()
    frame_and_commit(sess)
    results = run(sess, [_hypothesis(1), _hypothesis(2), ("Help?", out("ask_help"))]
                  + [_hypothesis(i) for i in range(3, 10)])
    rules = [r for r, _ in results]
    assert rules[2] == "P13" and rules.index("P15") == 8  # 6 investigate turns after the P13 hint
    assert sess.state.hint_level["s1"] == 2


def test_hint_levels_never_skip_except_to_the_reveal(start, store, lesson, reader, cfg):
    sessions = []
    for runner in (run_main, run_hints):
        sess, _ = TutorSession.start(store, lesson, reader, cfg, f"L-{runner.__name__}")
        runner(sess)
        sessions.append(sess)
    for sess in sessions:
        for row in sess.store.state_log(sess.session_id):
            if row["field"] != "hint_level" or row["cause"] == "start":
                continue
            old, new = json.loads(row["old_value"]), json.loads(row["new_value"])
            for stage, level in new.items():
                if level == old[stage]:
                    continue
                if level == HINT_REVEAL:
                    assert row["cause"] == "P07"
                else:
                    assert level == old[stage] + 1 and row["cause"] in ("P13", "P14", "P15")


# Q26 (b): after the trigger, a check request no longer postpones the reveal or the reflection.

def _to_survival(sess) -> str:
    hyp = frame_and_commit(sess)
    r = sess.step("Let me see the alignment check.", out("request_check", request("alignment", target=hyp)))
    assert r.rule == "P03" and sess.state.phase == Phase.survival
    return hyp


def _result_text(lesson, check_id: str) -> str:
    return next(c.result_text for st in lesson.stages for c in st.requestable_checks if c.check_id == check_id)


def _shown(sess, lesson, check_id: str) -> bool:
    return any(r.content == _result_text(lesson, check_id) for r in records(sess, "check_result"))


def test_a_check_before_the_survival_answer_still_gets_only_its_result(start):
    sess, _ = start()
    _to_survival(sess)
    r = sess.step("And the spectrum?", out("request_check", request("spectrum")))
    assert (r.rule, r.moves) == ("P05", ["check_result"]) and sess.state.phase == Phase.survival


def test_the_reveal_goes_out_with_a_result_asked_for_on_the_same_turn(start, lesson, reader):
    sess, _ = start()
    hyp = _to_survival(sess)
    r = sess.step("Not misalignment then. I commit to a bearing problem. And the spectrum?",
                  out("reframe", ch("drop_hypothesis", "Not misalignment.", target=hyp),
                      ch("new_hypothesis", "A bearing problem."), commit("A bearing problem."), request("spectrum"),
                      accounts="yes", match="alternative", survival="reframe"))
    assert (r.rule, r.moves) == ("P07", ["check_result", "reveal"])
    assert sess.state.phase == Phase.reflect and sess.state.revealed_stages == ["s1"]
    assert _shown(sess, lesson, "s1-spectrum") and not sess.state.held_request_ids
    text = templates.render(r.decision, LessonData.load(lesson, reader), sess.state)
    assert text.strip()


def test_in_reflect_a_result_comes_with_the_reflection_prompt_or_the_next_brief(start, lesson):
    sess, _ = start()
    hyp = _to_survival(sess)
    sess.step("Not misalignment. I commit to a bearing problem.",
              out("reframe", ch("drop_hypothesis", "Not misalignment.", target=hyp), commit("A bearing problem."),
                  accounts="yes", match="alternative", survival="reframe"))
    r = sess.step("Can I hear it running?", out("request_check", request("listen")))
    assert (r.rule, r.moves) == ("P10", ["check_result", "reflect_prompt"]) and _shown(sess, lesson, "s1-listen")
    r = sess.step("I should have checked alignment first. And the flow?",
                  out("reflect", ch("reflection", "Check the alignment first."), request("flow"),
                      reflection="names_strategy"))
    assert (r.rule, r.moves) == ("P09", ["check_result", "brief"]) and _shown(sess, lesson, "s1-flow")
    assert sess.state.stage_id == "s2" and sess.state.phase == Phase.frame


def test_the_reveal_can_follow_survival_from_any_level(start):
    sess, _ = start()
    run(sess, main_script())
    assert sess.state.hint_level["s1"] == 1
    hyp = records(sess, "hypothesis")[0].record_id
    run(sess, main_script_rest(hyp)[:1])
    assert sess.state.hint_level["s1"] == HINT_REVEAL


# ---------------------------------------------------------------------------
# commit before reveal
# ---------------------------------------------------------------------------


def test_ask_answer_before_a_commit_gives_prompt_commit(start):
    sess, _ = start()
    for _ in range(3):
        r = sess.step("What is the answer?", out("ask_answer"))
        assert (r.rule, r.moves) == ("P06", ["prompt_commit"])
    assert sess.state.phase == Phase.frame


def test_a_check_before_the_commit_is_held_until_the_commit(start):
    sess, _ = start()
    r = sess.step("Alignment check please.", out("request_check", request("alignment")))
    assert (r.rule, r.moves) == ("P04", ["prompt_commit"])
    assert "s1-alignment" not in sess.state.released_ids and len(sess.state.held_request_ids) == 1
    assert "Laser alignment check at 09:00" not in r.context.text  # the result is not in the context yet
    r = sess.step("Misalignment. I commit.", out("frame", ch("new_hypothesis", "Misalignment."), commit()))
    assert (r.rule, r.moves) == ("P03", ["check_result", "survival_prompt"])  # held trigger check released
    assert sess.state.held_request_ids == [] and "s1-alignment" in sess.state.released_ids


def test_no_reveal_before_the_survival_answer_and_commitment(start):
    sess, _ = start()
    hyp = frame_and_commit(sess)
    sess.step("Alignment.", out("request_check", request("alignment", target=hyp)))
    assert sess.state.phase == Phase.survival
    r = sess.step("I commit to misalignment still.", out("elaborate", commit(target=hyp)))  # committed, not answered
    assert r.rule == "P08"
    r = sess.step("Give me the answer.", out("ask_answer"))
    assert r.rule == "P08" and r.moves == ["survival_prompt"]
    r = sess.step("It still holds.", out("preserve", survival="preserve"))
    assert r.rule == "P07"


def test_survival_answer_without_commitment_does_not_reveal(start):
    sess, _ = start()
    hyp = frame_and_commit(sess)
    sess.step("Alignment.", out("request_check", request("alignment", target=hyp)))
    r = sess.step("It still holds.", out("preserve", survival="preserve"))
    assert r.rule == "P08" and r.decision.moves[0].params["answered"] is True
    r = sess.step("I commit.", out("elaborate", commit(target=hyp)))
    assert r.rule == "P07"


def test_the_frame_commitment_does_not_count_for_survival(start):
    sess, _ = start()
    sess.step("Misalignment.", out("frame", ch("new_hypothesis", "Misalignment.")))
    sess.step("Alignment?", out("request_check", request("alignment")))
    sess.step("I commit.", out("frame", commit()))  # releases the held trigger check: survival starts
    assert sess.state.phase == Phase.survival and not sess.state.survival_committed
    r = sess.step("It holds.", out("preserve", survival="preserve"))
    assert r.rule == "P08"


# ---------------------------------------------------------------------------
# request handler
# ---------------------------------------------------------------------------


def test_exact_matching_ignores_case_punctuation_and_hyphens(lesson, cfg):
    handler = RequestHandler(lesson, cfg)
    for query in ("Laser-Alignment  check!", "laser alignment check", "ALIGNMENT"):
        reply = handler.match(query, 0)
        assert (reply.kind, reply.check_ids, reply.matched_by) == (ReplyKind.result, ("s1-alignment",), "exact")
    assert normalize_query("Drive-end bearing temperature?") == "drive end bearing temperature"


def test_a_shared_alias_gives_a_menu(lesson, cfg):
    data = json.loads(LESSON_FILE.read_text(encoding="utf-8"))
    data["stages"][0]["requestable_checks"][1]["aliases"].append("pump check")
    data["stages"][0]["requestable_checks"][2]["aliases"].append("pump check")
    handler = RequestHandler(Lesson.model_validate(data), cfg)
    reply = handler.match("pump check", 0)
    assert reply.kind == ReplyKind.menu and reply.check_ids == ("s1-bearing-temperature", "s1-spectrum")


def test_embedding_match_menu_and_threshold(lesson, cfg):
    emb = StubEmbedder(lesson, {
        "is it shaking at bearing frequencies": {"s1-spectrum": 0.9},
        "tell me about the vibration": {"s1-spectrum": 0.86, "s1-listen": 0.84, "s1-bearing-temperature": 0.83,
                                        "s1-alignment": 0.82},
        "oil analysis": {"s1-bearing-temperature": 0.6},
        "how does the valve affect it": {"s2-valve": 0.9},
    })
    # the threshold logic, tested at 0.80 (the stub's similarities are scripted around it)
    handler = RequestHandler(lesson, cfg.model_copy(update={"request_match_threshold": 0.80}), emb)
    r = handler.match("is it shaking at bearing frequencies", 0)
    assert (r.kind, r.check_ids, r.matched_by) == (ReplyKind.result, ("s1-spectrum",), "embedding")
    r = handler.match("tell me about the vibration", 0)
    assert r.kind == ReplyKind.menu
    assert r.check_ids == ("s1-spectrum", "s1-listen", "s1-bearing-temperature")  # within margin, capped at 3
    r = handler.match("oil analysis", 0)
    assert (r.kind, r.best_check_id, round(r.best_score, 2)) == (ReplyKind.not_recorded, "s1-bearing-temperature", 0.6)
    r = handler.match("how does the valve affect it", 0)
    assert (r.kind, r.check_ids) == (ReplyKind.not_available, ("s2-valve",))
    assert handler.match("how does the valve affect it", 1).kind == ReplyKind.result
    assert emb.calls == 1 + 5  # check texts embedded once, then one call per query


def test_not_recorded_is_logged_and_closes_the_request(start):
    sess, _ = start()
    frame_and_commit(sess)
    r = sess.step("Oil analysis?", out("request_check", request("oil analysis")))
    assert (r.rule, r.moves) == ("P05", ["not_recorded"])
    assert '"oil analysis" → Not recorded in this case.' in r.context.text
    [row] = sess.store.unmatched(sess.session_id)
    assert (row["check_query"], row["case_id"], row["stage_id"]) == ("oil analysis", "pump-p101-ref", "s1")
    [item] = items(sess, "check_request")
    assert item.closed and item.close_reason == "not recorded in this case"
    result = records(sess, "check_result")[-1]
    assert result.content == NOT_RECORDED_TEXT
    assert result.relations[0].type == "answers" and result.relations[0].target_id == item.record_id


def test_a_menu_reply_then_the_choice(start, lesson):
    emb = StubEmbedder(lesson, {"tell me about the vibration": {"s1-spectrum": 0.86, "s1-listen": 0.84}})
    sess, _ = start(embedder=emb)
    frame_and_commit(sess)
    r = sess.step("Tell me about the vibration.", out("request_check", request("tell me about the vibration")))
    assert (r.rule, r.moves) == ("P05", ["check_menu"])
    assert "matches several checks: Vibration spectrum; Listen to the pump" in r.context.text
    assert not items(sess, "check_request")[0].closed  # waits for the choice
    sess.step("The spectrum.", out("request_check", request("spectrum")))
    first, second = items(sess, "check_request")
    assert first.closed and first.close_reason == "result for s1-spectrum returned"
    assert second.closed and second.close_reason == "result returned"
    assert sess.store.unmatched(sess.session_id) == []


def test_a_later_stage_check_is_not_available_and_logged_apart(start):
    sess, _ = start()
    frame_and_commit(sess)
    r = sess.step("Can I see the discharge valve?", out("request_check", request("discharge valve")))
    assert (r.rule, r.moves) == ("P05", ["not_recorded"])
    assert '"discharge valve" → Not available at this point.' in r.context.text
    assert "About 11:00: an operator opened" not in r.context.text
    assert sess.store.unmatched(sess.session_id) == []  # Q12: not an unmatched request
    [row] = sess.store.early_requests(sess.session_id)
    assert (row["check_id"], row["stage_id"], row["available_in_stage"]) == ("s2-valve", "s1", "s2")
    [item] = items(sess, "check_request")
    assert not item.closed and item.related_ids == ["s2-valve"]


def test_earlier_stage_checks_stay_available(start):
    sess, _ = start()
    run(sess, main_script())
    hyp = records(sess, "hypothesis")[0].record_id
    run(sess, main_script_rest(hyp)[:3])  # into stage 2
    sess.step("I commit.", out("frame", commit()))
    r = sess.step("Spectrum again?", out("request_check", request("spectrum")))
    assert r.rule == "P05" and r.decision.moves[0].params["replies"][0]["check_ids"] == ["s1-spectrum"]
    assert sess.state.stage_checks["s2"] == ["s1-spectrum"]


# ---------------------------------------------------------------------------
# learner merge: records, relations, rejections
# ---------------------------------------------------------------------------


def test_each_change_type_writes_its_record_and_relations(start):
    sess, _ = start()
    hyp = frame_and_commit(sess)
    sess.step("Lots at once.", out("elaborate",
                                   ch("prediction", "The alignment will be off.", target=hyp),
                                   request("alignment", target=hyp),
                                   ch("evidence_cited", "The alarm came at night.", cited=("b6",),
                                      stance="contradicts", target=hyp),
                                   ch("question", "Is the coupling new?"),
                                   ch("reflection", "I jumped to the coupling.")))
    by_type = {r.record_type: r for r in records(sess)}
    rel = lambda r: [(x.type.value, x.target_id) for x in r.relations]
    assert rel(by_type[NoviceRecordType.prediction]) == [("tests", hyp)]
    assert rel(by_type[NoviceRecordType.check_request]) == [("tests", hyp)]
    assert rel(by_type[NoviceRecordType.evidence_cited]) == [("contradicts", hyp)]  # Q9 stance
    assert by_type[NoviceRecordType.evidence_cited].released_item_ids == ["b6"]  # Q10
    assert rel(by_type[NoviceRecordType.commitment]) == [("supports", hyp)]
    result = by_type[NoviceRecordType.check_result]
    assert result.content.startswith("Laser alignment check at 09:00")
    assert rel(result) == [("answers", by_type[NoviceRecordType.check_request].record_id),
                           ("tests", by_type[NoviceRecordType.prediction].record_id)]
    assert {r.record_type for r in records(sess)} == set(NoviceRecordType)


def test_revise_and_drop_set_statuses(start):
    sess, _ = start()
    hyp = frame_and_commit(sess)
    sess.step("More precisely...", out("elaborate", ch("revise_hypothesis", "Angular misalignment.", target=hyp)))
    new = last_id(sess, "hypothesis")
    assert sess.store.record(hyp).status == NoviceStatus.revised
    assert [(x.type.value, x.target_id) for x in sess.store.record(new).relations] == [("revises", hyp)]
    sess.step("No.", out("elaborate", ch("drop_hypothesis", "Not that.", target=new)))
    assert sess.store.record(new).status == NoviceStatus.dropped
    reasons = [e["reason"] for e in sess.store.status_events(new)]
    assert reasons == ["created", f"dropped at turn {sess.state.turn}"]


@pytest.mark.parametrize("target, why", [("N999", "is not a record of this session"),
                                         ("commitment", "is a commitment, not a hypothesis")])
def test_relations_to_bad_targets_are_rejected_and_logged(start, target, why):
    sess, _ = start()
    frame_and_commit(sess)
    if target == "commitment":
        target = last_id(sess, "commitment")
    sess.step("Evidence.", out("elaborate", ch("evidence_cited", "x", stance="supports", target=target)))
    assert records(sess, "evidence_cited")[-1].relations == []  # the record is kept, the relation is not
    log = [r for r in sess.store.merge_log(sess.session_id) if r["decision"] == "relation_rejected"]
    assert log and why in log[-1]["details"]


def test_unreleased_item_ids_are_rejected_and_logged(start):
    sess, _ = start()
    sess.step("Using the valve data.", out("frame", ch("new_hypothesis", "x", cited=("b1", "s2-valve", "R22"))))
    assert records(sess, "hypothesis")[-1].released_item_ids == ["b1"]
    assert sess.state.cited_ids == ["b1"]
    rejected = [r["details"] for r in sess.store.merge_log(sess.session_id) if r["decision"] == "released_id_rejected"]
    assert rejected == ["s2-valve has not been released to the novice", "R22 has not been released to the novice"]


# ---------------------------------------------------------------------------
# ledger: all five kinds open and close
# ---------------------------------------------------------------------------


def test_ledger_check_request_opens_and_closes(start):
    sess, _ = start()
    sess.step("Spectrum?", out("request_check", request("spectrum")))  # held (Q11)
    [item] = items(sess, "check_request")
    assert not item.closed
    sess.step("I commit.", out("frame", ch("new_hypothesis", "Bearing."), commit()))
    [item] = items(sess, "check_request")
    assert item.closed and item.close_reason == "result returned"


def test_ledger_prediction_opens_and_closes(start):
    sess, _ = start()
    hyp = frame_and_commit(sess)
    sess.step("It will be hot.", out("elaborate", ch("prediction", "The bearing will be hot.", target=hyp)))
    [pred] = items(sess, "prediction")
    assert not pred.closed
    sess.step("Temperature?", out("request_check", request("bearing temperature", target=hyp)))  # same target
    [pred] = items(sess, "prediction")
    assert pred.closed and pred.close_reason.startswith("checked by N")
    sess.step("The spectrum will show peaks.", out("elaborate", ch("prediction", "Peaks.")))  # no target
    assert not items(sess, "prediction")[-1].closed
    sess.step("Spectrum.", out("request_check", request("spectrum")))  # a later turn, no shared target
    assert not items(sess, "prediction")[-1].closed


def test_ledger_untested_hypothesis_opens_and_closes(start):
    sess, _ = start()
    hyp = frame_and_commit(sess)
    [h] = items(sess, "untested_hypothesis")
    assert not h.closed
    sess.step("Temperature?", out("request_check", request("bearing temperature", target=hyp)))
    [h] = items(sess, "untested_hypothesis")
    assert h.closed and h.close_reason.startswith("tested by N")
    sess.step("Bearing.", out("elaborate", ch("new_hypothesis", "The bearing.")))
    second = last_id(sess, "hypothesis")
    sess.step("The temperature says no.", out("elaborate", ch("evidence_cited", "42 °C", cited=("s1-bearing-temperature",),
                                                              stance="contradicts", target=second)))
    assert items(sess, "untested_hypothesis")[-1].closed
    sess.step("Seal.", out("elaborate", ch("new_hypothesis", "The seal.")))
    third = last_id(sess, "hypothesis")
    sess.step("Not the seal.", out("elaborate", ch("drop_hypothesis", "no", target=third)))
    assert items(sess, "untested_hypothesis")[-1].close_reason == f"{third} dropped"


def test_ledger_deflected_question_opens_and_closes_at_the_reveal(start):
    sess, _ = start()
    hyp = frame_and_commit(sess)
    sess.step("Why 2.4?", out("question", ch("question", "Why does it say 2.4?")))
    [q] = items(sess, "deflected_question")
    assert not q.closed and q.description == "Why does it say 2.4?"
    sess.step("Alignment.", out("request_check", request("alignment", target=hyp)))
    sess.step("Holds; commit.", out("preserve", commit(target=hyp), survival="preserve"))  # reveal
    [q] = items(sess, "deflected_question")
    assert q.closed and q.close_reason == "answered by the reveal"


def test_ledger_contradiction_opens_and_closes_on_revision(start):
    sess, _ = start()
    hyp = frame_and_commit(sess)
    sess.step("Not misalignment.", out("elaborate", ch("drop_hypothesis", "no", target=hyp)))
    sess.step("But the coupling is new...", out("elaborate", ch("evidence_cited", "new coupling", cited=("b4",),
                                                                stance="supports", target=hyp)))
    [c] = items(sess, "contradiction")
    assert not c.closed and c.related_ids == [hyp] and "which the novice dropped" in c.description
    sess.step("Maybe it is misaligned after all, at an angle.",
              out("elaborate", ch("revise_hypothesis", "Angular misalignment.", target=hyp)))
    [c] = items(sess, "contradiction")
    assert c.closed and c.close_reason.startswith(f"{hyp} revised by N")


# ---------------------------------------------------------------------------
# contradiction flags
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("first, second, flagged", [
    ("drop", ch("evidence_cited", "x", stance="supports", target="{h}"), True),
    ("drop", commit(target="{h}"), True),
    ("drop", ch("prediction", "x", target="{h}"), True),
    ("drop", request("spectrum", target="{h}"), True),
    ("revise", ch("evidence_cited", "x", stance="supports", target="{h}"), True),
    ("drop", ch("evidence_cited", "x", stance="contradicts", target="{h}"), False),
    ("none", ch("evidence_cited", "x", stance="supports", target="{h}"), False),
])
def test_contradiction_flags(start, first, second, flagged):
    sess, _ = start()
    hyp = frame_and_commit(sess)
    if first == "drop":
        sess.step("Drop.", out("elaborate", ch("drop_hypothesis", "no", target=hyp)))
    elif first == "revise":
        sess.step("Revise.", out("elaborate", ch("revise_hypothesis", "Angular.", target=hyp)))
    second = json.loads(json.dumps(second).replace("{h}", hyp))
    sess.step("Then.", out("elaborate", second))
    assert bool(items(sess, "contradiction")) == flagged
    logged = [r for r in sess.store.merge_log(sess.session_id) if r["decision"] == "contradiction"]
    assert bool(logged) == flagged


# ---------------------------------------------------------------------------
# turning-point outcomes (Q8)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("turn, level, expected", [
    (None, None, TPOutcome.missed), (5, 0, TPOutcome.reached_unprompted), (5, 2, TPOutcome.reached_unprompted),
    (5, 3, TPOutcome.reached_with_help)])
def test_tp_outcome_rule(turn, level, expected):
    assert tp_outcome(turn, level) == expected


def _to_survival_by_hints(sess):
    frame_and_commit(sess)
    for _ in range(3):
        sess.step("Help?", out("ask_help"))
    assert sess.state.phase == Phase.survival


@pytest.mark.parametrize("accounts, match, expected", [
    ("yes", "frame_after", TPOutcome.reached_with_help),
    ("yes", "alternative", TPOutcome.reached_with_help),
    ("partial", "frame_after", TPOutcome.missed),  # Q8: partial does not count
    ("yes", "other", TPOutcome.missed),
    ("yes", "frame_before", TPOutcome.missed),
])
def test_tp_outcome_after_hint_three(start, accounts, match, expected):
    sess, _ = start()
    _to_survival_by_hints(sess)
    sess.step("My answer; I commit.", out("reframe", commit(), accounts=accounts, match=match, survival="reframe"))
    assert sess.state.tp_outcomes["s1"] == expected
    [row] = sess.store.tp_outcomes(sess.session_id)
    assert (row["outcome"], row["turning_point_id"], row["hint_level_at_reveal"]) == (expected.value, "R16", 3)


def test_the_level_at_the_first_reframe_counts(start):
    sess, _ = start()
    frame_and_commit(sess)
    sess.step("Help?", out("ask_help"))  # level 1
    sess.step("It is something about flow through the pump.",
              out("reframe", ch("new_hypothesis", "Flow through the pump."), accounts="yes", match="alternative"))
    sess.step("Help?", out("ask_help"))  # level 2
    sess.step("Help?", out("ask_help"))  # level 3, trigger released
    sess.step("Still flow; I commit.", out("preserve", commit(), accounts="yes", match="alternative",
                                           survival="preserve"))
    assert sess.state.reframe_hint_level["s1"] == 1
    assert sess.state.tp_outcomes["s1"] == TPOutcome.reached_unprompted


def test_main_session_outcomes(start):
    sess, _ = start()
    run_main(sess)
    assert sess.state.tp_outcomes == {"s1": TPOutcome.reached_unprompted, "s2": TPOutcome.reached_unprompted}
    rows = sess.store.tp_outcomes(sess.session_id)
    assert [(r["stage_id"], r["turning_point_id"], r["hint_level_at_reframe"], r["hint_level_at_reveal"])
            for r in rows] == [("s1", "R16", 1, 1), ("s2", "R23", 0, 0)]


# ---------------------------------------------------------------------------
# disclosure gate
# ---------------------------------------------------------------------------


def _hidden_texts(data: LessonData, stage_index: int) -> list[str]:
    """Text of stage `stage_index`'s held-back records and rubric (never shown before its reveal)."""
    stage = data.lesson.stages[stage_index]
    out_ = []
    for rid in stage.held_back_record_ids:
        r = data.records[rid]
        out_.append(r.content)
        if r.item_type.value == "turning_point":
            out_ += [r.frame_before, r.frame_after, r.behavior_change]
    rb = stage.rubric
    return out_ + [rb.frame_before, rb.frame_after, rb.behavior_change, *rb.acceptable_alternative_frames]


def _later_texts(data: LessonData, stage_index: int) -> list[str]:
    """Novice-facing text of stages after `stage_index` (never shown before that stage)."""
    out_ = []
    for stage in data.lesson.stages[stage_index + 1:]:
        out_ += [i.text for i in stage.released_at_start]
        out_ += [x for c in stage.requestable_checks for x in (c.name, c.result_text)]
        out_ += [stage.hint_ladder.text(level) for level in (1, 2, 3)] + [stage.rubric.survival_question]
    return out_


def _assert_clean(text: str, data: LessonData, stage_index: int, revealed_through: int, where: str) -> None:
    """Nothing held back by an unrevealed stage, nothing of a later stage, and (before the last
    reveal) no key term."""
    n = len(data.lesson.stages)
    for j in range(revealed_through + 1, n):
        for hidden in _hidden_texts(data, j):
            assert hidden not in text, f"{where}: held-back text of stage {j + 1}: {hidden!r}"
    for later in _later_texts(data, stage_index):
        assert later not in text, f"{where}: later-stage text: {later!r}"
    if revealed_through < n - 1:
        assert key_terms_in(text, data.lesson.key_terms) == [], f"{where}: key term"


def _sweep_moves(data: LessonData, k: int) -> list[MoveStep]:
    lesson = data.lesson
    stage = lesson.stages[k]
    available = [c for s in lesson.stages[: k + 1] for c in s.requestable_checks]
    later = [c for s in lesson.stages[k + 1:] for c in s.requestable_checks]
    reply = lambda kind, ids, q: {"request_id": "N1", "query": q, "kind": kind, "check_ids": ids}
    replies = [reply("result", [c.check_id], c.name) for c in available]
    steps = [
        MoveStep(Move.brief, {"stage_id": stage.stage_id,
                              "item_ids": ([i.item_id for i in lesson.brief.released] if k == 0 else [])
                              + [i.item_id for i in stage.released_at_start],
                              "menu": [c.name for c in available],
                              "new_checks": [c.name for c in stage.requestable_checks] if k else []}),
        MoveStep(Move.prompt_frame, {"missing": ["problem", "explanation", "first_check", "commitment"]}),
        MoveStep(Move.prompt_commit, {"held_requests": replies}),
        MoveStep(Move.probe, {"level": 0, "focus": "first_check"}),
        MoveStep(Move.probe, {"level": 0, "focus": "open"}),
        MoveStep(Move.deflect_probe, {"question_ids": []}),
        MoveStep(Move.explain_concept, {"question_ids": []}),  # Q59 (a)
        MoveStep(Move.check_result, {"replies": replies}),
        MoveStep(Move.check_result, {"replies": [{**r, "partial": True} for r in replies]}),  # U1
        MoveStep(Move.check_menu, {"replies": [reply("menu", [c.check_id for c in available[:2]], "data")]}),
        MoveStep(Move.not_recorded, {"replies": [reply("not_recorded", [], "oil analysis")]
                                     + [reply("not_available", [c.check_id], "that later check") for c in later]}),
        MoveStep(Move.survival_prompt, {"survival_question": stage.rubric.survival_question,
                                        "answered": True, "committed": False}),
        MoveStep(Move.reflect_prompt, {"stage_id": stage.stage_id}),
        MoveStep(Move.redirect, {}),
        MoveStep(Move.end, {}),
        MoveStep(Move.ack, {"expecting": "commitment", "declined": True, "held_requests": replies}),
        MoveStep(Move.ack, {"expecting": "checks", "declined": False, "held_requests": []}),
    ]
    trigger = next(c for c in stage.requestable_checks if c.is_trigger)
    for level in (1, 2, 3):
        params = {"level": level, "text": stage.hint_ladder.text(level)}
        if level == 3:
            params["released_check_id"] = trigger.check_id
        steps.append(MoveStep(Move.hint, params))
    return steps


def test_gate_sweep_every_non_reveal_move_in_every_phase(start, reader, lesson):
    """For every stage, every phase and every hint level, every non-reveal move: the context holds
    no held-back record text, no rubric text, no later-stage content and no key term. The released
    list is as full as it can be in that phase (every check result of this and earlier stages)."""
    sess, _ = start()
    base = sess.state
    data = LessonData.load(lesson, reader)
    covered = set()
    for k, stage in enumerate(lesson.stages):
        for phase in (Phase.frame, Phase.investigate, Phase.survival, Phase.reflect):
            revealed_through = k if phase == Phase.reflect else k - 1
            released = [i.item_id for i in lesson.brief.released]
            for j, s in enumerate(lesson.stages[: k + 1]):
                released += [i.item_id for i in s.released_at_start] + [c.check_id for c in s.requestable_checks]
                if j <= revealed_through:
                    released += list(s.held_back_record_ids)
            for level in (0, 1, 2, 3):
                state = LearnerState.model_validate({
                    **base.model_dump(), "stage_index": k, "stage_id": stage.stage_id, "phase": phase,
                    "hint_level": {**base.hint_level, stage.stage_id: level}, "released_ids": released,
                    "revealed_stages": [s.stage_id for s in lesson.stages[: revealed_through + 1]]})
                for step in _sweep_moves(data, k):
                    ctx = build_context(Decision(Rule.P17, [step]), state, data, [], [], [], 3)
                    _assert_clean(ctx.text, data, k, revealed_through,
                                  f"stage {stage.stage_id} · {phase.value} · level {level} · {step.move.value}")
                    covered.add(step.move)
    # model_step: test_tutor_modes; recap (earlier stages' reveals, T7): test_fading_sequencer
    assert covered == set(Move) - {Move.reveal, Move.close, Move.model_step, Move.recap}


def test_gate_over_scripted_sessions(start, store, lesson, reader, cfg):
    """The same check on every context the scripted sessions produced, with real memory and records."""
    data = LessonData.load(lesson, reader)
    n_checked = 0
    for runner in (run_main, run_hints):
        sess, first = TutorSession.start(store, lesson, reader, cfg, f"G-{runner.__name__}")
        contexts = [(first, sess.state)]
        original = sess.step

        def step(message, output, _orig=original, _ctx=contexts, _sess=sess):
            r = _orig(message, output)
            _ctx.append((r, _sess.state))
            return r
        sess.step = step
        runner(sess)
        for r, state in contexts:
            if "reveal" in r.moves:
                continue
            revealed = [i for i, s in enumerate(lesson.stages) if s.stage_id in state.revealed_stages]
            _assert_clean(r.context.text, data, state.stage_index, max(revealed, default=-1),
                          f"{runner.__name__} turn {r.turn} {r.moves}")
            n_checked += 1
    assert n_checked > 20


def test_the_gate_check_catches_a_leak(start, reader, lesson):
    """The checks above are not vacuous: the same assertion fails on a reveal context, on a stage-2
    check name in stage 1, and on a key term."""
    sess, _ = start()
    data = LessonData.load(lesson, reader)
    reveal = MoveStep(Move.reveal, {"stage_id": "s1", "record_ids": list(lesson.stages[0].held_back_record_ids)})
    ctx = build_context(Decision(Rule.P07, [reveal]), sess.state, data, [], [], [], 3)
    with pytest.raises(AssertionError, match="held-back text of stage 1"):
        _assert_clean(ctx.text, data, 0, -1, "reveal")
    with pytest.raises(AssertionError, match="later-stage text"):
        _assert_clean("Ask for the Discharge valve position.", data, 0, -1, "name")
    with pytest.raises(AssertionError, match="key term"):
        _assert_clean("Maybe it is recirculating.", data, 0, -1, "term")


def test_reveal_context_has_the_expert_account(start, lesson):
    sess, _ = start()
    run(sess, main_script())
    hyp = records(sess, "hypothesis")[0].record_id
    r = sess.step(*main_script_rest(hyp)[0])
    assert r.moves == ["reveal"]
    text = r.context.text
    for rid in lesson.stages[0].held_back_record_ids:
        assert f"[{rid} · " in text
    assert "frame before: Shaft misalignment" in text
    assert "Expert's checks in this stretch: Plant operating conditions; Listen to the pump; Laser alignment check" in text
    assert "Novice's checks in this stage: Bearing temperature; Laser alignment check" in text
    assert "## Novice's frame history" in text
    assert r.context.record_ids == sorted(lesson.stages[0].held_back_record_ids)
    stage2 = set(lesson.stages[1].held_back_record_ids)
    assert not any(f"[{rid} · " in text for rid in stage2)


def test_frame_history_only_on_reveal_and_reflect(start):
    sess, _ = start()
    rows = []
    for message, output in main_script():
        r = sess.step(message, output)
        rows.append(r)
    assert all("## Novice's frame history" not in r.context.text for r in rows)
    hyp = records(sess, "hypothesis")[0].record_id
    reveal, reflect = (sess.step(m, o) for m, o in main_script_rest(hyp)[:2])
    assert "## Novice's frame history" in reveal.context.text
    assert reflect.moves == ["reflect_prompt"] and "## Novice's frame history" in reflect.context.text


def test_gate_shows_the_current_status_from_retrieval(start, reader, lesson):
    sess, _ = start()
    data = LessonData.load(lesson, reader)
    r14 = data.records["R14"].model_copy(update={"status": Status.disputed})
    data = LessonData(data.lesson, {**data.records, "R14": r14}, data.items, data.checks)
    state = LearnerState.model_validate({**sess.state.model_dump(), "released_ids": ["s1-alignment"]})
    ctx = build_context(Decision(Rule.P17, [MoveStep(Move.probe, {"level": 0, "focus": "open"})]),
                        state, data, [], [], [], 3)
    assert "[s1-alignment · Laser alignment check · documented · confidence: unstated · disputed]" in ctx.text


def test_gate_contexts_are_stored(start):
    sess, _ = start()
    run_main(sess)
    rows = sess.store.gate_contexts(sess.session_id)
    assert len(rows) == 1 + len(MAIN_RULES)
    assert all(row["chars"] == len(row["text"]) for row in rows)


# ---------------------------------------------------------------------------
# learner state log
# ---------------------------------------------------------------------------


def _replay(sess) -> dict:
    state: dict = {}
    for row in sess.store.state_log(sess.session_id):
        state[row["field"]] = json.loads(row["new_value"])
    return state


def test_every_state_change_is_in_the_log(start):
    sess, _ = start()
    run_main(sess)
    snapshot = sess.store.load_state(sess.session_id).model_dump(mode="json")
    assert _replay(sess) == snapshot
    causes = {row["cause"] for row in sess.store.state_log(sess.session_id)}
    assert causes <= {"start", "merge"} | {r.value for r in Rule}
    assert {"P01", "P03", "P07", "P09"} <= causes


def test_the_log_matches_the_snapshot_after_every_turn(start):
    sess, _ = start()
    for message, output in main_script():
        sess.step(message, output)
        assert _replay(sess) == sess.store.load_state(sess.session_id).model_dump(mode="json")


def test_state_log_rows_name_the_turn(start):
    sess, _ = start()
    frame_and_commit(sess)
    sess.step("Hmm.", out("elaborate"))
    rows = [r for r in sess.store.state_log(sess.session_id) if r["field"] == "unproductive_count"]
    assert [(r["turn"], json.loads(r["new_value"]), r["cause"]) for r in rows] == [(0, 0, "start"), (3, 1, "merge")]


# ---------------------------------------------------------------------------
# randomized sessions: invariants hold whatever the classifier says
# ---------------------------------------------------------------------------


def _random_output(rng: random.Random, sess, lesson: Lesson) -> ClassifierOutput:
    names = [x for s in lesson.stages for c in s.requestable_checks for x in (c.name, *c.aliases)]
    hyps = [r.record_id for r in records(sess, "hypothesis")] + ["none", "N9999"]
    released = sess.state.released_ids + ["s2-valve", "R24"]
    changes = []
    for _ in range(rng.randint(0, 3)):
        kind = rng.choice(["new_hypothesis", "revise_hypothesis", "drop_hypothesis", "check_request", "prediction",
                           "evidence_cited", "commitment", "question", "reflection"])
        target = rng.choice(hyps)
        if kind in ("revise_hypothesis", "drop_hypothesis") and target == "none":
            target = "N9999"
        changes.append(ch(kind, f"{kind} text", target=target,
                          cited=tuple(rng.sample(released, k=min(len(released), rng.randint(0, 2)))),
                          query=rng.choice(names + ["oil analysis"]) if kind == "check_request" else "none",
                          stance=rng.choice(["supports", "contradicts"]) if kind == "evidence_cited" else "n/a"))
    return out(rng.choice(["frame", "elaborate", "question", "preserve", "compare", "reframe", "request_check",
                           "ask_help", "ask_answer", "reflect", "off_task"]), *changes,
               accounts=rng.choice(["yes", "partial", "no", "not_applicable"]),
               match=rng.choice(["frame_before", "frame_after", "alternative", "other", "not_applicable"]),
               survival=rng.choice(["preserve", "elaborate", "question", "reframe", "not_applicable"]))


@pytest.mark.parametrize("seed", range(12))
def test_randomized_sessions_keep_the_invariants(start, lesson, reader, seed):
    rng = random.Random(seed)
    sess, _ = start()
    data = LessonData.load(lesson, reader)
    for _ in range(80):
        if sess.state.ended:
            break
        before = sess.state
        r = sess.step("…", _random_output(rng, sess, lesson))
        if "reveal" in r.moves:
            # commit before reveal: the frame was committed, and survival answered and committed
            assert before.phase == Phase.survival and before.committed
            assert sess.store.decisions(sess.session_id)[-1]["rule_id"] == "P07"
            log = json.loads(sess.store.decisions(sess.session_id)[-1]["inputs_json"])
            assert log["survival_answered"] and log["survival_committed"]
        else:
            # The novice's own words may name anything (here, any check name); the gate echoes them
            # back in replies and raw turns. Only text the tutor adds is checked.
            text = r.context.text
            for row in sess.store.conn.execute("SELECT check_query FROM handler_replies WHERE session_id = ?",
                                               (sess.session_id,)):
                text = text.replace(f'"{row["check_query"]}"', '"(query)"')
            revealed = [i for i, s in enumerate(lesson.stages) if s.stage_id in sess.state.revealed_stages]
            _assert_clean(text, data, sess.state.stage_index, max(revealed, default=-1), f"seed {seed} turn {r.turn}")
        level_before = before.hint_level[before.stage_id]
        level_after = sess.state.hint_level[before.stage_id]
        assert level_after in (level_before, level_before + 1, HINT_REVEAL)
        if level_after == HINT_REVEAL and level_before != HINT_REVEAL:
            assert r.rule == "P07"
    assert _replay(sess) == sess.store.load_state(sess.session_id).model_dump(mode="json")


def test_support_sets_the_starting_level_and_probe_count(start):
    sess, _ = start(support=Support(start_hint_level=1, probes_before_hint=3))
    frame_and_commit(sess)
    levels = _levels(sess, [("Hmm.", out("elaborate"))] * 3)
    assert levels == [("P17", 1), ("P17", 1), ("P14", 2)]
    assert copy.deepcopy(sess.state.support).probes_before_hint == 3
