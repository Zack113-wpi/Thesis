"""Live checks against the real API (run with: pytest -m live). C2 costs about $0.06, C4 about $0.03."""

import os
import re

import pytest

from capture.runtime import build_capture
from core.config import REPO_ROOT, load_env
from core.render import render_record
from tests.capture_helpers import cand, ingest, rel

load_env()
pytestmark = [pytest.mark.live,
              pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")]


def test_sample_report_end_to_end(tmp_path):
    capture = build_capture(tmp_path / "capture.db")
    text = (REPO_ROOT / "data/inputs/sample_press_report.md").read_text(encoding="utf-8")
    result = capture.pipeline.ingest("press4", text, "document")

    assert result.failed_chunks == 0 and len(result.created) >= 10
    observations = [r for r in capture.store.get_case_records("press4") if r.item_type == "observation"]
    with_numbers = [r for r in observations if re.search(r"\d", r.content)]
    assert all(r.raw_value != "none" for r in with_numbers), [r.content for r in with_numbers if r.raw_value == "none"]
    assert sum(r.raw_value != "none" for r in observations) >= 5  # the report has at least 8 readings

    summary = capture.store.get_summary("press4")
    ids = {r.record_id for r in capture.store.get_case_records("press4")}
    assert summary is not None and set(summary.cited_record_ids) <= ids
    assert {row["status"] for row in capture.call_log.rows()} == {"ok"}


def _hand_built_pump_case(capture) -> None:
    """Nine records with a clear reframe (cue R5) and no turning point recorded."""
    t = {"source": "expert_testimony"}
    ingest(capture.store, capture.merge, "pump", [
        cand("c1", "observation", "Vibration alarm on pump P-101 at the drive end",
             raw_value="0.8 -> 2.4 mm/s over 3 h", event_time="2026-03-01T02:00", **t),
        cand("c2", "hypothesis", "Shaft misalignment at the coupling", confidence="high", **t),
        cand("c3", "action", "Laser alignment check on the coupling", event_time="2026-03-01T09:00", **t,
             relations=[rel("led_to", "c4", "the check produced the reading")]),
        cand("c4", "observation", "Alignment within spec", raw_value="0.02 mm offset",
             event_time="2026-03-01T10:00", relations=[rel("rules_out", "c2", "alignment was fine")], **t),
        cand("c5", "cue", "Vibration dropped whenever the discharge valve was opened further",
             event_time="2026-03-01T11:00", **t),
        cand("c6", "hypothesis", "Low-flow recirculation inside the pump", confidence="medium", **t,
             relations=[]),
        cand("c7", "action", "Throttle test: ran the pump at three flow rates", event_time="2026-03-01T13:00", **t,
             relations=[]),
        cand("c8", "evidence", "Vibration fell to 0.9 mm/s above 60 % of design flow", confidence="high",
             relations=[rel("supports", "c6", "vibration tracks flow")], **t),
        cand("c9", "decision", "Raise the minimum-flow setpoint to 60 % of design flow",
             event_time="2026-03-01T15:00", **t),
    ])


def test_specialists_on_a_hand_built_case(tmp_path):
    """C4: the detector finds the reframe, and the question writer asks about open gaps. Costs about $0.03."""
    capture = build_capture(tmp_path / "capture.db")
    capture.merge.on_merged = None  # no summarizer: the detector sees "No summary yet."
    _hand_built_pump_case(capture)

    tp_run = capture.turning_points.run("pump")
    proposals = capture.store.get_proposals("pump", "turning_point")
    for p in proposals:
        print(f"\n{p.outcome.value} {p.result_id} {p.reason}\n  " +
              "\n  ".join(f"{k}: {v}" for k, v in p.payload.items()))
    assert len(tp_run.created) >= 1
    tp = capture.store.get_record(tp_run.created[0])
    assert (tp.source, tp.status, tp.trigger) == ("agent_inferred", "needs_confirmation", "R5")

    capture.supervisor.update_gaps("pump")
    q_run = capture.question_writer.run("pump")
    for q in q_run.round.questions:
        print(f"{q.rank}. [{q.gap_id} {capture.store.get_gap(q.gap_id).rule.value}] {q.text}")
    for rej in q_run.round.rejected:
        print(f"rejected ({rej.reason}): {rej.proposal}")
    assert 1 <= len(q_run.round.questions) <= 5
    assert sum(capture.store.get_gap(q.gap_id).rule == "timeline_gap" for q in q_run.round.questions) <= 1
    assert {row["status"] for row in capture.call_log.rows()} == {"ok"}


def test_expert_confirms_an_inferred_turning_point(tmp_path):
    """C5 / Q3: an answer to a needs_confirmation question confirms the record. Costs about $0.02."""
    capture = build_capture(tmp_path / "capture.db")
    capture.merge.on_merged = None
    _hand_built_pump_case(capture)
    [tp] = capture.turning_points.run("pump").created
    capture.supervisor.update_gaps("pump")
    gap = capture.store.find_gap("pump", f"needs_confirmation:{tp}")
    qid = capture.store.add_question("pump", gap.gap_id, round=1, rank=1,
                                     text="The record says seeing the vibration drop with the discharge valve open "
                                          "was when you moved from misalignment to recirculation. Is that how it went?")
    capture.supervisor.mark_asked(gap.gap_id, qid)

    result = capture.pipeline.answer(
        "pump", qid, "Yes, that's about right. Once the alignment came back fine and I saw the vibration drop when "
                     "we opened the discharge valve, I stopped thinking about the coupling and started thinking "
                     "about flow.")
    print(f"\nconfirmations: {result.confirmations}")
    for rid in result.created:
        print("created:", render_record(0, capture.store.get_record(rid)))
    assert [(c["record_id"], c["verdict"], c.get("applied")) for c in result.confirmations] == [
        (tp, "confirmed", "status -> active")]
    record = capture.store.get_record(tp)
    assert (record.status, record.source) == ("active", "agent_inferred")
    assert capture.store.get_gap(gap.gap_id).state == "answered"
    assert {row["status"] for row in capture.call_log.rows()} == {"ok"}


def test_pair_checker_flags_a_restatement_but_not_a_new_fact(tmp_path):
    """Q16: a later input that restates a decision gets it disputed; a new constraint stays. Costs < $0.01."""
    capture = build_capture(tmp_path / "capture.db")
    capture.merge.on_merged = None
    _hand_built_pump_case(capture)  # R9: raise the minimum-flow setpoint
    t = {"source": "expert_testimony"}
    second = ingest(capture.store, capture.merge, "pump", [
        cand("n1", "action", "I had operations raise P-101's minimum-flow setpoint to 60 percent of design", **t),
        cand("n2", "constraint", "The standby pump was in the workshop, so P-101 could not be shut down", **t),
    ], kind="transcript")
    checks = capture.pipeline.pair_checker.run("pump", second.input_id, second.created)
    applied = capture.merge.apply_pair_checks(second.input_id, checks)
    for c in checks:
        print(f"\n{c.new_id} vs {c.earlier_id} ({c.similarity:.2f}): {c.verdict}. {c.note}")
    assert ("R10", "R9", "same") in {(c.new_id, c.earlier_id, c.verdict) for c in checks}
    assert applied["disputed"] == ["R10"]
    assert capture.store.get_record("R10").status == "disputed"
    assert capture.store.get_record("R11").status == "active"
    assert {row["status"] for row in capture.call_log.rows()} == {"ok"}
