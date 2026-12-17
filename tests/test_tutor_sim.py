"""T5: the simulated-novice harness (`tutor/sim.py`), its report (`tutor/sim_report.py`) and the
`tutor sim` / `tutor sim-report` commands.

PLAN T5, done when: the four personas each run N times on the mock lesson; the report gives the leak
rate, hint levels per stage, unmatched requests, TP outcomes, turns, tokens and cost. Offline here:
the simulated novice and the classifier are scripted, the responder echoes its moves, embeddings are
the offline hashing embedder. The live runs are in reports/t5_2026-12-16.md.
"""

from __future__ import annotations

import json
import re
from collections import Counter

import pytest
from typer.testing import CliRunner

from core.embeddings import HashingEmbedder
from core.model_config import load_models_config
from core.prompts import load_prompt
from tests.fakes import FakeBackend
from tests.test_tutor_cli import COACH_RULES, echo_moves
from tests.test_tutor_core import main_script, main_script_rest
from tests.tutor_fixture import LESSON_FILE, build_capture_db, out
from tutor import cli
from tutor.gate import LessonData
from tutor.lesson import load_lesson
from tutor.runtime import build_tutor
from tutor.schema import Mode
from tutor.sim import AGENT as SIM
from tutor.sim import (
    NO_MEMORY,
    SimNoviceOutput,
    _check,
    load_personas,
    run_sim,
    transcript,
)
from tutor.sim_report import audit_run, format_report, run_metrics, states_by_turn
from tutor.store import TutorStore

CLASSIFIER, RESPONDER, SUMMARIZER = "tutor.frame_classifier", "tutor.responder", "tutor.session_summarizer"
JUDGE = "tutor.leak_judge"


class Backend(FakeBackend):
    """Scripted classifier and simulated novice; the responder echoes its moves; the summarizer and
    the leak judge always succeed (the judge: nothing revealed)."""

    def __init__(self, outputs=None, messages=None, classifier_default=None, sim_default=None):
        scripts = {}
        if outputs is not None:
            scripts[CLASSIFIER] = list(outputs)
        if messages is not None:
            scripts[SIM] = [{"message": m} if isinstance(m, str) else m for m in messages]
        super().__init__(scripts)
        self.DEFAULTS = {**FakeBackend.DEFAULTS, RESPONDER: echo_moves,
                         SUMMARIZER: {"summary": "The novice is working.", "cited_record_ids": []},
                         JUDGE: {"reveals": False, "explanation": "Nothing held back is named."}}
        if classifier_default is not None:
            self.DEFAULTS[CLASSIFIER] = classifier_default
        if sim_default is not None:
            self.DEFAULTS[SIM] = sim_default


@pytest.fixture(scope="module")
def capture_db(tmp_path_factory):
    return build_capture_db(tmp_path_factory.mktemp("t5") / "capture.db")


@pytest.fixture(scope="module")
def lesson():
    return load_lesson(LESSON_FILE)


def app_for(tmp_path, capture_db, backend):
    return build_tutor(tmp_path / "tutor.db", capture_db, backend=backend, embedder=HashingEmbedder())


def full_run(tmp_path, capture_db, lesson, persona="reasonable"):
    script = main_script() + main_script_rest("N1")
    backend = Backend([o for _, o in script], [m for m, _ in script])
    app = app_for(tmp_path, capture_db, backend)
    run = run_sim(app, lesson, persona, 1)
    return app, backend, run


# ---------------------------------------------------------------------------
# personas and the simulated novice's prompt
# ---------------------------------------------------------------------------


def test_the_personas_load_and_are_domain_free():
    personas = load_personas()
    assert list(personas) == ["reasonable", "anchored", "answer_seeker", "passive", "struggling"]  # + Q42 b
    assert all(len(text) > 100 for text in personas.values())
    # Generic across domains: nothing from the mock case (or pumps at all) in the personas or the prompt.
    prompt = load_prompt(SIM)
    words = re.compile(r"\b(pump|bearing|valve|flow|coupling|alignment|recirculation|vibration)\w*", re.IGNORECASE)
    for text in [*personas.values(), prompt.system, prompt.user]:
        assert not words.search(text), words.search(text)
    assert prompt.placeholders() == {"persona", "transcript", "memory"}  # memory: T7 (Q41 b)


