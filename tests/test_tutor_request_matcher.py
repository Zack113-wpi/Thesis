"""Q23 (c): the request matcher (tutor.request_matcher) and how the handler uses it.

- only for queries with no exact name or alias match;
- it sees the top `request_matcher_candidates` checks by embedding, from every stage, with names and
  aliases but never a result;
- its picks become a result, a menu, "not available at this point" or "not recorded";
- an ID that is not a candidate is retried, and two failures fall back to the embedding rule;
- `request_matcher: embedding` keeps the T3 handler;
- in a session it gets the novice's message and runs outside the turn's transaction.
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
from tests.test_tutor_core import frame_and_commit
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


def handler_with(lesson, cfg, conn, *picks, **cfg_update):
    fake = FakeBackend({AGENT: list(picks)})
    llm = LLMClient(load_models_config(), CallLogger(conn), fake, retries=cfg.validation_retries)
    c = cfg.model_copy(update=cfg_update)
    return RequestHandler(lesson, c, StubEmbedder(lesson, SCORES), RequestMatcher(llm)), fake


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
    assert json.loads(rows[1]["context"])["candidates"] == ["s1-spectrum", "s2-throttle-test", "s1-listen"]
    assert "What does the vibration look like?" in user_message(fake.calls_for(AGENT)[1])
