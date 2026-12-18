"""The workbench's pages (U2, Q60): Capture, Lesson and Tutor, switched from the sidebar.

Start it with `workbench` (or `streamlit run workbench/app.py`). Every action goes through
`workbench.service.Workbench`, which keeps the databases and the running chat for this browser tab;
this file only lays out widgets and shows what the service returns.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from typing import TypeVar

import streamlit as st

from tutor.compiler import default_lesson_id
from workbench.service import (
    KINDS,
    ChatMessage,
    ChatView,
    Done,
    LessonInfo,
    Paths,
    Workbench,
    WorkbenchError,
    shown,
)

T = TypeVar("T")

PAGES = ("Capture", "Lesson", "Tutor")
MODES = ("coach", "model", "assessment")
NEW_CASE = "+ New case"


def md(text: str) -> str:
    """Text for st.markdown, shown as written: a dollar sign would start LaTeX, and underscores in labels
    like new_hypothesis would turn into italics."""
    return text.replace("\\", "\\\\").replace("$", "\\$").replace("_", "\\_")


def initial_paths(argv: list[str]) -> Paths:
    """The files to start with: the launcher's --capture-db, --tutor-db and --lessons-dir, else config."""
    parser = argparse.ArgumentParser(add_help=False)
    for flag in ("--capture-db", "--tutor-db", "--lessons-dir"):
        parser.add_argument(flag)
    args, _ = parser.parse_known_args(argv)
    d = Paths.defaults()
    return Paths.of(args.capture_db or str(d.capture_db), args.tutor_db or str(d.tutor_db),
                    args.lessons_dir or str(d.lessons_dir))


def workbench() -> Workbench:
    """This tab's workbench (tests put one in session_state before the first run)."""
    if "workbench" not in st.session_state:
        st.session_state["workbench"] = Workbench(initial_paths(sys.argv[1:]))
    return st.session_state["workbench"]


def attempt(action: Callable[..., T], *args, spinner: str = "Working...", **kwargs) -> T | None:
    """Run one workbench action; a WorkbenchError is shown as an error and gives None."""
    try:
        with st.spinner(spinner):
            return action(*args, **kwargs)
    except WorkbenchError as e:
        st.error(str(e))
        return None


def show_done(done: Done, title: str) -> None:
    """A one-line outcome; the full report and the cost fold away (the tabs below show the case)."""
    st.success(f"{title} {md(done.text.splitlines()[0])}")
    total = done.cost.strip().splitlines()[-1] if done.cost.strip() else ""
    with st.expander(f"What it did · {total}" if total else "What it did"):
        st.code(done.text, language=None, wrap_lines=True)
        st.code(done.cost, language=None)


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------


def sidebar(wb: Workbench) -> str:
    st.sidebar.title("Workbench")
    page = st.sidebar.radio("Page", PAGES, key="page")
    with st.sidebar.expander("Files"):
        p = wb.paths
        capture_db = st.text_input("Capture database", shown(p.capture_db), key="path_capture")
        tutor_db = st.text_input("Tutor database", shown(p.tutor_db), key="path_tutor")
        lessons_dir = st.text_input("Lessons folder", shown(p.lessons_dir), key="path_lessons")
        st.caption("Relative paths are inside the project folder. Changing them ends a running chat.")
        if st.button("Use these files", key="use_paths"):
            wb.set_paths(Paths.of(capture_db, tutor_db, lessons_dir))
            for key in ("capture_done", "lesson_done", "approve_done"):
                st.session_state.pop(key, None)
            st.rerun()
    st.sidebar.caption("Capture: give the expert's documents and answers. Lesson: compile a case and approve it. "
                       "Tutor: chat with the tutor as a novice.")
    return page


# ---------------------------------------------------------------------------
# Capture
# ---------------------------------------------------------------------------


