"""C3: gap rules, gap state, specialist contexts and rendering (no LLM)."""

import pytest

from capture.schema import GapRule, GapState, Status
from capture.supervisor import (
    Supervisor,
    find_gaps,
    rule_missing_cue,
    rule_missing_frame,
    rule_missing_section,
    rule_needs_confirmation,
    rule_no_alternatives,
    rule_timeline_gap,
    rule_untested_hypothesis,
    rule_unstated_confidence,
)
from core.embeddings import HashingEmbedder
from tests.capture_helpers import PUMP_CASE, ask, cand, ingest, order, rel


@pytest.fixture
def supervisor(store, capture_config):
    return Supervisor(store, capture_config, HashingEmbedder())


def records(store, case="pump"):
    return store.get_case_records(case)


def hits(findings):
    return [f.record_ids for f in findings]


# ---------------------------------------------------------------------------
# Rule 1: missing_cue (decision/action with no earlier linked cue or observation)
# ---------------------------------------------------------------------------


def test_missing_cue_fires_for_unexplained_decisions_and_actions(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)  # R3 action and R6 decision have nothing linked
    assert hits(rule_missing_cue(records(store))) == [("R3",), ("R6",)]


def test_missing_cue_is_satisfied_by_an_earlier_linked_cue_or_observation(store, merge):
    ingest(store, merge, "pump", [
        cand("c1", "observation", "Vibration alarm", relations=[rel("led_to", "c2")]),
        cand("c2", "action", "Alignment check"),
        cand("c3", "cue", "Vibration dropped with the valve open", relations=[rel("supports", "c4")]),
        cand("c4", "decision", "Raise the minimum-flow setpoint"),
    ])
    assert rule_missing_cue(records(store)) == []


def test_missing_cue_ignores_unlinked_earlier_observations(store, merge):
    # The literal reading (any earlier observation) would pass this; the agreed linked reading does not.
    ingest(store, merge, "pump", [cand("c1", "observation", "Alignment within spec"),
                                  cand("c2", "decision", "Raise the minimum-flow setpoint")])
    assert hits(rule_missing_cue(records(store))) == [("R2",)]


def test_missing_cue_needs_the_linked_cue_to_be_earlier(store, merge):
    ingest(store, merge, "pump", [cand("c1", "decision", "Raise the minimum-flow setpoint")])
    ingest(store, merge, "pump", [cand("c1", "cue", "Valve effect noticed", relations=[rel("led_to", "R1")])])
    assert hits(rule_missing_cue(records(store))) == [("R1",)]  # the cue sits later in the timeline


def test_missing_cue_ignores_other_relation_types_and_sources(store, merge):
    ingest(store, merge, "pump", [
        cand("c1", "hypothesis", "Recirculation", relations=[rel("led_to", "c3")]),  # not a cue/observation
        cand("c2", "cue", "Hum changed", relations=[rel("contradicts", "c3")]),  # not a reason relation
        cand("c3", "decision", "Raise the minimum-flow setpoint"),
    ])
    assert hits(rule_missing_cue(records(store))) == [("R3",)]


# ---------------------------------------------------------------------------
# Rule 2: untested_hypothesis
# ---------------------------------------------------------------------------


def test_untested_hypothesis(store, merge):
    ingest(store, merge, "pump", [
        cand("c1", "hypothesis", "Shaft misalignment"),
        cand("c2", "hypothesis", "Recirculation"),
        cand("c3", "hypothesis", "Bearing wear"),
        cand("c4", "hypothesis", "Soft foot"),
        cand("c5", "evidence", "Alignment within spec", relations=[rel("rules_out", "c1")]),
        cand("c6", "evidence", "Vibration fell with more flow", relations=[rel("supports", "c2")]),
        cand("c7", "observation", "Bearing temperature normal", relations=[rel("contradicts", "c3")]),
        cand("c8", "observation", "Base bolts tight", relations=[rel("led_to", "c4")]),  # led_to is not a test
    ])
    assert hits(rule_untested_hypothesis(records(store))) == [("R4",)]


