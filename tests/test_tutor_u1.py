"""U1 (2026-12-18): the tutor fixes after the user's own session, offline with scripted outputs.

- Q59 (a): a concept question (what a term means, a general fact) gets an `explain_concept` move in
  coach mode, before whatever the matched row does; a question about the case is still turned back
  (P16); a question asked on a hint turn is acknowledged in the hint, not dropped, and opens a
  deflected-question ledger item; assessment mode explains nothing;
- trend requests: a request-matcher pick marked `partial` gives the reading and says the rest is
  not recorded (gate and template);
- stale summary: `frame_changed` on a new, revised or dropped hypothesis, the `frame_change` summary
  reason, the current frame first in the memory view, and the summaries table migration.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from capture.retrieval import CaptureReader
from core.db import connect
from tests.test_tutor_core import (
    _assert_clean,
    frame_and_commit,
    items,
    last_id,
    records,
    run,
)
from tests.tutor_fixture import LESSON_FILE, build_capture_db, ch, out, request
from tutor import templates
from tutor.config import load_tutor_config
from tutor.gate import LessonData, build_context
from tutor.lesson import load_lesson
from tutor.schema import Mode, Move, NoviceRecordType, Phase, Rule
from tutor.session import TutorSession
from tutor.store import SCHEMA, TutorStore
from tutor.summarizer import SessionSummarizer
from tutor.turn import Decision, MoveStep

CONCEPT = "What is broad-band noise?"
CASE_Q = "Why is the bearing only at 42 degrees?"


@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    path = build_capture_db(tmp_path_factory.mktemp("u1") / "capture.db")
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
def store() -> TutorStore:
    return TutorStore(connect(":memory:"))


@pytest.fixture
def start(store, lesson, reader, cfg):
    def _start(mode=Mode.coach):
        sess, _ = TutorSession.start(store, lesson, reader, cfg, "L1", mode)
        return sess
    return _start


def concept(text: str = CONCEPT):
    return out("question", ch("concept_question", text))


def case_question(text: str = CASE_Q):
    return out("question", ch("question", text))


def five_checks():
    return [(f"Show me the {q}.", out("request_check", request(q)))
            for q in ("bearing temperature", "spectrum", "listen", "operating conditions", "flow")]


# ---------------------------------------------------------------------------
# Q59 (a): concept questions
# ---------------------------------------------------------------------------


def test_a_concept_question_is_a_question_record_and_gets_an_explanation(start):
    sess = start()
    frame_and_commit(sess)
    r = sess.step(CONCEPT, concept())
    qid = last_id(sess, "question")
    assert records(sess, NoviceRecordType.question)[-1].content == CONCEPT
    assert r.facts.concept_question_ids == [qid] and r.facts.question_ids == []
    assert (r.rule, r.moves) == ("P17", ["explain_concept", "probe"])
    assert r.decision.moves[0].params == {"question_ids": [qid]}
    assert not items(sess, "deflected_question")  # explained, so nothing is left open


def test_the_explanation_context_asks_for_general_background_only(start, data):
    sess = start()
    frame_and_commit(sess)
    r = sess.step(CONCEPT, concept())
    text = r.context.text
    assert "from general engineering knowledge" in text and "not something from this case" in text
    assert "do not name possible causes of this case's problem" in text
    assert f'Their question: "{CONCEPT}"' in text
    _assert_clean(text, data, 0, -1, "explain_concept")


def test_a_question_about_the_case_is_still_turned_back(start):
    sess = start()
    frame_and_commit(sess)
    r = sess.step(CASE_Q, case_question())
    assert (r.rule, r.moves) == ("P16", ["deflect_probe"])
    [q] = items(sess, "deflected_question")
    assert q.description == CASE_Q and not q.closed


def test_both_kinds_in_one_turn_explain_one_and_turn_back_the_other(start):
    sess = start()
    frame_and_commit(sess)
    r = sess.step(f"{CONCEPT} {CASE_Q}", out("question", ch("concept_question", CONCEPT), ch("question", CASE_Q)))
    assert (r.rule, r.moves) == ("P16", ["explain_concept", "deflect_probe"])
    [q] = items(sess, "deflected_question")
    assert q.description == CASE_Q


def test_a_concept_question_on_a_ladder_turn_is_explained_before_the_hint(start, cfg):
    """The user's session: P15 fired on the turn they asked what broad-band noise is, and the question
    was dropped. Now it is explained, then the hint."""
    sess = start()
    frame_and_commit(sess)
    results = run(sess, five_checks() + [(CONCEPT, concept())])
    assert cfg.turns_before_ladder == 6
    assert results[-1] == ("P15", ["explain_concept", "hint"])


def test_a_concept_question_before_the_commit_is_explained_too(start):
    sess = start()
    r = sess.step(CONCEPT, concept())
    assert sess.state.phase == Phase.frame
    assert (r.rule, r.moves) == ("P11", ["explain_concept", "prompt_frame"])


def test_a_case_question_on_a_hint_turn_is_acknowledged_and_logged(start, data):
    sess = start()
    frame_and_commit(sess)
    results = run(sess, five_checks() + [(CASE_Q, case_question())])
    assert results[-1] == ("P15", ["hint"])
    qid = last_id(sess, "question")
    [hint] = json.loads(sess.store.decisions(sess.session_id)[-1]["moves_json"])
    assert hint["params"]["question_ids"] == [qid]
    [q] = items(sess, "deflected_question")
    assert q.description == CASE_Q and not q.closed
    assert "First acknowledge their question" in sess.store.gate_contexts(sess.session_id)[-1]["text"]


def test_a_case_question_with_ask_help_is_acknowledged_in_the_hint(start):
    sess = start()
    frame_and_commit(sess)
    r = sess.step(f"{CASE_Q} Can you help?", out("ask_help", ch("question", CASE_Q)))
    assert (r.rule, r.moves) == ("P13", ["hint"])
    assert r.decision.moves[0].params["question_ids"] == [last_id(sess, "question")]
    assert "First acknowledge their question in a few words without answering it" in r.context.text
    assert f'Their question: "{CASE_Q}"' in r.context.text
    assert len(items(sess, "deflected_question")) == 1


def test_a_hint_turn_without_a_question_is_unchanged(start):
    sess = start()
    frame_and_commit(sess)
    r = sess.step("Can you help?", out("ask_help"))
    assert "question_ids" not in r.decision.moves[0].params
    assert "First acknowledge" not in r.context.text and not items(sess, "deflected_question")


def test_the_commitment_prompt_asks_them_to_hold_their_explanation(start):
    """U1: a bare "commitment" was read as "commit to a check" in a live replay."""
    sess = start()
    r = sess.step("The coupling is misaligned.", out("frame", ch("new_hypothesis", "The coupling is misaligned.")))
    assert r.decision.moves[0].params["missing"] == ["first_check", "commitment"]
    assert "what they would check first; their commitment" in r.context.text
    assert "ask them to say they hold their explanation for now (it can change later), not which check" \
        in r.context.text


@pytest.mark.parametrize("mode", [Mode.assessment, Mode.model])
def test_no_explanation_move_outside_coach_mode(start, mode):
    sess = start(mode)
    r = sess.step(CONCEPT, concept())
    assert "explain_concept" not in r.moves


def test_templates_for_the_explanation_and_the_acknowledged_hint(start, data):
    sess = start()
    one = Decision(Rule.P17, [MoveStep(Move.explain_concept, {"question_ids": []})])
    two = Decision(Rule.P17, [MoveStep(Move.explain_concept, {"question_ids": []}),
                              MoveStep(Move.probe, {"level": 0, "focus": "open"})])
    alone = templates.render(one, data, sess.state)
    assert alone.startswith("That's general background I can't go into here")
    assert alone.endswith("What do you think it means, given the data so far?")
    assert "What do you think it means" not in templates.render(two, data, sess.state)
    hint = Decision(Rule.P13, [MoveStep(Move.hint, {"level": 1, "text": "Look at the timing.", "question_ids": ["N3"]})])
    assert templates.render(hint, data, sess.state) == (
        "Good question; that one is yours to work out from the data. Look at the timing.")


# ---------------------------------------------------------------------------
# trend requests: a partial result
# ---------------------------------------------------------------------------


def _result_decision(partial: bool) -> Decision:
    reply = {"query": "bearing temperature over 3 hours", "kind": "result",
             "check_ids": ["s1-bearing-temperature"], "partial": partial}
    return Decision(Rule.P05, [MoveStep(Move.check_result, {"replies": [reply]})])


def test_a_partial_result_says_it_is_the_only_record(start, data):
    sess = start()
    whole = templates.render(_result_decision(False), data, sess.state)
    part = templates.render(_result_decision(True), data, sess.state)
    note = "That one result is all the case records for this check."
    assert note in part and note not in whole
    assert part.startswith(data.checks["s1-bearing-temperature"].result_text)


def test_the_gate_tells_the_responder_the_rest_is_not_recorded(start, data):
    sess = start()
    ctx = build_context(_result_decision(True), sess.state, data, [], [], [], 4)
    assert "They may have asked for more than this one result" in ctx.text
    assert "If part of what they asked is in neither this result nor 'Released so far'" in ctx.text
    assert "Do not suggest the rest stayed the same." in ctx.text
    ctx = build_context(_result_decision(False), sess.state, data, [], [], [], 4)
    assert "They may have asked for more" not in ctx.text


# ---------------------------------------------------------------------------
# stale summary
# ---------------------------------------------------------------------------


def test_frame_changed_marks_new_revised_and_dropped_hypotheses(start):
    sess = start()
    hid = frame_and_commit(sess)
    steps = [
        ("Bearing temperature?", out("request_check", request("bearing temperature", target=hid)), False),
        ("Or it is the bearing.", out("elaborate", ch("new_hypothesis", "The bearing is failing.")), True),
        ("Hmm.", out("elaborate"), False),
        ("Not misaligned, more a loose coupling.",
         out("reframe", ch("revise_hypothesis", "The coupling is loose.", target=hid)), True),
        (CONCEPT, concept(), False),
    ]
    for message, output, changed in steps:
        assert sess.step(message, output).facts.frame_changed is changed, message
    bearing = next(r.record_id for r in records(sess, "hypothesis") if r.content == "The bearing is failing.")
    r = sess.step("Not the bearing.", out("elaborate", ch("drop_hypothesis", "Not the bearing.", target=bearing)))
    assert r.facts.frame_changed


@pytest.mark.parametrize("turn, stage, frame, on, expected", [
    (3, False, True, True, "frame_change"),
    (3, False, True, False, None),
    (4, False, True, True, "frame_change"),
    (4, False, False, True, "every_n_turns"),
    (3, True, True, True, "stage_change"),
    (3, False, False, True, None),
])
def test_summary_reasons(turn, stage, frame, on, expected):
    s = SessionSummarizer(llm=None, store=None, max_words=250, every_n_turns=4, on_frame_change=on)
    assert s.reason(turn, stage, frame) == expected


def test_summaries_run_on_a_frame_change_by_default(cfg):
    assert cfg.summarize_on_frame_change is True


def test_the_current_frame_comes_before_the_summary(start):
    sess = start()
    frame_and_commit(sess)
    text = sess.step("Hmm.", out("elaborate")).context.text
    frame_at = text.index("Current frame (up to date):")
    summary_at = text.index("Summary (may be older; where it differs from the current frame, the current frame is right):")
    assert frame_at < summary_at


def _old_schema() -> str:
    old = SCHEMA.replace("CHECK (reason IN ('every_n_turns', 'stage_change', 'frame_change'))",
                         "CHECK (reason IN ('every_n_turns', 'stage_change'))")
    assert old != SCHEMA
    reviewed = next(line for line in old.splitlines() if line.strip().startswith("lesson_reviewed"))
    return old.replace(reviewed + "\n", "")  # and no sessions.lesson_reviewed (U2)


def test_an_old_database_takes_the_new_summary_reason(tmp_path):
    path = tmp_path / "tutor.db"
    conn = connect(path)
    conn.executescript(_old_schema())
    cols = ("session_id, version, turn, stage_id, reason, text, cited_record_ids, new_record_ids, llm_call_id, "
            "created_time")
    insert = f"INSERT INTO summaries ({cols}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
    row = ("S1", 1, 4, "s1", "every_n_turns", "Old summary.", "[]", "[]", 7, "2026-12-17T00:00:00Z")
    new = ("S1", 2, 5, "s1", "frame_change", "New.", "[]", "[]", 8, "2026-12-18T00:00:00Z")
    with conn:
        conn.execute("INSERT INTO sessions VALUES ('S1', 'L1', 'mock', 1, 'case', 'coach', '2026-12-17T00:00:00Z')")
        conn.execute(insert, row)
    with pytest.raises(sqlite3.IntegrityError), conn:
        conn.execute(insert, new)
    conn.close()

    store = TutorStore.open(path)
    assert [tuple(r) for r in store.conn.execute(f"SELECT {cols} FROM summaries")] == [row]
    with store.conn:
        store.conn.execute(insert, new)
    with pytest.raises(sqlite3.DatabaseError), store.conn:  # still append-only
        store.conn.execute("DELETE FROM summaries")
    tables = {r[0] for r in store.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "summaries_before_u1" not in tables
    store.conn.close()
    store = TutorStore.open(path)  # opening again changes nothing
    assert len(store.summaries("S1")) == 2
    store.conn.close()
