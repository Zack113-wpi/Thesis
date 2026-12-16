"""T4: the tutor CLI (`tutor run`, `tutor state`, `tutor trace`), with scripted stdin.

PLAN T4, done when: `tutor run` works in all three modes on the mock lesson; `tutor state` and
`tutor trace` work; unreviewed lessons are refused without `--allow-unreviewed`; a scripted-stdin
test per mode. Offline: the classifier's outputs are scripted, the responder echoes its moves, and
embeddings are the offline hashing embedder.
"""

from __future__ import annotations

import json
import re

import pytest
from typer.testing import CliRunner

from core.embeddings import HashingEmbedder
from tests.fakes import FakeBackend
from tests.test_tutor_core import main_script, main_script_rest
from tests.test_tutor_modes import (
    ASSESS_RULES,
    MODEL_RULES,
    assessment_script,
    model_script,
)
from tests.tutor_fixture import LESSON_FILE, build_capture_db, out
from tutor import cli
from tutor.runtime import build_tutor
from tutor.store import TutorStore

CLASSIFIER, RESPONDER, SUMMARIZER = "tutor.frame_classifier", "tutor.responder", "tutor.session_summarizer"
COACH_RULES = ["P11", "P06", "P04", "P05", "P02", "P16", "P14", "P03", "P08",
               "P07", "P10", "P09", "P12", "P03", "P07", "P09", "P00"]


def echo_moves(messages) -> dict:
    """The responder's stand-in: names the moves from its context."""
    moves = re.findall(r"^### (\w+)", messages[-1]["content"], re.MULTILINE)
    return {"message": "[" + " ".join(moves) + "]"}


class Backend(FakeBackend):
    """Scripted classifier; the responder echoes its moves; the summarizer always succeeds."""

    def __init__(self, outputs):
        super().__init__({CLASSIFIER: list(outputs)})
        self.DEFAULTS = {**FakeBackend.DEFAULTS, RESPONDER: echo_moves,
                         SUMMARIZER: {"summary": "The novice is working.", "cited_record_ids": []}}


@pytest.fixture(scope="module")
def capture_db(tmp_path_factory):
    return build_capture_db(tmp_path_factory.mktemp("t4cli") / "capture.db")


@pytest.fixture
def tutor_db(tmp_path):
    return tmp_path / "tutor.db"


@pytest.fixture
def runner():
    return CliRunner()


def invoke_run(runner, monkeypatch, tutor_db, capture_db, outputs, stdin, *args):
    backend = Backend(outputs)
    monkeypatch.setattr(cli, "_build", lambda t, c: build_tutor(tutor_db, capture_db, backend=backend,
                                                                embedder=HashingEmbedder()))
    result = runner.invoke(cli.app, ["run", "--lesson", "pump_low_flow_mock", "--learner", "L1", *args],
                           input=stdin)
    return result, backend


def session_rules(tutor_db) -> tuple[str, list[str]]:
    store = TutorStore.open(tutor_db)
    sid = store.conn.execute("SELECT session_id FROM sessions").fetchone()[0]
    return sid, [d["rule_id"] for d in store.decisions(sid)][1:]


def stdin_for(script) -> str:
    return "".join(message + "\n" for message, _ in script)


# ---------------------------------------------------------------------------
# one scripted-stdin session per mode
# ---------------------------------------------------------------------------


def test_run_coach_mode_with_scripted_stdin(runner, monkeypatch, tutor_db, capture_db):
    script = main_script() + main_script_rest("N1")
    result, backend = invoke_run(runner, monkeypatch, tutor_db, capture_db, [o for _, o in script],
                                 stdin_for(script), "--allow-unreviewed")
    assert result.exit_code == 0, result.output
    sid, rules = session_rules(tutor_db)
    assert rules == COACH_RULES
    assert "mode coach" in result.output and "UNREVIEWED lesson" in result.output
    assert "tutor> [brief]" in result.output and "tutor> [reveal]" in result.output
    assert f"Session {sid} ended." in result.output
    assert "you> I commit to misalignment." in result.output  # piped input is echoed into the transcript
    assert "total (estimated, prices unverified)" in result.output
    assert not backend.scripts[CLASSIFIER]  # one classifier call per message


def test_run_assessment_mode_with_scripted_stdin(runner, monkeypatch, tutor_db, capture_db):
    script = assessment_script()
    result, _ = invoke_run(runner, monkeypatch, tutor_db, capture_db, [o for _, o in script], stdin_for(script),
                           "--mode", "assessment", "--allow-unreviewed")
    assert result.exit_code == 0, result.output
    sid, rules = session_rules(tutor_db)
    assert rules == ASSESS_RULES
    assert "mode assessment" in result.output
    assert "tutor> [ack]" in result.output and "tutor> [reveal reveal close]" in result.output
    assert "hint" not in " ".join(re.findall(r"tutor> \[([^\]]*)\]", result.output))
    assert f"Session {sid} ended." in result.output


def test_run_model_mode_with_scripted_stdin(runner, monkeypatch, tutor_db, capture_db):
    script = model_script()
    result, _ = invoke_run(runner, monkeypatch, tutor_db, capture_db, [o for _, o in script], stdin_for(script),
                           "--mode", "model", "--allow-unreviewed")
    assert result.exit_code == 0, result.output
    sid, rules = session_rules(tutor_db)
    assert rules == MODEL_RULES
    assert result.output.count("tutor> [model_step]") == 6
    assert result.output.count("tutor> [check_result model_step]") == 2
    assert "tutor> [close]" in result.output
    assert f"Session {sid} ended." in result.output


# ---------------------------------------------------------------------------
# refusals and failures
# ---------------------------------------------------------------------------


