"""P3: the frame-classifier replay (tutor/classifier_replay.py, scripts/classifier_replay.py), offline.

A scripted session runs through the LLM classifier path into a file DB, so the replay reads real
llm_calls, learner_state_log and tp_outcomes rows.
"""

from __future__ import annotations

import importlib.util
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
from tests.tutor_fixture import LESSON_FILE, build_capture_db, ch, commit, out, request
from tutor.classifier import AGENT
from tutor.classifier_replay import (
    agreement,
    change_counts,
    compare,
    fact_agreement,
    kappa,
    level_at,
    logged_outcomes,
    logged_turns,
    replay_turns,
    replayed,
    session_outcomes,
)
from tutor.config import load_tutor_config
from tutor.embed_cache import CachedEmbedder
from tutor.lesson import load_lesson
from tutor.schema import Phase, TPOutcome
from tutor.session import TutorSession
from tutor.store import TutorStore

REPO = LESSON_FILE.parents[2]


def script() -> list[tuple[str, object]]:
    """Frame, commit, unproductive turns and a request for help (the hint level rises), a turn that
    matches frame_after without accounting for the trigger (not a reframe), then a reframe."""
    return [
        ("Maybe the coupling is misaligned.", out("frame", ch("new_hypothesis", "The coupling is misaligned."))),
        ("I commit to that.", out("frame", commit())),
        ("Hmm.", out("elaborate")),
        ("Not sure.", out("elaborate")),
        ("Can you help?", out("ask_help")),
        ("Maybe it is the flow.", out("elaborate", match="frame_after", accounts="no")),
        ("Hmm.", out("elaborate")),
        ("It depends on how much water goes through. I commit.",
         out("reframe", ch("new_hypothesis", "It depends on the flow."), commit("The flow."),
             accounts="yes", match="frame_after", survival="reframe")),
    ]


@pytest.fixture(scope="module")
def run_db(tmp_path_factory):
    """A tutor.db with one session on stage s1, classified through the LLM path. Returns the DB path
    and the (phase, hint level) the session had before each turn."""
    tmp = tmp_path_factory.mktemp("p3")
    reader = CaptureReader(build_capture_db(tmp / "capture.db"))
    store = TutorStore.open(tmp / "tutor.db")
    cfg = load_tutor_config()
    fake = Fake()
    llm = LLMClient(load_models_config(), CallLogger(store.conn), fake, retries=cfg.validation_retries)
    sess, _ = TutorSession.start(store, load_lesson(LESSON_FILE), reader, cfg, "L1", llm=llm,
                                 leak_embedder=CachedEmbedder(HashingEmbedder(), store.conn), end_stage=0)
    levels = []
    for message, output in script():
        fake.add(AGENT, output)
        levels.append((sess.state.phase, sess.state.hint_level["s1"]))
        sess.step(message)
    assert sess.state.tp_outcomes["s1"] in (TPOutcome.reached_unprompted, TPOutcome.reached_with_help)
    store.conn.close()
    reader.close()
    return tmp / "tutor.db", levels


def cheap_client(db_path, backend):
    models = load_models_config()
    models = models.model_copy(update={"agents": {**models.agents, AGENT: "cheap"}})
    return LLMClient(models, CallLogger(connect(db_path)), backend, retries=1)


# ---------------------------------------------------------------------------
# reading the run
# ---------------------------------------------------------------------------


def test_logged_turns_read_phase_hint_level_and_output(run_db):
    db, levels = run_db
    turns = logged_turns(db)
    assert [t.turn for t in turns] == list(range(1, len(script()) + 1))
    assert [(t.phase, t.hint_level) for t in turns] == levels
    assert levels[0] == (Phase.frame, 0) and max(level for _, level in levels) > 0
    assert [t.output for t in turns] == [o for _, o in script()]
    assert all(t.attempts == 1 and t.messages[-1]["role"] == "user" for t in turns)


