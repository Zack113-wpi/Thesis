"""The workbench's engine (U2, Q60): capture, lessons and the tutor chat behind one object per browser
session. The pages (workbench/app.py) only call these methods and show the text and data they return.

Streamlit runs the page script again on every click, in a thread of its own. A sqlite connection may be
used only in the thread that opened it, and a tutor session cannot be rebuilt from its database. So a
`Workbench` keeps one worker thread, and every database and LLM object is made and used in it.

Nothing here decides anything the CLI does not: ingest, rounds and answers go through the capture
pipeline; compile, review sheet and approve through the tutor's compiler, review and structural checks;
each chat message through `TutorSession.step`. What is new is how lesson files are replaced (a recompile
makes the next version and keeps the old file, as `e2e` does) and that a session records whether its
lesson had been reviewed (Q62, in the tutor store).
"""

from __future__ import annotations

import dataclasses
import shutil
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

from capture.config import load_capture_config
from capture.documents import DocumentError, extract_text
from capture.pipeline import EmbedderMismatch
from capture.retrieval import UnknownCaseError
from capture.runtime import CaptureApp, build_capture
from capture.schema import NONE
from capture.views import (
    answer_report,
    gaps_text,
    ingest_report,
    round_report,
    show_text,
)
from core.config import REPO_ROOT, resolve_path
from core.costs import cost_report, format_cost_report
from core.embeddings import Embedder
from core.llm import Backend
from tutor.classifier import ClassifierFailed
from tutor.compiler import (
    CompileError,
    LessonCompiler,
    default_lesson_id,
    format_compile_report,
)
from tutor.config import load_tutor_config
from tutor.fading import support_for
from tutor.lesson import Lesson, check_lesson, load_lesson, save_lesson
from tutor.review import find_compile_report, local_compile_report, review_sheet
from tutor.runtime import TutorApp, build_tutor
from tutor.schema import Mode
from tutor.session import TurnResult, TutorSession

T = TypeVar("T")

KINDS = ("document", "transcript")


class WorkbenchError(Exception):
    """Something the person can fix (a missing case, an existing file, a lesson that fails its checks).
    The pages show the message; anything else is a bug and shows as one."""


def shown(path: str | Path) -> str:
    """A path relative to the repo when it is inside it, else the path as given (the person's own)."""
    p = Path(path)
    try:
        return p.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(p)


# ---------------------------------------------------------------------------
# What the pages get back
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Paths:
    capture_db: Path
    tutor_db: Path
    lessons_dir: Path

    @classmethod
    def defaults(cls) -> Paths:
        """From config/capture.yaml and config/tutor.yaml."""
        tutor = load_tutor_config()
        return cls(resolve_path(load_capture_config().db_path), resolve_path(tutor.tutor_db),
                   resolve_path(tutor.lessons_dir))

    @classmethod
    def of(cls, capture_db: str, tutor_db: str, lessons_dir: str) -> Paths:
        """From what the person typed: relative paths are relative to the repo, as in config."""
        return cls(resolve_path(capture_db.strip()), resolve_path(tutor_db.strip()), resolve_path(lessons_dir.strip()))


@dataclass(frozen=True)
class Done:
    """What one capture or lesson action did (the CLI's text) and what its LLM calls cost."""
    text: str
    cost: str


@dataclass(frozen=True)
class QuestionView:
    question_id: str
    round: int
    rank: int
    gap_id: str
    rule: str
    text: str
    answers: int  # answers already given (an answer can be added to)


@dataclass(frozen=True)
class CaseView:
    case_id: str
    records: int
    summary: str
    overview: str  # show_text: counts, summary and the timeline
    gaps: str
    pending: list[QuestionView]


@dataclass(frozen=True)
class LessonInfo:
    lesson_id: str
    version: int
    case_id: str
    reviewed: bool
    path: Path
    stages: int
    checks: int

    @property
    def label(self) -> str:
        return (f"{self.lesson_id} v{self.version} · case {self.case_id} · "
                + ("reviewed" if self.reviewed else "NOT reviewed"))


