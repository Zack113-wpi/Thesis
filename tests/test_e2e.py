"""T8: the end-to-end script (e2e), offline.

The whole script runs on the C6 scenario with fake LLM backends and the hashing embedder:
- capture: the real C6 harness on a small scenario (tests/test_capture_harness.py's), and, for the
  rest of the script, a stand-in harness that restores C6 run 3's captured case (its export), so the
  compile and the sessions see exactly what capture gave at C6;
- compile: the scripted drafts of tests/test_compiler.py;
- sessions: the scripted classifier and simulated novice of tests/test_tutor_sim.py.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from capture.config import load_capture_config
from capture.harness import (
    HarnessRun,
    RoundSnapshot,
    _gap_counts,
    _last_call_id,
    load_scenario,
    measure_recovery,
)
from capture.runtime import build_capture
from core.config import REPO_ROOT
from core.embeddings import HashingEmbedder
from e2e import cli as e2e_cli
from e2e import pipeline
from e2e.pipeline import (
    CAPTURE_EXPORT,
    CAPTURE_REPORT,
    COMPILE_REPORT,
    E2EError,
    Factories,
    Run,
)
from e2e.report import combined_report, demote, follow_up_rows, sections
from tests.capture_helpers import PUMP_CASE
from tests.case_fixture import PUMP_RUN3, load_export
from tests.fakes import FakeBackend
from tests.test_capture_harness import (
    CFG,
    EXTRACTOR,
    QUESTIONS,
    QW,
    SUMMARIZER,
    TPD,
    answer_records,
    extraction,
    summary,
    write_scenario,
)
from tests.test_compiler import FAKE_TERMS, fake_stage, fake_texts
from tests.test_tutor_sim import Backend
from tests.tutor_fixture import out
from tutor import cli as tutor_cli
from tutor.compiler import STAGE_AGENT, TERMS_AGENT, TEXTS_AGENT
from tutor.lesson import load_lesson, save_lesson
from tutor.runtime import build_tutor
from tutor.store import TutorStore

SCENARIO = REPO_ROOT / "data/cases/pump_low_flow"
PERSONAS = "passive,reasonable"


def c6_harness(app, scenario, cfg, embedder, rounds=None, db_path=":memory:", log=print):
    """Stands in for run_harness: restores C6 run 3's captured case, then measures it as the harness does."""
    load_export(app.store, PUMP_RUN3, HashingEmbedder())
    run = HarnessRun(scenario, db_path, "I1", 0)
    for n in range(2):
        run.rounds.append(RoundSnapshot(n, measure_recovery(app, scenario, embedder, cfg, "I1"),
                                        _gap_counts(app, scenario.case_id), _last_call_id(app)))
    return run


def tutor_backend() -> FakeBackend:
    """Compile drafts for C6's one stage, then sessions where the novice elaborates until cut off."""
    backend = Backend(classifier_default=out("elaborate"), sim_default={"message": "Not sure yet."})
    backend.add(TEXTS_AGENT, fake_texts(interpretive={"R58"}))
    backend.add(TERMS_AGENT, {"key_terms": FAKE_TERMS})
    backend.add(STAGE_AGENT, fake_stage(new_explanation=False))
    return backend


def fake_factories(backend: FakeBackend | None = None, capture_backend: FakeBackend | None = None) -> Factories:
    backend = backend or tutor_backend()
    return Factories(
        capture=lambda db: build_capture(db, backend=capture_backend or FakeBackend(), embedder=HashingEmbedder()),
        harness_embedder=lambda app: HashingEmbedder(),
        tutor=lambda tdb, cdb: build_tutor(tdb, cdb, backend=backend, embedder=HashingEmbedder()))


@pytest.fixture
def e2e(monkeypatch):
    """The e2e CLI with fake agents and the C6 stand-in harness; returns an invoke(*args) function."""
    backend = tutor_backend()
    monkeypatch.setattr(pipeline, "run_harness", c6_harness)
    monkeypatch.setattr(e2e_cli, "factories", lambda: fake_factories(backend))
    runner = CliRunner()
    return lambda *args: runner.invoke(e2e_cli.app, [str(a) for a in args])


def start_args(folder: Path, report: Path, *more) -> list:
    return ["run", SCENARIO, "--folder", folder, "--report", report, "--rounds", 1, "--personas", PERSONAS,
            "--sessions", 1, "--max-turns", 3, "--quiet", *more]


def approve(run_folder: Path):
    lesson = run_folder / "pump_p101_e2e.json"
    return CliRunner().invoke(tutor_cli.app, ["lesson", "approve", str(lesson), "--capture-db",
                                              str(run_folder / "capture.db")])


