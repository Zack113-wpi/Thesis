"""U2 (Q60-Q62): the workbench. The service is tested directly with a fake backend and the offline
embedder; the pages through Streamlit's AppTest with the same workbench put in session_state."""

from __future__ import annotations

import json
import shutil
import threading

import pytest
from typer.testing import CliRunner

import capture.cli as capture_cli
from capture.runtime import build_capture
from core.config import REPO_ROOT
from core.embeddings import HashingEmbedder
from tests.capture_helpers import PUMP_CASE, cand
from tests.fakes import FakeBackend
from tests.test_capture_documents import make_docx
from tests.test_capture_loop import (
    QW,
    SUMMARIZER,
    TP,
    TPD,
    VALVE_CUE,
    extraction,
    gap_ref,
    summary,
)
from tests.test_compiler import (
    FAKE_TERMS,
    STAGE_AGENT,
    TERMS_AGENT,
    TEXTS_AGENT,
    fake_stage,
    fake_texts,
)
from tests.test_tutor_cli import echo_moves
from tests.tutor_fixture import LESSON_FILE, build_capture_db, ch, out
from tutor.lesson import load_lesson
from tutor.store import TutorStore
from workbench.cli import split_args
from workbench.service import Builders, Paths, Workbench, WorkbenchError

streamlit_testing = pytest.importorskip("streamlit.testing.v1")

EXTRACTOR, CLASSIFIER = "capture.extractor", "tutor.frame_classifier"
APP = REPO_ROOT / "workbench" / "app.py"


class Backend(FakeBackend):
    """Capture and tutor agents on one fake: the tutor's responder echoes its moves, its summarizer
    always succeeds; everything else is scripted per test."""

    def __init__(self):
        super().__init__()
        self.DEFAULTS = {**FakeBackend.DEFAULTS, "tutor.responder": echo_moves,
                         "tutor.session_summarizer": {"summary": "The novice is working.", "cited_record_ids": []}}


def compile_script(backend: FakeBackend, stages: int = 2) -> None:
    backend.add(TEXTS_AGENT, fake_texts()).add(TERMS_AGENT, {"key_terms": FAKE_TERMS})
    backend.add(STAGE_AGENT, *[fake_stage() for _ in range(stages)])


@pytest.fixture
def backend() -> Backend:
    return Backend()


@pytest.fixture
def paths(tmp_path) -> Paths:
    return Paths(tmp_path / "db" / "capture.db", tmp_path / "db" / "tutor.db", tmp_path / "lessons")


@pytest.fixture
def ref_paths(tmp_path) -> Paths:
    """The reference case in capture.db, and the mock lesson (not reviewed) in the lessons folder."""
    lessons = tmp_path / "lessons"
    lessons.mkdir()
    shutil.copy(LESSON_FILE, lessons / LESSON_FILE.name)
    (lessons / "capture_export.json").write_text(json.dumps({"case_id": "x", "records": []}), encoding="utf-8")
    return Paths(build_capture_db(tmp_path / "capture.db"), tmp_path / "tutor.db", lessons)


def make(paths: Paths, backend: FakeBackend) -> Workbench:
    return Workbench(paths, Builders(backend=backend, embedder=HashingEmbedder))


@pytest.fixture
def wb(paths, backend):
    w = make(paths, backend)
    yield w
    w.close()


@pytest.fixture
def ref_wb(ref_paths, backend):
    w = make(ref_paths, backend)
    yield w
    w.close()


# ---------------------------------------------------------------------------
# Capture
# ---------------------------------------------------------------------------