@dataclass(frozen=True)
class Review:
    lesson: LessonInfo
    problems: list[str]
    sheet: str  # markdown
    compile_report: str = ""  # the lesson's compile report (markdown: flags and similarity hits), if found
    compile_report_path: str = ""


@dataclass(frozen=True)
class TurnInfo:
    """Behind the scenes of one tutor turn: what code decided, and what the classifier read."""
    turn: int
    rule: str
    moves: list[str]
    phase: str
    stage_id: str
    hint_level: int
    reading: list[str]  # the classifier's labels; empty for the opening turn
    summary_version: int | None = None


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "tutor", "novice" or "note" (the workbench's own line, not the tutor's)
    text: str
    info: TurnInfo | None = None


@dataclass(frozen=True)
class ChatView:
    session_id: str
    lesson: LessonInfo
    learner_id: str
    mode: str
    support: str  # the fading line, or "" when fading is off or the mode is not coach
    messages: list[ChatMessage]
    ended: bool
    cost: str


@dataclass
class Builders:
    """How the capture and tutor apps are made. The workbench uses the real API; tests pass a fake
    backend and an offline embedder."""
    backend: Backend | None = None
    embedder: Callable[[], Embedder] | None = None

    def capture(self, path: Path) -> CaptureApp:
        return build_capture(path, backend=self.backend, embedder=self.embedder() if self.embedder else None)

    def tutor(self, tutor_db: Path, capture_db: Path) -> TutorApp:
        return build_tutor(tutor_db, capture_db, backend=self.backend,
                           embedder=self.embedder() if self.embedder else None)


@dataclass
class _Chat:
    session: TutorSession
    lesson: LessonInfo
    learner_id: str
    mode: Mode
    fading: bool
    allow_unreviewed: bool
    support: str
    first_call: int
    messages: list[ChatMessage] = field(default_factory=list)


# ---------------------------------------------------------------------------
# The workbench
# ---------------------------------------------------------------------------


