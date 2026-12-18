"""Command-line interface for the tutor agent.

    tutor lesson check <lesson file or lesson_id> [--capture-db <path>]
    tutor lesson approve <lesson file or lesson_id> [--capture-db <path>]
    tutor lesson diff <lesson> <other lesson> [--capture-db <path>] [--out <file.md>]
    tutor compile --case <case_id> [--lesson-id <id>] [--capture-db <path>] [--force] [--report <file.md>]
    tutor run --lesson <id> --learner <id> [--mode coach|model|assessment] [--allow-unreviewed] [--no-fading]
    tutor next --learner <id> [--course <file>] [--mode coach|assessment] [--dry-run] [--allow-unreviewed]
    tutor sim-course [--persona <name>|all] [--learners N] [--course <file>] [--no-memory] [--quiet]
    tutor sim-course-report --tutor-db <db> [--tutor-db <db> ...] [--out <file.md>]
    tutor state --session <id>
    tutor trace --session <id> [--turn N] [--context]
    tutor sim --lesson <id> [--persona <name>|all] [--runs N] [--mode ...] [--max-turns N] [--quiet]
    tutor sim-report --lesson <id> --tutor-db <db> [--tutor-db <db> ...] [--audit] [--out <file.md>]
    tutor requests --lesson <id|file> --out <requests.json> [--tutor-db <db>] [--sessions S11,S12,...]

`run` is interactive: the novice types a message per line (stdin), the tutor answers. `/quit` stops,
leaving the session where it is. A lesson that has not been reviewed is refused unless
`--allow-unreviewed` is given, and a lesson that fails its structural checks is always refused.
`sim` (T5) runs simulated novices (prompts/tutor/sim_personas.md) through a lesson, one sim_runs row
per run; `sim-report` turns the runs in one or more tutor databases into a markdown report, and with
`--audit` asks the leak judge about every LLM reply sent while something was held back.
`compile` (T6) turns a captured case into a lesson with `reviewed: false` and prints (or writes) the compile
report; `lesson approve` sets `reviewed: true` once the lesson passes its structural checks; `lesson diff`
compares two lessons of a case record by record. `next` (T7) asks the case sequencer for the learner's
next lesson (tutor/sequencer.py), prints the pick, why, and the support fading set, then runs the
session as `run` does; `--dry-run` prints the course's concepts and plans and the pick, and stops. `run`
also applies fading in coach mode (tutor/fading.py), unless `--no-fading`. `sim-course` runs simulated
learners session after session through `next` (Q41), and `sim-course-report` reports them.
`requests` (P4, Q51 a) writes the novice-requests file for `capture requests`: the lesson's "Not recorded
in this case" requests, grouped by similarity (tutor/requests.py); by default from the sessions that ran
the lesson at its current version.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import typer

from capture.retrieval import CaptureReader, UnknownCaseError
from core.calllog import CallLogger
from core.config import REPO_ROOT, resolve_path
from core.costs import cost_report, format_cost_report
from core.embeddings import Embedder, OpenAIEmbedder
from core.handoff import dump_requests
from core.model_config import load_models_config
from tutor.classifier import ClassifierFailed
from tutor.compiler import (
    CompileError,
    LessonCompiler,
    default_lesson_id,
    format_compile_report,
)
from tutor.config import load_tutor_config
from tutor.embed_cache import CachedEmbedder
from tutor.fading import support_for
from tutor.gate import LessonData
from tutor.lesson import Lesson, check_lesson, load_lesson, save_lesson
from tutor.lesson_diff import diff_lessons
from tutor.requests import NoRequestsError, export_requests, format_requests
from tutor.review import find_compile_report, local_compile_report, review_sheet
from tutor.runtime import TutorApp, build_tutor
from tutor.schema import Mode
from tutor.sequencer import CourseError, Sequencer, format_pick, load_course, start_pick
from tutor.sim import load_personas, run_course_sim, run_sim, sim_learner_id
from tutor.sim_course_report import collect_course, format_course_report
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
COURSE = typer.Option(None, "--course", dir_okay=False,
                      help="Course file (default: sequencer.course in config/tutor.yaml).")
COMPILE_REPORT = typer.Option(None, "--report", dir_okay=False,
                              help="Write the compile report (markdown) here instead of printing it.")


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


@lesson_app.command("sheet")
def sheet(
    lesson: str = typer.Argument(..., help="A lesson file, or a lesson_id in the lessons directory."),
    capture_db: Path = CAPTURE_DB,
    out: Path = REPORT_OUT,
) -> None:
    """A review sheet for the lesson (P2): structural checks, flags, and each stage as the novice meets
    it, with a checklist for the review before `lesson approve` (markdown). No LLM calls."""
    path = _lesson_path(lesson)
    script = load_lesson(path)
    db = capture_db or resolve_path(load_tutor_config().capture_db)
    if not Path(db).exists():
        _fail(f"No capture database at {db}.")
    with CaptureReader(db) as reader:
        local = local_compile_report(path, script.version)
        text = review_sheet(script, reader, _shown(path), _shown(Path(db)),
                            _shown(local) if local else find_compile_report(script.lesson_id, REPO_ROOT / "reports"))
    if out:
        out.write_text(text, encoding="utf-8")
        typer.echo(f"Wrote {out}.")
    else:
        typer.echo(text)


def _shown(path: Path) -> str:
    """A path relative to the repo when it is inside it, else just its file name (no local paths)."""
    try:
        return str(Path(path).resolve().relative_to(REPO_ROOT))
    except ValueError:
        return Path(path).name


@lesson_app.command("diff")
def diff(
    lesson: str = typer.Argument(..., help="Lesson A: a lesson file, or a lesson_id in the lessons directory."),
    other: str = typer.Argument(..., help="Lesson B, the same way."),
    capture_db: Path = CAPTURE_DB,
    out: Path = REPORT_OUT,
) -> None:
    """Compare two lessons of one case record by record: placement, triggers, checks, texts, rubrics and
    key terms (markdown)."""
    a, b = load_lesson(_lesson_path(lesson)), load_lesson(_lesson_path(other))
    db = capture_db or resolve_path(load_tutor_config().capture_db)
    records = {}
    if a.case_id == b.case_id and Path(db).exists():
        with CaptureReader(db) as reader:
            try:
                records = {r.record_id: r for r in reader.get_timeline(a.case_id)}
            except UnknownCaseError:
                records = {}
    text = diff_lessons(a, b, records)
    if out:
        out.write_text(text, encoding="utf-8")
        typer.echo(f"Diff written to {out}.")
    else:
        typer.echo(text)


@app.command("compile")
def compile_case(
    case: str = typer.Option(..., "--case", help="The case to compile: a case_id in the capture database."),
    lesson_id: str = typer.Option(None, "--lesson-id",
                                  help="Default: the case ID with characters other than letters and digits as _."),
    capture_db: Path = CAPTURE_DB,
    tutor_db: Path = TUTOR_DB,
    force: bool = typer.Option(False, "--force", help="Overwrite an existing lesson file."),
    report: Path = COMPILE_REPORT,
) -> None:
    """Compile a captured case into a lesson script with `reviewed: false` (T6). LLM calls are logged to the
    tutor database. Nothing is written if a draft fails; the lesson is written even if a structural check
    fails, and `lesson approve` refuses it until the file is fixed."""
    lid = lesson_id or default_lesson_id(case)
    path = resolve_path(load_tutor_config().lessons_dir) / f"{lid}.json"
    if path.exists() and not force:
        _fail(f"{path} exists. Use --force to overwrite it, or --lesson-id to write another lesson.")
    tutor = _build(tutor_db, capture_db)
    first_call = tutor.store.last_call_id()
    try:
        result = LessonCompiler(tutor.llm, tutor.reader, tutor.config, tutor.embedder).compile(case, lid)
    except UnknownCaseError:
        _fail(f"No case {case!r} in the capture database.")
    except CompileError as e:
        for problem in e.problems:
            typer.echo(f"  {problem}", err=True)
        typer.echo(format_cost_report(cost_report(tutor.store.conn, tutor.models, after_call_id=first_call)), err=True)
        _fail(f"Compile stopped, nothing written: {e}")
    save_lesson(result.lesson, path)
    shown = path.resolve().relative_to(REPO_ROOT) if path.resolve().is_relative_to(REPO_ROOT) else path
    text = format_compile_report(result, str(shown))
    if report:
        report.write_text(text, encoding="utf-8")
    else:
        typer.echo(text)
    L = result.lesson
    checks = sum(len(s.requestable_checks) for s in L.stages)
    typer.echo(f"{L.lesson_id} v{L.version} written to {shown} (reviewed: false): {len(L.stages)} stage(s), "
               f"{checks} checks; {len(result.problems)} structural problem(s), {len(result.similarity)} similarity "
               f"hit(s), {len(result.flags)} flag(s) for the reviewer." + (f" Report: {report}." if report else ""))
    typer.echo(format_cost_report(cost_report(tutor.store.conn, tutor.models, after_call_id=first_call)))
    typer.echo(f"Review and edit the file, then: tutor lesson approve {L.lesson_id}")


@app.command()
def run(
    lesson: str = typer.Option(..., "--lesson", help="A lesson_id in the lessons directory, or a lesson file."),
    learner: str = typer.Option(..., "--learner", help="Learner ID."),
    mode: Mode = MODE,
    allow_unreviewed: bool = typer.Option(False, "--allow-unreviewed",
                                          help="Run a lesson that has not been reviewed (testing only)."),
    no_fading: bool = typer.Option(False, "--no-fading",
                                   help="Start with the config's support, not the one fading sets (coach mode)."),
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
        support = None
        if mode == Mode.coach and not no_fading:
            support = support_for(tutor.store, learner.strip(), tutor.config)
            typer.echo(f"Support (fading): tier {support.tier.value}, start at hint level {support.start_hint_level}, "
                       f"probes before a hint {support.probes_before_hint}. Basis: {support.basis}.")
        _run(tutor, script, learner.strip(), mode, lambda: tutor.start(script, learner.strip(), mode, support))
    finally:
        tutor.store.conn.close()
        tutor.reader.close()


@app.command("next")
def next_lesson(
    learner: str = typer.Option(..., "--learner", help="Learner ID."),
    course: Path = COURSE,
    mode: Mode = MODE,
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the course's plan and the pick, and stop."),
    allow_unreviewed: bool = typer.Option(False, "--allow-unreviewed",
                                          help="Allow lessons that have not been reviewed (testing only)."),
    tutor_db: Path = TUTOR_DB,
    capture_db: Path = CAPTURE_DB,
) -> None:
    """The case sequencer's pick for the learner's next session (T7), then that session, interactively."""
    if mode == Mode.model:
        _fail("tutor next runs coach or assessment sessions; use tutor run for modeling mode.")
    if not learner.strip():
        _fail("The learner ID is empty.")
    learner = learner.strip()
    tutor = _build(tutor_db, capture_db)
    try:
        try:
            script_course = load_course(course or tutor.config.sequencer.course, tutor.config.lessons_dir,
                                        tutor.reader, allow_unreviewed)
        except CourseError as exc:
            _fail(str(exc))
        seq = Sequencer(script_course, tutor.reader, tutor.store, tutor.config)
        result = seq.next(learner, mode)
        if dry_run:
            typer.echo(seq.explain() + "\n")
        for note in result.notes:
            typer.echo(f"Note: {note}")
        if result.pick is None:
            typer.echo(f"Nothing left for learner {learner} in course {script_course.course_id}.")
            return
        pick = result.pick
        typer.echo(format_pick(learner, pick, mode) + "\n")
        if dry_run:
            return
        _run(tutor, pick.lesson, learner, mode, lambda: start_pick(tutor, script_course, pick, learner, mode))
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


def _run(tutor: TutorApp, script, learner: str, mode: Mode, start: Callable[[], tuple] | None = None) -> None:
    conn = tutor.store.conn
    first_call = conn.execute("SELECT COALESCE(MAX(call_id), 0) FROM llm_calls").fetchone()[0]
    echo_input = not sys.stdin.isatty()  # a piped or scripted session: show each message in the transcript
    session, result = start() if start else tutor.start(script, learner, mode)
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


@app.command("sim-course")
def sim_course(
    persona: str = typer.Option("all", "--persona", help="A persona from prompts/tutor/sim_personas.md, or all."),
    learners: int = typer.Option(1, "--learners", min=1, help="Simulated learners per persona."),
    first: int = typer.Option(1, "--first", min=1, help="Number of the first learner (learner IDs sim7-<persona>-<n>)."),
    course: Path = COURSE,
    no_memory: bool = typer.Option(False, "--no-memory",
                                   help="The simulated novice starts every session blank (Q41 a)."),
    max_sessions: int = typer.Option(None, "--max-sessions", min=1,
                                     help="Most sessions per learner (default: sequencer.sim_max_sessions)."),
    max_turns: int = typer.Option(None, "--max-turns", min=1, help="Most novice turns per session (default: sim_max_turns)."),
    allow_unreviewed: bool = typer.Option(False, "--allow-unreviewed",
                                          help="Allow lessons that have not been reviewed (testing only)."),
    quiet: bool = typer.Option(False, "--quiet", help="One line per session instead of the conversation."),
    tutor_db: Path = TUTOR_DB,
    capture_db: Path = CAPTURE_DB,
) -> None:
    """Run simulated learners session after session through the case sequencer (T7, Q41)."""
    personas = load_personas()
    names = list(personas) if persona == "all" else [persona]
    if unknown := [n for n in names if n not in personas]:
        _fail(f"Unknown persona {unknown[0]!r}; known: {', '.join(personas)}, or all.")
    tutor = _build(tutor_db, capture_db)
    try:
        try:
            script_course = load_course(course or tutor.config.sequencer.course, tutor.config.lessons_dir,
                                        tutor.reader, allow_unreviewed)
        except CourseError as exc:
            _fail(str(exc))
        first_call = tutor.store.last_call_id()
        for name in names:
            for index in range(first, first + learners):
                typer.echo(f"== learner {sim_learner_id(name, index)}")
                say = None if quiet else (lambda role, text: typer.echo(f"{'tutor' if role == 'tutor' else 'novice'}> "
                                                                        f"{text}\n"))
                show = (lambda p: typer.echo(f"-- {p.step.value}: {p.lesson.lesson_id} ({p.stages_text()}), "
                                             f"tier {p.support.tier.value}, start level {p.support.start_hint_level}"))
                runs = run_course_sim(tutor, script_course, name, index, Mode.coach, not no_memory, max_sessions,
                                      max_turns, personas, say, show)
                for r in runs:
                    outcomes = ", ".join(o["outcome"] for o in tutor.store.tp_outcomes(r.session_id)) or "none"
                    typer.echo(f"-> {r.session_id}: {r.stop_reason} after {r.novice_turns} novice turns; {outcomes}")
        typer.echo(format_cost_report(cost_report(tutor.store.conn, tutor.models, after_call_id=first_call)))
    finally:
        tutor.store.conn.close()
        tutor.reader.close()


@app.command("sim-course-report")
def sim_course_report(
    tutor_dbs: list[Path] = SIM_DBS,
    out: Path = REPORT_OUT,
) -> None:
    """Report on multi-session simulations: picks, starting support, outcomes, cost (T7)."""
    for db in tutor_dbs:
        if not db.exists():
            _fail(f"No tutor database at {db}.")
    cfg = load_tutor_config()
    models = load_models_config()
    rows = collect_course(tutor_dbs, models, cfg.lessons_dir)
    if not rows:
        _fail(f"No sequencer-picked sim sessions in {', '.join(str(d) for d in tutor_dbs)}.")
    header = ["# T7 multi-session simulations", "",
              f"Generated {datetime.now(UTC).date().isoformat()} by `tutor sim-course-report` from "
              + ", ".join(f"`{d.name}`" for d in tutor_dbs) + ".",
              (f"Config: fading_window_sessions {cfg.fading_window_sessions}, fading_majority {cfg.fading_majority}, "
               f"probes_before_hint {cfg.probes_before_hint}, turns_before_ladder {cfg.turns_before_ladder}, "
               f"sim_max_turns {cfg.sim_max_turns}, sim_max_sessions {cfg.sequencer.sim_max_sessions}.")]
    text = format_course_report(rows, header)
    if out:
        out.write_text(text + "\n", encoding="utf-8")
        typer.echo(f"Wrote {out}.")
    else:
        typer.echo(text)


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


REQUESTS_OUT = typer.Option(..., "--out", dir_okay=False, help="Where to write the novice-requests file (JSON).")


def _requests_embedder(store: TutorStore) -> Embedder:
    """Embeddings for `requests`, through the tutor database's cache and call log."""
    return CachedEmbedder(OpenAIEmbedder(load_models_config(), CallLogger(store.conn), agent="tutor.embeddings"),
                          store.conn)


