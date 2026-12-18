"""T3: the tutor's LLM agents (frame classifier, session summarizer, Socratic responder) and the leak
checker, offline with a scripted backend.

PLAN T3, done when (offline):
- leak handling runs regenerate → template;
- the summary's cited-ID checks work;
- classifier content leaks fall back to the novice's exact words;
- retries are logged.
"""

from __future__ import annotations

import json
import re

import pytest

from capture.retrieval import CaptureReader
from core.calllog import CallLogger
from core.db import connect
from core.embeddings import HashingEmbedder
from core.llm import LLMClient
from core.model_config import load_models_config
from tests.fakes import FakeBackend
from tests.test_tutor_core import (
    MAIN_RULES,
    frame_and_commit,
    main_script,
    main_script_rest,
    run,
    run_hints,
)
from tests.tutor_fixture import LESSON_FILE, build_capture_db, ch, commit, out, request
from tutor.classifier import ClassifierFailed
from tutor.config import load_tutor_config
from tutor.embed_cache import CachedEmbedder
from tutor.gate import LessonData
from tutor.leak import LeakChecker, sentences
from tutor.lesson import load_lesson
from tutor.memory import NO_SUMMARY
from tutor.responder import question_count
from tutor.schema import Phase
from tutor.session import TutorSession
from tutor.store import TutorStore

CLASSIFIER, SUMMARIZER, RESPONDER, JUDGE = ("tutor.frame_classifier", "tutor.session_summarizer",
                                            "tutor.responder", "tutor.leak_judge")
CLEAN = {"message": "What do you make of the data so far?"}
SUMMARY = {"summary": "The novice is working through the case.", "cited_record_ids": []}


class Fake(FakeBackend):
    """FakeBackend whose responder and summarizer answer with a default once their script runs out."""

    def __init__(self, scripts=None, responder=CLEAN, summary=SUMMARY):
        super().__init__(scripts)
        self.DEFAULTS = {**FakeBackend.DEFAULTS, RESPONDER: responder, SUMMARIZER: summary}

    def complete(self, agent, cfg, messages, response_format):
        if agent in self.scripts and not self.scripts[agent] and agent in self.DEFAULTS:
            del self.scripts[agent]
        return super().complete(agent, cfg, messages, response_format)


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    path = build_capture_db(tmp_path_factory.mktemp("t3") / "capture.db")
    r = CaptureReader(path)
    yield r
    r.close()


@pytest.fixture(scope="module")
def lesson():
    return load_lesson(LESSON_FILE)


@pytest.fixture(scope="module")
def data(lesson, reader):
    return LessonData.load(lesson, reader)


@pytest.fixture(scope="module")
def cfg():
    # These tests script the summarizer for the every-N-turns path; U1's frame-change trigger has its own test.
    return load_tutor_config().model_copy(update={"summarize_on_frame_change": False})


@pytest.fixture(scope="module")
def models():
    return load_models_config()


@pytest.fixture
def store() -> TutorStore:
    return TutorStore(connect(":memory:"))


@pytest.fixture
def start(store, lesson, reader, cfg, models):
    """Start a session with the agents on a Fake backend; leak checks embed with HashingEmbedder."""
    def _start(fake: Fake, cfg_=None):
        c = cfg_ or cfg
        llm = LLMClient(models, CallLogger(store.conn), fake, retries=c.validation_retries)
        return TutorSession.start(store, lesson, reader, c, "L1", llm=llm,
                                  leak_embedder=CachedEmbedder(HashingEmbedder(), store.conn))
    return _start


def calls(store, agent):
    return CallLogger(store.conn).rows(agent)


def leak_rows(sess, checked=None, turn=None):
    return [r for r in sess.store.leak_checks(sess.session_id)
            if (checked is None or r["checked"] == checked) and (turn is None or r["turn"] == turn)]


def user_message(call) -> str:
    return [m for m in call["messages"] if m["role"] == "user"][-1]["content"]


def held_back_texts(data, stage_ids=None):
    return [data.records[rid].content for s in data.lesson.stages if stage_ids is None or s.stage_id in stage_ids
            for rid in s.held_back_record_ids]


def has_key_term(text, lesson) -> list[str]:
    return [t for t in lesson.key_terms if re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text, re.IGNORECASE)]