class Workbench:
    def __init__(self, paths: Paths | None = None, builders: Builders | None = None):
        self.paths = paths or Paths.defaults()
        self._builders = builders or Builders()
        self._worker: int | None = None
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="workbench", initializer=self._mark_worker)
        self._capture: CaptureApp | None = None
        self._tutor: TutorApp | None = None
        self._chat: _Chat | None = None

    def _mark_worker(self) -> None:
        self._worker = threading.get_ident()

    def _do(self, fn: Callable[..., T], *args, **kwargs) -> T:
        """Run `fn` in the worker thread and wait for it (directly, when already in it)."""
        if threading.get_ident() == self._worker:
            return fn(*args, **kwargs)
        return self._pool.submit(fn, *args, **kwargs).result()

    # -- lifecycle ---------------------------------------------------------------

    def set_paths(self, paths: Paths) -> None:
        """Point the workbench at other files. The open databases are closed and the chat ends (its
        session stays in the tutor database as it is)."""
        if paths != self.paths:
            self._do(self._close_apps)
            self.paths = paths

    def close(self) -> None:
        self._do(self._close_apps)
        self._pool.shutdown(wait=True)

    def _close_apps(self) -> None:
        self._chat = None
        if self._tutor is not None:
            self._tutor.store.conn.close()
            self._tutor.reader.close()
            self._tutor = None
        if self._capture is not None:
            self._capture.store.conn.close()
            self._capture = None

    def _cap(self) -> CaptureApp:
        if self._capture is None:
            self._capture = self._builders.capture(self.paths.capture_db)
        return self._capture

    def _tut(self) -> TutorApp:
        if self._tutor is None:
            self._cap()  # makes capture.db if it is new: the tutor opens it read-only
            self._tutor = self._builders.tutor(self.paths.tutor_db, self.paths.capture_db)
        return self._tutor

    # -- capture -----------------------------------------------------------------

    def cases(self) -> list[str]:
        return self._do(self._cases)

    def _cases(self) -> list[str]:
        rows = self._cap().store.conn.execute(
            "SELECT case_id FROM records UNION SELECT case_id FROM inputs ORDER BY case_id").fetchall()
        return [r["case_id"] for r in rows]

    def case_view(self, case_id: str) -> CaseView:
        return self._do(self._case_view, case_id)

    def _case_view(self, case_id: str) -> CaseView:
        store = self._cap().store
        summary = store.get_summary(case_id)
        pending = []
        for q in store.pending_questions(case_id):
            gap = store.get_gap(q.gap_id)
            pending.append(QuestionView(q.question_id, q.round, q.rank, gap.gap_id, gap.rule.value, q.text,
                                        len(store.answer_inputs(q.question_id))))
        return CaseView(case_id, len(store.get_case_records(case_id)), summary.text if summary else "",
                        show_text(store, case_id), gaps_text(store, case_id), pending)

    def ingest(self, case_id: str, kind: str, *, text: str = "", file_name: str = "",
               data: bytes | None = None) -> Done:
        """Pasted text, or an uploaded .txt/.md/.pdf/.docx file (only its text is kept)."""
        case_id = _case_id(case_id)
        if kind not in KINDS:
            raise WorkbenchError(f"The kind is {kind!r}; use document or transcript.")
        if data is not None:
            try:
                body = extract_text(file_name, data)
            except DocumentError as e:
                raise WorkbenchError(str(e)) from None
            source = f"upload:{file_name}"
        else:
            body, source = text.replace("\r\n", "\n").strip(), NONE
            if not body:
                raise WorkbenchError("There is no text to add.")
        return self._do(self._ingest, case_id, kind, body, source)

    def _ingest(self, case_id: str, kind: str, body: str, source: str) -> Done:
        capture = self._cap()
        try:
            result = capture.pipeline.ingest(case_id, body, kind, source_path=source)
        except EmbedderMismatch as e:
            raise WorkbenchError(str(e)) from None
        return Done(ingest_report(capture.store, case_id, result),
                    format_cost_report(cost_report(capture.store.conn, capture.models, input_id=result.input_id)))

    def new_round(self, case_id: str, requests_only: bool = False) -> Done:
        """The next round of questions for the expert (the turning-point detector first, as in the CLI);
        `requests_only` is P4's follow-up round from the novices' requests."""
        return self._do(self._new_round, _case_id(case_id), requests_only)

    def _new_round(self, case_id: str, requests_only: bool) -> Done:
        capture = self._cap()
        if not capture.store.get_case_records(case_id):
            raise WorkbenchError(f"Case {case_id!r} has no records yet; add a document or transcript first.")
        start = capture.store.conn.execute("SELECT COALESCE(MAX(call_id), 0) FROM llm_calls").fetchone()[0]
        pipeline = capture.pipeline
        try:
            result = pipeline.follow_up_round(case_id) if requests_only else pipeline.new_round(case_id)
        except EmbedderMismatch as e:
            raise WorkbenchError(str(e)) from None
        return Done(round_report(capture.store, result),
                    format_cost_report(cost_report(capture.store.conn, capture.models, after_call_id=start)))

    def answer(self, case_id: str, question_id: str, text: str) -> Done:
        body = text.replace("\r\n", "\n").strip()
        if not body:
            raise WorkbenchError("The answer is empty.")
        return self._do(self._answer, _case_id(case_id), question_id, body)

    def _answer(self, case_id: str, question_id: str, body: str) -> Done:
        capture = self._cap()
        q = capture.store.get_question(question_id)
        if q is None or q.case_id != case_id:
            raise WorkbenchError(f"{question_id!r} is not a question in case {case_id!r}.")
        note = (f"Note: {question_id} already had an answer; this one is added to it.\n"
                if capture.store.answer_inputs(question_id) else "")
        try:
            result = capture.pipeline.answer(case_id, question_id, body, source_path=NONE)
        except EmbedderMismatch as e:
            raise WorkbenchError(str(e)) from None
        return Done(note + answer_report(capture.store, q, result),
                    format_cost_report(cost_report(capture.store.conn, capture.models, input_id=result.input_id)))

    def capture_costs(self, case_id: str | None = None) -> str:
        return self._do(lambda: format_cost_report(cost_report(self._cap().store.conn, self._cap().models,
                                                               case_id=case_id)))

    # -- lessons -----------------------------------------------------------------

    def lessons(self) -> list[LessonInfo]:
        """The lessons in the lessons folder (other JSON files, like a capture export, are skipped)."""
        out = []
        for path in sorted(self.paths.lessons_dir.glob("*.json")):
            try:
                out.append(_info(load_lesson(path), path))
            except (ValueError, OSError):
                continue
        return out

    def compile(self, case_id: str, lesson_id: str = "", replace: bool = False) -> tuple[LessonInfo, Done]:
        """Compile a case into a lesson (`reviewed: false`), as `tutor compile` does. Replacing an existing
        lesson file makes the next version and keeps the old file in `lesson_v<n>/` next to it."""
        case_id = _case_id(case_id)
        lid = lesson_id.strip() or default_lesson_id(case_id)
        path = self.paths.lessons_dir / f"{lid}.json"
        if path.exists() and not replace:
            raise WorkbenchError(f"{shown(path)} exists. Tick 'replace it' to make the next version (the old file "
                                 f"is kept), or give another lesson ID.")
        return self._do(self._compile, case_id, lid, path)

    def _compile(self, case_id: str, lid: str, path: Path) -> tuple[LessonInfo, Done]:
        tutor = self._tut()
        first = tutor.store.last_call_id()

        def cost() -> str:
            return format_cost_report(cost_report(tutor.store.conn, tutor.models, after_call_id=first))

        try:
            result = LessonCompiler(tutor.llm, tutor.reader, tutor.config, tutor.embedder).compile(case_id, lid)
        except UnknownCaseError:
            raise WorkbenchError(f"No case {case_id!r} in the capture database.") from None
        except CompileError as e:
            raise WorkbenchError("\n".join([f"Compile stopped, nothing written: {e}",
                                            *(f"  {p}" for p in e.problems), "", cost()])) from None
        lesson, kept = result.lesson, None
        if path.exists():
            old = _load_or_none(path)
            version = old.version + 1 if old else 1
            lesson = lesson.model_copy(update={"version": version})
            kept = _keep(path, old.version if old else 0)
            result = dataclasses.replace(result, lesson=lesson)
        save_lesson(lesson, path)
        report = format_compile_report(result, shown(path))
        report_path = _report_path(path, lesson.version)
        report_path.write_text(report, encoding="utf-8")
        head = (f"{lesson.lesson_id} v{lesson.version} written to {shown(path)} (reviewed: false): "
                f"{len(lesson.stages)} stage(s), {sum(len(s.requestable_checks) for s in lesson.stages)} checks; "
                f"{len(result.problems)} structural problem(s), {len(result.flags)} flag(s) for the reviewer. "
                f"Compile report: {shown(report_path)}.")
        if kept:
            head += f"\nThe version it replaces is kept as {shown(kept)}."
        return _info(lesson, path), Done(head + "\n\n" + report, cost())

    def review(self, path: Path) -> Review:
        """The structural checks and the review sheet (P2) for a lesson file. No LLM calls."""
        return self._do(self._review, Path(path))

    def _review(self, path: Path) -> Review:
        tutor = self._tut()
        lesson = load_lesson(path)
        problems = [str(p) for p in check_lesson(lesson, tutor.reader)]
        report = _find_report(path, lesson)
        sheet = review_sheet(lesson, tutor.reader, shown(path), shown(self.paths.capture_db), report)
        text = ""
        if report:
            file = Path(report) if Path(report).is_absolute() else REPO_ROOT / report
            text = file.read_text(encoding="utf-8") if file.is_file() else ""
        return Review(_info(lesson, path), problems, sheet, text, report or "")

    def approve(self, path: Path) -> str:
        """Set `reviewed: true` once the lesson passes its structural checks (as `tutor lesson approve`)."""
        return self._do(self._approve, Path(path))

    def _approve(self, path: Path) -> str:
        lesson = load_lesson(path)
        if lesson.reviewed:
            return f"{lesson.lesson_id} v{lesson.version} is already reviewed."
        problems = check_lesson(lesson, self._tut().reader)
        if problems:
            head = f"{lesson.lesson_id} not approved: {len(problems)} problem(s). Fix them in the file, then approve again."
            raise WorkbenchError("\n".join([head, *(str(p) for p in problems)]))
        save_lesson(lesson.model_copy(update={"reviewed": True}), path)
        return f"{lesson.lesson_id} v{lesson.version} approved: reviewed is now true ({shown(path)})."

    # -- tutor chat --------------------------------------------------------------

    def start_chat(self, path: Path, learner_id: str, mode: str = "coach", fading: bool = True,
                   allow_unreviewed: bool = False) -> ChatView:
        """A new tutoring session. An unreviewed lesson runs only with `allow_unreviewed` (Q62: "try before
        approving"); the session records that its lesson was not reviewed."""
        learner = learner_id.strip()
        if not learner:
            raise WorkbenchError("The learner ID is empty.")
        try:
            m = Mode(mode)
        except ValueError:
            raise WorkbenchError(f"Unknown mode {mode!r}; use coach, model or assessment.") from None
        return self._do(self._start_chat, Path(path), learner, m, fading, allow_unreviewed)

    def _start_chat(self, path: Path, learner: str, mode: Mode, fading: bool, allow_unreviewed: bool) -> ChatView:
        tutor = self._tut()
        lesson = load_lesson(path)
        if not lesson.reviewed and not allow_unreviewed:
            raise WorkbenchError(f"{lesson.lesson_id} v{lesson.version} has not been reviewed. Approve it on the "
                                 f"Lesson page, or tick 'Try before approving' to run it for testing.")
        problems = check_lesson(lesson, tutor.reader)
        if problems:
            head = f"{lesson.lesson_id} fails {len(problems)} structural check(s); fix it before running it."
            raise WorkbenchError("\n".join([head, *(str(p) for p in problems)]))
        support, line = None, ""
        if mode == Mode.coach and fading:
            support = support_for(tutor.store, learner, tutor.config)
            line = (f"Support (fading): tier {support.tier.value}, start at hint level {support.start_hint_level}, "
                    f"probes before a hint {support.probes_before_hint}. Basis: {support.basis}.")
        first = tutor.store.last_call_id()
        session, result = tutor.start(lesson, learner, mode, support)
        self._chat = _Chat(session, _info(lesson, path), learner, mode, fading, allow_unreviewed, line, first)
        self._chat.messages.append(ChatMessage("tutor", result.text or "", _turn_info(session, result)))
        return self._chat_view()

    def send(self, message: str) -> ChatView:
        """One novice message, through `TutorSession.step`. A message the classifier could not read is
        noted and nothing else changes (as in `tutor run`)."""
        text = message.strip()
        if not text:
            raise WorkbenchError("The message is empty.")
        return self._do(self._send, text)

    def _send(self, text: str) -> ChatView:
        chat = self._need_chat()
        if chat.session.state.ended:
            raise WorkbenchError("This session has ended. Reset the chat to start a new one.")
        chat.messages.append(ChatMessage("novice", text))
        try:
            result = chat.session.step(text)
        except ClassifierFailed:
            chat.messages.append(ChatMessage("note", "The tutor couldn't read that message (the classifier failed "
                                                     "twice). Nothing changed; please send it again."))
            return self._chat_view()
        chat.messages.append(ChatMessage("tutor", result.text or "", _turn_info(chat.session, result)))
        if chat.session.state.ended:
            chat.messages.append(ChatMessage("note", f"Session {chat.session.session_id} ended."))
        return self._chat_view()

    def reset_chat(self) -> ChatView:
        """A new session with the same lesson, learner and settings. The old one stays in the tutor database
        as it was (like /quit in `tutor run`). The lesson file is read again, so an edit shows."""
        return self._do(self._reset_chat)

    def _reset_chat(self) -> ChatView:
        chat = self._need_chat()
        return self._start_chat(chat.lesson.path, chat.learner_id, chat.mode, chat.fading, chat.allow_unreviewed)

    def end_chat(self) -> None:
        """Leave the chat (the session stays in the tutor database as it is)."""
        self._do(setattr, self, "_chat", None)

    def chat(self) -> ChatView | None:
        return self._do(lambda: self._chat_view() if self._chat else None)

    def _need_chat(self) -> _Chat:
        if self._chat is None:
            raise WorkbenchError("No chat is running. Start one first.")
        return self._chat

    def _chat_view(self) -> ChatView:
        chat = self._need_chat()
        tutor = self._tut()
        cost = format_cost_report(cost_report(tutor.store.conn, tutor.models, after_call_id=chat.first_call))
        return ChatView(chat.session.session_id, chat.lesson, chat.learner_id, chat.mode.value, chat.support,
                        list(chat.messages), chat.session.state.ended, cost)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _case_id(case_id: str) -> str:
    cid = case_id.strip()
    if not cid:
        raise WorkbenchError("The case ID is empty.")
    return cid


