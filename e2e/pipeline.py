"""T8: one run from a capture harness scenario to a combined report (PLAN §8; Q44-Q47).

Phases, in order; `run.json` in the run folder records how far a run got, so `e2e resume` picks up
at the first phase not done:

1. capture  -- the C6 harness on the scenario (first pass, then question rounds answered by the
               synthetic expert). Writes `capture.db`, `capture_report.md` (the harness report) and
               `capture_export.json` (`capture export` of the case).
2. compile  -- T6's compiler on the captured case. The lesson (`<case>_e2e`) is written into the run
               folder, never into `data/lessons/`, so a run cannot overwrite a reviewed lesson.
               Writes `compile_report.md`; LLM calls go to the run's `tutor.db`.
3. review   -- Q44 (a): the run stops until the lesson is reviewed (`reviewed: true`, set by
               `tutor lesson approve <lesson file> --capture-db <run>/capture.db` after reading and
               editing it). With `allow_unreviewed` the sessions run on the unreviewed lesson and the
               report says so on its first line. A lesson that fails its structural checks never runs.
4. sims     -- Q47 (a): each persona runs `sessions_per_persona` coach-mode sessions (T5's harness).
5. report   -- the combined report (`e2e.report`).

After a finished set of sessions, `e2e follow-up` (P4, Q51 a; e2e/follow_up.py) sends the set's "not
recorded" requests back to capture, asks the synthetic expert one requests-only round, recompiles the
lesson as the next version and clears the review, so the run stops for review again; `e2e resume` then
runs a new set of sessions on it.

The run folder holds everything a run made. Nothing here imports capture internals into the tutor:
this package sits beside both halves, and the tutor still reads capture only through
`capture.retrieval`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from capture.harness import load_scenario, run_harness, write_report
from capture.runtime import CaptureApp, build_capture
from capture.views import export_case
from core.config import REPO_ROOT
from core.embeddings import Embedder, OpenAIEmbedder
from tutor.compiler import (
    CompileError,
    LessonCompiler,
    default_lesson_id,
    format_compile_report,
)
from tutor.lesson import Lesson, check_lesson, load_lesson, save_lesson
from tutor.runtime import TutorApp, build_tutor
from tutor.schema import Mode
from tutor.sim import load_personas, run_sim

RUN_FILE = "run.json"
CAPTURE_DB, TUTOR_DB = "capture.db", "tutor.db"
CAPTURE_REPORT, COMPILE_REPORT, CAPTURE_EXPORT = "capture_report.md", "compile_report.md", "capture_export.json"
DEFAULT_RUNS_DIR = REPO_ROOT / "data/db/e2e"
DEFAULT_SESSIONS = 2  # Q47 (a): 5 personas x 2 sessions
LESSON_SUFFIX = "_e2e"


class E2EError(Exception):
    """A phase could not run; the message says why and what to do."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CapturePhase(_Model):
    finished: str
    last_call_id: int
    rounds: int
    questions: int
    hidden_items: int
    recovered_by_round: list[int]  # R0 (first pass) .. Rn
    recovered_items: list[str]  # at the last round


class CompilePhase(_Model):
    finished: str
    first_call_id: int  # calls after this one ...
    last_call_id: int  # ... up to this one are the compile's (in tutor.db)
    error: str = ""
    stages: int = 0
    checks: int = 0
    problems: int = 0
    flags: int = 0


class ReviewPhase(_Model):
    checked: str
    reviewed: bool  # false only when the sessions ran with allow_unreviewed
    lesson_version: int


class SimSession(_Model):
    persona: str
    run_index: int
    session_id: str
    stop_reason: str
    novice_turns: int


class SimsPhase(_Model):
    first_call_id: int
    last_call_id: int = 0
    finished: str = ""
    sessions: list[SimSession] = []
    lesson_version: int = 0  # the lesson version the set ran on (0: not recorded, before T8's Q49)


class FollowUpQA(_Model):
    question_id: str
    gap_id: str
    group_key: str  # the request group the gap is about
    question: str
    answered: bool = False
    passage_id: str = ""  # the synthetic expert's passage; "none": "I don't recall that."
    input_id: str = ""
    created: list[str] = []


class SupersededCompile(_Model):
    """A follow-up's recompile replaced before any session ran on it (`e2e follow-up --recompile`)."""

    compile: CompilePhase
    folder: str  # in the run folder: the superseded lesson, compile report and diff
    reason: str = ""