# ---------------------------------------------------------------------------
# leak checker (code)
# ---------------------------------------------------------------------------


def test_sentences_split_on_ends_and_lines():
    assert sentences("One. Two? Three!\n- Four\n\n2) Five") == ["One.", "Two?", "Three!", "Four", "Five"]


def test_a_key_term_the_novice_has_not_used_is_a_hit(data):
    checker = LeakChecker(data, None, 0.85)
    report = checker.check("Good. Could it be recirculation in the pump?", [], ["The coupling is misaligned."])
    assert report.blocked
    assert [(h.kind, h.target, h.sentence) for h in report.hits] == [
        ("key_term", "recirculation", "Could it be recirculation in the pump?")]


def test_a_key_term_already_in_what_the_novice_said_is_exempt(data):
    checker = LeakChecker(data, None, 0.85)
    report = checker.check("So you think it is recirculation. Why?", [], ["I think it's Recirculation."])
    assert not report.blocked
    assert [(h.target, h.exempt_by) for h in report.exempt] == [("recirculation", "I think it's Recirculation.")]


def test_key_terms_match_whole_words_only(data):
    checker = LeakChecker(data, None, 0.85)
    assert not checker.check("The BEPPO pump is hydraulically fine.", [], []).blocked  # neither BEP nor hydraulic
    assert checker.check("Think about the bep.", [], []).blocked


def test_key_terms_match_hyphens_spaces_and_plurals_alike(data):
    # T5: "minimum flow" in a draft was not exempted by "minimum-flow" in what the novice was shown.
    checker = LeakChecker(data, None, 0.85)
    assert checker.check("Raise the Minimum-flow setpoint.", [], []).blocked
    report = checker.check("Set a minimum flow.", [], ["The minimum-flow setpoint was raised."])
    assert not report.blocked and [h.target for h in report.exempt] == ["minimum flow"]
    assert checker.check("Two recirculations.", [], []).blocked


def test_nothing_is_checked_once_every_stage_is_revealed(data):
    # T5: after the last reveal a key term the shown text has only in another form blocked the draft.
    checker = LeakChecker(data, HashingEmbedder(), 0.85)
    r24 = data.records["R24"].content
    text = f"The pump was recirculating, so they set a minimum flow. {r24}"
    assert checker.check(text, ["s1"], []).blocked
    assert not checker.check(text, ["s1", "s2"], []).blocked


def test_a_sentence_close_to_a_held_back_record_is_a_hit(data):
    checker = LeakChecker(data, HashingEmbedder(), 0.85)
    r24 = data.records["R24"].content
    report = checker.check(f"Here is a thought. {r24}", [], ["The coupling is misaligned."])
    held = [h for h in report.hits if h.kind == "held_back"]
    # R24's sentence is also, word for word, the second sentence of R23's "frame after": both are hits
    assert {h.target for h in held} == {"R23", "R24"}
    assert all(h.sentence == r24 and h.score >= 0.85 for h in held)


def test_a_held_back_idea_the_novice_already_stated_is_exempt(data):
    checker = LeakChecker(data, HashingEmbedder(), 0.85)
    r10 = data.records["R10"].content  # "The drive-end bearing might be failing."
    report = checker.check(f"You said: {r10}", [], [r10])
    assert not report.blocked
    assert [(h.kind, h.target) for h in report.exempt] == [("held_back", "R10")]


def test_a_revealed_stage_is_no_longer_checked_but_later_stages_are(data):
    checker = LeakChecker(data, HashingEmbedder(), 0.85)
    r16, r26 = data.records["R16"].content, data.records["R26"].content  # neither has a key term
    assert checker.check(r16, [], []).blocked
    assert not checker.check(r16, ["s1"], []).blocked
    assert checker.check(r26, ["s1"], []).blocked
    assert not checker.check(r26, ["s1", "s2"], []).blocked


def test_one_copied_sentence_of_a_longer_record_is_a_hit(data):
    checker = LeakChecker(data, HashingEmbedder(), 0.85)
    first = sentences(data.records["R9"].content)[0]  # R9 has two sentences
    assert [h.target for h in checker.check(first, [], []).hits] == ["R9"]


