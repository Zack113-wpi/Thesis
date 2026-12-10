"""C5: the question loop (round -> question -> answer -> gaps), Q3 confirmations, trace and the CLI."""

import json

import pytest
from typer.testing import CliRunner

import capture.cli as cli
from capture.runtime import build_capture
from capture.schema import GapRule, GapState
from capture.supervisor import rule_missing_cue, rule_needs_confirmation
from capture.views import _source_calls, show_text, trace_text
from core.embeddings import HashingEmbedder
from tests.capture_helpers import PUMP_CASE, cand, rel
from tests.fakes import FakeBackend

EXTRACTOR, SUMMARIZER = "capture.extractor", "capture.summarizer"
TPD, QW, LINKER = "capture.turning_point_detector", "capture.question_writer", "capture.case_linker"


def summary(text="Pump vibration case."):
    return {"summary": text, "cited_record_ids": []}


def extraction(*records, confirmations=()):
    return {"records": list(records), "confirmations": list(confirmations)}


@pytest.fixture
def backend():
    return FakeBackend()


@pytest.fixture
def app(backend):
    return build_capture(":memory:", backend=backend, embedder=HashingEmbedder())


def ingest_pump(app, backend, extra=()):
    backend.add(EXTRACTOR, extraction(*PUMP_CASE, *extra)).add(SUMMARIZER, summary())
    return app.pipeline.ingest("pump", "The pump report.", "document", source_path="report.md")


def gap_ref(app, ref):
    """A gap ID, or a fingerprint like "needs_confirmation:R8" looked up when the writer is called."""
    if ":" not in ref:
        return ref
    gap = app.store.find_gap("pump", ref)
    return gap.gap_id if gap else ref


def ask_round(app, backend, *refs, turning_points=None):
    if turning_points is not None:
        backend.add(TPD, {"turning_points": turning_points})
        if turning_points:
            backend.add(SUMMARIZER, summary("Pump case with an inferred turning point."))
    backend.add(QW, lambda messages: {
        "questions": [{"gap_id": gap_ref(app, r), "question": f"Question about {gap_ref(app, r)}?"} for r in refs],
        "vague_records": []})
    return app.pipeline.new_round("pump")


# ---------------------------------------------------------------------------
# Acceptance: a missing_cue gap through question and answer with a cue
# ---------------------------------------------------------------------------


def test_missing_cue_gap_through_question_and_answer(app, backend):
    ingested = ingest_pump(app, backend)
    assert len(ingested.gaps.opened) == 16
    gap = app.store.find_gap("pump", "missing_cue:R6")
    assert gap.state == GapState.open and "R6" in [f.record_ids[0] for f in rule_missing_cue(
        app.store.get_case_records("pump"))]

    result = ask_round(app, backend, gap.gap_id)  # no cue in the case yet, so no detector call
    assert result.turning_points.skipped.startswith("no cue records")
    [question] = result.questions.round.questions
    assert app.store.get_gap(gap.gap_id).state == GapState.asked
    assert app.pipeline.pending_questions("pump") == [question]

    seen = {}

    def answer_extraction(messages):
        seen["user"] = messages[1]["content"]
        return extraction(cand("a1", "cue", "Vibration dropped whenever the discharge valve was opened further",
                               relations=[rel("led_to", "R6", "this is why the setpoint went up")]))

    backend.add(EXTRACTOR, answer_extraction).add(SUMMARIZER, summary("Now with the valve cue."))
    answered = app.pipeline.answer("pump", question.question_id, "I saw the vibration drop when we opened the valve.")

    # The extractor was told what the answer responds to.
    assert f"This input answers question {question.question_id}: Question about {gap.gap_id}?" in seen["user"]
    assert "R6 · decision" in seen["user"]
    # The cue is placed right before the decision and linked to it and to the question.
    [cue] = answered.created
    order = [r.record_id for r in app.store.get_case_records("pump")]
    assert order.index(cue) == order.index("R6") - 1
    assert {(r.type.value, r.target_id) for r in app.store.get_record(cue).relations} == {
        ("led_to", "R6"), ("answers", question.question_id)}
    # The gap is answered, the rule no longer fires for R6, and nothing is waiting.
    assert app.store.get_gap(gap.gap_id).state == GapState.answered
    assert [h["state"] for h in app.store.gap_history(gap.gap_id)] == ["open", "asked", "answered"]
    assert "R6" not in [f.record_ids[0] for f in rule_missing_cue(app.store.get_case_records("pump"))]
    assert app.pipeline.pending_questions("pump") == []
    assert app.store.get_summary("pump").version == 2


