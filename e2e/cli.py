"""Command-line interface for the end-to-end run (T8).

    e2e run <scenario dir> [--rounds N] [--sessions N] [--personas a,b] [--max-turns N]
            [--allow-unreviewed] [--folder <run folder>] [--report <file.md>] [--quiet]
    e2e resume <run folder> [--report <file.md>] [--quiet]
    e2e follow-up <run folder> [--recompile [--reason <text>]] [--report <file.md>] [--quiet]
    e2e report <run folder> [--out <file.md>]

`run` makes a run folder (default `data/db/e2e/<scenario>_<time>/`), runs the C6 harness on the
scenario, compiles the captured case into `<case>_e2e.json` in the run folder, and stops for your
review (Q44 a). After `tutor lesson approve <lesson file> --capture-db <run>/capture.db`, `resume` runs
the simulated sessions (Q47 a: every persona x 2, coach mode) and writes the combined report (default
`reports/t8_<date>_e2e.md`). `resume` refuses a lesson that has not been reviewed. With
`--allow-unreviewed`, `run` goes straight through on the unreviewed lesson and the report says so on
its first line (for test runs). `report` writes the report again from the run folder without LLM calls.
`follow-up` (P4, Q51 a) sends the finished set's "not recorded" requests back to the synthetic expert in one
follow-up round, recompiles the lesson as the next version and stops for your review; `resume` then runs a
new set of sessions on it (e2e/follow_up.py). `follow-up --recompile` compiles the last round's lesson again,
before any session ran on it (after a compiler change, Q58 a).
"""

from __future__ import annotations

from pathlib import Path

import typer

from capture.config import load_capture_config
from e2e.follow_up import follow_up, follow_up_instructions, recompile
from e2e.pipeline import (
    DEFAULT_SESSIONS,
    E2EError,
    Factories,
    Run,
    advance,
    new_session_set,
    review_instructions,
    shown,
)
from e2e.report import write_combined_report

app = typer.Typer(no_args_is_help=True, add_completion=False,
                  help="T8: capture harness case -> reviewed lesson -> simulated sessions -> combined report.")
REPORT = typer.Option(None, "--report", dir_okay=False, help="Combined report path (default reports/t8_<date>_e2e.md).")
QUIET = typer.Option(False, "--quiet", help="One line per session instead of the conversations.")
SCENARIO = typer.Argument(..., file_okay=False, help="A capture harness scenario, e.g. data/cases/pump_low_flow.")
RUN_FOLDER = typer.Argument(..., file_okay=False, help="The run folder.")
NEW_FOLDER = typer.Option(None, "--folder", file_okay=False, help="Run folder (default data/db/e2e/<scenario>_<time>).")
NEW_SESSIONS = typer.Option(False, "--new-sessions",
                            help="Keep the finished sessions and run a new set (after the lesson was edited).")
OUT = typer.Option(None, "--out", dir_okay=False, help="Report path (default: the run's report path).")


def factories() -> Factories:
    """The real agents. Tests replace this."""
    return Factories()


def _fail(message: str) -> None:
    typer.echo(message, err=True)
    raise typer.Exit(code=1)


def _go(run: Run, report: Path | None, quiet: bool, refuse_unreviewed: bool = False) -> None:
    say = None if quiet else (lambda role, text: typer.echo(f"{'tutor' if role == 'tutor' else 'novice'}> {text}\n"))
    try:
        outcome = advance(run, factories(), report, log=typer.echo, on_message=say)
    except E2EError as e:
        _fail(str(e))
    if outcome == "stopped_for_review" and refuse_unreviewed:
        _fail(f"{run.state.lesson_id} has not been reviewed, so the sessions don't run.\n" + review_instructions(run))
    if outcome == "stopped_for_review":
        typer.echo(review_instructions(run))


@app.callback()
def main() -> None:
    """End-to-end run commands."""


@app.command()
def run(
    scenario: Path = SCENARIO,
    rounds: int = typer.Option(None, "--rounds", min=1, help="Question rounds (default: harness.rounds in capture.yaml)."),
    sessions: int = typer.Option(DEFAULT_SESSIONS, "--sessions", min=1, help="Sessions per persona."),
    personas: str = typer.Option("all", "--personas", help="Comma-separated personas, or all."),
    max_turns: int = typer.Option(None, "--max-turns", min=1, help="Most novice turns per session (default: sim_max_turns)."),
    allow_unreviewed: bool = typer.Option(False, "--allow-unreviewed",
                                          help="Run the sessions on the unreviewed lesson (test runs only)."),
    folder: Path = NEW_FOLDER,
    report: Path = REPORT,
    quiet: bool = QUIET,
) -> None:
    """Start an end-to-end run: capture, compile, then stop for your review."""
    names = None if personas == "all" else [p.strip() for p in personas.split(",") if p.strip()]
    try:
        r = Run.create(scenario, folder, rounds, names, sessions, max_turns, allow_unreviewed,
                       rounds_default=load_capture_config().harness.rounds)
    except (E2EError, ValueError, FileNotFoundError) as e:
        _fail(str(e))
    if report:  # kept, so `resume` writes the report to the same place
        r.state.report = shown(report)
        r.save()
    typer.echo(f"run folder: {shown(r.folder)}")
    _go(r, report, quiet)


@app.command()
def resume(
    folder: Path = RUN_FOLDER,
    report: Path = REPORT,
    quiet: bool = QUIET,
    new_sessions: bool = NEW_SESSIONS,
) -> None:
    """Carry on a run from its first unfinished phase (after your review: the sessions and the report)."""
    try:
        r = Run.load(folder)
        if new_sessions:
            new_session_set(r)
    except E2EError as e:
        _fail(str(e))
    _go(r, report, quiet, refuse_unreviewed=True)


@app.command("follow-up")
def follow_up_cmd(
    folder: Path = RUN_FOLDER,
    report: Path = REPORT,
    quiet: bool = QUIET,
    again: bool = typer.Option(False, "--recompile",
                               help="Compile the last follow-up round's lesson again (before any session ran on it)."),
    reason: str = typer.Option("", "--reason", help="With --recompile: why, for the report."),
) -> None:
    """Send the last set's "not recorded" requests back to the expert, recompile, stop for your review (P4)."""
    try:
        r = Run.load(folder)
        phase = (recompile(r, factories(), reason, log=typer.echo) if again
                 else follow_up(r, factories(), log=typer.echo))
    except E2EError as e:
        _fail(str(e))
    typer.echo(follow_up_instructions(r, phase))
    _go(r, report, quiet)


@app.command("report")
def report_cmd(
    folder: Path = RUN_FOLDER,
    out: Path = OUT,
) -> None:
    """Write the combined report again from the run folder (no LLM calls)."""
    try:
        r = Run.load(folder)
    except E2EError as e:
        _fail(str(e))
    path = write_combined_report(r, None, out, remember=out is None)
    typer.echo(f"Wrote {shown(path)}.")


if __name__ == "__main__":
    app()