def calls(db: Path) -> int:
    with sqlite3.connect(db) as conn:
        return conn.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0]


# ---------------------------------------------------------------------------
# The run folder
# ---------------------------------------------------------------------------


def test_a_run_starts_with_its_settings_in_run_json(tmp_path):
    run = Run.create(SCENARIO, tmp_path / "r", rounds_default=3)
    state = json.loads((tmp_path / "r/run.json").read_text())
    assert (state["scenario"], state["case_id"], state["lesson_id"]) == (
        "data/cases/pump_low_flow", "pump-p101", "pump_p101_e2e")
    assert state["personas"] == ["reasonable", "anchored", "answer_seeker", "passive", "struggling"]  # Q47 (a)
    assert (state["sessions_per_persona"], state["rounds"], state["allow_unreviewed"]) == (2, 3, False)
    assert run.next_phase() == "capture" and run.lesson_path == tmp_path / "r/pump_p101_e2e.json"


def test_a_run_needs_a_fresh_folder_and_known_personas(tmp_path):
    Run.create(SCENARIO, tmp_path / "r")
    with pytest.raises(E2EError, match="not empty"):
        Run.create(SCENARIO, tmp_path / "r")
    with pytest.raises(E2EError, match="Unknown persona 'nobody'"):
        Run.create(SCENARIO, tmp_path / "s", personas=["passive", "nobody"])
    with pytest.raises(E2EError, match="not an end-to-end run folder"):
        Run.load(tmp_path)


# ---------------------------------------------------------------------------
# Capture: the real harness on a small scenario
# ---------------------------------------------------------------------------


def test_the_capture_phase_runs_the_harness_and_keeps_its_report_and_export(tmp_path):
    scenario_dir = write_scenario(tmp_path / "s")
    sc = load_scenario(scenario_dir)
    capture_backend = FakeBackend()
    capture_backend.add(EXTRACTOR, extraction(*PUMP_CASE), *[answer_records] * 5)
    capture_backend.add(SUMMARIZER, *[summary()] * 10)
    config = load_capture_config().model_copy(update={"harness": CFG})
    apps = []

    def capture(db):
        apps.append(build_capture(db, backend=capture_backend, embedder=HashingEmbedder(), config=config))
        return apps[-1]

    def round_one(messages):
        store = apps[-1].store
        gaps = [g for g in store.list_gaps(sc.case_id) if g.state == "open" and g.rule != "timeline_gap"]
        return {"questions": [{"gap_id": g.gap_id, "question": q} for g, q in zip(gaps, QUESTIONS)],
                "vague_records": []}

    capture_backend.add(QW, round_one, {"questions": [], "vague_records": []})
    capture_backend.add(TPD, {"turning_points": []})
    factories = fake_factories()
    factories.capture = capture
    run = Run.create(scenario_dir, tmp_path / "r", rounds=2)
    pipeline.capture_phase(run, factories, log=lambda *a: None)

    state = Run.load(tmp_path / "r").state
    assert (state.capture.rounds, state.capture.questions, state.capture.hidden_items) == (2, 5, 4)
    assert state.capture.recovered_by_round == [0, 3, 3] and state.capture.recovered_items == ["H1", "H2", "H4"]
    assert (tmp_path / "r" / CAPTURE_REPORT).read_text().startswith("# C6 harness report: mini")
    assert str(REPO_ROOT) not in (tmp_path / "r" / CAPTURE_REPORT).read_text()
    export = json.loads((tmp_path / "r" / CAPTURE_EXPORT).read_text())
    assert export["case_id"] == sc.case_id and len(export["questions"]) == 5
    assert run.next_phase() == "compile"

    # The small case has no turning point, so the compile stops; run.json says why and compile stays next.
    # The report is still written, with the capture part and the reason.
    report = tmp_path / "report.md"
    with pytest.raises(E2EError, match="Compile stopped, nothing written"):
        pipeline.advance(run, factories, report, log=lambda *a: None)
    assert "turning point" in Run.load(tmp_path / "r").state.compile.error
    assert run.next_phase() == "compile" and not run.lesson_path.exists()
    text = report.read_text()
    assert "- **Lesson:** compile failed: " in text and "\n### Recovery per round\n" in text
    assert "\n## 2. The lesson\n" not in text and "| Capture: the capture agent |" in text


def test_capture_does_not_run_twice_into_one_database(tmp_path):
    run = Run.create(SCENARIO, tmp_path / "r")
    run.capture_db.write_bytes(b"")
    with pytest.raises(E2EError, match="capture did not finish; start a new run"):
        pipeline.capture_phase(run, fake_factories())