def test_the_capture_loop_from_text_to_question_to_answer(wb, backend):
    assert wb.cases() == []
    backend.add(EXTRACTOR, extraction(*PUMP_CASE, VALVE_CUE)).add(SUMMARIZER, summary())
    done = wb.ingest("pump", "document", text="The pump report.\r\n")
    assert "7 records created" in done.text and "Gaps: 17 opened" in done.text and "Timeline:" in done.text
    assert "capture.extractor" in done.cost
    assert backend.calls_for(EXTRACTOR)[0]["messages"][-1]["content"].count("The pump report.") == 1
    assert wb.cases() == ["pump"]

    view = wb.case_view("pump")
    assert view.records == 7 and view.summary == "Pump vibration case." and view.pending == []
    assert "Case pump: 7 records from 1 inputs" in view.overview and "missing_cue" in view.gaps

    backend.add(TPD, {"turning_points": [TP]}).add(SUMMARIZER, summary())
    backend.add(QW, lambda messages: {"questions": [
        {"gap_id": wb._do(lambda: gap_ref(wb._cap(), "needs_confirmation:R8")), "question": "Is that how it went?"},
        {"gap_id": "G2", "question": "What did you notice before raising min flow?"}], "vague_records": []})
    done = wb.new_round("pump")
    assert "Turning-point detector: 1 proposed" in done.text and "Round 1: 2 question(s)." in done.text
    assert "Answer with" not in done.text  # the CLI's hint, not the workbench's
    q1, _ = wb.case_view("pump").pending
    assert (q1.question_id, q1.rule, q1.answers) == ("Q1", "needs_confirmation", 0)

    backend.add(EXTRACTOR, extraction(cand("a1", "cue", "Vibration dropped with the valve open")))
    backend.add(SUMMARIZER, summary())
    done = wb.answer("pump", "Q2", "The vibration dropped when we opened the valve.")
    assert "answers Q2: 1 records created" in done.text and "Gap G2 (missing_cue) is now answered." in done.text
    assert [q.question_id for q in wb.case_view("pump").pending] == ["Q1"]
    assert "capture.extractor" in wb.capture_costs("pump")


def test_an_uploaded_word_file_is_ingested_as_its_text(wb, backend):
    backend.add(EXTRACTOR, extraction(*PUMP_CASE)).add(SUMMARIZER, summary())
    data = make_docx(["Interview with the shift lead.", "We raised the minimum flow."])
    done = wb.ingest("pump", "transcript", file_name="interview.docx", data=data)
    assert "6 records created" in done.text
    prompt = backend.calls_for(EXTRACTOR)[0]["messages"][-1]["content"]
    assert "Interview with the shift lead.\nWe raised the minimum flow." in prompt
    row = wb._do(lambda: dict(wb._cap().store.conn.execute("SELECT kind, source_path FROM inputs").fetchone()))
    assert row == {"kind": "transcript", "source_path": "upload:interview.docx"}


@pytest.mark.parametrize(("call", "message"), [
    (lambda w: w.ingest(" ", "document", text="x"), "The case ID is empty."),
    (lambda w: w.ingest("pump", "email", text="x"), "use document or transcript"),
    (lambda w: w.ingest("pump", "document", text=" \n "), "There is no text to add."),
    (lambda w: w.ingest("pump", "document", file_name="a.xlsx", data=b"x"), "can't read .xlsx files"),
    (lambda w: w.new_round("pump"), "has no records yet"),
    (lambda w: w.answer("pump", "Q9", "an answer"), "'Q9' is not a question in case 'pump'."),
    (lambda w: w.answer("pump", "Q9", "  "), "The answer is empty."),
])
def test_capture_mistakes_are_explained_and_change_nothing(wb, backend, call, message):
    with pytest.raises(WorkbenchError, match=message.replace("(", r"\(").replace(".", r"\.")):
        call(wb)
    assert backend.calls == [] and wb.cases() == []