class FollowUpPhase(_Model):
    """P4: the novices' requests of one session set, back through capture into a recompiled lesson."""

    number: int
    after_set: int  # the session set whose requests went back (1 = the first set)
    lesson_version_before: int
    started: str
    sessions: list[str]
    requests_file: str  # in the run folder
    groups: int
    requests: int
    tutor_first_call_id: int  # tutor.db calls after this one are the export's and the recompile's
    input_id: str = ""  # the novice_requests input in capture.db
    gaps_opened: list[str] = []
    capture_first_call_id: int = 0  # capture.db calls after this one ...
    capture_last_call_id: int = 0  # ... up to this one are the follow-up round's (0: not finished)
    round_done: bool = False
    skipped: str = ""  # why the question writer asked nothing
    rejected_questions: int = 0
    questions: list[FollowUpQA] = []
    hidden_items: int = 0
    recovered_before: list[str] = []
    recovered_after: list[str] = []
    previous_lesson: str = ""  # the lesson before the recompile, kept in the run folder
    compile: CompilePhase | None = None
    compile_report: str = ""
    lesson_diff: str = ""
    superseded: list[SupersededCompile] = []
    finished: str = ""


class RunState(_Model):
    scenario: str  # the scenario directory, relative to the repo root when inside it
    scenario_name: str
    case_id: str
    lesson_id: str
    created: str
    rounds: int
    personas: list[str]
    sessions_per_persona: int
    max_turns: int | None = None
    allow_unreviewed: bool = False
    capture: CapturePhase | None = None
    compile: CompilePhase | None = None
    review: ReviewPhase | None = None
    sims: SimsPhase | None = None
    earlier_sims: list[SimsPhase] = []  # finished session sets kept by `resume --new-sessions` (Q49)
    follow_ups: list[FollowUpPhase] = []  # P4: `e2e follow-up`
    report: str = ""


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def shown(path: Path) -> str:
    """A path as the report and messages show it: relative to the repo root when inside it."""
    p = Path(path).resolve()
    return p.relative_to(REPO_ROOT).as_posix() if p.is_relative_to(REPO_ROOT) else str(path)


@dataclass
class Factories:
    """How a run builds its agents. The CLI uses the real ones; tests pass fakes."""
    capture: Callable[[Path], CaptureApp] = field(default=lambda db: build_capture(db))
    harness_embedder: Callable[[CaptureApp], Embedder] = field(
        default=lambda app: OpenAIEmbedder(app.models, app.call_log, agent="harness.embeddings"))
    tutor: Callable[[Path, Path], TutorApp] = field(default=lambda tutor_db, capture_db: build_tutor(tutor_db,
                                                                                                    capture_db))