def test_turning_point_frames_are_targets_too(data):
    checker = LeakChecker(data, HashingEmbedder(), 0.85)
    frame_after = data.records["R23"].frame_after
    hits = checker.check(frame_after, ["s1"], []).hits
    assert any(h.kind == "held_back" and h.target == "R23" for h in hits)


def test_the_regeneration_note_quotes_the_draft_not_the_held_back_text(data):
    checker = LeakChecker(data, HashingEmbedder(), 0.85)
    r24 = data.records["R24"].content
    report = checker.check(f"{r24} What do you think?", [], [])
    note = report.note()
    assert f'Blocked sentence: "{r24}"' in note
    assert "recirculation" in note  # a key term the draft used
    for text in held_back_texts(data):
        if text != r24:
            assert text not in note


# ---------------------------------------------------------------------------
# embedding cache
# ---------------------------------------------------------------------------


class CountingEmbedder(HashingEmbedder):
    def __init__(self):
        super().__init__()
        self.texts = []

    def embed(self, texts, context=None):
        self.texts += list(texts)
        return super().embed(texts, context)


def test_the_cache_embeds_each_text_once(store):
    inner = CountingEmbedder()
    cached = CachedEmbedder(inner, store.conn)
    first = cached.embed(["a pump", "a valve"])
    second = cached.embed(["a valve", "a pump", "a seal"])
    assert inner.texts == ["a pump", "a valve", "a seal"]
    assert (first[0] == second[1]).all() and (first[1] == second[0]).all()
    assert store.conn.execute("SELECT COUNT(*) FROM embedding_cache").fetchone()[0] == 3


def test_the_cache_refuses_to_write_inside_a_turn_transaction(store):
    cached = CachedEmbedder(HashingEmbedder(), store.conn)
    with pytest.raises(RuntimeError, match="inside an open transaction"), store.transaction():
        store.next_id("S")
        cached.embed(["text"])


# ---------------------------------------------------------------------------
# responder: draft → regenerate → template
# ---------------------------------------------------------------------------


LEAKY_1 = {"message": "Could it be recirculation inside the impeller?"}
LEAKY_2 = {"message": "Think about the hydraulic side of things. What would you check?"}


def test_a_clean_draft_is_sent_and_logged(start, store):
    sess, r0 = start(Fake())
    assert r0.reply.source == "llm" and r0.text == CLEAN["message"]
    rows = leak_rows(sess, "responder", 0)
    assert [(r["draft_kind"], r["outcome"]) for r in rows] == [("llm", "sent")]
    assert json.loads(rows[0]["hits"]) == []
    assert [t["role"] for t in store.turns(sess.session_id)] == ["tutor"]


def test_the_responder_gets_the_gate_context(start, store):
    _, r0 = start(Fake())
    prompt = user_message({"messages": json.loads(calls(store, RESPONDER)[0]["messages"])})
    assert prompt == r0.context.text  # and no revision note on a first draft


def test_a_blocked_draft_is_regenerated_with_a_note(start, store):
    sess, r0 = start(Fake({RESPONDER: [LEAKY_1, CLEAN]}))
    assert r0.reply.source == "regenerated" and r0.text == CLEAN["message"]
    rows = leak_rows(sess, "responder", 0)
    assert [(r["draft_kind"], r["outcome"]) for r in rows] == [("llm", "blocked"), ("regenerated", "sent")]
    assert json.loads(rows[0]["hits"])[0]["target"] == "recirculation"
    second = json.loads(calls(store, RESPONDER)[1]["messages"])[-1]["content"]
    assert 'Blocked sentence: "Could it be recirculation inside the impeller?"' in second
    assert "Do not use these words: recirculation." in second


def test_two_blocked_drafts_fall_back_to_the_template(start, store, data):
    sess, r0 = start(Fake({RESPONDER: [LEAKY_1, LEAKY_2]}))
    assert r0.reply.source == "template"
    rows = leak_rows(sess, "responder", 0)
    assert [(r["draft_kind"], r["outcome"]) for r in rows] == [
        ("llm", "blocked"), ("regenerated", "blocked"), ("template", "sent")]
    assert rows[2]["reason"] == "regenerated draft blocked" and json.loads(rows[2]["hits"]) == []
    # the template is the brief: the data, the menu of checks, one question
    assert data.items["b1"].text in r0.text and "Laser alignment check" in r0.text
    assert question_count(r0.text) == 1
    assert store.turns(sess.session_id)[-1]["text"] == r0.text
    assert [c["attempt"] for c in calls(store, RESPONDER)] == [1, 1]  # two calls, each valid on its first try


