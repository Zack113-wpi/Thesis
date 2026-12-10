"""C4: turning-point detector, question writer and case linker, with a scripted backend.

The specialists propose; these tests check what code does with the proposals.
"""

import pytest

from capture.runtime import build_capture
from capture.schema import GapState, ProposalKind
from core.embeddings import HashingEmbedder
from tests.capture_helpers import PUMP_CASE, cand, ingest
from tests.fakes import FakeBackend

TPD, QW, LINKER = "capture.turning_point_detector", "capture.question_writer", "capture.case_linker"


@pytest.fixture
def backend():
    return FakeBackend()


@pytest.fixture
def app(backend):
    app = build_capture(":memory:", backend=backend, embedder=HashingEmbedder())
    app.merge.on_merged = None  # keep the summarizer out of these tests
    return app


def add(app, case, candidates, kind="document"):
    return ingest(app.store, app.merge, case, candidates, kind=kind)


def tp(trigger, content="Stopped treating it as a mechanical fault", rationale="Before R2. Trigger R7. After R5."):
    return {"content": content, "frame_before": "shaft misalignment", "trigger": trigger,
            "frame_after": "low-flow recirculation", "behavior_change": "stopped realigning; tested flow",
            "event_time": "unknown", "context_tags": ["pump P-101"], "rationale": rationale}


def outcomes(app, case, kind):
    return [(p.outcome.value, p.result_id, p.reason) for p in app.store.get_proposals(case, kind)]


# ---------------------------------------------------------------------------
# Turning-point detector
# ---------------------------------------------------------------------------


@pytest.fixture
def pump(app):
    add(app, "pump", [cand("s1", "situation", "Night shift, plant at low demand"), *PUMP_CASE,
                      cand("c7", "cue", "Vibration dropped when the discharge valve was opened further")])
    return "pump"  # R1 situation, R2..R7 = PUMP_CASE, R8 cue


def test_turning_points_are_stored_as_agent_inferred_proposals_with_their_rationale(app, backend, pump):
    backend.add(TPD, {"turning_points": [tp("R8", rationale="Before: R3. Trigger: R8. After: R6.")]})
    run = app.turning_points.run(pump)

    [record_id] = run.created
    r = app.store.get_record(record_id)
    assert (r.item_type, r.source, r.status, r.trigger) == ("turning_point", "agent_inferred",
                                                            "needs_confirmation", "R8")
    assert (r.frame_before, r.frame_after, r.raw_value) == ("shaft misalignment", "low-flow recirculation", "n/a")
    assert [(rel.type, rel.target_id) for rel in app.store.get_record("R8").relations] == [("triggered", record_id)]
    assert app.store.get_input(run.input_id).kind == "agent_proposal"
    [proposal] = app.store.get_proposals(pump, ProposalKind.turning_point)
    assert (proposal.outcome, proposal.result_id) == ("accepted", record_id)
    assert proposal.payload["rationale"] == "Before: R3. Trigger: R8. After: R6."
    assert proposal.llm_call_id == app.call_log.rows(TPD)[-1]["call_id"]


def test_detector_context_has_only_the_six_types_and_the_summary(app, backend, pump):
    backend.add(TPD, {"turning_points": []})
    run = app.turning_points.run(pump)
    user = backend.calls_for(TPD)[0]["messages"][1]["content"]
    assert "Night shift" not in user  # situations are not part of the detector's context
    assert "R8 · cue" in user and "R2 · observation" in user and "No summary yet." in user
    assert run.created == [] and run.input_id == "none"  # nothing proposed, nothing stored


def test_a_bad_trigger_is_rejected_and_logged(app, backend, pump):
    add(app, "other", [cand("c1", "cue", "Hot tank")])  # R9, a cue in another case
    backend.add(TPD, {"turning_points": [tp("R3"), tp("R99"), tp("unknown"), tp("R9"),
                                         tp(" R8 ", content="Reframed to hydraulic"), tp("R8", rationale=" ")]})
    run = app.turning_points.run(pump)

    assert len(run.created) == 1 and app.store.get_record(run.created[0]).content == "Reframed to hydraulic"
    assert [rej.reason for rej in run.rejected] == [
        "trigger_not_a_cue: is a hypothesis, not a cue", "trigger_not_a_cue: not found",
        "trigger_not_a_cue: no trigger given", "trigger_not_a_cue: in another case", "blank rationale"]
    assert [o for o, _, _ in outcomes(app, pump, ProposalKind.turning_point)] == [
        "rejected", "rejected", "rejected", "rejected", "accepted", "rejected"]
    logged = [e.details for e in app.store.get_merge_log(input_id=run.input_id) if e.decision == "rejected"]
    assert [(d["temp_id"], d["trigger"]) for d in logged] == [("tp1", "R3"), ("tp2", "R99"), ("tp3", "unknown"),
                                                             ("tp4", "R9")]