# ---------------------------------------------------------------------------
# The whole script: run -> stop for review -> approve -> resume -> report
# ---------------------------------------------------------------------------


def test_the_whole_script_stops_for_review_then_resumes_to_the_report(e2e, tmp_path):
    folder, report = tmp_path / "run", tmp_path / "t8_e2e.md"
    result = e2e(*start_args(folder, report))
    assert result.exit_code == 0, result.output
    assert "The run stops here for your review (Q44 a)" in result.output
    assert f"tutor lesson approve {folder / 'pump_p101_e2e.json'} --capture-db {folder / 'capture.db'}" in result.output
    run = Run.load(folder)
    assert run.next_phase() == "review" and run.state.compile.stages == 1 and not report.exists()
    assert sorted(p.name for p in folder.iterdir()) == sorted(
        ["capture.db", "tutor.db", "pump_p101_e2e.json", CAPTURE_REPORT, COMPILE_REPORT, CAPTURE_EXPORT, "run.json"])
    assert load_lesson(run.lesson_path).reviewed is False

    # resume refuses the unreviewed lesson
    refused = e2e("resume", folder, "--quiet")
    assert refused.exit_code == 1 and "has not been reviewed" in refused.output
    assert Run.load(folder).state.sims is None

    assert approve(folder).exit_code == 0
    done = e2e("resume", folder, "--quiet")
    assert done.exit_code == 0, done.output
    state = Run.load(folder).state
    assert state.review.reviewed is True
    assert [(s.persona, s.run_index, s.stop_reason) for s in state.sims.sessions] == [
        ("passive", 1, "max_turns"), ("reasonable", 1, "max_turns")]
    assert state.report == str(report)

    text = report.read_text()
    assert text.startswith("# T8 end-to-end run: pump_low_flow (") and "NOT REVIEWED" not in text.split("\n")[0]
    for heading in ("## Summary", "## 1. Capture", "### Recovery per round", "## 2. The lesson",
                    "### For the reviewer", "### Structural checks", "## 3. Simulated sessions", "### Totals",
                    "### Per persona", "## 4. Follow-up questions for the expert", "## 5. Cost per phase"):
        assert f"\n{heading}\n" in text, heading
    assert "- **Lesson:** 1 stage(s), 4 checks, " in text and "structural checks: all pass now (0 at the compile)" in text
    assert "reviewed by you." in text and "Run on the lesson as it is now" in text
    assert "| s1 | R40 | R16 |" in text  # the stage table: turning point and trigger
    assert "| Compile | 3 |" in text and "| Sessions: the simulated novice |" in text

    # report: written again from the folder, no LLM calls
    before = calls(folder / "tutor.db")
    again = e2e("report", folder, "--out", tmp_path / "again.md")
    assert again.exit_code == 0 and calls(folder / "tutor.db") == before
    assert Run.load(folder).state.report == str(report)  # a one-off copy doesn't move the run's own report
    assert (tmp_path / "again.md").read_text().split("\n")[2:] == text.split("\n")[2:]


def test_allow_unreviewed_runs_straight_through_and_says_so_first(e2e, tmp_path):
    report = tmp_path / "r.md"
    result = e2e(*start_args(tmp_path / "run", report, "--allow-unreviewed"))
    assert result.exit_code == 0, result.output
    assert "stops here for your review" not in result.output
    first = report.read_text().split("\n")[0]
    assert first.endswith("— LESSON NOT REVIEWED (--allow-unreviewed)")
    assert "**not reviewed**" in report.read_text()


def test_a_lesson_failing_its_structural_checks_never_runs(e2e, tmp_path):
    folder = tmp_path / "run"
    e2e(*start_args(folder, tmp_path / "r.md", "--allow-unreviewed"))  # runs through; now break the lesson
    run = Run.load(folder)
    lesson = load_lesson(run.lesson_path)
    lesson.stages[0].requestable_checks[0].source_record_id = "R999"
    save_lesson(lesson, run.lesson_path)
    run.state.review = run.state.sims = None
    run.save()
    (tmp_path / "r.md").unlink()
    result = e2e("resume", folder, "--quiet")
    assert result.exit_code == 1 and "fails 2 structural check(s)" in result.output and "[unknown_record]" in result.output
    text = (tmp_path / "r.md").read_text()  # an unattended run still says why it stopped
    assert "- **Stopped before the sessions:** the lesson fails 2 structural check(s)" in text
    assert "Not run: the lesson fails its structural checks" in text and "[unknown_record]" in text