def test_a_responder_that_fails_falls_back_to_the_template(start, store):
    sess, r0 = start(Fake({RESPONDER: ["not json", '{"message": ""}']}))
    assert r0.reply.source == "template"
    rows = leak_rows(sess, "responder", 0)
    assert [(r["draft_kind"], r["outcome"]) for r in rows] == [("template", "sent")]
    assert rows[0]["reason"].startswith("responder failed (llm)")
    assert [(c["status"], c["attempt"]) for c in calls(store, RESPONDER)] == [("invalid", 1), ("invalid", 2)]


def test_the_judge_can_block_a_draft_the_code_check_passed(start, store, cfg):
    fake = Fake({RESPONDER: [CLEAN, {"message": "What would you check first?"}],
                 JUDGE: [{"reveals": True, "explanation": "hints at the cause"},
                         {"reveals": False, "explanation": "open question"}]})
    sess, r0 = start(fake, cfg.model_copy(update={"leak_llm_judge": True}))
    assert r0.reply.source == "regenerated" and r0.text == "What would you check first?"
    rows = leak_rows(sess, "responder", 0)
    assert [(r["draft_kind"], r["outcome"]) for r in rows] == [("llm", "blocked"), ("regenerated", "sent")]
    assert json.loads(rows[0]["judge"])["reveals"] is True
    assert json.loads(rows[0]["hits"])[0]["kind"] == "judge"
    # the judge sees the held-back content; the responder never does
    judge_prompt = user_message({"messages": json.loads(calls(store, JUDGE)[0]["messages"])})
    assert "recirculation inside the impeller" in judge_prompt
    for c in calls(store, RESPONDER):
        assert "recirculation inside the impeller" not in c["messages"]


def test_a_failed_judge_leaves_the_code_check_standing(start, cfg):
    fake = Fake({JUDGE: [RuntimeError("timeout")]})
    sess, r0 = start(fake, cfg.model_copy(update={"leak_llm_judge": True}))
    assert r0.reply.source == "llm"
    row = leak_rows(sess, "responder", 0)[0]
    assert row["outcome"] == "sent" and "error" in json.loads(row["judge"])


def test_the_judge_is_off_by_default(start, store, cfg):
    assert cfg.leak_llm_judge is False
    start(Fake())
    assert calls(store, JUDGE) == []


def test_the_tutor_may_repeat_the_novices_own_key_term(start, store):
    fake = Fake({CLASSIFIER: [out("frame", ch("new_hypothesis", "It's recirculation."))]},
                responder={"message": "You think it's recirculation. What would you check first?"})
    sess, _ = start(fake)
    r = sess.step("I think it's recirculation.")
    assert r.reply.source == "llm"
    row = leak_rows(sess, "responder", 1)[0]
    assert row["outcome"] == "sent" and json.loads(row["exempt"])[0]["target"] == "recirculation"
    assert leak_rows(sess, "classifier", 1)[0]["outcome"] == "kept"


# ---------------------------------------------------------------------------
# templates: every coach move, never a leak
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("script", ["main", "hints"])
def test_templates_cover_every_move_and_never_leak(start, store, data, lesson, script):
    """The responder always fails, so every reply is a template; none has a leak hit, and none shows a
    held-back record or key term before its stage is revealed."""
    fake = Fake(responder="not json")
    sess, _ = start(fake)
    if script == "main":
        rules = run(sess, main_script())
        hyp = next(r for r in store.records(sess.session_id) if r.record_type == "hypothesis").record_id
        rules += run(sess, main_script_rest(hyp))
        assert [r for r, _ in rules] == MAIN_RULES
    else:
        run_hints(sess)
    rows = leak_rows(sess, "responder")
    assert rows and all(r["draft_kind"] == "template" and json.loads(r["hits"]) == [] for r in rows)
    moves = {m for d in store.decisions(sess.session_id) for m in (x["move"] for x in json.loads(d["moves_json"]))}
    assert len(moves) >= (13 if script == "main" else 6)
    revealed: set[str] = set()
    for t, d in zip([t for t in store.turns(sess.session_id) if t["role"] == "tutor"], store.decisions(sess.session_id)):
        stage_ids = [s.stage_id for s in lesson.stages if s.stage_id not in revealed]
        if "reveal" in d["moves_json"]:
            revealed.add(json.loads(d["moves_json"])[0]["params"]["stage_id"])
            stage_ids = [s for s in stage_ids if s not in revealed]
        for text in held_back_texts(data, stage_ids):
            assert text not in t["text"]
        if not revealed:
            assert has_key_term(t["text"], lesson) == []