# ---------------------------------------------------------------------------
# Rule 3: no_alternatives
# ---------------------------------------------------------------------------


def test_no_alternatives(store, merge):
    ingest(store, merge, "pump", [
        cand("c1", "decision", "Raise the minimum-flow setpoint"),
        cand("c2", "alternative", "Replace the impeller", relations=[rel("alternative_to", "c1")]),
        cand("c3", "decision", "Replace the pump", relations=[rel("alternative_to", "c4")]),  # either direction
        cand("c4", "alternative", "Rebuild the pump"),
        cand("c5", "decision", "Order a spare coupling"),
    ])
    assert hits(rule_no_alternatives(records(store))) == [("R5",)]


# ---------------------------------------------------------------------------
# Rule 4: timeline_gap
# ---------------------------------------------------------------------------


def test_timeline_gap_for_unknown_times_only(store, merge):
    ingest(store, merge, "pump", [cand("c1", "observation", "Alarm", event_time="2026-03-01"),
                                  cand("c2", "action", "Alignment check", event_time="day 2, after the restart"),
                                  cand("c3", "decision", "Raise min flow")])
    assert hits(rule_timeline_gap(records(store))) == [("R3",)]  # free text counts as known


def test_timeline_gap_for_same_time_from_different_inputs(store, merge):
    ingest(store, merge, "pump", [cand("c1", "action", "Alignment check", event_time="2026-03-02"),
                                  cand("c2", "observation", "Alignment OK", event_time="2026-03-02")])
    assert rule_timeline_gap(records(store)) == []  # same input: the narrative order is trusted
    ingest(store, merge, "pump", [cand("c1", "cue", "Valve effect noticed", event_time="2026-03-02")])
    [finding] = rule_timeline_gap(records(store))
    assert finding.record_ids == ("R2", "R3") and finding.target_record_id == "R3"


def test_timeline_gap_does_not_compare_free_text_times(store, merge):
    ingest(store, merge, "pump", [cand("c1", "action", "Looked at the tank", event_time="while the valve was out")])
    ingest(store, merge, "pump", [cand("c1", "cue", "Fan running flat out", event_time="While the valve was out")])
    assert rule_timeline_gap(records(store)) == []


def test_timeline_gap_compares_equal_times_written_differently(store, merge):
    ingest(store, merge, "pump", [cand("c1", "action", "Bench test", event_time="2026-03-14T23:30")])
    ingest(store, merge, "pump", [cand("c1", "cue", "Hot tank", event_time="2026-03-14 23:30")])
    assert hits(rule_timeline_gap(records(store))) == [("R1", "R2")]


# ---------------------------------------------------------------------------
# Rule 5: unstated_confidence
# ---------------------------------------------------------------------------


def test_unstated_confidence_on_hypotheses_and_evidence_only(store, merge):
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Misalignment"),
                                  cand("c2", "hypothesis", "Recirculation", confidence="high"),
                                  cand("c3", "evidence", "Alignment report"),
                                  cand("c4", "observation", "Alarm")])  # observations are not checked
    assert hits(rule_unstated_confidence(records(store))) == [("R1",), ("R3",)]


# ---------------------------------------------------------------------------
# Rule 6: missing_section
# ---------------------------------------------------------------------------


def test_missing_section_lists_each_missing_section(store, merge):
    assert rule_missing_section(records(store)) == []  # empty case: nothing to say yet
    ingest(store, merge, "pump", [cand("c1", "constraint", "Could not stop the pump before morning")])
    findings = rule_missing_section(records(store))
    assert [f.key for f in findings] == ["resolution_criterion", "reflection"]
    assert all(f.record_ids == () and f.target_record_id == "none" for f in findings)
    ingest(store, merge, "pump", [cand("c1", "resolution_criterion", "Below 1 mm/s for a week"),
                                  cand("c2", "reflection", "Check flow first next time")])
    assert rule_missing_section(records(store)) == []