def test_an_answer_that_adds_nothing_still_closes_the_gap(app, backend):
    ingest_pump(app, backend)
    [question] = ask_round(app, backend, "G2").questions.round.questions
    backend.add(EXTRACTOR, extraction())  # "I don't recall": no records, no merge, no summary call
    result = app.pipeline.answer("pump", question.question_id, "I don't recall.")
    assert result.created == [] and app.store.get_gap("G2").state == GapState.answered
    # The rule still fires, but the gap is never offered again (no cues, so no detector call).
    assert "R6" in [f.record_ids[0] for f in rule_missing_cue(app.store.get_case_records("pump"))]
    nxt = ask_round(app, backend, "G2")
    assert "Gap G2 " not in backend.calls_for(QW)[-1]["messages"][1]["content"]
    assert nxt.questions.round.questions == [] and nxt.questions.round.rejected[0].reason == "gap is answered, not open"


def test_a_gap_closed_by_other_input_makes_its_question_moot(app, backend):
    ingest_pump(app, backend)
    [question] = ask_round(app, backend, "G4").questions.round.questions  # untested_hypothesis R5
    backend.add(EXTRACTOR, extraction(cand("c1", "evidence", "Vibration fell as flow rose",
                                           relations=[rel("supports", "R5")]))).add(SUMMARIZER, summary())
    later = app.pipeline.ingest("pump", "Follow-up note.", "document")
    assert "G4" in later.gaps.resolved and app.store.get_gap("G4").state == GapState.answered
    assert question not in app.pipeline.pending_questions("pump")


# ---------------------------------------------------------------------------
# Q3: the expert's verdict on inferred records
# ---------------------------------------------------------------------------


VALVE_CUE = cand("c7", "cue", "Vibration dropped when the discharge valve was opened further")
TP = {"content": "Reframed from mechanical to hydraulic", "frame_before": "misalignment", "trigger": "R7",
      "frame_after": "recirculation", "behavior_change": "tested flow", "event_time": "unknown",
      "context_tags": [], "rationale": "Before R2, trigger R7, after R5."}


@pytest.fixture
def confirmation_question(app, backend):
    ingest_pump(app, backend, extra=[VALVE_CUE])
    result = ask_round(app, backend, "needs_confirmation:R8", turning_points=[TP])
    [tp] = result.turning_points.created
    gap = app.store.get_gap(result.questions.round.questions[0].gap_id)
    assert (tp, gap.rule, gap.record_ids) == ("R8", GapRule.needs_confirmation, ["R8"])
    return result.questions.round.questions[0].question_id


def answer_with(app, backend, qid, *records, confirmations):
    seen = {}

    def respond(messages):
        seen["user"] = messages[1]["content"]
        return extraction(*records, confirmations=confirmations)

    backend.add(EXTRACTOR, respond)
    if records:
        backend.add(SUMMARIZER, summary("After the answer."))
    result = app.pipeline.answer("pump", qid, "The expert's answer.")
    return result, seen["user"]


def test_confirmed_turning_point_becomes_active_and_keeps_its_source(app, backend, confirmation_question):
    result, prompt = answer_with(app, backend, confirmation_question,
                                 confirmations=[{"record_id": "R8", "verdict": "confirmed", "note": "yes, exactly"}])
    assert "confirm records the system inferred: R8" in prompt
    r = app.store.get_record("R8")
    assert (r.status, r.source) == ("active", "agent_inferred")
    assert result.confirmations[0]["applied"] == "status -> active"
    assert rule_needs_confirmation(app.store.get_case_records("pump")) == []
    assert "agent_inferred · confirmed by expert" in app.supervisor.case_linker_context("pump", []).text
    assert "[R8 · turning_point · agent_inferred · confirmed by expert · confidence: unstated · active]" in \
        show_text(app.store, "pump")


def test_rejected_turning_point_becomes_disputed(app, backend, confirmation_question):
    answer_with(app, backend, confirmation_question,
                confirmations=[{"record_id": "R8", "verdict": "rejected", "note": "it was the noise, not vibration"}])
    assert app.store.get_record("R8").status == "disputed"
    assert app.store.get_status_history("R8")[-1]["reason"].startswith("rejected by expert in I")


def test_corrected_turning_point_is_revised_by_the_experts_account(app, backend, confirmation_question):
    correction = cand("a1", "turning_point", "The hum changing pitch was what made me drop alignment",
                      trigger="unknown", relations=[rel("revises", "R8", "expert's own account")])
    result, _ = answer_with(app, backend, confirmation_question, correction,
                            confirmations=[{"record_id": "R8", "verdict": "corrected", "note": "different cue"}])
    assert app.store.get_record("R8").status == "revised"
    assert app.store.get_record(result.created[0]).source == "expert_testimony"
    assert result.confirmations[0]["applied"] == "revised by a record from this answer"