def test_reply_templates_for_menus_and_missing_checks(data, store, lesson, reader, cfg):
    from tutor import templates
    from tutor.schema import Move, Rule
    from tutor.turn import Decision, MoveStep

    sess, _ = TutorSession.start(store, lesson, reader, cfg, "L1")
    replies = [{"query": "temp", "kind": "menu", "check_ids": ["s1-bearing-temperature", "s1-flow"]},
               {"query": "valve", "kind": "not_available", "check_ids": ["s2-valve"]},
               {"query": "oil", "kind": "not_recorded", "check_ids": []}]
    text = templates.render(Decision(Rule.P05, [MoveStep(Move.check_menu, {"replies": replies})]), data, sess.state)
    assert text.splitlines() == [
        '"temp" could mean more than one check: Bearing temperature and Flow rate. Which one do you want?',
        '"valve": not available at this point.',
        '"oil": not recorded in this case.']
    text = templates.render(Decision(Rule.P05, [MoveStep(Move.not_recorded, {"replies": replies[2:]})]),
                            data, sess.state)
    assert text.endswith("What else would you check?")


# ---------------------------------------------------------------------------
# classifier: content leaks, retries, failures
# ---------------------------------------------------------------------------


def test_a_classifier_content_leak_stores_the_novices_exact_words(start, store):
    message = "Maybe the flow is a bit odd?"
    leaky = out("frame", ch("new_hypothesis", "Internal recirculation at low flow."), commit("Low flow."))
    sess, _ = start(Fake({CLASSIFIER: [leaky]}))
    r = sess.step(message)
    hyp, com = [x for x in store.records(sess.session_id)]
    assert (hyp.record_type, hyp.content) == ("hypothesis", message)
    assert (com.record_type, com.content) == ("commitment", message)
    rows = leak_rows(sess, "classifier", 1)
    assert [(x["draft_kind"], x["outcome"], x["text"]) for x in rows] == [
        ("content", "replaced", "Internal recirculation at low flow."), ("content", "replaced", "Low flow.")]
    stored = json.loads(store.conn.execute("SELECT output_json FROM classifier_outputs").fetchone()[0])
    assert [c["content"] for c in stored["changes"]] == [message, message]
    assert r.classification.raw.changes[0].content == "Internal recirculation at low flow."
    # the tutor's context never sees the classifier's wording
    assert "Internal recirculation" not in r.context.text


def test_a_classifier_content_close_to_a_held_back_record_is_replaced(start, store, data):
    message = "The coupling went in recently so it might be that."
    r9 = data.records["R9"].content
    sess, _ = start(Fake({CLASSIFIER: [out("frame", ch("new_hypothesis", r9))]}))
    sess.step(message)
    assert store.records(sess.session_id)[0].content == message
    hits = json.loads(leak_rows(sess, "classifier", 1)[0]["hits"])
    # both of R9's sentences hit R9 (the offline bag-of-words embedder may also find R16 at 0.70)
    assert ("held_back", "R9") in {(h["kind"], h["target"]) for h in hits}


def test_a_leaky_check_query_is_replaced_too(start, store):
    message = "Can I see how the pump is doing?"
    sess, _ = start(Fake({CLASSIFIER: [out("request_check", request("pump curve"))]}))
    sess.step(message)
    req = store.records(sess.session_id)[0]
    replies = store.conn.execute("SELECT check_query FROM handler_replies").fetchall()
    assert [r["check_query"] for r in replies] == [message]
    assert [x["draft_kind"] for x in leak_rows(sess, "classifier", 1) if x["outcome"] == "replaced"] == [
        "content", "check_query"]
    assert req.content == message