@dataclass
class Run:
    folder: Path
    state: RunState

    # -- files -----------------------------------------------------------------

    @property
    def capture_db(self) -> Path:
        return self.folder / CAPTURE_DB

    @property
    def tutor_db(self) -> Path:
        return self.folder / TUTOR_DB

    @property
    def lesson_path(self) -> Path:
        return self.folder / f"{self.state.lesson_id}.json"

    def save(self) -> None:
        (self.folder / RUN_FILE).write_text(self.state.model_dump_json(indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, folder: str | Path) -> Run:
        folder = Path(folder)
        if not (folder / RUN_FILE).exists():
            raise E2EError(f"{folder} is not an end-to-end run folder (no {RUN_FILE}).")
        return cls(folder, RunState.model_validate_json((folder / RUN_FILE).read_text(encoding="utf-8")))

    @classmethod
    def create(cls, scenario_dir: str | Path, folder: str | Path | None = None, rounds: int | None = None,
               personas: list[str] | None = None, sessions: int = DEFAULT_SESSIONS, max_turns: int | None = None,
               allow_unreviewed: bool = False, rounds_default: int = 3) -> Run:
        scenario = load_scenario(scenario_dir)  # validates the scenario before anything is written
        known = load_personas()
        names = personas or list(known)
        if unknown := [n for n in names if n not in known]:
            raise E2EError(f"Unknown persona {unknown[0]!r}; known: {', '.join(known)}.")
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        folder = Path(folder) if folder else DEFAULT_RUNS_DIR / f"{scenario.story.scenario}_{stamp}"
        if folder.exists() and any(folder.iterdir()):
            raise E2EError(f"{folder} exists and is not empty; an end-to-end run needs a fresh folder.")
        folder.mkdir(parents=True, exist_ok=True)
        run = cls(folder, RunState(
            scenario=shown(Path(scenario_dir)), scenario_name=scenario.story.scenario, case_id=scenario.case_id,
            lesson_id=default_lesson_id(scenario.case_id) + LESSON_SUFFIX, created=now_iso(),
            rounds=rounds or rounds_default, personas=names, sessions_per_persona=sessions, max_turns=max_turns,
            allow_unreviewed=allow_unreviewed))
        run.save()
        return run

    def next_phase(self) -> str:
        s = self.state
        if s.capture is None:
            return "capture"
        if s.compile is None or s.compile.error:
            return "compile"
        if s.review is None:
            return "review"
        if s.sims is None or not s.sims.finished:
            return "sims"
        return "report"


# ---------------------------------------------------------------------------
# Phases
# ---------------------------------------------------------------------------


def capture_phase(run: Run, factories: Factories, log: Callable[[str], None] = print) -> None:
    if run.capture_db.exists():
        raise E2EError(f"{shown(run.capture_db)} exists but capture did not finish; start a new run "
                       "(the harness needs a fresh database).")
    scenario_dir = Path(run.state.scenario)
    scenario = load_scenario(scenario_dir if scenario_dir.is_absolute() else REPO_ROOT / scenario_dir)
    app = factories.capture(run.capture_db)
    try:
        cfg = app.config.harness
        result = run_harness(app, scenario, cfg, factories.harness_embedder(app), run.state.rounds,
                             str(run.capture_db), log=log)
        # Paths inside the repo are shown relative to it, as elsewhere in the reports.
        local = f"{REPO_ROOT}/"
        (run.folder / CAPTURE_REPORT).write_text(write_report(app, result, cfg).replace(local, ""), encoding="utf-8")
        (run.folder / CAPTURE_EXPORT).write_text(
            json.dumps(export_case(app.store, scenario.case_id), indent=2, ensure_ascii=False).replace(local, "")
            + "\n", encoding="utf-8")
        final = result.rounds[-1].recovery
        run.state.capture = CapturePhase(
            finished=now_iso(), last_call_id=result.rounds[-1].last_call_id, rounds=len(result.rounds) - 1,
            questions=len(result.qa), hidden_items=len(final),
            recovered_by_round=[sum(i.recovered for i in r.recovery) for r in result.rounds],
            recovered_items=[i.item_id for i in final if i.recovered])
        run.save()
    finally:
        app.store.conn.close()


def compile_phase(run: Run, factories: Factories, log: Callable[[str], None] = print) -> None:
    tutor = factories.tutor(run.tutor_db, run.capture_db)
    try:
        first = tutor.store.last_call_id()
        try:
            result = LessonCompiler(tutor.llm, tutor.reader, tutor.config, tutor.embedder).compile(
                run.state.case_id, run.state.lesson_id)
        except CompileError as e:
            problems = "; ".join(str(p) for p in e.problems)
            run.state.compile = CompilePhase(finished=now_iso(), first_call_id=first,
                                             last_call_id=tutor.store.last_call_id(),
                                             error=f"{e}" + (f" ({problems})" if problems else ""))
            run.save()
            raise E2EError(f"Compile stopped, nothing written: {run.state.compile.error}") from e
        save_lesson(result.lesson, run.lesson_path)
        (run.folder / COMPILE_REPORT).write_text(format_compile_report(result, shown(run.lesson_path)),
                                                 encoding="utf-8")
        L = result.lesson
        run.state.compile = CompilePhase(
            finished=now_iso(), first_call_id=first, last_call_id=tutor.store.last_call_id(), stages=len(L.stages),
            checks=sum(len(s.requestable_checks) for s in L.stages), problems=len(result.problems),
            flags=len(result.flags))
        run.save()
        log(f"compile: {L.lesson_id} v{L.version}, {len(L.stages)} stage(s), {run.state.compile.checks} checks, "
            f"{len(result.problems)} structural problem(s), {len(result.flags)} flag(s) for the reviewer")
    finally:
        tutor.store.conn.close()
        tutor.reader.close()


def latest_compile(run: Run) -> tuple[CompilePhase | None, Path]:
    """The compile that made the lesson file as it is now (a follow-up's recompile, or the first), and its
    report."""
    for f in reversed(run.state.follow_ups):
        if f.compile is not None and not f.compile.error:
            return f.compile, run.folder / f.compile_report
    return run.state.compile, run.folder / COMPILE_REPORT


def review_instructions(run: Run) -> str:
    folder = shown(run.folder)
    return "\n".join([
        f"The run stops here for your review (Q44 a). Lesson: {shown(run.lesson_path)}",
        f"Compile report (flags for the reviewer first): {shown(latest_compile(run)[1])}",
        "Read the lesson, edit it if needed, then approve it:",
        f"  tutor lesson approve {shown(run.lesson_path)} --capture-db {shown(run.capture_db)}",
        "Then run the sessions and write the report:",
        f"  e2e resume {folder}"])


def review_phase(run: Run, factories: Factories) -> bool:
    """True when the sessions may run: the lesson passes its structural checks and is reviewed (or the
    run allows an unreviewed lesson). Records the review in run.json."""
    if not run.lesson_path.exists():
        raise E2EError(f"No lesson at {shown(run.lesson_path)}.")
    lesson = load_lesson(run.lesson_path)
    tutor = factories.tutor(run.tutor_db, run.capture_db)
    try:
        problems = check_lesson(lesson, tutor.reader)
    finally:
        tutor.store.conn.close()
        tutor.reader.close()
    if problems:
        raise E2EError(f"{lesson.lesson_id} fails {len(problems)} structural check(s); fix the file, approve it, "
                       "then resume:\n" + "\n".join(f"  {p}" for p in problems))
    if not lesson.reviewed and not run.state.allow_unreviewed:
        return False
    run.state.review = ReviewPhase(checked=now_iso(), reviewed=lesson.reviewed, lesson_version=lesson.version)
    run.save()
    return True


def sim_learner(persona: str, index: int, set_number: int = 1) -> str:
    """The simulated learner of a session; a later set (`resume --new-sessions`) has learners of its own."""
    return f"sim-{persona}-{index}" + (f"-set{set_number}" if set_number > 1 else "")


def new_session_set(run: Run) -> None:
    """Keep the finished session set and start a new one (Q49: the lesson was edited after the sessions).
    The lesson is checked again before the new set runs."""
    if run.state.sims is None or not run.state.sims.finished:
        raise E2EError("No finished set of sessions to keep; use `e2e resume` to finish this one.")
    run.state.earlier_sims.append(run.state.sims)
    run.state.sims = None
    run.state.review = None
    run.save()


def sims_phase(run: Run, factories: Factories, log: Callable[[str], None] = print,
               on_message: Callable[[str, str], None] | None = None) -> None:
    lesson: Lesson = load_lesson(run.lesson_path)
    if run.state.review is None or (not lesson.reviewed and not run.state.allow_unreviewed):
        raise E2EError("The lesson has not been reviewed; approve it first.\n" + review_instructions(run))
    personas = load_personas()
    tutor = factories.tutor(run.tutor_db, run.capture_db)
    try:
        if run.state.sims is None:
            run.state.sims = SimsPhase(first_call_id=tutor.store.last_call_id(), lesson_version=lesson.version)
            run.save()
        done = {(s.persona, s.run_index) for s in run.state.sims.sessions}
        set_number = len(run.state.earlier_sims) + 1
        for persona in run.state.personas:
            for index in range(1, run.state.sessions_per_persona + 1):
                if (persona, index) in done:
                    continue
                log(f"== {persona} #{index}")
                learner = sim_learner(persona, index, set_number)
                result = run_sim(tutor, lesson, persona, index, Mode.coach, run.state.max_turns, personas, on_message,
                                 start=lambda learner=learner: tutor.start(lesson, learner, Mode.coach))
                run.state.sims.sessions.append(SimSession(persona=persona, run_index=index,
                                                          session_id=result.session_id,
                                                          stop_reason=result.stop_reason,
                                                          novice_turns=result.novice_turns))
                run.save()
                log(f"-> {result.session_id}: {result.stop_reason} after {result.novice_turns} novice turns")
        run.state.sims.last_call_id = tutor.store.last_call_id()
        run.state.sims.finished = now_iso()
        run.save()
    finally:
        tutor.store.conn.close()
        tutor.reader.close()


def advance(run: Run, factories: Factories, report_path: Path | None = None,
            log: Callable[[str], None] = print, on_message: Callable[[str, str], None] | None = None) -> str:
    """Run phases from the first one not done. Returns "stopped_for_review" or "done". When the compile
    fails, or (with allow_unreviewed) the lesson fails its structural checks, the report is still written
    (what ran, and why it stopped), then the error is raised."""
    from e2e.report import write_combined_report  # the report reads the finished phases

    if run.next_phase() == "capture":
        log(f"capture: {run.state.scenario}, {run.state.rounds} round(s)")
        capture_phase(run, factories, log)
    if run.next_phase() == "compile":
        try:
            compile_phase(run, factories, log)
        except E2EError:
            log(f"report (capture only): {shown(write_combined_report(run, factories, report_path))}")
            raise
    if run.next_phase() == "review":
        try:
            reviewed = review_phase(run, factories)
        except E2EError:
            if run.state.allow_unreviewed:  # no one is there to fix the file: the report says why it stopped
                log(f"report (no sessions): {shown(write_combined_report(run, factories, report_path))}")
            raise
        if not reviewed:
            return "stopped_for_review"
    if run.next_phase() == "sims":
        sims_phase(run, factories, log, on_message)
    path = write_combined_report(run, factories, report_path)
    log(f"report: {shown(path)}")
    return "done"