@app.command("requests")
def requests(
    lesson: str = typer.Option(..., "--lesson", help="A lesson_id in the lessons directory, or a lesson file."),
    out: Path = REQUESTS_OUT,
    tutor_db: Path = TUTOR_DB,
    sessions: str = typer.Option("", "--sessions",
                                 help="Comma-separated session IDs (default: the sessions that ran this lesson "
                                      "at its version)."),
) -> None:
    """Write the lesson's "Not recorded in this case" requests, grouped, for `capture requests` (P4).
    Embeds the request texts (cached in the tutor database); no LLM calls."""
    script = load_lesson(_lesson_path(lesson))
    store = _open_store(tutor_db)
    try:
        chosen = [x.strip() for x in sessions.split(",") if x.strip()] or None
        for session_id in chosen or []:
            _session_or_fail(store, session_id)
        try:
            data = export_requests(store.conn, script, _requests_embedder(store),
                                   load_tutor_config().request_group_threshold, chosen)
        except NoRequestsError as e:
            _fail(f"Nothing to write: {e}.")
    finally:
        store.conn.close()
    out.write_text(dump_requests(data), encoding="utf-8")
    typer.echo(format_requests(data))
    typer.echo(f"Wrote {out}. Hand it to capture with: capture requests --case {data.case_id} --file {out}")


if __name__ == "__main__":
    app()