def test_the_runs_own_labels_rebuild_its_stored_outcome(run_db):
    """The replay's rule is the session's rule: the stored outcome, reframe turn and level come back."""
    db, levels = run_db
    [s] = session_outcomes(compare(logged_turns(db), {}))
    stored = logged_outcomes(db)[("S1", "s1")]
    assert (s.a_outcome.value, *s.a_reframe) == stored
    assert s.a_reframe == (8, levels[7][1])   # turn 6 matched frame_after but did not account for the trigger


def test_level_at_uses_the_last_change_before_the_turn():
    changes = [(0, {"s1": 0}), (3, {"s1": 1}), (5, {"s1": 3})]
    assert [level_at(changes, t, "s1") for t in (1, 3, 4, 5, 6)] == [0, 0, 1, 1, 3]
    assert level_at(changes, 6, "s2") == 0


# ---------------------------------------------------------------------------
# replay
# ---------------------------------------------------------------------------


def test_replay_sends_the_logged_messages_to_the_other_tier_once_per_run(run_db, tmp_path):
    db, _ = run_db
    turns = logged_turns(db)
    backend = FakeBackend({AGENT: [o for _, o in script()] * 2})
    llm = cheap_client(tmp_path / "replay.db", backend)
    assert replay_turns(turns, llm, run=1, limit=3) == 3
    assert replay_turns(turns, llm, run=1) == len(turns) - 3      # picks up where it stopped
    assert replay_turns(turns, llm, run=1) == 0
    assert replay_turns(turns, llm, run=2, limit=2) == 2
    sent = backend.calls_for(AGENT)
    assert [c["messages"] for c in sent[:len(turns)]] == [t.messages for t in turns]
    assert {c["model"] for c in sent} == {load_models_config().tiers["cheap"].model}
    ctx = json.loads(llm.call_log.rows(AGENT)[0]["context"])
    assert ctx == {"replay_of": turns[0].call_id, "run": 1, "session_id": "S1", "stage_id": "s1", "turn": 1}
    assert len(replayed(tmp_path / "replay.db", run=1)) == len(turns)
    assert len(replayed(tmp_path / "replay.db", run=2)) == 2


def test_compare_counts_agreement_changes_and_the_replays_outcome(run_db, tmp_path):
    """The replay labels turn 6 a reframe (two turns early) and drops the commitment on turn 8."""
    db, levels = run_db
    turns = logged_turns(db)
    outputs = [o for _, o in script()]
    outputs[5] = out("reframe", match="frame_after", accounts="yes")
    outputs[7] = out("reframe", ch("new_hypothesis", "It depends on the flow."), accounts="yes",
                     match="frame_after", survival="reframe")
    replay_turns(turns, cheap_client(tmp_path / "r.db", FakeBackend({AGENT: outputs})), run=1)
    rows = compare(turns, replayed(tmp_path / "r.db", run=1))
    move = agreement(rows, "move_type")
    assert (move.n, move.same) == (8, 7) and move.pairs[("elaborate", "reframe")] == 1
    assert agreement(rows, "reframe").same == 7
    assert agreement(rows, "frame_match").same == 8
    assert change_counts(rows)["commitment"] == (2, 1, 1)
    [s] = session_outcomes(rows)
    assert s.b_reframe == (6, levels[5][1]) and s.a_reframe == (8, levels[7][1])