def test_detector_skips_a_case_without_cues_and_survives_bad_output(app, backend):
    add(app, "pump", PUMP_CASE)
    assert app.turning_points.run("pump").skipped.startswith("no cue records")
    assert backend.calls_for(TPD) == []

    add(app, "pump", [cand("c1", "cue", "Hum changed")])
    backend.add(TPD, "not json", '{"turning_points": [{"content": "missing fields"}]}')
    run = app.turning_points.run("pump")
    assert run.failed and run.created == [] and app.store.get_proposals("pump") == []
    assert [row["status"] for row in app.call_log.rows(TPD)] == ["invalid", "invalid"]


# ---------------------------------------------------------------------------
# Question writer
# ---------------------------------------------------------------------------


def q(gap_id, text=None):
    return {"gap_id": gap_id, "question": text or f"Question about {gap_id}?"}


@pytest.fixture
def pump_gaps(app):
    add(app, "pump", PUMP_CASE)
    app.supervisor.update_gaps("pump")
    # G1/G2 missing_cue R3/R6, G3/G4 untested R2/R5, G5 no_alternatives R6, G6-G11 timeline,
    # G12/G13 unstated_confidence, G14-G16 missing_section
    return "pump"


def test_question_writer_keeps_at_most_five_ranked_questions_on_open_gaps(app, backend, pump_gaps):
    backend.add(QW, {"questions": [q("G2", "What did you notice right before you raised the minimum flow?"),
                                   q("G999"), q("G6"), q("G2", "Why did you raise it?"), q("G7"),
                                   q("G4"), q("G1"), q("G5", "  "), q("G3"), q("G14")],
                     "vague_records": []})
    run = app.question_writer.run(pump_gaps)

    questions = run.round.questions
    assert [(x.gap_id, x.rank, x.round) for x in questions] == [("G2", 1, 1), ("G6", 2, 1), ("G4", 3, 1),
                                                               ("G1", 4, 1), ("G3", 5, 1)]
    assert questions[0].text == "What did you notice right before you raised the minimum flow?"
    assert all(app.store.get_gap(x.gap_id).state == GapState.asked for x in questions)
    assert [(rej.proposal["gap_id"], rej.reason) for rej in run.round.rejected] == [
        ("G999", "unknown gap"),
        ("G2", "second question for the same gap"),
        ("G7", "past the limit of 1 timing questions per round"),
        ("G5", "blank question"),
        ("G14", "past the limit of 5 questions per round"),
    ]
    assert app.store.get_gap("G14").state == GapState.open  # cut questions leave their gap open
    accepted = [p for p in app.store.get_proposals(pump_gaps, ProposalKind.question) if p.outcome == "accepted"]
    assert [p.result_id for p in accepted] == [x.question_id for x in questions]


def test_question_writer_sees_only_open_gaps_and_rounds_count_up(app, backend, pump_gaps):
    backend.add(QW, {"questions": [q("G1"), q("G2")], "vague_records": []})
    app.question_writer.run(pump_gaps)
    app.supervisor.mark_answered("G2", "I1")

    backend.add(QW, {"questions": [q("G1"), q("G2"), q("G3")], "vague_records": []})
    second = app.question_writer.run(pump_gaps)
    gaps_text = backend.calls_for(QW)[1]["messages"][1]["content"]
    assert "Gap G1 " not in gaps_text and "Gap G2 " not in gaps_text and "Gap G3 " in gaps_text
    assert second.round.round == 2 and [x.gap_id for x in second.round.questions] == ["G3"]
    assert [rej.reason for rej in second.round.rejected] == ["gap is asked, not open", "gap is answered, not open"]


def test_question_writer_refuses_gaps_from_another_case(app, backend, pump_gaps):
    add(app, "other", [cand("c1", "decision", "Replace the seal")])
    app.supervisor.update_gaps("other")
    other_gap = app.store.list_gaps("other")[0].gap_id
    backend.add(QW, {"questions": [q(other_gap)], "vague_records": []})
    run = app.question_writer.run(pump_gaps)
    assert run.round.questions == [] and run.round.rejected[0].reason == "gap belongs to another case"
    assert app.store.get_gap(other_gap).state == GapState.open


def test_vague_record_flags_are_stored_with_their_round(app, backend, pump_gaps):
    add(app, "other", [cand("c1", "observation", "Something seemed off")])  # R7, another case
    backend.add(QW, {"questions": [q("G1")],
                     "vague_records": [{"record_id": "R4", "reason": "No reading or location given"},
                                       {"record_id": "R4", "reason": "Same again"},
                                       {"record_id": "R7", "reason": "Not this case"},
                                       {"record_id": "R99", "reason": "Unknown"},
                                       {"record_id": "R1", "reason": " "}]})
    run = app.question_writer.run(pump_gaps)
    assert [(f.record_id, f.reason, f.round) for f in run.round.flags] == [("R4", "No reading or location given", 1)]
    assert [rej.reason for rej in run.round.rejected] == [
        "record already flagged this round", "not a record in this case", "not a record in this case",
        "blank reason"]
    assert [o for o, _, _ in outcomes(app, pump_gaps, ProposalKind.vague_flag)] == [
        "accepted", "rejected", "rejected", "rejected", "rejected"]