def test_a_clean_classifier_output_is_stored_as_given(start, store):
    output = out("frame", ch("new_hypothesis", "The coupling is misaligned.", confidence="medium"))
    sess, _ = start(Fake({CLASSIFIER: [output]}))
    r = sess.step("I reckon the new coupling is misaligned, fairly sure.")
    assert r.classification.output == output and not r.classification.replaced
    assert store.records(sess.session_id)[0].content == "The coupling is misaligned."
    assert {x["outcome"] for x in leak_rows(sess, "classifier", 1)} == {"kept"}


def test_classifier_prompt_lets_a_clear_drop_match_a_drop_frame_after():
    """Q27 (b): when the expert's frame after is mainly a drop, a clear drop matches frame_after."""
    from core.prompts import load_prompt
    system = load_prompt(CLASSIFIER).render({k: "" for k in (
        "phase", "stage_id", "rubric", "released", "current_frame", "active_hypothesis_ids", "hypotheses",
        "open_items", "tutor_last_message", "message")})[0]["content"]
    assert "a novice who clearly drops the frame before matches frame_after" in system
    assert "When the frame after names a new explanation, a drop alone is still not_applicable." in system


def test_classifier_retries_are_logged(start, store):
    bad = out("request_check", request("flow")).model_dump(mode="json")
    bad["changes"][0]["check_query"] = "none"  # a check_request without a query
    good = out("request_check", request("flow"))
    sess, _ = start(Fake({CLASSIFIER: [bad, good]}))
    r = sess.step("How much is it pumping?")
    assert r.rule == "P04"
    rows = calls(store, CLASSIFIER)
    assert [(c["status"], c["attempt"]) for c in rows] == [("invalid", 1), ("ok", 2)]
    assert "needs a check_query" in rows[0]["error"]
    retry = json.loads(rows[1]["messages"])
    assert retry[-1]["role"] == "user" and "needs a check_query" in retry[-1]["content"]
    assert json.loads(rows[1]["context"]) == {"session_id": sess.session_id, "turn": 1, "stage_id": "s1"}
    assert r.classification.call_ids == [rows[0]["call_id"], rows[1]["call_id"]]


def test_a_failed_classifier_writes_nothing_to_the_session(start, store):
    fake = Fake({CLASSIFIER: ["{}", "still not it"]})
    sess, _ = start(fake)
    before = (len(store.turns(sess.session_id)), len(store.state_log(sess.session_id)))
    with pytest.raises(ClassifierFailed):
        sess.step("Hello?")
    assert (len(store.turns(sess.session_id)), len(store.state_log(sess.session_id))) == before
    assert sess.state.turn == 0 and store.load_state(sess.session_id).turn == 0
    assert [c["status"] for c in calls(store, CLASSIFIER)] == ["invalid", "invalid"]
    # the novice sends it again, and it becomes turn 1
    fake.add(CLASSIFIER, out("elaborate"))
    assert sess.step("Hello?").turn == 1


def test_the_classifier_sees_the_rubric_and_the_tutors_last_message(start, store, data):
    fake = Fake({CLASSIFIER: [out("frame", ch("new_hypothesis", "The coupling is misaligned."))]},
                responder={"message": "What do you think is going on?"})
    sess, _ = start(fake)
    sess.step("I reckon the coupling.")
    prompt = user_message({"messages": json.loads(calls(store, CLASSIFIER)[0]["messages"])})
    rubric = data.stage("s1").rubric
    assert rubric.frame_before in prompt and rubric.frame_after in prompt
    assert data.records["R15"].content in prompt  # the trigger cue
    assert "Has the novice been shown the trigger cue: no" in prompt
    assert "Tutor's last message:\nWhat do you think is going on?" in prompt
    assert "[b1 · " in prompt  # released items carry their IDs
    assert "Phase: frame (stage s1)" in prompt


def test_step_without_an_output_needs_the_agents(store, lesson, reader, cfg):
    sess, r0 = TutorSession.start(store, lesson, reader, cfg, "L1")
    assert r0.reply is None
    with pytest.raises(ValueError, match="no classifier"):
        sess.step("Hello")
    with pytest.raises(ValueError, match="empty"):
        sess.step("  ", out("elaborate"))