def test_new_sessions_keep_the_earlier_set_and_run_a_new_one_with_learners_of_its_own(e2e, tmp_path):
    folder, report = tmp_path / "run", tmp_path / "r.md"
    assert e2e(*start_args(folder, report)).exit_code == 0  # stops for review
    no_set = e2e("resume", folder, "--new-sessions", "--quiet")
    assert no_set.exit_code == 1 and "No finished set of sessions to keep" in no_set.output
    assert approve(folder).exit_code == 0 and e2e("resume", folder, "--quiet").exit_code == 0
    run = Run.load(folder)
    lesson = load_lesson(run.lesson_path)
    lesson.version = 2  # the lesson edited after the first set (Q49)
    save_lesson(lesson, run.lesson_path)

    result = e2e("resume", folder, "--new-sessions", "--quiet")
    assert result.exit_code == 0, result.output
    state = Run.load(folder).state
    [first] = state.earlier_sims
    assert (first.lesson_version, state.sims.lesson_version, state.review.lesson_version) == (1, 2, 2)
    assert len(first.sessions) == len(state.sims.sessions) == 2
    assert not {s.session_id for s in first.sessions} & {s.session_id for s in state.sims.sessions}
    store = TutorStore.open(run.tutor_db)
    try:
        learners = [store.session(s.session_id)["learner_id"] for s in [*first.sessions, *state.sims.sessions]]
    finally:
        store.conn.close()
    assert learners == ["sim-passive-1", "sim-reasonable-1", "sim-passive-1-set2", "sim-reasonable-1-set2"]
    text = report.read_text()
    assert "; this is set 2 (lesson v2), earlier set(s) in §3." in text
    assert "Session set 2 (lesson v2). Earlier set(s), kept in `run.json`" in text
    assert "| Sessions, set 1 (lesson v1): the tutor |" in text and "| Sessions, set 2 (lesson v2): the tutor |" in text


def test_resume_skips_sessions_already_run(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "run_harness", c6_harness)
    factories = fake_factories()
    run = Run.create(SCENARIO, tmp_path / "r", rounds=1, personas=["passive"], sessions=2, max_turns=2,
                     allow_unreviewed=True)
    for phase in (pipeline.capture_phase, pipeline.compile_phase):
        phase(run, factories, log=lambda *a: None)
    assert pipeline.review_phase(run, factories)
    pipeline.sims_phase(run, factories, log=lambda *a: None)
    first = [s.session_id for s in run.state.sims.sessions]
    run.state.sims.sessions.pop()  # as if the run stopped before the second session
    run.state.sims.finished = ""
    pipeline.sims_phase(run, factories, log=lambda *a: None)
    assert run.state.sims.sessions[0].session_id == first[0]
    assert [s.run_index for s in run.state.sims.sessions] == [1, 2]


# ---------------------------------------------------------------------------
# Report pieces
# ---------------------------------------------------------------------------


def test_not_recorded_requests_are_grouped_as_follow_up_questions(e2e, tmp_path):
    folder = tmp_path / "run"
    e2e(*start_args(folder, tmp_path / "r.md", "--allow-unreviewed"))
    run = Run.load(folder)
    lesson = load_lesson(run.lesson_path)
    check = lesson.stages[0].requestable_checks[0]
    store = TutorStore.open(run.tutor_db)
    s1, s2 = (s.session_id for s in run.state.sims.sessions)
    with store.conn:
        store.add_unmatched(s1, lesson.lesson_id, lesson.case_id, 2, "s1", "R1", "The motor current", check.check_id, 0.41)
        store.add_unmatched(s2, lesson.lesson_id, lesson.case_id, 3, "s1", "R2", "the  motor current", check.check_id, 0.44)
        store.add_unmatched(s2, lesson.lesson_id, lesson.case_id, 4, "s1", "R3", "Suction pressure", "none", 0.0)
    store.conn.close()
    rows = follow_up_rows(run, lesson)
    assert [(g["request"], g["times"], dict(g["personas"])) for g in rows] == [
        ("The motor current", 2, {"passive": 1, "reasonable": 1}), ("Suction pressure", 1, {"reasonable": 1})]
    assert rows[0]["closest"] == f"{check.name} (0.44)" and rows[1]["closest"] == "–"
    text = combined_report(run)
    assert "| The motor current | 2 | passive 1, reasonable 1 | s1 |" in text
    assert "- **Not recorded:** 3 request(s) the case does not answer (§4)." in text


def test_demote_and_sections():
    text = "# Title\n\n## A one\nx\n```\n# not a heading\n```\n## B two\ny\n## C three\nz\n"
    assert demote(text).startswith("## Title\n\n### A one") and "\n# not a heading\n" in demote(text)
    assert sections(text, ("A", "C")) == "## A one\nx\n```\n# not a heading\n```\n\n## C three\nz\n"