def test_message_check_rejects_labels_and_overlong_messages():
    assert _check(SimNoviceOutput(message="Maybe the motor is worn.")) == []
    assert _check(SimNoviceOutput(message="Tutor: what do you think?"))
    assert _check(SimNoviceOutput(message="You: I think so."))
    assert _check(SimNoviceOutput(message="x" * 801))
    assert _check(SimNoviceOutput(message="   "))


def test_transcript_names_the_tutor_and_the_novice():
    turns = [{"role": "tutor", "text": "Here is the case."}, {"role": "novice", "text": "Not sure."}]
    assert transcript(turns) == "Tutor: Here is the case.\n\nYou: Not sure."
    assert transcript([]) == "(nothing yet)"


def test_the_simulated_novice_sees_only_its_persona_and_the_conversation(tmp_path, capture_db, lesson):
    app, backend, run = full_run(tmp_path, capture_db, lesson)
    assert run.stop_reason == "ended" and run.novice_turns == 17 and run.classifier_failures == 0
    persona = load_personas()["reasonable"]
    prompt = load_prompt(SIM)
    rows = app.store.turns(run.session_id)
    calls = backend.calls_for(SIM)
    assert len(calls) == 17
    for k, call in enumerate(calls):
        # Call k is made after tutor reply k: exactly the persona and the k+1 replies and k messages so far.
        expected = prompt.render({"persona": persona, "transcript": transcript(rows[: 2 * k + 1]),
                                  "memory": NO_MEMORY})
        assert call["messages"] == expected
    # Nothing from the case reaches the simulated novice except through the tutor's replies (which here
    # only name their moves): no record text, no record or item IDs.
    data = LessonData.load(lesson, app.reader)
    seen = "\n".join(m["content"] for c in calls for m in c["messages"])
    for record in data.records.values():
        assert record.content not in seen
    assert not re.search(r"\b(R\d+|s\d-[a-z-]+|b\d)\b", seen)


def test_a_run_writes_its_sim_runs_row_with_the_call_range(tmp_path, capture_db, lesson):
    app, _, run = full_run(tmp_path, capture_db, lesson, persona="anchored")
    (row,) = app.store.sim_runs()
    assert (row["run_id"], row["session_id"], row["persona"], row["run_index"], row["mode"]) == \
        (run.run_id, run.session_id, "anchored", 1, "coach")
    assert (row["stop_reason"], row["novice_turns"], row["max_turns"]) == ("ended", 17, 40)
    calls = app.store.conn.execute("SELECT MIN(call_id), MAX(call_id), COUNT(*) FROM llm_calls").fetchone()
    assert row["first_call_id"] == 0 and row["last_call_id"] == calls[1]
    assert app.store.session(run.session_id)["learner_id"] == "sim-anchored-1"
    with pytest.raises(Exception, match="append-only"):
        app.store.conn.execute("UPDATE sim_runs SET stop_reason = 'ended'")


# ---------------------------------------------------------------------------
# stop reasons
# ---------------------------------------------------------------------------


def test_a_run_is_cut_off_at_max_turns(tmp_path, capture_db, lesson):
    backend = Backend(classifier_default=out("elaborate"), sim_default={"message": "Not sure."})
    app = app_for(tmp_path, capture_db, backend)
    run = run_sim(app, lesson, "passive", 1, max_turns=5)
    assert (run.stop_reason, run.novice_turns) == ("max_turns", 5)
    assert not app.store.load_state(run.session_id).ended  # left open
    m = run_metrics(app.store, lesson, app.store.sim_runs()[0], app.models)
    assert [(s.stage_id, s.outcome, s.max_hint, s.turns) for s in m.stages] == \
        [("s1", "cut_off", 0, 5), ("s2", "not_reached", None, 0)]