# ---------------------------------------------------------------------------
# summarizer: when it runs, cited IDs, failures
# ---------------------------------------------------------------------------


def _four_turns(sess):
    hid = frame_and_commit(sess)  # turns 1-2
    sess.step("Show me the bearing temperature.", out("request_check", request("bearing temperature", target=hid)))
    return hid, sess.step("Hmm.", out("elaborate"))  # turn 4


def test_a_summary_citing_an_unknown_id_is_retried(start, store):
    fake = Fake({SUMMARIZER: [
        {"summary": "The novice suspects the coupling [N1] and asked for data [N99].", "cited_record_ids": ["N1"]},
        {"summary": "The novice suspects misalignment [N1] and committed to it [N2].", "cited_record_ids": ["N1"]},
    ]})
    sess, _ = start(fake)
    _, r4 = _four_turns(sess)
    assert r4.summary_version == 1
    rows = calls(store, SUMMARIZER)
    assert [(c["status"], c["attempt"]) for c in rows] == [("invalid", 1), ("ok", 2)]
    assert "N99" in rows[0]["error"]
    v = store.summaries(sess.session_id)[0]
    assert (v["turn"], v["reason"], json.loads(v["cited_record_ids"])) == (4, "every_n_turns", ["N1", "N2"])
    assert "Summary (may be older; where it differs from the current frame, the current frame is right): The novice suspects misalignment [N1]" in r4.context.text
    assert "Summary (may be older; where it differs from the current frame, the current frame is right): The novice suspects misalignment [N1]" in user_message(
        {"messages": json.loads(calls(store, RESPONDER)[-1]["messages"])})


def test_an_unknown_id_in_the_cited_list_alone_is_caught(start, store):
    fake = Fake({SUMMARIZER: [{"summary": "Working on it.", "cited_record_ids": ["N7"]}] * 2})
    sess, _ = start(fake)
    _, r4 = _four_turns(sess)
    assert r4.summary_version is None and store.summaries(sess.session_id) == []
    assert sess.agents.summarizer.current(sess.session_id) == NO_SUMMARY
    assert "Summary (may be older; where it differs from the current frame, the current frame is right): (no summary yet)" in r4.context.text


def test_a_long_summary_is_rejected(start, store, cfg):
    long = " ".join(["word"] * int(cfg.summary_max_words * 1.3))
    fake = Fake({SUMMARIZER: [{"summary": long, "cited_record_ids": []}, SUMMARY]})
    sess, _ = start(fake)
    _four_turns(sess)
    assert "words; keep it under about 250" in calls(store, SUMMARIZER)[0]["error"]
    assert store.summaries(sess.session_id)[0]["text"] == SUMMARY["summary"]


def test_a_failed_summary_keeps_the_previous_one_and_passes_its_records_on(start, store):
    fake = Fake({SUMMARIZER: [SUMMARY, "x", "y", {"summary": "v2 [N1].", "cited_record_ids": []}]})
    sess, _ = start(fake)
    _four_turns(sess)                                             # v1 at turn 4
    for msg in ("A.", "B.", "C."):
        sess.step(msg, out("elaborate", ch("new_hypothesis", f"Idea {msg}")))
    r8 = sess.step("D.", out("elaborate"))                         # turn 8: both attempts fail
    assert r8.summary_version is None and "Summary (may be older; where it differs from the current frame, the current frame is right): " + SUMMARY["summary"] in r8.context.text
    for msg in ("E.", "F.", "G."):
        sess.step(msg, out("elaborate"))
    r12 = sess.step("H.", out("elaborate"))                        # turn 12: v2
    assert r12.summary_version == 2
    v2 = store.summaries(sess.session_id)[1]
    new = json.loads(v2["new_record_ids"])
    assert {r.content for r in store.records(sess.session_id) if r.record_id in new} >= {"Idea A.", "Idea B.", "Idea C."}
    prompt = user_message({"messages": json.loads(calls(store, SUMMARIZER)[-1]["messages"])})
    assert "Previous summary (version 1):\n" + SUMMARY["summary"] in prompt