def test_run_refuses_an_unreviewed_lesson(runner, monkeypatch, tutor_db, capture_db):
    built = []
    monkeypatch.setattr(cli, "_build", lambda t, c: built.append(1))
    result = runner.invoke(cli.app, ["run", "--lesson", "pump_low_flow_mock", "--learner", "L1"], input="hi\n")
    assert result.exit_code == 1
    assert "has not been reviewed" in result.output and "--allow-unreviewed" in result.output
    assert not built and not tutor_db.exists()


def test_run_refuses_a_lesson_that_fails_its_checks(runner, monkeypatch, tutor_db, capture_db, tmp_path):
    broken = json.loads(LESSON_FILE.read_text())
    broken["stages"][0]["requestable_checks"][0]["source_record_id"] = "R999"
    path = tmp_path / "pump_low_flow_mock.json"
    path.write_text(json.dumps(broken))
    monkeypatch.setattr(cli, "_build", lambda t, c: build_tutor(tutor_db, capture_db, backend=Backend([]),
                                                                embedder=HashingEmbedder()))
    result = runner.invoke(cli.app, ["run", "--lesson", str(path), "--learner", "L1", "--allow-unreviewed"])
    assert result.exit_code == 1
    assert "fails" in result.output and "structural check" in result.output
    assert TutorStore.open(tutor_db).conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


def test_run_asks_again_when_the_classifier_fails(runner, monkeypatch, tutor_db, capture_db):
    """Two invalid classifier outputs (the call and its retry) → ClassifierFailed: the turn doesn't
    happen, the novice is asked to send the message again, and the next message works."""
    outputs = ["not json", "still not json", out("elaborate")]
    result, _ = invoke_run(runner, monkeypatch, tutor_db, capture_db, outputs, "Hello?\nNot sure.\n/quit\n",
                           "--allow-unreviewed")
    assert result.exit_code == 0, result.output
    assert result.output.count("Please send it again.") == 1
    assert "1 message(s) could not be read." in result.output
    sid, rules = session_rules(tutor_db)
    assert rules == ["P11"]
    store = TutorStore.open(tutor_db)
    assert [t["text"] for t in store.turns(sid) if t["role"] == "novice"] == ["Not sure."]
    assert {r["status"] for r in store.conn.execute(
        "SELECT status FROM llm_calls WHERE agent = ?", (CLASSIFIER,))} == {"invalid", "ok"}


def test_quit_and_end_of_input_leave_the_session_open(runner, monkeypatch, tutor_db, capture_db):
    result, _ = invoke_run(runner, monkeypatch, tutor_db, capture_db, [out("elaborate")], "\nNot sure.\n",
                           "--allow-unreviewed")
    assert result.exit_code == 0, result.output
    sid, rules = session_rules(tutor_db)
    assert rules == ["P11"]  # the blank line is skipped
    assert f"Session {sid} stopped at turn 1 (phase frame, stage s1)." in result.output


# ---------------------------------------------------------------------------
# state and trace
# ---------------------------------------------------------------------------


def test_state_and_trace(runner, monkeypatch, tutor_db, capture_db):
    script = main_script()[:4]
    result, _ = invoke_run(runner, monkeypatch, tutor_db, capture_db, [o for _, o in script],
                           stdin_for(script) + "/quit\n", "--allow-unreviewed")
    assert result.exit_code == 0, result.output
    sid, _ = session_rules(tutor_db)

    state = runner.invoke(cli.app, ["state", "--session", sid, "--tutor-db", str(tutor_db)])
    assert state.exit_code == 0, state.output
    out_ = state.output
    assert f"Session {sid} · learner L1 · lesson pump_low_flow_mock v1" in out_
    assert "Learner state (turn 4)" in out_ and "phase investigate · committed yes" in out_
    assert "Memory view (what the responder gets):" in out_ and "Current frame:" in out_
    assert "The coupling is misaligned." in out_
    assert re.search(r"Ledger \(\d+ items, \d+ open\):", out_)
    assert "checks released: s1: s1-bearing-temperature" in out_

    trace = runner.invoke(cli.app, ["trace", "--session", sid, "--tutor-db", str(tutor_db)])
    assert trace.exit_code == 0, trace.output
    t = trace.output
    for n, rule in enumerate(["P01", "P11", "P06", "P04", "P05"]):
        assert f"── turn {n} ·" in t
        assert f"rule {rule} →" in t
    assert "classifier (llm): move frame" in t
    assert 'handler: "bearing temperature" → result s1-bearing-temperature (exact, 1.00)' in t
    assert "merge state: committed false → true" in t
    assert "decision state: held_request_ids + N2" in t
    assert "check_requests + s1-bearing-temperature" in t and 'phase "frame" → "investigate"' in t
    assert re.search(r"gate context: \d+ chars", t)
    assert "leak check: responder llm: sent" in t
    assert "tutor: [check_result]" in t

    one = runner.invoke(cli.app, ["trace", "--session", sid, "--turn", "3", "--context",
                                  "--tutor-db", str(tutor_db)])
    assert one.exit_code == 0
    assert "── turn 3 ·" in one.output and "── turn 2 ·" not in one.output
    assert "gate context text:" in one.output and "### prompt_commit" in one.output


def test_state_and_trace_refuse_unknown_sessions(runner, tutor_db, tmp_path):
    missing = runner.invoke(cli.app, ["state", "--session", "S1", "--tutor-db", str(tmp_path / "none.db")])
    assert missing.exit_code == 1 and "No tutor database" in missing.output
    TutorStore.open(tutor_db).conn.close()
    for command in ("state", "trace"):
        r = runner.invoke(cli.app, [command, "--session", "S404", "--tutor-db", str(tutor_db)])
        assert r.exit_code == 1 and "No session S404" in r.output