def capture_page(wb: Workbench) -> None:
    st.header("Capture")
    st.caption("Add the expert's documents and interview transcripts to a case, then let the capture agent ask "
               "the expert about what is missing. Everything goes into the capture database.")
    cases = wb.cases()
    picked = st.selectbox("Case", [*cases, NEW_CASE], key="capture_case")
    case_id = st.text_input("New case ID", key="new_case_id",
                            placeholder="for example pump-p101") if picked == NEW_CASE else picked
    if not case_id:
        st.info("Name the new case to start it.")
        return

    view = wb.case_view(case_id)
    done = st.session_state.get("capture_done")
    if done and done[0] == case_id:
        show_done(done[2], done[1])

    add, questions, case, gaps, costs = st.tabs(["Add text or a document", "Questions for the expert", "Case",
                                                 "Gaps", "Costs"])
    with add:
        kind = st.radio("Kind", KINDS, horizontal=True, key="ingest_kind",
                        help="A document (report, log, procedure) or an interview transcript with the expert.")
        upload = st.file_uploader("A file (.txt, .md, .pdf or .docx; only its text is kept)",
                                  type=["txt", "md", "pdf", "docx"], key="ingest_file")
        pasted = st.text_area("Or paste the text", height=200, key="ingest_text")
        if st.button("Add to the case", type="primary", key="ingest_go"):
            if upload is not None:
                result = attempt(wb.ingest, case_id, kind, file_name=upload.name, data=upload.getvalue(),
                                 spinner="Reading it and extracting records (this can take a minute)...")
            else:
                result = attempt(wb.ingest, case_id, kind, text=pasted,
                                 spinner="Extracting records (this can take a minute)...")
            if result:
                st.session_state["capture_done"] = (case_id, "Added to the case.", result)
                st.rerun()

    with questions:
        if not view.records:
            st.info("The case has no records yet: add a document or transcript first.")
        if view.pending:
            st.write(f"{len(view.pending)} question(s) waiting for the expert's answer.")
        for q in view.pending:
            with st.container(border=True):
                st.markdown(f"**{q.question_id}** · round {q.round}, rank {q.rank} · gap {q.gap_id} ({q.rule})"
                            + (f" · {q.answers} answer(s) so far" if q.answers else ""))
                st.markdown(md(q.text))
                answer = st.text_area("The expert's answer", key=f"answer_{q.question_id}", height=100)
                if st.button("Send the answer", key=f"send_{q.question_id}"):
                    result = attempt(wb.answer, case_id, q.question_id, answer, spinner="Merging the answer...")
                    if result:
                        st.session_state["capture_done"] = (case_id, f"Answer to {q.question_id} added.", result)
                        st.session_state.pop(f"answer_{q.question_id}", None)
                        st.rerun()
        if view.records:
            st.divider()
            requests_only = st.checkbox("Only from the novices' requests (P4 follow-up round)", key="requests_only")
            label = "Write the next round of questions" + (" anyway" if view.pending else "")
            if st.button(label, key="new_round"):
                result = attempt(wb.new_round, case_id, requests_only,
                                 spinner="Looking for gaps and writing questions...")
                if result:
                    st.session_state["capture_done"] = (case_id, "New round written.", result)
                    st.rerun()

    with case:
        if view.summary:
            st.subheader("Summary")
            st.markdown(md(view.summary))
        st.code(view.overview, language=None, wrap_lines=True)
    with gaps:
        st.code(view.gaps, language=None, wrap_lines=True)
    with costs:
        st.code(wb.capture_costs(case_id), language=None)


# ---------------------------------------------------------------------------
# Lesson
# ---------------------------------------------------------------------------


def lesson_page(wb: Workbench) -> None:
    st.header("Lesson")
    st.caption("Compile a captured case into a lesson for the tutor, read its review sheet, and approve it.")
    compile_section(wb)
    st.divider()
    review_section(wb)


def compile_section(wb: Workbench) -> None:
    st.subheader("Compile a case")
    cases = wb.cases()
    if not cases:
        st.info("The capture database has no cases yet. Add one on the Capture page.")
        return
    case_id = st.selectbox("Case", cases, key="compile_case")
    lesson_id = st.text_input("Lesson ID", key="compile_lesson_id", placeholder=default_lesson_id(case_id),
                              help="Leave it empty to use the case ID.")
    replace = st.checkbox("Replace it if it exists (it becomes the next version; the old file is kept)",
                          key="compile_replace")
    if st.button("Compile", type="primary", key="compile_go"):
        result = attempt(wb.compile, case_id, lesson_id, replace, spinner="Compiling (about a minute)...")
        if result:
            st.session_state["lesson_done"] = result
            st.session_state["review_pick"] = str(result[0].path)
            st.rerun()
    done = st.session_state.get("lesson_done")
    if done:
        _, out = done
        head, _, report = out.text.partition("\n\n")
        st.success(head)
        with st.expander("Compile report"):
            st.markdown(report)
        st.caption("Cost of the compile")
        st.code(out.cost, language=None)


def review_section(wb: Workbench) -> None:
    st.subheader("Review and approve")
    lessons = wb.lessons()
    if not lessons:
        st.info(f"No lessons in {shown(wb.paths.lessons_dir)} yet.")
        return
    paths = [str(lesson.path) for lesson in lessons]
    if st.session_state.get("review_pick") not in paths:
        st.session_state["review_pick"] = paths[0]
    labels = {str(lesson.path): lesson.label for lesson in lessons}
    pick = st.selectbox("Lesson", paths, format_func=labels.get, key="review_pick")
    review = attempt(wb.review, pick, spinner="Checking...")
    if review is None:
        return
    info = review.lesson
    st.caption(f"File: {shown(info.path)}. Edit it in a text editor if the sheet shows something to fix; this page "
               f"reads it again each time.")
    if review.problems:
        st.error(f"{len(review.problems)} structural problem(s):\n\n" + "\n".join(f"- {md(p)}" for p in review.problems))
    else:
        st.success("It passes its structural checks.")
    approved = st.session_state.get("approve_done")
    if approved and approved[0] == pick:
        st.success(approved[1])
    if info.reviewed:
        st.info(f"{info.lesson_id} v{info.version} is reviewed: it shows in the Tutor page's lesson list.")
    else:
        st.caption("Before approving, read the review sheet and the compile report's flags and similarity hits "
                   "below: a released sentence close to a held-back record will be blocked by the leak check when "
                   "the tutor says it.")
        if st.button("Approve", type="primary", key="approve_go", disabled=bool(review.problems),
                     help="Sets reviewed: true in the file."):
            message = attempt(wb.approve, pick, spinner="Approving...")
            if message:
                st.session_state["approve_done"] = (pick, message)
                st.rerun()
    with st.expander("Review sheet", expanded=not info.reviewed):
        st.markdown(review.sheet)
    if review.compile_report:
        with st.expander(f"Compile report ({review.compile_report_path})"):
            st.markdown(review.compile_report)
    else:
        st.caption("No compile report found for this version.")


