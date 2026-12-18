"""Q23 (c): the request matcher (tutor.request_matcher) and how the handler uses it.

- only for queries with no exact name or alias match;
- it sees the top `request_matcher_candidates` checks by embedding, from every stage, with names and
  aliases but never a result;
- its picks become a result, a menu, "not available at this point" or "not recorded";
- an ID that is not a candidate is retried, and two failures fall back to the embedding rule;
- `request_matcher: embedding` keeps the T3 handler;
- in a session it gets the novice's message and runs outside the turn's transaction;
- Q43: it also sees the lesson's closing outcomes, with their text; an outcome pick is "not available
  at this point" and an `early_requests` row, and the close then answers the request.
"""

from __future__ import annotations

import json

import pytest

from capture.retrieval import CaptureReader
from core.calllog import CallLogger
from core.db import connect
from core.embeddings import HashingEmbedder
from core.llm import LLMClient
from core.model_config import load_models_config
from tests.fakes import FakeBackend
from tests.test_tutor_agents import Fake
from tests.test_tutor_core import (
    frame_and_commit,
    main_script,
    main_script_rest,
    records,
    run,
)
from tests.tutor_fixture import (
    LESSON_FILE,
    StubEmbedder,
    build_capture_db,
    out,
    request,
)
from tutor.config import load_tutor_config
from tutor.embed_cache import CachedEmbedder
from tutor.handler import RequestHandler
from tutor.lesson import load_lesson
from tutor.request_matcher import AGENT, RequestMatcher
from tutor.schema import ReplyKind
from tutor.session import TutorSession
from tutor.store import TutorStore

VIBRATION = "tell me about the vibration"
SCORES = {VIBRATION: {"s1-spectrum": 0.6, "s2-throttle-test": 0.55, "s1-listen": 0.5, "s1-flow": 0.2}}


@pytest.fixture(scope="module")
def lesson():
    return load_lesson(LESSON_FILE)


@pytest.fixture(scope="module")
def cfg():
    return load_tutor_config()


@pytest.fixture
def conn():
    return connect(":memory:")


OUTCOME = "Vibration stayed under 1.0 mm/s through the 24-hour check."


def handler_with(lesson, cfg, conn, *picks, outcomes=None, **cfg_update):
    fake = FakeBackend({AGENT: list(picks)})
    llm = LLMClient(load_models_config(), CallLogger(conn), fake, retries=cfg.validation_retries)
    c = cfg.model_copy(update=cfg_update)
    return RequestHandler(lesson, c, StubEmbedder(lesson, SCORES), RequestMatcher(llm), outcomes=outcomes), fake


def pick(*ids, reason="test"):
    return {"check_ids": list(ids), "reason": reason}


def user_message(call) -> str:
    return [m for m in call["messages"] if m["role"] == "user"][-1]["content"]


def test_config_defaults_to_the_llm_matcher_on_the_cheap_tier(cfg):
    assert (cfg.request_matcher, cfg.request_matcher_candidates) == ("llm", 3)
    assert load_models_config().agents[AGENT] == "cheap"


def test_the_matcher_sees_the_top_candidates_from_every_stage_without_results(lesson, cfg, conn):
    handler, fake = handler_with(lesson, cfg, conn, pick("s1-spectrum"))
    r = handler.match(VIBRATION, 0, "Hmm. Tell me about the vibration?")
    assert (r.kind, r.check_ids, r.matched_by, r.scores) == (ReplyKind.result, ("s1-spectrum",), "llm", (0.6,))
    [call] = fake.calls_for(AGENT)
    text = user_message(call)
    assert "s1-spectrum: Vibration spectrum" in text and "s2-throttle-test: Throttle test" in text
    assert "s1-listen: Listen to the pump" in text and "s1-flow" not in text  # top 3 only
    assert "Hmm. Tell me about the vibration?" in text and "Request: tell me about the vibration" in text
    for check in (c for s in lesson.stages for c in s.requestable_checks):
        assert check.result_text not in text