def _info(lesson: Lesson, path: Path) -> LessonInfo:
    return LessonInfo(lesson.lesson_id, lesson.version, lesson.case_id, lesson.reviewed, Path(path),
                      len(lesson.stages), sum(len(s.requestable_checks) for s in lesson.stages))


def _load_or_none(path: Path) -> Lesson | None:
    try:
        return load_lesson(path)
    except (ValueError, OSError):
        return None


def _keep(path: Path, version: int) -> Path:
    """Move a lesson file that is being replaced to `lesson_v<n>/<file>` next to it (a numbered folder if
    that one is taken), with its compile report if it has one."""
    base = path.parent / f"lesson_v{version}"
    folder, n = base, 1
    while (folder / path.name).exists():
        n += 1
        folder = path.parent / f"{base.name}_{n}"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), folder / path.name)
    report = _report_path(path, version)
    if report.exists():
        shutil.move(str(report), folder / report.name)
    return folder / path.name


def _report_path(path: Path, version: int) -> Path:
    """Where the workbench writes a lesson's compile report: next to the lesson, one per version."""
    return path.parent / f"{path.stem}_compile_report_v{version}.md"


def _find_report(path: Path, lesson: Lesson) -> str | None:
    own = _report_path(path, lesson.version)
    if own.exists():
        return shown(own)
    local = local_compile_report(path, lesson.version)
    return shown(local) if local else find_compile_report(lesson.lesson_id, REPO_ROOT / "reports")


def _turn_info(session: TutorSession, result: TurnResult) -> TurnInfo:
    state = session.state
    reading: list[str] = []
    if result.classification is not None:
        out = result.classification.output
        reading.append(f"move: {out.move_type.value}")
        reading += [f"{c.change_type.value}: {c.content}" for c in out.changes]
        tp = out.tp_comparison
        parts = {"accounts for the trigger": tp.accounts_for_trigger.value, "frame match": tp.frame_match.value,
                 "survival": tp.survival_response.value}
        shown_parts = [f"{k} {v}" for k, v in parts.items() if v != "not_applicable"]
        if shown_parts:
            reading.append("turning point: " + ", ".join(shown_parts))
    return TurnInfo(result.turn, result.rule, list(result.moves), state.phase.value, state.stage_id,
                    state.hint_level.get(state.stage_id, 0), reading, result.summary_version)