def test_verdicts_that_fail_the_checks_are_dropped_and_logged(app, backend, confirmation_question):
    result, _ = answer_with(app, backend, confirmation_question, confirmations=[
        {"record_id": "R2", "verdict": "confirmed", "note": "not asked about"},
        {"record_id": "R8", "verdict": "corrected", "note": "but no new record"},
        {"record_id": "R8", "verdict": "confirmed", "note": "second verdict"},
    ])
    assert [c["dropped"] for c in result.confirmations] == [
        "not a record the question asked about", "corrected, but no record from this answer revises it",
        "second verdict on the same record"]
    assert app.store.get_record("R8").status == "needs_confirmation"
    logged = [e.decision for e in app.store.get_merge_log(input_id=result.input_id)]
    assert logged.count("confirmation_dropped") == 3


def test_only_confirmation_questions_can_confirm(app, backend):
    ingest_pump(app, backend, extra=[VALVE_CUE])
    result = ask_round(app, backend, "G2", turning_points=[TP])  # a missing_cue question
    qid = result.questions.round.questions[0].question_id
    answered, prompt = answer_with(app, backend, qid, confirmations=[
        {"record_id": "R8", "verdict": "confirmed", "note": "volunteered"}])
    assert "confirm records" not in prompt
    assert answered.confirmations[0]["dropped"] == "the question was not a confirmation question"
    assert app.store.get_record("R8").status == "needs_confirmation"


# ---------------------------------------------------------------------------
# trace
# ---------------------------------------------------------------------------


def test_trace_follows_a_record_to_its_input_call_and_merge_decisions(app, backend):
    ingest_pump(app, backend)
    [question] = ask_round(app, backend, "G2").questions.round.questions
    backend.add(EXTRACTOR, "not json",  # first attempt fails validation, the retry succeeds
                extraction(cand("a1", "cue", "Valve effect", relations=[rel("led_to", "R6", "why"),
                                                                        rel("supports", "R99", "bad")])))
    backend.add(SUMMARIZER, summary())
    answered = app.pipeline.answer("pump", question.question_id, "When we opened the valve it calmed down.")
    text = trace_text(app.store, app.call_log, answered.created[0])

    calls = [c for c in app.call_log.rows(EXTRACTOR)][-2:]
    assert f"Input {answered.input_id} · answer" in text
    assert f"Answers {question.question_id} (round 1, rank 1; gap G2 missing_cue)" in text
    assert "When we opened the valve it calmed down." in text
    assert f"call {calls[0]['call_id']} · capture.extractor" in text and "invalid · attempt 1" in text
    assert f"call {calls[1]['call_id']} · capture.extractor" in text and "ok · attempt 2" in text
    assert '"content": "Valve effect"' in text  # the candidate as the model proposed it
    for decision in ("created", "placed", "relation_dropped"):
        assert f"  {decision}" in text
    assert "answer to missing_cue: before R6" in text


def test_trace_of_a_specialist_turning_point_shows_its_rationale(app, backend):
    ingest_pump(app, backend, extra=[VALVE_CUE])
    ask_round(app, backend, turning_points=[TP])
    text = trace_text(app.store, app.call_log, "R8")
    assert "agent_proposal" in text and "capture.turning_point_detector" in text
    assert "Specialist rationale: Before R2, trigger R7, after R5." in text
    assert "turning point: after its trigger R7" in text


def test_trace_finds_the_call_for_records_merged_before_call_ids_were_logged(app, backend):
    ingest_pump(app, backend)
    created = app.store.get_merge_log(record_id="R1")[0].details
    [logged] = created["llm_call_ids"]
    # A C2-era "created" entry had only the temp_id; the call is then found by input, temp_id and content.
    [call] = _source_calls(app.store, app.call_log, app.store.get_record("R1"), {"temp_id": created["temp_id"]})
    assert call["call_id"] == logged and call["agent"] == EXTRACTOR


def test_trace_of_a_record_written_without_an_llm_call(store, merge):
    from tests.capture_helpers import ingest
    from core.calllog import CallLogger
    ingest(store, merge, "pump", PUMP_CASE[:1])
    assert "(no LLM call found" in trace_text(store, CallLogger(store.conn), "R1")


# ---------------------------------------------------------------------------
# CLI: all eight commands
# ---------------------------------------------------------------------------


@pytest.fixture
def run(app, monkeypatch):
    monkeypatch.setattr(cli, "_build", lambda db: app)
    runner = CliRunner()

    def invoke(*args):
        result = runner.invoke(cli.app, list(args))
        assert result.exit_code == 0, result.output
        return result.output

    return invoke


