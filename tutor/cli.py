"""Command-line interface for the tutor agent.

    tutor lesson check <lesson file or lesson_id> [--capture-db <path>]
    tutor run --lesson <id> --learner <id> [--mode coach|model|assessment] [--allow-unreviewed]
    tutor state --session <id>
    tutor trace --session <id> [--turn N] [--context]

`run` is interactive: the novice types a message per line (stdin), the tutor answers. `/quit` stops,
leaving the session where it is. A lesson that has not been reviewed is refused unless
`--allow-unreviewed` is given, and a lesson that fails its structural checks is always refused.
More commands arrive with their milestones (T6: compile, lesson approve; T7: next).
"""

from __future__ import annotations

import sys
from pathlib import Path

import typer

from capture.retrieval import CaptureReader
from core.config import resolve_path
from core.costs import cost_report, format_cost_report
from tutor.classifier import ClassifierFailed
from tutor.config import load_tutor_config
from tutor.lesson import check_lesson, load_lesson
from tutor.runtime import TutorApp, build_tutor
from tutor.schema import Mode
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
    path = _lesson_path(lesson)
    if not path.exists():
        _fail(f"No lesson file {path}.")
    script = load_lesson(path)
    if not script.reviewed and not allow_unreviewed:
        _fail(f"Lesson {script.lesson_id} v{script.version} has not been reviewed. Review and approve it first "
              f"(tutor lesson approve, T6), or pass --allow-unreviewed to run it for testing.")
    if not learner.strip():
        _fail("The learner ID is empty.")

    tutor = _build(tutor_db, capture_db)
    try:
        problems = check_lesson(script, tutor.reader)
        if problems:
            for problem in problems:
                typer.echo(str(problem), err=True)
            _fail(f"Lesson {script.lesson_id} fails {len(problems)} structural check(s); fix it before running it.")
        _run(tutor, script, learner.strip(), mode)
    finally:
        tutor.store.conn.close()
        tutor.reader.close()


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


if __name__ == "__main__":
    app()