# ---------------------------------------------------------------------------
# Tutor
# ---------------------------------------------------------------------------


def tutor_page(wb: Workbench) -> None:
    st.header("Tutor")
    lessons = wb.lessons()
    try_unreviewed = st.toggle("Try before approving", key="try_unreviewed",
                               help="Also list lessons that are not reviewed yet. Sessions on them are marked as "
                                    "run on an unreviewed lesson.")
    choices = [lesson for lesson in lessons if lesson.reviewed or try_unreviewed]
    chat = wb.chat()
    with st.expander("Session settings", expanded=chat is None):
        if not choices:
            st.info(f"No reviewed lessons in {shown(wb.paths.lessons_dir)}. Approve one on the Lesson page, or turn "
                    f"on 'Try before approving'.")
            return
        settings = chat_settings(choices)
        if st.button("Start a new chat", type="primary", key="chat_start"):
            started = attempt(wb.start_chat, settings[0].path, settings[1], settings[2], settings[3],
                              allow_unreviewed=try_unreviewed, spinner="Starting the session...")
            if started:
                st.rerun()
    if chat is None:
        st.info("Pick a lesson and start a chat.")
        return
    chat_view(wb, chat)


def chat_settings(choices: list[LessonInfo]) -> tuple[LessonInfo, str, str, bool]:
    labels = {str(lesson.path): lesson.label for lesson in choices}
    paths = list(labels)
    if st.session_state.get("chat_lesson") not in paths:
        st.session_state["chat_lesson"] = paths[0]
    pick = st.selectbox("Lesson", paths, format_func=labels.get, key="chat_lesson")
    lesson = next(lesson for lesson in choices if str(lesson.path) == pick)
    cols = st.columns(3)
    learner = cols[0].text_input("Learner ID", value="me", key="chat_learner",
                                 help="Fading (coach mode) uses this learner's earlier finished sessions.")
    mode = cols[1].selectbox("Mode", MODES, key="chat_mode",
                             help="coach: you investigate with hints; model: a walkthrough; assessment: no help.")
    fading = cols[2].checkbox("Fading", value=True, key="chat_fading", disabled=mode != "coach",
                              help="Coach mode: start with the support your earlier sessions call for.")
    return lesson, learner, mode, fading


def chat_view(wb: Workbench, chat: ChatView) -> None:
    lesson = chat.lesson
    top = st.columns([4, 1, 1])
    top[0].caption(f"Session {chat.session_id} · lesson {lesson.lesson_id} v{lesson.version} · mode {chat.mode} · "
                   f"learner {chat.learner_id}")
    details = top[1].toggle("Details", key="chat_details", help="Show what the tutor decided at each turn.")
    reset = top[2].button("Reset chat", key="chat_reset",
                          help="Start this lesson again in a new session. The old session stays in the tutor database.")
    if reset and attempt(wb.reset_chat, spinner="Starting a new session..."):
        st.rerun()
    if not lesson.reviewed:
        st.warning("This lesson is not reviewed: the session is marked as run on an unreviewed lesson.")
    if chat.support and details:
        st.caption(chat.support)

    for m in chat.messages:
        message(m, details)

    if chat.ended:
        st.info("The session has ended. Reset the chat to go again.")
    prompt = st.chat_input("Your message", key="chat_input", disabled=chat.ended)
    if prompt and attempt(wb.send, prompt, spinner="The tutor is thinking..."):
        st.rerun()
    with st.expander("Cost of this session"):
        st.code(chat.cost, language=None)


def message(m: ChatMessage, details: bool) -> None:
    if m.role == "note":
        st.info(m.text)
        return
    with st.chat_message("assistant" if m.role == "tutor" else "user"):
        st.markdown(md(m.text))
        if details and m.info:
            i = m.info
            lines = [f"turn {i.turn} · rule {i.rule} · moves {', '.join(i.moves) or 'none'}",
                     f"phase {i.phase} · stage {i.stage_id} · hint level {i.hint_level}"
                     + (f" · summary v{i.summary_version}" if i.summary_version else "")]
            lines += [f"your message read as {r}" for r in i.reading]
            st.caption("  \n".join(md(line) for line in lines))


# ---------------------------------------------------------------------------


def main() -> None:
    st.set_page_config(page_title="Workbench", layout="wide")
    wb = workbench()
    page = sidebar(wb)
    {"Capture": capture_page, "Lesson": lesson_page, "Tutor": tutor_page}[page](wb)


main()
