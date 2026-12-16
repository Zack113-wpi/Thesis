"""Command-line interface for the tutor agent.

    tutor lesson check <lesson file or lesson_id> [--capture-db <path>]
    tutor lesson approve <lesson file or lesson_id> [--capture-db <path>]
    tutor run --lesson <id> --learner <id> [--mode coach|model|assessment] [--allow-unreviewed]
    tutor state --session <id>
    tutor trace --session <id> [--turn N] [--context]
    tutor sim --lesson <id> [--persona <name>|all] [--runs N] [--mode ...] [--max-turns N] [--quiet]
    tutor sim-report --lesson <id> --tutor-db <db> [--tutor-db <db> ...] [--audit] [--out <file.md>]

`run` is interactive: the novice types a message per line (stdin), the tutor answers. `/quit` stops,
leaving the session where it is. A lesson that has not been reviewed is refused unless
`--allow-unreviewed` is given, and a lesson that fails its structural checks is always refused.
`sim` (T5) runs simulated novices (prompts/tutor/sim_personas.md) through a lesson, one sim_runs row
per run; `sim-report` turns the runs in one or more tutor databases into a markdown report, and with
`--audit` asks the leak judge about every LLM reply sent while something was held back.
`lesson approve` (T6) sets `reviewed: true` once the lesson passes its structural checks.
More commands arrive with their milestones (T6: compile; T7: next).
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import typer

from capture.retrieval import CaptureReader
from core.config import resolve_path
from core.costs import cost_report, format_cost_report
from core.model_config import load_models_config
from tutor.classifier import ClassifierFailed
from tutor.config import load_tutor_config
from tutor.gate import LessonData
from tutor.lesson import Lesson, check_lesson, load_lesson, save_lesson
from tutor.runtime import TutorApp, build_tutor
from tutor.schema import Mode
from tutor.sim import load_personas, run_sim
from tutor.sim_report import audit_cost, audit_run, collect, format_report
from tutor.store import TutorStore
from tutor.views import state_view, trace_view

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Coach novices from captured cases.")
lesson_app = typer.Typer(no_args_is_help=True, help="Lesson scripts.")
app.add_typer(lesson_app, name="lesson")

QUIT = "/quit"
CAPTURE_DB = typer.Option(None, "--capture-db", dir_okay=False,
                          help="Capture database to read (default: capture_db in config/tutor.yaml).")
TUTOR_DB = typer.Option(None, "--tutor-db", dir_okay=False,
                        help="Tutor database (default: tutor_db in config/tutor.yaml).")
SESSION = typer.Option(..., "--session", help="Session ID (S...).")
MODE = typer.Option(Mode.coach, "--mode", help="coach, model (walkthrough) or assessment.")
SIM_DBS = typer.Option(..., "--tutor-db", dir_okay=False, help="A tutor database with sim runs; repeat for several.")
REPORT_OUT = typer.Option(None, "--out", dir_okay=False, help="Write the markdown here instead of printing it.")


def _lesson_path(lesson: str) -> Path:
    p = Path(lesson)
    if p.suffix == ".json" or p.exists():
        return p
    return resolve_path(load_tutor_config().lessons_dir) / f"{lesson}.json"


def _fail(message: str) -> None:
    typer.echo(message, err=True)
    raise typer.Exit(code=1)


def _build(tutor_db: Path | None, capture_db: Path | None) -> TutorApp:
    return build_tutor(tutor_db, capture_db)


def _open_store(tutor_db: Path | None) -> TutorStore:
    path = resolve_path(tutor_db or load_tutor_config().tutor_db)
    if not Path(path).exists():
        _fail(f"No tutor database at {path}.")
    return TutorStore.open(path)


def _session_or_fail(store: TutorStore, session_id: str) -> None:
    if store.conn.execute("SELECT 1 FROM sessions WHERE session_id = ?", (session_id,)).fetchone() is None:
        _fail(f"No session {session_id} in this tutor database.")


@app.callback()
def main() -> None:
    """Tutor agent commands."""


@lesson_app.command("check")
def check(
    lesson: str = typer.Argument(..., help="A lesson file, or a lesson_id in the lessons directory."),
    capture_db: Path = CAPTURE_DB,
) -> None:
    """Run the structural checks on a lesson against its case in the capture database."""
    path = _lesson_path(lesson)
    script = load_lesson(path)
    db = capture_db or resolve_path(load_tutor_config().capture_db)
    with CaptureReader(db) as reader:
        problems = check_lesson(script, reader)
    for problem in problems:
        typer.echo(str(problem))
    checks = sum(len(s.requestable_checks) for s in script.stages)
    status = "reviewed" if script.reviewed else "NOT reviewed"
    typer.echo(f"{script.lesson_id} v{script.version} ({status}): {len(script.stages)} stages, {checks} checks, "
               f"{len(script.referenced_record_ids())} records of case {script.case_id}; "
               f"{len(problems)} problem(s).")
    if problems:
        raise typer.Exit(code=1)


@lesson_app.command("approve")
def approve(
    lesson: str = typer.Argument(..., help="A lesson file, or a lesson_id in the lessons directory."),
    capture_db: Path = CAPTURE_DB,
) -> None:
    """Mark a lesson as reviewed (`reviewed: true`), after you have read and edited it. Refused while
    the lesson fails its structural checks."""
    path = _lesson_path(lesson)
    script = load_lesson(path)
    if script.reviewed:
        typer.echo(f"{script.lesson_id} v{script.version} is already reviewed.")
        return
    db = capture_db or resolve_path(load_tutor_config().capture_db)
    with CaptureReader(db) as reader:
        problems = check_lesson(script, reader)
    if problems:
        for problem in problems:
            typer.echo(str(problem), err=True)
        _fail(f"{script.lesson_id} not approved: {len(problems)} problem(s). Fix them, then approve again.")
    save_lesson(script.model_copy(update={"reviewed": True}), path)
    typer.echo(f"{script.lesson_id} v{script.version} approved: reviewed is now true ({path}).")


@app.command()
def run(
    lesson: str = typer.Option(..., "--lesson", help="A lesson_id in the lessons directory, or a lesson file."),
    learner: str = typer.Option(..., "--learner", help="Learner ID."),
    mode: Mode = MODE,
    allow_unreviewed: bool = typer.Option(False, "--allow-unreviewed",
                                          help="Run a lesson that has not been reviewed (testing only)."),
    tutor_db: Path = TUTOR_DB,
    capture_db: Path = CAPTURE_DB,
) -> None:
    """Run a tutoring session interactively: one novice message per line, /quit to stop."""
    script = _runnable_lesson(lesson, allow_unreviewed)
    if not learner.strip():
        _fail("The learner ID is empty.")

    tutor = _build(tutor_db, capture_db)
    try:
        _check_structure(script, tutor)
        _run(tutor, script, learner.strip(), mode)
    finally:
        tutor.store.conn.close()
        tutor.reader.close()


def _runnable_lesson(lesson: str, allow_unreviewed: bool) -> Lesson:
    path = _lesson_path(lesson)
    if not path.exists():
        _fail(f"No lesson file {path}.")
    script = load_lesson(path)
    if not script.reviewed and not allow_unreviewed:
        _fail(f"Lesson {script.lesson_id} v{script.version} has not been reviewed. Review and approve it first "
              f"(tutor lesson approve, T6), or pass --allow-unreviewed to run it for testing.")
    return script


def _check_structure(script: Lesson, tutor: TutorApp) -> None:
    problems = check_lesson(script, tutor.reader)
    if problems:
        for problem in problems:
            typer.echo(str(problem), err=True)
        _fail(f"Lesson {script.lesson_id} fails {len(problems)} structural check(s); fix it before running it.")


def _run(tutor: TutorApp, script, learner: str, mode: Mode) -> None:
    conn = tutor.store.conn
    first_call = conn.execute("SELECT COALESCE(MAX(call_id), 0) FROM llm_calls").fetchone()[0]
    echo_input = not sys.stdin.isatty()  # a piped or scripted session: show each message in the transcript
    session, result = tutor.start(script, learner, mode)
    sid = session.session_id
    note = "" if script.reviewed else " · UNREVIEWED lesson"
    typer.echo(f"Session {sid} · lesson {script.lesson_id} v{script.version} · mode {mode.value} · "
               f"learner {learner}{note}")
    typer.echo(f"Type one message per line. {QUIT} stops (the session stays as it is).\n")
    typer.echo(f"tutor> {result.text}\n")

    failed = 0
    while not session.state.ended:
        typer.echo("you> ", nl=False)
        line = sys.stdin.readline()
        if not line:  # end of input
            typer.echo("")
            break
        message = line.strip()
        if echo_input:
            typer.echo(message)
        if not message:
            continue
        if message == QUIT:
            break
        try:
            result = session.step(message)
        except ClassifierFailed:
            failed += 1
            typer.echo("tutor> (I couldn't read that message. Please send it again.)\n")
            continue
        typer.echo(f"tutor> {result.text}\n")

    state = session.state
    status = "ended" if state.ended else f"stopped at turn {state.turn} (phase {state.phase.value}, stage {state.stage_id})"
    typer.echo(f"Session {sid} {status}." + (f" {failed} message(s) could not be read." if failed else ""))
    typer.echo(format_cost_report(cost_report(conn, tutor.models, after_call_id=first_call)))
    typer.echo(f"Inspect it with: tutor state --session {sid}   |   tutor trace --session {sid}")


@app.command()
def state(session: str = SESSION, tutor_db: Path = TUTOR_DB) -> None:
    """Where a session stands: the learner state, the memory view and the ledger."""
    store = _open_store(tutor_db)
    _session_or_fail(store, session)
    typer.echo(state_view(store, session, load_tutor_config().raw_turns_in_memory))


@app.command()
def trace(
    session: str = SESSION,
    turn: int = typer.Option(None, "--turn", help="Only this turn."),
    context: bool = typer.Option(False, "--context", help="Also print each gate context in full."),
    tutor_db: Path = TUTOR_DB,
) -> None:
    """Turn by turn: classifier output, merge changes, rule fired, gate context size, leak checks."""
    store = _open_store(tutor_db)
    _session_or_fail(store, session)
    typer.echo(trace_view(store, session, turn=turn, show_context=context))


@app.command()
def sim(
    lesson: str = typer.Option(..., "--lesson", help="A lesson_id in the lessons directory, or a lesson file."),
    persona: str = typer.Option("all", "--persona", help="A persona from prompts/tutor/sim_personas.md, or all."),
    runs: int = typer.Option(None, "--runs", min=1, help="Runs per persona (default: sim_runs_per_persona)."),
    mode: Mode = MODE,
    max_turns: int = typer.Option(None, "--max-turns", min=1,
                                  help="Most novice turns per run (default: sim_max_turns)."),
    allow_unreviewed: bool = typer.Option(False, "--allow-unreviewed",
                                          help="Run a lesson that has not been reviewed (testing only)."),
    quiet: bool = typer.Option(False, "--quiet", help="One line per run instead of the conversation."),
    tutor_db: Path = TUTOR_DB,
    capture_db: Path = CAPTURE_DB,
) -> None:
    """Run simulated novices through a lesson (T5): the LLM plays the novice, the tutor runs as usual."""
    personas = load_personas()
    names = list(personas) if persona == "all" else [persona]
    unknown = [n for n in names if n not in personas]
    if unknown:
        _fail(f"Unknown persona {unknown[0]!r}; known: {', '.join(personas)}, or all.")
    script = _runnable_lesson(lesson, allow_unreviewed)

    tutor = _build(tutor_db, capture_db)
    try:
        _check_structure(script, tutor)
        first_call = tutor.store.last_call_id()
        n = runs or tutor.config.sim_runs_per_persona
        for name in names:
            start = 1 + max((r["run_index"] for r in tutor.store.sim_runs() if r["persona"] == name), default=0)
            for index in range(start, start + n):
                typer.echo(f"== {name} #{index}")
                say = None if quiet else (lambda role, text: typer.echo(f"{'tutor' if role == 'tutor' else 'novice'}> "
                                                                        f"{text}\n"))
                result = run_sim(tutor, script, name, index, mode, max_turns, personas, say)
                failures = f", {result.classifier_failures} classifier failure(s)" if result.classifier_failures else ""
                typer.echo(f"-> {result.session_id}: {result.stop_reason} after {result.novice_turns} novice turns"
                           f"{failures}")
        typer.echo(format_cost_report(cost_report(tutor.store.conn, tutor.models, after_call_id=first_call)))
        typer.echo("Report: tutor sim-report --lesson " + script.lesson_id + " --tutor-db <this database>")
    finally:
        tutor.store.conn.close()
        tutor.reader.close()


@app.command("sim-report")
def sim_report(
    lesson: str = typer.Option(..., "--lesson", help="A lesson_id in the lessons directory, or a lesson file."),
    tutor_dbs: list[Path] = SIM_DBS,
    audit: bool = typer.Option(False, "--audit", help="Ask the leak judge about each sent LLM reply (LLM calls)."),
    out: Path = REPORT_OUT,
    capture_db: Path = CAPTURE_DB,
) -> None:
    """Report on the simulated runs: leak rate, hint levels, TP outcomes, unmatched requests, cost."""
    script = load_lesson(_lesson_path(lesson))
    for db in tutor_dbs:
        if not db.exists():
            _fail(f"No tutor database at {db}.")
    models = load_models_config()
    cfg = load_tutor_config()
    found = collect(tutor_dbs, script, models)
    if not found:
        _fail(f"No sim runs of lesson {script.lesson_id} in {', '.join(str(d) for d in tutor_dbs)}.")
    audit_usd = None
    if audit:
        audit_usd = 0.0
        for db in tutor_dbs:
            tutor = _build(db, capture_db)
            try:
                data = LessonData.load(script, tutor.reader)
                for _, label, m in found:
                    if label == db.stem:
                        m.audit = audit_run(tutor.store, data, m.session_id, tutor.llm)
                audit_usd += audit_cost(tutor.store.conn, models)
            finally:
                tutor.store.conn.close()
                tutor.reader.close()
    tiers = {a: models.resolve(a).model for a in ("tutor.frame_classifier", "tutor.responder", "tutor.sim_novice")}
    header = [f"# T5 simulated novices: {script.lesson_id} v{script.version}", "",
              f"Generated {datetime.now(UTC).date().isoformat()} by `tutor sim-report` from "
              + ", ".join(f"`{d.name}`" for d in tutor_dbs) + ".",
              f"Config: request_match_threshold {cfg.request_match_threshold}, leak_threshold {cfg.leak_threshold}, "
              f"leak_llm_judge {str(cfg.leak_llm_judge).lower()}, probes_before_hint {cfg.probes_before_hint}, "
              f"turns_before_ladder {cfg.turns_before_ladder}. Models: "
              + ", ".join(f"{a} {m}" for a, m in tiers.items()) + "."]
    text = format_report([m for _, _, m in found], script, header, audit_usd)
    for store in {id(s): s for s, _, _ in found}.values():
        store.conn.close()
    if out:
        out.write_text(text + "\n", encoding="utf-8")
        typer.echo(f"Wrote {out} ({len(found)} runs).")
    else:
        typer.echo(text)


if __name__ == "__main__":
    app()