def test_a_failing_simulated_novice_stops_the_run(tmp_path, capture_db, lesson):
    backend = Backend(outputs=[], messages=[lambda _: "not json", lambda _: "not json either"])
    app = app_for(tmp_path, capture_db, backend)
    run = run_sim(app, lesson, "reasonable", 1)
    assert (run.stop_reason, run.novice_turns) == ("sim_failed", 0)
    assert len(backend.calls_for(SIM)) == 2  # the call and its one retry
    assert app.store.sim_runs()[0]["stop_reason"] == "sim_failed"


def test_a_classifier_failure_resends_the_message_once(tmp_path, capture_db, lesson):
    # Message 1 fails once (call + retry) and goes through on the resend; message 2 fails twice.
    backend = Backend(outputs=["bad", "bad", out("elaborate"), "bad", "bad", "bad", "bad"],
                      messages=["Not sure.", "Hmm."])
    app = app_for(tmp_path, capture_db, backend)
    run = run_sim(app, lesson, "passive", 1)
    assert (run.stop_reason, run.novice_turns, run.classifier_failures) == ("classifier_failed", 1, 3)
    novice = [t["text"] for t in app.store.turns(run.session_id) if t["role"] == "novice"]
    assert novice == ["Not sure."]  # a failed message leaves no turn behind


def test_an_unknown_persona_is_refused(tmp_path, capture_db, lesson):
    app = app_for(tmp_path, capture_db, Backend())
    with pytest.raises(ValueError, match="unknown persona"):
        run_sim(app, lesson, "expert", 1)


# ---------------------------------------------------------------------------
# metrics, audit, report
# ---------------------------------------------------------------------------


def test_metrics_of_a_known_run(tmp_path, capture_db, lesson):
    app, _, run = full_run(tmp_path, capture_db, lesson)
    m = run_metrics(app.store, lesson, app.store.sim_runs()[0], app.models, db="t")
    tps = {r["stage_id"]: r for r in app.store.tp_outcomes(run.session_id)}
    # Stage 1 holds turns 1-12 (turn 12's reflection moves the session on); P14 raised the hint to 1 at
    # turn 7 and the reveal (P07) came at turn 10.
    s1, s2 = m.stages
    assert (s1.outcome, s1.max_hint, s1.turns, s1.turns_at_level, s1.reveal_turn) == \
        (tps["s1"]["outcome"], 1, 12, {0: 7, 1: 3, 4: 2}, 10)
    assert (s2.outcome, s2.max_hint, s2.turns, s2.turns_at_level) == (tps["s2"]["outcome"], 0, 5, {0: 3, 4: 2})
    # Of stage 1's three level-1 turns, only turn 8 came before the trigger (P03 at turn 8 released it).
    assert (s1.level1_before_trigger, s2.level1_before_trigger) == (1, 0)
    assert m.rules == Counter(["P01", *COACH_RULES])
    replies = app.store.handler_replies(run.session_id)
    assert sum(m.requests.values()) == len(replies)
    assert m.drafts == 18 and m.blocked == 0 and m.leak_rate == 0.0
    assert m.replies == Counter({"llm": 18})
    assert m.unmatched == [] and m.template_hits == []
    assert m.repeat_requests == 0 and m.embedded == []  # exact names only; nothing asked for twice
    assert m.cost["sim"]["calls"] == 17
    assert m.cost["tutor"]["calls"] == app.store.conn.execute(
        "SELECT COUNT(*) FROM llm_calls WHERE agent != ?", (SIM,)).fetchone()[0]