def test_cli_question_loop_end_to_end(app, backend, run, tmp_path):
    report = tmp_path / "report.md"
    report.write_text("The pump report.", encoding="utf-8")
    backend.add(EXTRACTOR, extraction(*PUMP_CASE, VALVE_CUE)).add(SUMMARIZER, summary())
    out = run("ingest", str(report), "--case", "pump", "--kind", "document")
    assert "7 records created" in out and "Gaps: 17 opened" in out

    backend.add(TPD, {"turning_points": [TP]}).add(SUMMARIZER, summary())
    backend.add(QW, lambda messages: {
        "questions": [{"gap_id": gap_ref(app, "needs_confirmation:R8"), "question": "Is that how it changed?"},
                      {"gap_id": "G2", "question": "What did you notice before raising min flow?"}],
        "vague_records": [{"record_id": "R4", "reason": "No location"}]})
    out = run("questions", "--case", "pump")
    assert "Turning-point detector: 1 proposed and stored as needs_confirmation (R8)" in out
    confirm_gap = app.store.find_gap("pump", "needs_confirmation:R8").gap_id
    assert "Round 1: 2 question(s)." in out and f"Q1 (round 1, rank 1; gap {confirm_gap} needs_confirmation)" in out
    assert "R4: No location" in out

    out = run("questions", "--case", "pump")  # nothing answered yet: shows the waiting questions, no calls
    assert "2 question(s) waiting for an answer" in out

    backend.add(EXTRACTOR, extraction(confirmations=[{"record_id": "R8", "verdict": "confirmed", "note": "yes"}]))
    out = run("answer", "--case", "pump", "--question", "Q1", "Yes, that is how it went.")
    assert f"Gap {confirm_gap} (needs_confirmation) is now answered." in out
    assert "Expert verdict on R8: confirmed (status -> active)." in out

    answer_file = tmp_path / "a2.txt"
    answer_file.write_text("The vibration dropped when we opened the valve.", encoding="utf-8")
    backend.add(EXTRACTOR, extraction(cand("a1", "cue", "Vibration dropped with the valve open",
                                           relations=[rel("led_to", "R6", "why")]))).add(SUMMARIZER, summary())
    out = run("answer", "--case", "pump", "--question", "Q2", "--file", str(answer_file))
    assert "1 records created" in out and "Gap G2 (missing_cue) is now answered." in out
    assert "· cue · expert_testimony" in out

    out = run("show", "--case", "pump")
    assert "Case pump: 9 records" in out and "agent_inferred · confirmed by expert" in out
    out = run("gaps", "--case", "pump", "--state", "answered")
    assert "G2    answered missing_cue" in out and "Q2 (round 1, rank 2, answered in I4)" in out
    out = run("trace", "--record", "R9")
    assert "Answers Q2" in out and "Merge decisions:" in out

    out_file = tmp_path / "pump.json"
    assert "Wrote" in run("export", "--case", "pump", "--out", str(out_file))
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(data["records"]) == 9 and len(data["questions"]) == 2
    assert data["questions"][1]["answer_input_ids"] == ["I4"] and data["gaps"][0]["history"]
    assert "embedding" not in data["records"][0] and data["records"][0]["embedding_model"] == "hashing-256"

    assert "capture.extractor" in run("costs", "--case", "pump")


def test_cli_link(app, backend, run):
    from tests.capture_helpers import ingest
    app.merge.on_merged = None  # no summarizer: summaries are added by hand below
    for case, summary_text in [("pump-a", "Pump vibration from recirculation"), ("pump-b", "Pump vibration, low flow")]:
        r = ingest(app.store, app.merge, case, [cand("c1", "cue", f"cue in {case}"),
                                                cand("c2", "turning_point", f"reframe in {case}", trigger="c1")])
        app.store.add_summary(case, summary_text, [], r.input_id, llm_call_id=0)
    backend.add(LINKER, {"links": [{"source_record_id": "R2", "type": "similar_to", "target_record_id": "R4",
                                    "reason": "Both reframed after a flow cue"}]})
    out = run("link", "--case", "pump-a")
    assert "Most similar cases: pump-b" in out and "R2 similar_to R4: Both reframed after a flow cue" in out


def test_cli_reports_mistakes_without_a_traceback(app, backend, run):
    runner = CliRunner()
    result = runner.invoke(cli.app, ["questions", "--case", "nothing"])
    assert result.exit_code == 1 and "has no records yet" in result.output
    result = runner.invoke(cli.app, ["answer", "--case", "pump", "--question", "Q9", "text"])
    assert result.exit_code == 1 and "is not a question in case" in result.output
    result = runner.invoke(cli.app, ["answer", "--case", "pump", "--question", "Q9"])
    assert result.exit_code == 1 and "either as text or with --file" in result.output
    assert "No record 'R404'" in run("trace", "--record", "R404")
    assert "No case 'nothing'" in run("show", "--case", "nothing")