def test_every_database_call_runs_in_the_one_worker_thread(wb):
    """Streamlit reruns the page in new threads; sqlite refuses a connection from another thread."""
    results, errors = [], []

    def page_run():
        try:
            results.append(wb.cases())
        except Exception as e:  # noqa: BLE001 -- collected for the assert
            errors.append(e)

    threads = [threading.Thread(target=page_run) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == [] and results == [[]] * 4


# ---------------------------------------------------------------------------
# Lessons
# ---------------------------------------------------------------------------


def test_compile_review_and_approve(ref_wb, backend, ref_paths):
    assert [i.lesson_id for i in ref_wb.lessons()] == ["pump_low_flow_mock"]  # the capture export is skipped
    compile_script(backend)
    info, done = ref_wb.compile("pump-p101-ref")
    path = ref_paths.lessons_dir / "pump_p101_ref.json"
    assert (info.lesson_id, info.version, info.reviewed, info.path, info.stages) == ("pump_p101_ref", 1, False, path, 2)
    assert done.text.startswith("pump_p101_ref v1 written to ") and "# Compile report" in done.text
    assert TEXTS_AGENT in done.cost and STAGE_AGENT in done.cost
    assert (ref_paths.lessons_dir / "pump_p101_ref_compile_report_v1.md").exists()

    review = ref_wb.review(path)
    assert review.problems == [] and review.lesson.reviewed is False
    assert "pump_p101_ref_compile_report_v1.md" in review.sheet and review.compile_report.startswith("# Compile report")
    assert review.compile_report_path.endswith("pump_p101_ref_compile_report_v1.md")
    assert ref_wb.approve(path).startswith("pump_p101_ref v1 approved: reviewed is now true")
    assert load_lesson(path).reviewed and ref_wb.approve(path).endswith("is already reviewed.")

    with pytest.raises(WorkbenchError, match="exists. Tick 'replace it'"):
        ref_wb.compile("pump-p101-ref")
    compile_script(backend)
    info, done = ref_wb.compile("pump-p101-ref", replace=True)
    assert (info.version, info.reviewed) == (2, False)
    kept = ref_paths.lessons_dir / "lesson_v1" / "pump_p101_ref.json"
    assert load_lesson(kept).reviewed and load_lesson(kept).version == 1
    assert (kept.parent / "pump_p101_ref_compile_report_v1.md").exists()
    assert f"kept as {kept}" in done.text
    assert [(i.lesson_id, i.version) for i in ref_wb.lessons()] == [("pump_low_flow_mock", 1), ("pump_p101_ref", 2)]


def test_a_failed_compile_writes_nothing_and_says_what_it_cost(ref_wb, backend, ref_paths):
    backend.add(TEXTS_AGENT, "not json", "still not json")
    with pytest.raises(WorkbenchError, match=r"(?s)Compile stopped, nothing written.*tutor\.lesson"):
        ref_wb.compile("pump-p101-ref")
    with pytest.raises(WorkbenchError, match="No case 'nope'"):
        ref_wb.compile("nope")
    assert not (ref_paths.lessons_dir / "pump_p101_ref.json").exists()


def test_a_lesson_that_fails_its_checks_is_not_approved_or_run(ref_wb, ref_paths):
    path = ref_paths.lessons_dir / LESSON_FILE.name
    data = json.loads(path.read_text(encoding="utf-8"))
    data["stages"][0]["turning_point_record_id"] = "R999"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert ref_wb.review(path).problems
    with pytest.raises(WorkbenchError, match="not approved"):
        ref_wb.approve(path)
    with pytest.raises(WorkbenchError, match="fails .* structural check"):
        ref_wb.start_chat(path, "L1", allow_unreviewed=True)


# ---------------------------------------------------------------------------
# Tutor chat
# ---------------------------------------------------------------------------


def test_a_chat_runs_turn_by_turn_and_reset_starts_a_new_session(ref_wb, backend, ref_paths):
    path = ref_paths.lessons_dir / LESSON_FILE.name
    with pytest.raises(WorkbenchError, match="has not been reviewed"):
        ref_wb.start_chat(path, "L1")
    assert ref_wb.chat() is None

    chat = ref_wb.start_chat(path, "L1", allow_unreviewed=True)
    assert chat.support.startswith("Support (fading): tier default") and chat.mode == "coach"
    [opening] = chat.messages
    assert opening.role == "tutor" and opening.info.turn == 0 and opening.info.reading == []

    backend.add(CLASSIFIER, out("elaborate"))
    chat = ref_wb.send("Not sure what is going on.")
    novice, reply = chat.messages[1:]
    assert (novice.role, novice.text) == ("novice", "Not sure what is going on.")
    assert reply.role == "tutor" and reply.text.startswith("[") and reply.info.turn == 1
    assert reply.info.reading == ["move: elaborate"] and reply.info.phase == "frame"
    assert "tutor.frame_classifier" in chat.cost

    backend.add(CLASSIFIER, "not json", "still not json")
    chat = ref_wb.send("Hmm?")
    assert chat.messages[-1].role == "note" and "couldn't read that message" in chat.messages[-1].text
    backend.add(CLASSIFIER, out("question", ch("question", "Why is the bearing cool?")))
    chat = ref_wb.send("Why is the bearing cool?")
    assert chat.messages[-1].info.turn == 2 and "question: Why is the bearing cool?" in chat.messages[-1].info.reading

    first = chat.session_id
    again = ref_wb.reset_chat()
    assert again.session_id != first and len(again.messages) == 1 and again.learner_id == "L1"
    store = TutorStore.open(ref_paths.tutor_db)
    rows = {r["session_id"]: r["lesson_reviewed"] for r in store.conn.execute("SELECT * FROM sessions")}
    assert rows == {first: 0, again.session_id: 0}  # Q62: both marked as run on an unreviewed lesson
    store.conn.close()

    with pytest.raises(WorkbenchError, match="The message is empty."):
        ref_wb.send("  ")
    ref_wb.set_paths(Paths(ref_paths.capture_db, ref_paths.tutor_db.with_name("other.db"), ref_paths.lessons_dir))
    assert ref_wb.chat() is None  # new files: the chat ends


@pytest.mark.parametrize(("args", "message"), [(("L1", "teach"), "Unknown mode 'teach'"), ((" ", "coach"), "learner ID is empty")])
def test_chat_settings_are_checked(ref_wb, ref_paths, args, message):
    with pytest.raises(WorkbenchError, match=message):
        ref_wb.start_chat(ref_paths.lessons_dir / LESSON_FILE.name, *args, allow_unreviewed=True)


def test_the_launcher_splits_our_options_from_streamlits():
    assert split_args(["--capture-db", "a.db", "--server.port", "8502", "--lessons-dir=x"]) == (
        ["--capture-db", "a.db", "--lessons-dir=x"], ["--server.port", "8502"])
    with pytest.raises(SystemExit, match="unknown option"):
        split_args(["--db", "a.db"])
    with pytest.raises(SystemExit, match="needs a value"):
        split_args(["--tutor-db"])


# ---------------------------------------------------------------------------
# Pages (AppTest)
# ---------------------------------------------------------------------------


def page(workbench: Workbench, name: str):
    at = streamlit_testing.AppTest.from_file(str(APP), default_timeout=60)
    at.session_state["workbench"] = workbench
    at.run()
    at.sidebar.radio(key="page").set_value(name).run()
    assert not at.exception, at.exception
    return at


def codes(at) -> str:
    return "\n".join(c.value for c in at.code)


def test_the_capture_page_adds_pasted_text_to_a_new_case(wb, backend):
    at = page(wb, "Capture")
    at.selectbox(key="capture_case").set_value("+ New case").run()
    assert "Name the new case" in at.info[0].value
    at.text_input(key="new_case_id").input("pump").run()
    at.text_area(key="ingest_text").input("The pump report.").run()
    backend.add(EXTRACTOR, extraction(*PUMP_CASE)).add(SUMMARIZER, summary())
    at.button(key="ingest_go").click().run()
    assert not at.exception, at.exception
    assert at.success[0].value.startswith("Added to the case. Input I1: 1 chunk(s), 6 records created")
    assert "total (estimated" in at.expander[0].label and "capture.extractor" in codes(at)
    assert at.selectbox(key="capture_case").options == ["pump", "+ New case"]


def test_the_lesson_page_reviews_and_approves(ref_wb, ref_paths):
    at = page(ref_wb, "Lesson")
    assert "It passes its structural checks." in [s.value for s in at.success]
    assert any("Review sheet" in e.label for e in at.expander)
    assert "No compile report found for this version." in [c.value for c in at.caption]  # the mock lesson has none
    at.button(key="approve_go").click().run()
    assert not at.exception, at.exception
    assert any("approved: reviewed is now true" in s.value for s in at.success)
    assert load_lesson(ref_paths.lessons_dir / LESSON_FILE.name).reviewed


def test_the_tutor_page_chats_and_resets(ref_wb, backend):
    at = page(ref_wb, "Tutor")
    assert "No reviewed lessons" in at.info[0].value
    at.toggle(key="try_unreviewed").set_value(True).run()
    at.text_input(key="chat_learner").input("L1").run()
    at.button(key="chat_start").click().run()
    assert not at.exception, at.exception
    assert len(at.chat_message) == 1 and "not reviewed" in at.warning[0].value

    backend.add(CLASSIFIER, out("elaborate"))
    at.chat_input(key="chat_input").set_value("Not sure what is going on.").run()
    assert not at.exception, at.exception
    assert [m.name for m in at.chat_message] == ["assistant", "user", "assistant"]
    assert at.chat_message[1].markdown[0].value == "Not sure what is going on."
    assert not at.chat_message[2].caption  # details are off: just the conversation
    at.toggle(key="chat_details").set_value(True).run()
    assert "your message read as move: elaborate" in at.chat_message[2].caption[0].value

    first = ref_wb.chat().session_id
    at.button(key="chat_reset").click().run()
    assert not at.exception, at.exception
    assert len(at.chat_message) == 1 and ref_wb.chat().session_id != first


# ---------------------------------------------------------------------------
# A case embedded with another model (U2: a restored snapshot)
# ---------------------------------------------------------------------------


def wide_embedder() -> HashingEmbedder:
    """Another model, with vectors of another length (as a real embedder's are next to hashing-256)."""
    return HashingEmbedder(512)


def test_a_case_embedded_with_another_model_is_refused_before_anything_is_written(paths, backend, monkeypatch):
    first = make(paths, backend)
    backend.add(EXTRACTOR, extraction(*PUMP_CASE)).add(SUMMARIZER, summary())
    first.ingest("pump", "document", text="The pump report.")
    first.close()

    wide = Workbench(paths, Builders(backend=backend, embedder=wide_embedder))
    try:
        inputs = wide._do(lambda: wide._cap().store.conn.execute("SELECT COUNT(*) FROM inputs").fetchone()[0])
        for call in (lambda: wide.ingest("pump", "document", text="More."), lambda: wide.new_round("pump")):
            with pytest.raises(WorkbenchError, match=r"holds records embedded with hashing-256, and new records "
                                                     r"would be embedded with hashing-512.*Add the new material as a "
                                                     r"new case"):
                call()
        assert wide._do(lambda: wide._cap().store.conn.execute("SELECT COUNT(*) FROM inputs").fetchone()[0]) == inputs
        assert backend.scripts[EXTRACTOR] == []  # no extractor call was made

        backend.add(EXTRACTOR, extraction(*PUMP_CASE[:2])).add(SUMMARIZER, summary())
        assert "2 records created" in wide.ingest("pump-2", "document", text="Another case.").text
    finally:
        wide.close()

    app = build_capture(paths.capture_db, backend=backend, embedder=wide_embedder())
    monkeypatch.setattr(capture_cli, "_build", lambda db: app)
    doc = paths.capture_db.parent / "more.md"
    doc.write_text("More.", encoding="utf-8")
    result = CliRunner().invoke(capture_cli.app, ["ingest", str(doc), "--case", "pump"])
    assert result.exit_code == 1 and "embedded with hashing-256" in result.output  # the CLI says the same
    app.store.conn.close()