def test_an_exact_match_never_calls_the_matcher(lesson, cfg, conn):
    handler, fake = handler_with(lesson, cfg, conn)
    assert handler.match("spectrum", 0).matched_by == "exact"
    assert handler.match("discharge valve", 0).kind == ReplyKind.not_available
    assert fake.calls_for(AGENT) == []


@pytest.mark.parametrize("ids, stage, kind, check_ids", [
    (("s2-throttle-test",), 0, ReplyKind.not_available, ("s2-throttle-test",)),
    (("s2-throttle-test",), 1, ReplyKind.result, ("s2-throttle-test",)),
    (("s1-spectrum", "s1-listen"), 0, ReplyKind.menu, ("s1-spectrum", "s1-listen")),
    (("s2-throttle-test", "s1-listen"), 0, ReplyKind.not_available, ("s2-throttle-test",)),  # first pick
    (("s1-listen", "s2-throttle-test"), 0, ReplyKind.result, ("s1-listen",)),  # one available: no menu
    ((), 0, ReplyKind.not_recorded, ()),
])
def test_the_picks_become_the_reply(lesson, cfg, conn, ids, stage, kind, check_ids):
    handler, _ = handler_with(lesson, cfg, conn, pick(*ids))
    r = handler.match(VIBRATION, stage, VIBRATION)
    assert (r.kind, r.check_ids, r.matched_by) == (kind, check_ids, "llm")
    if kind == ReplyKind.not_recorded:
        assert (r.best_check_id, round(r.best_score, 2)) == ("s1-spectrum", 0.6)  # for unmatched_requests


def test_a_pick_outside_the_candidates_is_retried(lesson, cfg, conn):
    handler, fake = handler_with(lesson, cfg, conn, pick("s1-flow"), pick("s1-listen"))
    r = handler.match(VIBRATION, 0, VIBRATION)
    assert (r.kind, r.check_ids, r.matched_by) == (ReplyKind.result, ("s1-listen",), "llm")
    assert "are not candidates" in user_message(fake.calls_for(AGENT)[1])


def test_two_failures_fall_back_to_the_embedding_rule(lesson, cfg, conn):
    handler, fake = handler_with(lesson, cfg, conn, pick("s1-flow"), pick("s1-spectrum", "s1-spectrum"))
    r = handler.match(VIBRATION, 0, VIBRATION)
    assert len(fake.calls_for(AGENT)) == 2
    assert (r.kind, r.check_ids, r.matched_by) == (ReplyKind.result, ("s1-spectrum",), "embedding")


def test_request_matcher_embedding_keeps_the_threshold_rule(lesson, cfg, conn):
    handler, fake = handler_with(lesson, cfg, conn, request_matcher="embedding")
    assert handler.matcher is None
    r = handler.match(VIBRATION, 0, VIBRATION)
    assert (r.kind, r.check_ids, r.matched_by) == (ReplyKind.result, ("s1-spectrum",), "embedding")
    assert fake.calls_for(AGENT) == []


# ---------------------------------------------------------------------------
# in a session
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    path = build_capture_db(tmp_path_factory.mktemp("q23") / "capture.db")
    r = CaptureReader(path)
    yield r
    r.close()


def test_a_session_passes_the_message_and_logs_the_match(lesson, cfg, reader):
    store = TutorStore(connect(":memory:"))
    fake = Fake({AGENT: [pick(), pick("s1-spectrum")]})
    llm = LLMClient(load_models_config(), CallLogger(store.conn), fake, retries=cfg.validation_retries)
    sess, _ = TutorSession.start(store, lesson, reader, cfg, "L1", llm=llm, embedder=StubEmbedder(lesson, SCORES),
                                 leak_embedder=CachedEmbedder(HashingEmbedder(), store.conn))
    frame_and_commit(sess)
    r = sess.step("And the strainer?", out("request_check", request("check the strainer")))
    assert r.moves == ["not_recorded"]
    [row] = store.unmatched(sess.session_id)
    assert row["check_query"] == "check the strainer"
    r = sess.step("What does the vibration look like?", out("request_check", request(VIBRATION)))
    assert r.moves == ["check_result"]
    replies = store.handler_replies(sess.session_id)
    assert [(h["kind"], h["matched_by"]) for h in replies] == [("not_recorded", "llm"), ("result", "llm")]
    rows = CallLogger(store.conn).rows(AGENT)
    assert [json.loads(c["context"])["turn"] for c in rows] == [3, 4]
    # the top 3 checks, then the closing outcome (Q43)
    assert json.loads(rows[1]["context"])["candidates"] == ["s1-spectrum", "s2-throttle-test", "s1-listen", "R33"]
    assert "What does the vibration look like?" in user_message(fake.calls_for(AGENT)[1])