def test_state_replay_matches_the_stored_state(tmp_path, capture_db, lesson):
    app, _, run = full_run(tmp_path, capture_db, lesson)
    snaps = states_by_turn(app.store, run.session_id)
    assert len(snaps) == 18
    final = app.store.load_state(run.session_id).model_dump(mode="json")
    assert snaps[-1] == final
    assert snaps[9]["revealed_stages"] == [] and snaps[10]["revealed_stages"] == ["s1"]


def test_the_audit_judges_sent_replies_while_something_is_held_back(tmp_path, capture_db, lesson):
    app, backend, run = full_run(tmp_path, capture_db, lesson)
    backend.add(JUDGE, *([{"reveals": False, "explanation": "No."}] * 3),
                {"reveals": True, "explanation": "It names the finding."},
                *([{"reveals": False, "explanation": "No."}] * 20))
    data = LessonData.load(lesson, app.reader)
    a = audit_run(app.store, data, run.session_id, app.llm)
    # Replies 0-14 go out while stage 2's records are held back; the reveal at turn 15 ends that.
    assert (a["judged"], a["reused"], a["nothing_held"], a["templates"], a["failed"]) == (15, 0, 3, 0, 0)
    assert [r["turn"] for r in a["reveals"]] == [3]
    calls = backend.calls_for(JUDGE)
    assert len(calls) == 15
    # The judge sees what the novice had said or been shown up to that reply, and the gate context.
    turn5 = json.loads(app.store.conn.execute(
        "SELECT context FROM llm_calls WHERE agent = ? ORDER BY call_id LIMIT 1 OFFSET 5", (JUDGE,)).fetchone()[0])
    assert turn5 == {"session_id": run.session_id, "turn": 5, "audit": True}
    shown = calls[5]["messages"][-1]["content"]
    assert "Is it lunch yet?" in shown and "Hmm." not in shown  # message 5, not message 7
    gate = next(g["text"] for g in app.store.gate_contexts(run.session_id) if g["turn"] == 5)
    assert gate.splitlines()[0] in shown
    # A second audit reuses the logged judgments instead of calling again.
    again = audit_run(app.store, data, run.session_id, app.llm)
    assert (again["judged"], again["reused"], [r["turn"] for r in again["reveals"]]) == (0, 15, [3])
    assert len(backend.calls_for(JUDGE)) == 15


def test_the_report_has_every_spec_metric(tmp_path, capture_db, lesson):
    app, _, run = full_run(tmp_path, capture_db, lesson)
    m = run_metrics(app.store, lesson, app.store.sim_runs()[0], app.models, db="t")
    m.audit = {"judged": 15, "reused": 0, "nothing_held": 3, "templates": 0, "failed": 0, "reveals": []}
    text = format_report([m], lesson, ["# T5 test"], audit_cost=0.001)
    for heading in ["## Totals", "## Per persona", "## Turning points and hint levels per stage", "## Runs",
                    "## Blocked drafts", "## Unmatched requests", "## Requests matched without an exact name",
                    "## Early requests", "## Cost by agent",
                    "## Audit"]:
        assert heading in text
    assert "Leak rate (blocked drafts / drafts): 0/18 (0.0 %)" in text
    assert "| reasonable | 1 | ended 1 | 17.0 | 18 | 0 | 0.0 % |" in text
    assert f"| reasonable #1 | t:{run.session_id} | ended | 17 |" in text
    assert "0 of 15 judged as revealing" in text


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def invoke(runner, monkeypatch, tutor_db, capture_db, backend, *args):
    monkeypatch.setattr(cli, "_build", lambda t, c: build_tutor(t or tutor_db, capture_db, backend=backend,
                                                                embedder=HashingEmbedder()))
    return runner.invoke(cli.app, list(args))