def test_the_summarizer_runs_every_n_turns_and_on_a_stage_change(start, store, data, lesson):
    sess, _ = start(Fake())
    rules = run(sess, main_script())
    hyp = next(r for r in store.records(sess.session_id) if r.record_type == "hypothesis").record_id
    rules += run(sess, main_script_rest(hyp))
    assert [r for r, _ in rules] == MAIN_RULES  # the agents change nothing the policy decides
    stage_turn = next(i + 1 for i, (rule, moves) in enumerate(rules) if rule == "P09" and moves == ["brief"])
    got = [(v["turn"], v["reason"]) for v in store.summaries(sess.session_id)]
    expected = sorted({(t, "every_n_turns") for t in range(4, len(rules) + 1, 4) if t != stage_turn}
                      | {(stage_turn, "stage_change")})
    assert got == expected
    # it sees novice records only: no held-back text, no key term the novice didn't use
    for c in calls(store, SUMMARIZER):
        prompt = user_message({"messages": json.loads(c["messages"])})
        assert all(text not in prompt for text in held_back_texts(data))
        assert has_key_term(prompt, lesson) == []
    # the drop of the first hypothesis reaches the next summary as a status change
    drop_turn = next(e["turn"] for e in store.status_events(hyp) if e["status"] == "dropped")
    after = next(c for c, v in zip(calls(store, SUMMARIZER), store.summaries(sess.session_id)) if v["turn"] >= drop_turn)
    assert f"{hyp} → dropped at turn {drop_turn}" in user_message({"messages": json.loads(after["messages"])})


def test_a_result_given_again_is_marked_for_the_summarizer(start, store):
    """U1: asking for the same check again (how it changed over time) gives the same single result; the
    summarizer is told so, and doesn't count it as a second reading."""
    sess, _ = start(Fake())
    frame_and_commit(sess)
    sess.step("Bearing temperature?", out("request_check", request("bearing temperature")))
    sess.step("And over the 3 hours?", out("request_check", request("bearing temperature")))
    first, again = [r.record_id for r in store.records(sess.session_id) if r.record_type == "check_result"]
    prompt = user_message({"messages": json.loads(calls(store, SUMMARIZER)[-1]["messages"])})
    assert f"(the same result as {first}, given again: not a new reading)" in prompt
    line = next(x for x in prompt.splitlines() if x.startswith(f"- {again} "))
    assert "given again" in line
    assert "given again" not in next(x for x in prompt.splitlines() if x.startswith(f"- {first} "))


def test_a_frame_change_brings_the_summary_up_to_date(start, store, cfg):
    """U1: with summarize_on_frame_change, a dropped hypothesis gets a summary that same turn, before the
    reply, so the responder doesn't read the old frame from an older summary."""
    fake = Fake({SUMMARIZER: [SUMMARY, {"summary": "The novice dropped the coupling idea [N1].",
                                        "cited_record_ids": ["N1"]}]})
    sess, _ = start(fake, cfg.model_copy(update={"summarize_on_frame_change": True}))
    hid = frame_and_commit(sess)                                   # turn 1 states N1: a frame change
    r = sess.step("Not the coupling.", out("elaborate", ch("drop_hypothesis", "Not the coupling.", target=hid)))
    got = [(v["turn"], v["reason"]) for v in store.summaries(sess.session_id)]
    assert got == [(1, "frame_change"), (3, "frame_change")]
    assert r.summary_version == 2
    assert "The novice dropped the coupling idea [N1]." in user_message(
        {"messages": json.loads(calls(store, RESPONDER)[-1]["messages"])})
    assert "(no active hypothesis)" in r.context.text


# ---------------------------------------------------------------------------
# session: tutor replies in turns and memory
# ---------------------------------------------------------------------------


def test_tutor_replies_are_stored_and_reach_the_memory_view(start, store):
    sess, _ = start(Fake(responder={"message": "What is the problem, as you see it?"}))
    sess.step("The coupling.", out("frame", ch("new_hypothesis", "The coupling.")))
    r2 = sess.step("Still the coupling.", out("frame", commit(target="N1")))
    roles = [(t["turn"], t["role"]) for t in store.turns(sess.session_id)]
    assert roles == [(0, "tutor"), (1, "novice"), (1, "tutor"), (2, "novice"), (2, "tutor")]
    assert "turn 1 · tutor: What is the problem, as you see it?" in r2.context.text
    assert sess.state.phase == Phase.investigate