# ---------------------------------------------------------------------------
# U1: a pick that gives only part of what was asked
# ---------------------------------------------------------------------------

TREND = "does the bearing temperature change over 3 hours"


@pytest.mark.parametrize("ids, stage, partial, kind, expected", [
    (("s1-spectrum",), 0, True, ReplyKind.result, True),
    (("s1-spectrum",), 0, False, ReplyKind.result, False),
    (("s2-throttle-test",), 0, True, ReplyKind.not_available, False),  # only a result is partial
    (("s1-spectrum", "s1-listen"), 0, True, ReplyKind.menu, False),
    ((), 0, True, ReplyKind.not_recorded, False),
])
def test_the_partial_flag_reaches_the_reply(lesson, cfg, conn, ids, stage, partial, kind, expected):
    handler, _ = handler_with(lesson, cfg, conn, pick(*ids) | {"partial": partial})
    r = handler.match(VIBRATION, stage, VIBRATION)
    assert (r.kind, r.partial) == (kind, expected)


def test_a_pick_without_the_flag_is_whole(lesson, cfg, conn):
    handler, _ = handler_with(lesson, cfg, conn, pick("s1-spectrum"))
    assert handler.match(VIBRATION, 0, VIBRATION).partial is False


def test_the_live_schema_asks_for_the_flag(lesson, cfg, conn):
    handler, fake = handler_with(lesson, cfg, conn, pick("s1-spectrum"))
    handler.match(VIBRATION, 0, VIBRATION)
    [call] = fake.calls_for(AGENT)
    assert '"partial"' in json.dumps(call["response_format"])
    assert "The partial rule: set partial to true only when the first ID's name is for one reading" in \
        next(m for m in call["messages"] if m["role"] == "system")["content"]


def test_a_session_says_the_rest_of_a_trend_is_not_recorded(lesson, cfg, reader):
    store = TutorStore(connect(":memory:"))
    fake = Fake({AGENT: [pick("s1-bearing-temperature") | {"partial": True}]})
    llm = LLMClient(load_models_config(), CallLogger(store.conn), fake, retries=cfg.validation_retries)
    sess, _ = TutorSession.start(store, lesson, reader, cfg, "L1", llm=llm,
                                 embedder=StubEmbedder(lesson, {TREND: {"s1-bearing-temperature": 0.7}}),
                                 leak_embedder=CachedEmbedder(HashingEmbedder(), store.conn))
    frame_and_commit(sess)
    r = sess.step(TREND + "?", out("request_check", request(TREND)))
    assert r.moves == ["check_result"]
    [reply] = r.decision.moves[0].params["replies"]
    assert reply["partial"] is True
    assert "Do not suggest the rest stayed the same." in r.context.text


# ---------------------------------------------------------------------------
# Q43: closing outcomes
# ---------------------------------------------------------------------------


def test_the_matcher_sees_the_closing_outcomes_with_their_text(lesson, cfg, conn):
    assert lesson.closing.outcome_ids == ["R33"]
    handler, fake = handler_with(lesson, cfg, conn, pick(), outcomes={"R33": OUTCOME, "R34": "not an outcome"})
    handler.match(VIBRATION, 0, VIBRATION)
    text = user_message(fake.calls_for(AGENT)[0])
    assert f"Outcomes (shown only at the end of the case):\n- R33: {OUTCOME}" in text
    assert "R34" not in text  # only the lesson's closing outcome_ids