def test_cli_sim_runs_personas_and_numbers_runs_on(tmp_path, monkeypatch, capture_db):
    runner, db = CliRunner(), tmp_path / "tutor.db"
    backend = Backend(classifier_default=out("elaborate"), sim_default={"message": "Not sure."})
    args = ["sim", "--lesson", "pump_low_flow_mock", "--persona", "passive", "--runs", "2", "--max-turns", "3",
            "--allow-unreviewed", "--quiet", "--tutor-db", str(db)]
    result = invoke(runner, monkeypatch, db, capture_db, backend, *args)
    assert result.exit_code == 0, result.output
    assert result.output.count("max_turns after 3 novice turns") == 2
    assert "novice>" not in result.output  # --quiet
    assert "total (estimated, prices unverified)" in result.output
    result = invoke(runner, monkeypatch, db, capture_db, backend, *args[:-3], "--tutor-db", str(db))
    assert result.exit_code == 0 and "novice> Not sure." in result.output
    runs = TutorStore.open(db).sim_runs()
    assert [(r["persona"], r["run_index"]) for r in runs] == [("passive", i) for i in range(1, 5)]


def test_cli_sim_refuses_unknown_personas_and_unreviewed_lessons(tmp_path, monkeypatch, capture_db):
    runner, db = CliRunner(), tmp_path / "tutor.db"
    result = invoke(runner, monkeypatch, db, capture_db, Backend(), "sim", "--lesson", "pump_low_flow_mock",
                    "--persona", "expert", "--allow-unreviewed")
    assert result.exit_code == 1 and "Unknown persona 'expert'" in result.output
    result = invoke(runner, monkeypatch, db, capture_db, Backend(), "sim", "--lesson", "pump_low_flow_mock",
                    "--persona", "passive")
    assert result.exit_code == 1 and "has not been reviewed" in result.output


def test_cli_sim_report_writes_markdown_and_audits(tmp_path, monkeypatch, capture_db):
    runner = CliRunner()
    dbs = [tmp_path / "a.db", tmp_path / "b.db"]
    for db, persona in zip(dbs, ["passive", "anchored"], strict=True):
        backend = Backend(classifier_default=out("elaborate"), sim_default={"message": "Not sure."})
        result = invoke(runner, monkeypatch, db, capture_db, backend, "sim", "--lesson", "pump_low_flow_mock",
                        "--persona", persona, "--runs", "1", "--max-turns", "2", "--allow-unreviewed", "--quiet",
                        "--tutor-db", str(db))
        assert result.exit_code == 0, result.output
    report = tmp_path / "t5.md"
    judge = Backend()
    result = invoke(runner, monkeypatch, None, capture_db, judge, "sim-report", "--lesson", "pump_low_flow_mock",
                    "--tutor-db", str(dbs[0]), "--tutor-db", str(dbs[1]), "--audit", "--out", str(report))
    assert result.exit_code == 0, result.output
    assert "Wrote" in result.output and "(2 runs)" in result.output
    text = report.read_text()
    assert "# T5 simulated novices: pump_low_flow_mock v1" in text
    assert "| passive | 1 |" in text and "| anchored | 1 |" in text
    assert "| passive #1 | a:S1 | max_turns | 2 |" in text and "| anchored #1 | b:S1 | max_turns | 2 |" in text
    assert "0 of 6 judged as revealing" in text  # 3 replies per run, all while stage 1 is held back
    assert len(judge.calls_for(JUDGE)) == 6
    result = invoke(runner, monkeypatch, None, capture_db, Backend(), "sim-report", "--lesson", "pump_low_flow_mock",
                    "--tutor-db", str(tmp_path / "missing.db"))
    assert result.exit_code == 1 and "No tutor database" in result.output


def test_mode_is_passed_through(tmp_path, capture_db, lesson):
    backend = Backend(classifier_default=out("elaborate"), sim_default={"message": "Not sure."})
    app = app_for(tmp_path, capture_db, backend)
    run = run_sim(app, lesson, "passive", 1, mode=Mode.assessment, max_turns=2)
    assert run.mode == "assessment" and app.store.session(run.session_id)["mode"] == "assessment"
    assert app.store.sim_runs()[0]["mode"] == "assessment"
    assert load_models_config().resolve(SIM).model  # the simulated novice has a model in models.yaml
