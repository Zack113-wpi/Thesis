"""Command-line interface for the tutor agent.

    tutor lesson check <lesson file or lesson_id> [--capture-db <path>]

More commands arrive with their milestones (T4: run, state, trace; T6: compile, lesson approve).
"""

from __future__ import annotations

from pathlib import Path

import typer

from capture.retrieval import CaptureReader
from core.config import resolve_path
from tutor.config import load_tutor_config
from tutor.lesson import check_lesson, load_lesson

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Coach novices from captured cases.")
lesson_app = typer.Typer(no_args_is_help=True, help="Lesson scripts.")
app.add_typer(lesson_app, name="lesson")


def _lesson_path(lesson: str) -> Path:
    p = Path(lesson)
    if p.suffix == ".json" or p.exists():
        return p
    return resolve_path(load_tutor_config().lessons_dir) / f"{lesson}.json"


@lesson_app.command("check")
def check(
    lesson: str = typer.Argument(..., help="A lesson file, or a lesson_id in the lessons directory."),
    capture_db: Path = typer.Option(None, "--capture-db", dir_okay=False,
                                    help="Capture database to read (default: capture_db in config/tutor.yaml)."),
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


if __name__ == "__main__":
    app()