# ---------------------------------------------------------------------------
# Rule 7: needs_confirmation
# ---------------------------------------------------------------------------


def test_needs_confirmation_follows_the_current_status(store, merge):
    result = ingest(store, merge, "pump", [cand("c1", "cue", "Valve effect"),
                                           cand("c2", "turning_point", "Mechanical to hydraulic", trigger="c1",
                                                source="agent_inferred", status="needs_confirmation")],
                    kind="agent_proposal")
    tp = result.created[1]
    assert hits(rule_needs_confirmation(records(store))) == [(tp,)]
    with store.transaction():
        store.add_status_event(tp, Status.active, "confirmed by expert", result.input_id)
    assert rule_needs_confirmation(records(store)) == []


# ---------------------------------------------------------------------------
# Rule 8 (Q45, T8): missing_frame
# ---------------------------------------------------------------------------


def test_missing_frame_fires_when_every_earlier_hypothesis_was_dropped(store, merge):
    ingest(store, merge, "pump", [
        cand("c1", "hypothesis", "Shaft misalignment at the coupling"),
        cand("c2", "hypothesis", "Drive-end bearing failing"),
        cand("c3", "hypothesis", "Soft foot on the motor base"),
        cand("c4", "evidence", "Alignment within spec", relations=[rel("rules_out", "c1")]),
        cand("c5", "observation", "Bearing temperature normal", relations=[rel("contradicts", "c2")]),
        cand("c6", "decision", "Raise the minimum-flow setpoint"),
    ])
    assert hits(rule_missing_frame(records(store))) == []  # R3 still stands
    # A later input revises R3. The revising record sits after the decision, so only R3's status counts.
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Not soft foot after all",
                                       relations=[rel("revises", "R3")])])
    assert store.get_record("R3").status == Status.revised
    (finding,) = rule_missing_frame(records(store))
    assert (finding.rule, finding.record_ids, finding.target_record_id) == (GapRule.missing_frame, ("R6",), "R6")
    assert finding.fingerprint == "missing_frame:R6"
    assert "No hypothesis was still standing when decision R6" in finding.description


def test_missing_frame_is_satisfied_by_one_standing_hypothesis(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)  # R5 (recirculation) still stands at R6
    assert rule_missing_frame(records(store)) == []


def test_missing_frame_fires_with_no_hypothesis_at_all(store, merge):
    ingest(store, merge, "pump", [cand("c1", "observation", "Vibration alarm"),
                                  cand("c2", "decision", "Raise the minimum-flow setpoint")])
    assert hits(rule_missing_frame(records(store))) == [("R2",)]


def test_missing_frame_counts_only_drops_before_the_decision(store, merge):
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Shaft misalignment"),
                                  cand("c2", "decision", "Ask for a laser alignment check"),
                                  cand("c3", "evidence", "Alignment within spec", relations=[rel("rules_out", "c1")]),
                                  cand("c4", "decision", "Raise the minimum-flow setpoint")])
    assert hits(rule_missing_frame(records(store))) == [("R4",)]  # R1 still stood at R2


def test_missing_frame_ignores_later_and_disputed_hypotheses(store, merge):
    result = ingest(store, merge, "pump", [cand("c1", "hypothesis", "Shaft misalignment"),
                                           cand("c2", "decision", "Raise the minimum-flow setpoint"),
                                           cand("c3", "hypothesis", "Low-flow recirculation")])
    assert rule_missing_frame(records(store)) == []
    with store.transaction():
        store.add_status_event("R1", Status.disputed, "restates an earlier record", result.input_id)
    assert hits(rule_missing_frame(records(store))) == [("R2",)]