def test_without_outcomes_the_matcher_is_told_there_are_none(lesson, cfg, conn):
    handler, fake = handler_with(lesson, cfg, conn, pick())
    handler.match(VIBRATION, 0, VIBRATION)
    assert "Outcomes (shown only at the end of the case):\n(none)" in user_message(fake.calls_for(AGENT)[0])


@pytest.mark.parametrize("ids, stage, kind, check_ids", [
    (("R33",), 0, ReplyKind.not_available, ("R33",)),
    (("R33",), 1, ReplyKind.not_available, ("R33",)),  # in the last stage too: only the close shows it
    (("R33", "s1-listen"), 0, ReplyKind.not_available, ("R33",)),  # first pick
    (("s1-listen", "R33"), 0, ReplyKind.result, ("s1-listen",)),
    (("s1-spectrum", "R33", "s1-listen"), 0, ReplyKind.menu, ("s1-spectrum", "s1-listen")),  # menus are checks only
])
def test_an_outcome_pick_is_not_available(lesson, cfg, conn, ids, stage, kind, check_ids):
    handler, _ = handler_with(lesson, cfg, conn, pick(*ids), outcomes={"R33": OUTCOME})
    r = handler.match(VIBRATION, stage, VIBRATION)
    assert (r.kind, r.check_ids, r.matched_by) == (kind, check_ids, "llm")


def test_an_outcome_is_never_matched_without_the_matcher(lesson, cfg, conn):
    handler, _ = handler_with(lesson, cfg, conn, request_matcher="embedding", outcomes={"R33": OUTCOME})
    assert handler.match(OUTCOME, 1).kind == ReplyKind.not_recorded  # even its own text: no names to match


def test_a_session_answers_an_outcome_request_with_not_available_and_closes_it_at_the_close(lesson, cfg, reader):
    store = TutorStore(connect(":memory:"))
    fake = Fake({AGENT: [pick("R33")]})
    llm = LLMClient(load_models_config(), CallLogger(store.conn), fake, retries=cfg.validation_retries)
    sess, _ = TutorSession.start(store, lesson, reader, cfg, "L1", llm=llm, embedder=StubEmbedder(lesson, SCORES),
                                 leak_embedder=CachedEmbedder(HashingEmbedder(), store.conn))
    script = main_script()
    run(sess, script[:4])  # framed and committed
    r = sess.step("Did the fix hold overnight?",
                  out("request_check", request("whether the fix held overnight", target="N1")))
    assert r.moves == ["not_recorded"]  # the move that carries "not available" replies (Q12)
    assert '"whether the fix held overnight" → Not available at this point.' in r.context.text
    [early] = store.early_requests(sess.session_id)
    assert (early["check_id"], early["available_in_stage"], early["check_query"]) == (
        "R33", "close", "whether the fix held overnight")
    assert store.unmatched(sess.session_id) == []
    record = reader.get_records(["R33"])[0]
    assert f"- R33: {record.content}" in user_message(fake.calls_for(AGENT)[0])
    [item] = [i for i in sess.merge.ledger.open_items() if i.kind.value == "check_request"]
    assert item.related_ids == ["R33"]

    run(sess, script[4:])
    run(sess, main_script_rest(records(sess, "hypothesis")[0].record_id))
    assert sess.state.ended
    assert [i for i in sess.merge.ledger.open_items() if i.kind.value == "check_request"] == []
    closed = store.conn.execute(
        "SELECT e.turn, e.reason FROM ledger_events e JOIN ledger_items i USING (item_id) "
        "WHERE i.item_id = ? AND e.event = 'closed'", (item.item_id,)).fetchone()
    assert closed["reason"] == "result for R33 returned"
    close_turn = next(d["turn"] for d in store.conn.execute(
        "SELECT turn, moves_json FROM policy_decisions WHERE session_id = ?", (sess.session_id,))
        if '"close"' in d["moves_json"])
    assert closed["turn"] == close_turn