def test_a_record_is_flagged_as_vague_only_once(app, backend, pump_gaps):
    flag = {"record_id": "R4", "reason": "No reading or location given"}
    backend.add(QW, {"questions": [q("G1")], "vague_records": [flag]},
                {"questions": [q("G2")], "vague_records": [flag]})
    app.question_writer.run(pump_gaps)
    second = app.question_writer.run(pump_gaps)
    assert second.round.flags == [] and second.round.rejected[0].reason == "record already flagged in round 1"
    assert len(app.store.get_vague_flags(pump_gaps)) == 1


def test_question_writer_prompt_gets_the_limits_and_skips_when_nothing_is_open(app, backend, pump_gaps):
    backend.add(QW, {"questions": [], "vague_records": []})
    app.question_writer.run(pump_gaps)
    system = backend.calls_for(QW)[0]["messages"][0]["content"]
    assert "at most 5 questions" in system.lower() and "At most 1 of your questions" in system

    add(app, "empty", [cand("c1", "constraint", "Two hours of downtime at most"),
                       cand("c2", "resolution_criterion", "Below 1 mm/s"), cand("c3", "reflection", "Check flow")])
    app.supervisor.update_gaps("empty")
    assert app.question_writer.run("empty").skipped == "no open gaps"
    assert len(backend.calls_for(QW)) == 1


# ---------------------------------------------------------------------------
# Case linker
# ---------------------------------------------------------------------------


@pytest.fixture
def linked_cases(app):
    """Three cases with one cue and one turning point each, and summaries."""
    ids = {}
    for case, summary in [("pump-a", "Pump vibration traced to low-flow recirculation"),
                          ("pump-b", "Pump vibration traced to recirculation at low flow"),
                          ("press", "Press pressure loss traced to internal pump wear")]:
        r = add(app, case, [cand("c1", "cue", f"cue in {case}"),
                            cand("c2", "turning_point", f"reframe in {case}", trigger="c1"),
                            cand("c3", "hypothesis", f"hypothesis in {case}")])
        app.store.add_summary(case, summary, [], r.input_id, llm_call_id=0)
        ids[case] = r.created
    return ids  # turning points: pump-a R2, pump-b R5, press R8


def link(source, type_, target, reason="Both experts dropped a mechanical frame after a flow cue"):
    return {"source_record_id": source, "type": type_, "target_record_id": target, "reason": reason}


def test_linker_adds_only_cross_case_links_between_turning_points_with_reasons(app, backend, linked_cases):
    app.config.linker.top_k = 1  # only pump-b is shown
    backend.add(LINKER, {"links": [
        link("R2", "similar_to", "R5"),
        link("R2", "differs_from", "R5", "Same vibration symptom; one expert tested flow first, the other not"),
        link("R2", "similar_to", "R5"),  # already added above
        link("R2", "similar_to", "R2"),  # same case
        link("R2", "similar_to", "R4"),  # a cue, not a turning point
        link("R5", "similar_to", "R2"),  # source in another case
        link("R2", "similar_to", "R8"),  # press was not shown
        link("R2", "similar_to", "R5", "  "),
    ]})
    run = app.linker.run("pump-a")

    assert [c for c, _ in run.similar_cases] == ["pump-b"]
    rels = [(r.type, r.target_id, r.note) for r in app.store.get_record("R2").relations]
    assert rels == [("similar_to", "R5", "Both experts dropped a mechanical frame after a flow cue"),
                    ("differs_from", "R5", "Same vibration symptom; one expert tested flow first, the other not")]
    assert [rej.reason for rej in run.result.rejected] == [
        "link already exists", "similar_to must point to another case", "target is not a turning point",
        "source is not a turning point in this case", "target is in a case the linker was not shown",
        "blank reason"]
    assert app.store.get_input(run.result.input_id).kind == "agent_proposal"
    decisions = [e.decision for e in app.store.get_merge_log(input_id=run.result.input_id)]
    assert decisions.count("relation_added") == 2 and decisions.count("relation_dropped") == 6


def test_linker_context_and_skips(app, backend, linked_cases):
    backend.add(LINKER, {"links": []})
    app.linker.run("pump-a")
    user = backend.calls_for(LINKER)[0]["messages"][1]["content"]
    assert "This case: pump-a" in user and "Other case: pump-b" in user and "Other case: press" in user
    assert "hypothesis in" not in user  # turning points only

    add(app, "lonely", [cand("c1", "observation", "A reading")])
    assert app.linker.run("lonely").skipped == "this case has no turning points"
    assert len(backend.calls_for(LINKER)) == 1


def test_linker_schema_only_allows_cross_case_types(app, backend, linked_cases):
    backend.add(LINKER, {"links": [link("R2", "supports", "R5")]}, {"links": [link("R2", "supports", "R5")]})
    run = app.linker.run("pump-a")
    assert run.failed and app.store.get_record("R2").relations == []
    schema = backend.calls_for(LINKER)[0]["response_format"]["json_schema"]["schema"]
    assert '"similar_to", "differs_from"' in str(schema).replace("'", '"')