def test_policy_facts_compare_what_the_session_would_do(run_db, tmp_path):
    """The replay misses the frame-phase commitment on turn 2 and hears a check request on turn 3."""
    db, levels = run_db
    turns = logged_turns(db)
    outputs = [o for _, o in script()]
    outputs[1] = out("frame")
    outputs[2] = out("request_check", request("flow"))
    replay_turns(turns, cheap_client(tmp_path / "r.db", FakeBackend({AGENT: outputs})), run=1)
    facts = fact_agreement(compare(turns, replayed(tmp_path / "r.db", run=1)))
    frame_or_survival = sum(phase in (Phase.frame, Phase.survival) for phase, _ in levels)
    assert facts["commitment counted"][:2] == (frame_or_survival, frame_or_survival - 1)
    assert facts["commitment counted"][2] == {(True, False): 1}
    assert facts["check requests"][1:] == (len(turns) - 1, {(0, 1): 1})
    investigate = sum(phase == Phase.investigate for phase, _ in levels)
    assert facts["productive"][:2] == (investigate, investigate - 1)   # turn 3 is productive only in the replay
    assert facts["move (as the policy reads it)"][1] == len(turns)      # request_check reads as "other"
    assert facts["survival answered"][0] == sum(phase == Phase.survival for phase, _ in levels)
    assert facts["reflection given"][0] == 0


def test_a_turn_the_replay_fails_on_counts_as_failed_not_as_a_label(run_db, tmp_path):
    db, _ = run_db
    turns = logged_turns(db)
    replay_turns(turns[:1], cheap_client(tmp_path / "r.db", FakeBackend({AGENT: ["not json", "still not"]})))
    [r] = replayed(tmp_path / "r.db").values()
    assert r.output is None and r.attempts == 2 and not r.first_attempt_ok
    rows = compare(turns[:1], replayed(tmp_path / "r.db"))
    assert agreement(rows, "move_type").n == 0
    assert session_outcomes(rows)[0].b_failed_turns == 1


def test_kappa():
    assert kappa([("a", "a"), ("b", "b")]) == 1.0
    assert kappa([("a", "a"), ("a", "b"), ("b", "b"), ("b", "b")]) == pytest.approx(0.5)
    assert kappa([("a", "a"), ("a", "a")]) is None and kappa([]) is None


# ---------------------------------------------------------------------------
# the script
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def script_module():
    spec = importlib.util.spec_from_file_location("classifier_replay", REPO / "scripts" / "classifier_replay.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_compare_writes_the_summary_and_the_csv_files(run_db, tmp_path, script_module):
    db, _ = run_db
    replay_turns(logged_turns(db), cheap_client(tmp_path / "r.db", FakeBackend({AGENT: [o for _, o in script()]})))
    assert script_module.main(["compare", str(db), str(tmp_path / "r.db"), str(tmp_path / "out")]) == 0
    summary = (tmp_path / "out" / "summary.md").read_text()
    assert "Stored outcomes reproduced from the run's own labels: 1/1 (100%)" in summary
    assert "Same outcome: 1/1 (100%)" in summary
    assert len((tmp_path / "out" / "turns.csv").read_text().splitlines()) == len(script()) + 1
    assert len((tmp_path / "out" / "sessions.csv").read_text().splitlines()) == 2


def test_run_refuses_when_the_prompt_changed_since_the_run(tmp_path, script_module, capsys):
    store = TutorStore.open(tmp_path / "tutor.db")
    CallLogger(store.conn).log(
        agent=AGENT, model="m", base_url="u", prompt_file="p", prompt_sha="0" * 64,
        messages=[{"role": "user", "content": "Phase: frame (stage s1)"}], raw_output="{}",
        parsed_output=out("frame").model_dump(mode="json"), status="ok", error="", attempt=1, input_tokens=0,
        cached_tokens=0, output_tokens=0, reasoning_tokens=0, latency_ms=0,
        context={"session_id": "S1", "turn": 1, "stage_id": "s1"})
    store.conn.close()
    assert script_module.main(["run", str(tmp_path / "tutor.db"), str(tmp_path / "r.db")]) == 1
    assert "prompt has changed" in capsys.readouterr().err
    assert not (tmp_path / "r.db").exists()


def test_missing_databases_are_reported(tmp_path, script_module):
    assert script_module.main(["run", str(tmp_path / "none.db"), str(tmp_path / "r.db")]) == 1
    assert script_module.main(["compare", str(tmp_path / "none.db"), str(tmp_path / "r.db"), str(tmp_path)]) == 1