def test_a_hypothesis_placed_before_the_decision_answers_missing_frame(store, merge, supervisor):
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Shaft misalignment"),
                                  cand("c2", "evidence", "Alignment within spec", relations=[rel("rules_out", "c1")]),
                                  cand("c3", "decision", "Raise the minimum-flow setpoint")])
    supervisor.update_gaps("pump")
    gap = store.find_gap("pump", "missing_frame:R3")
    assert gap is not None and gap.state == GapState.open
    qid = store.add_question("pump", gap.gap_id, round=1, rank=1, text="What did you think was causing it then?")
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "The pump was running too far back on its curve")],
           kind="answer", question_id=qid)
    assert order(store, "pump")[-2:] == ["R4", "R3"]  # before_target placement
    assert rule_missing_frame(records(store)) == []


def test_every_rule_runs_on_the_example_case(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    rules = {f.rule for f in find_gaps(records(store))}
    assert rules == {GapRule.missing_cue, GapRule.untested_hypothesis, GapRule.no_alternatives,
                     GapRule.timeline_gap, GapRule.unstated_confidence, GapRule.missing_section}


# ---------------------------------------------------------------------------
# Gap state: open -> asked -> answered; never duplicated or re-opened
# ---------------------------------------------------------------------------


def test_update_gaps_opens_each_gap_once(store, merge, supervisor):
    ingest(store, merge, "pump", PUMP_CASE)
    first = supervisor.update_gaps("pump")
    second = supervisor.update_gaps("pump")
    assert first.opened and second.opened == []
    assert sorted(second.still_firing) == sorted(first.opened)
    assert len(store.list_gaps("pump")) == len(first.opened)
    assert all(g.state == GapState.open for g in store.list_gaps("pump"))


def test_gap_goes_open_asked_answered_and_stays_answered(store, merge, supervisor):
    ingest(store, merge, "pump", PUMP_CASE)
    supervisor.update_gaps("pump")
    gap = store.find_gap("pump", "missing_cue:R6")
    qid = store.add_question("pump", gap.gap_id, round=1, rank=1, text="What did you notice before...?")
    supervisor.mark_asked(gap.gap_id, qid)
    assert store.get_gap(gap.gap_id).state == GapState.asked

    # The expert answers without giving a linked cue, so the rule still fires...
    answer = ingest(store, merge, "pump", [cand("a1", "reflection", "I just knew from experience")],
                    kind="answer", question_id=qid)
    supervisor.mark_answered(gap.gap_id, answer.input_id)
    update = supervisor.update_gaps("pump")
    # ...but an answered gap is never re-opened or re-asked.
    assert store.get_gap(gap.gap_id).state == GapState.answered
    assert gap.gap_id in update.still_firing and gap.gap_id not in update.opened
    assert gap.gap_id not in [g.gap_id for g in supervisor.open_gaps("pump")]
    assert [h["state"] for h in store.gap_history(gap.gap_id)] == ["open", "asked", "answered"]


def test_gap_resolved_by_new_input_is_closed_with_a_reason(store, merge, supervisor):
    ingest(store, merge, "pump", PUMP_CASE)
    supervisor.update_gaps("pump")
    gap = store.find_gap("pump", "untested_hypothesis:R5")
    later = ingest(store, merge, "pump", [cand("c1", "evidence", "Vibration fell as flow rose",
                                               relations=[rel("supports", "R5")])])
    update = supervisor.update_gaps("pump", later.input_id)
    assert gap.gap_id in update.resolved
    assert store.get_gap(gap.gap_id).state == GapState.answered
    assert store.gap_history(gap.gap_id)[-1]["reason"] == f"resolved by input {later.input_id}"


def test_only_open_gaps_can_be_asked(store, merge, supervisor):
    ingest(store, merge, "pump", PUMP_CASE)
    supervisor.update_gaps("pump")
    gap = store.find_gap("pump", "missing_cue:R6")
    supervisor.mark_answered(gap.gap_id, "I1")
    with pytest.raises(ValueError, match="only open gaps"):
        supervisor.mark_asked(gap.gap_id, "Q1")


def test_answering_a_missing_cue_question_with_a_cue_resolves_the_rule(store, merge, supervisor):
    ingest(store, merge, "pump", PUMP_CASE)
    supervisor.update_gaps("pump")
    gap = store.find_gap("pump", "missing_cue:R6")
    qid = ask(store, "pump", GapRule.missing_cue, "R6")  # same fingerprint -> same gap
    assert store.get_question(qid).gap_id == gap.gap_id
    supervisor.mark_asked(gap.gap_id, qid)
    answer = ingest(store, merge, "pump", [cand("a1", "cue", "Vibration dropped whenever the valve opened further",
                                                relations=[rel("led_to", "R6", "this is why")])],
                    kind="answer", question_id=qid)
    supervisor.mark_answered(gap.gap_id, answer.input_id)
    update = supervisor.update_gaps("pump", answer.input_id)
    assert "missing_cue:R6" not in [store.get_gap(g).fingerprint for g in update.still_firing]
    assert store.get_gap(gap.gap_id).state == GapState.answered


# ---------------------------------------------------------------------------
# Specialist contexts: filtered by type and order only
# ---------------------------------------------------------------------------


def test_turning_point_context_has_only_the_specified_types_in_order(store, merge, supervisor):
    ingest(store, merge, "pump", [cand("c1", "situation", "Night shift"),
                                  cand("c2", "observation", "Alarm", raw_value="2.4 mm/s"),
                                  cand("c3", "hypothesis", "Misalignment"),
                                  cand("c4", "reflection", "Should have checked flow"),
                                  cand("c5", "cue", "Valve effect"),
                                  cand("c6", "turning_point", "Reframed", trigger="c5"),
                                  cand("c7", "evidence", "Flow below design"),
                                  cand("c8", "action", "Throttle test"),
                                  cand("c9", "decision", "Raise min flow")])
    ctx = supervisor.turning_point_context("pump")
    assert [r.item_type.value for r in ctx.records] == ["observation", "hypothesis", "cue", "evidence",
                                                        "action", "decision"]
    sequences = [r.sequence for r in ctx.records]
    assert sequences == sorted(sequences)
    assert ctx.text.splitlines()[0] == (
        "1. [R2 · observation · expert_testimony · confidence: unstated · active] Alarm (raw: 2.4 mm/s)")
    assert ctx.summary == "No summary yet."


def test_question_writer_context_shows_open_gaps_with_their_neighbours(store, merge, supervisor, capture_config):
    capture_config.questions.context_window = 1
    ingest(store, merge, "pump", PUMP_CASE)
    supervisor.update_gaps("pump")
    gap = store.find_gap("pump", "missing_cue:R3")
    ctx = supervisor.question_writer_context("pump", [gap])
    lines = ctx.text.splitlines()
    assert lines[0].startswith(f"Gap {gap.gap_id} [missing_cue] No earlier cue or observation")
    assert [line.split("[")[1].split(" ")[0] for line in lines[1:]] == ["R2", "R3", "R4"]
    assert lines[2].endswith("<- gap record") and "  3. [R3 · action" in lines[2]  # numbered by timeline position
    assert [r.record_id for r in ctx.records] == ["R2", "R3", "R4"]


def test_question_writer_context_defaults_to_open_gaps(store, merge, supervisor):
    ingest(store, merge, "pump", PUMP_CASE)
    supervisor.update_gaps("pump")
    answered = store.find_gap("pump", "missing_cue:R6")
    supervisor.mark_answered(answered.gap_id, "I1")
    ctx = supervisor.question_writer_context("pump")
    assert f"Gap {answered.gap_id} " not in ctx.text
    assert "(this gap is about the case as a whole)" in ctx.text  # missing_section gaps


def test_case_linker_context_uses_the_most_similar_cases(store, merge, supervisor, capture_config):
    capture_config.linker.top_k = 1
    for case, summary in [("pump-a", "Pump vibration traced to low-flow recirculation"),
                          ("pump-b", "Pump vibration traced to recirculation at low flow"),
                          ("press", "Press pressure loss traced to pump wear")]:
        r = ingest(store, merge, case, [cand("c1", "cue", f"cue in {case}"),
                                        cand("c2", "turning_point", f"reframe in {case}", trigger="c1"),
                                        cand("c3", "hypothesis", f"hypothesis in {case}")])
        store.add_summary(case, summary, [], r.input_id, llm_call_id=0)
    assert [c for c, _ in supervisor.similar_cases("pump-a")] == ["pump-b"]
    ctx = supervisor.case_linker_context("pump-a")
    assert [r.case_id for r in ctx.records] == ["pump-a", "pump-b"]
    assert all(r.item_type == "turning_point" for r in ctx.records)
    assert ctx.text.startswith("This case: pump-a\n1. [R2 · turning_point")
    assert "Other case: pump-b" in ctx.text and "press" not in ctx.text


# ---------------------------------------------------------------------------
# Rendering (PLAN §4 format)
# ---------------------------------------------------------------------------


def test_contexts_use_the_shared_record_format(store, merge, supervisor):
    r = ingest(store, merge, "pump", [
        cand("c1", "cue", "Vibration dropped when the valve opened", event_time="2026-03-02"),
        cand("c2", "turning_point", "Mechanical to hydraulic", trigger="c1", source="agent_inferred",
             status="needs_confirmation", frame_before="mechanical fault", frame_after="low-flow recirculation",
             behavior_change="stopped alignment work"),
    ], kind="agent_proposal")
    store.add_summary("pump", "Pump P-101 vibration case.", [], r.input_id, llm_call_id=0)
    supervisor.update_gaps("pump")
    tp_lines = supervisor.turning_point_context("pump").text.splitlines()
    assert tp_lines == ["1. [R1 · cue · expert_testimony · confidence: unstated · active] "
                        "Vibration dropped when the valve opened (time: 2026-03-02) {triggered R2}"]  # no turning points
    gap = store.find_gap("pump", "needs_confirmation:R2")
    ctx = supervisor.question_writer_context("pump", [gap])
    assert ctx.summary == "Pump P-101 vibration case."
    assert ctx.text.splitlines()[2:] == [
        "  2. [R2 · turning_point · agent_inferred · confidence: unstated · needs_confirmation] "
        "Mechanical to hydraulic   <- gap record",
        "     frame before: mechanical fault | trigger: R1 | frame after: low-flow recirculation | "
        "behavior change: stopped alignment work",
    ]


def test_render_gaps_lists_state_and_rule(store, merge, supervisor):
    from capture.supervisor import render_gaps
    assert render_gaps([]) == "(no gaps)"
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Misalignment", confidence="high", event_time="day 1"),
                                  cand("c2", "evidence", "Alignment OK", confidence="high", event_time="day 1",
                                       relations=[rel("rules_out", "c1")])])
    supervisor.update_gaps("pump")
    assert render_gaps(store.list_gaps("pump")).splitlines()[0].split()[:3] == ["G1", "open", "missing_section"]


# ---------------------------------------------------------------------------
# Q17: background types get no timeline gap
# ---------------------------------------------------------------------------


def test_timeline_gap_skips_background_types_from_config(store, merge, supervisor, capture_config):
    assert capture_config.gaps.timeline_gap_skip_types == [
        "system_context", "constraint", "resolution_criterion", "open_question", "reflection"]
    ingest(store, merge, "pump", [cand("c1", "system_context", "Single-stage pump, 2019"),
                                  cand("c2", "constraint", "Two hours of downtime at most"),
                                  cand("c3", "open_question", "Why so early?", status="open"),
                                  cand("c4", "situation", "Night shift"),
                                  cand("c5", "assumption", "The alarm was real")])
    assert len(rule_timeline_gap(records(store))) == 5  # the rule on its own skips nothing
    assert hits(rule_timeline_gap(records(store), capture_config.gaps.timeline_gap_skip_types)) == [
        ("R4",), ("R5",)]
    supervisor.update_gaps("pump")
    timing = [g.record_ids for g in store.list_gaps("pump") if g.rule == GapRule.timeline_gap]
    assert timing == [["R4"], ["R5"]]
