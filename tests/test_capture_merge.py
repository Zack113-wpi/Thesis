"""C1: Merge validation, relations, sequence placement, near-duplicates, merge log."""

from datetime import datetime

import numpy as np
import pytest

from capture.merge import Merge
from capture.schema import NONE, GapRule
from core.embeddings import HashingEmbedder
from tests.capture_helpers import PUMP_CASE, ask, cand, ingest, order, rel


def decisions(store, input_id=None, record_id=None):
    return [e.decision for e in store.get_merge_log(input_id=input_id, record_id=record_id)]


def placed_rule(store, record_id):
    [entry] = [e for e in store.get_merge_log(record_id=record_id) if e.decision == "placed"]
    return entry.details["rule"]


# ---------------------------------------------------------------------------
# Storing and reading back
# ---------------------------------------------------------------------------


def test_valid_candidate_is_stored_with_assigned_fields(store, merge):
    result = ingest(store, merge, "pump", [cand(
        "c1", "observation", "Vibration rose at the drive end",
        raw_value="0.8 -> 2.4 mm/s over 3 h", confidence="medium", source="documented",
        event_time="2026-03-02T14:00", context_tags=["pump P-101", "drive end"])])

    assert result.created == ["R1"] and result.rejected == [] and result.temp_ids == {"c1": "R1"}
    rec = store.get_record("R1")
    assert rec.case_id == "pump" and rec.input_id == result.input_id
    assert rec.item_type == "observation" and rec.content == "Vibration rose at the drive end"
    assert rec.raw_value == "0.8 -> 2.4 mm/s over 3 h"
    assert rec.event_time == "2026-03-02T14:00" and rec.source == "documented" and rec.confidence == "medium"
    assert rec.status == "active" and rec.context_tags == ["pump P-101", "drive end"]
    assert rec.sequence == 1.0 and rec.embedding_model == "hashing-256"
    datetime.fromisoformat(rec.recorded_time)
    ids, matrix = store.get_embeddings("pump")
    assert ids == ["R1"] and matrix.shape == (1, 256)
    assert decisions(store, record_id="R1") == ["created", "placed"]


def test_case_is_a_query_over_records(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    ingest(store, merge, "chiller", [cand("c1", "observation", "Compressor short-cycling")])
    assert order(store, "pump") == ["R1", "R2", "R3", "R4", "R5", "R6"]
    assert order(store, "chiller") == ["R7"]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("field", ["content", "raw_value", "event_time", "frame_before", "trigger", "temp_id"])
def test_blank_field_rejects_the_record_and_is_logged(store, merge, field):
    bad = {**cand("bad", "observation", "Noise from the bearing housing"), field: "   "}
    result = ingest(store, merge, "pump", [bad, cand("ok", "hypothesis", "Bearing wear")])

    assert result.created == ["R1"]  # the good record in the same batch survives
    rejected = [e for e in store.get_merge_log(input_id=result.input_id) if e.decision == "rejected"]
    assert len(rejected) == 1
    assert rejected[0].record_id == NONE
    assert rejected[0].details["reason"] == "blank_field" and field in rejected[0].details["fields"]


def test_blank_context_tag_rejects_the_record(store, merge):
    result = ingest(store, merge, "pump", [cand("c1", "cue", "Hum changed pitch", context_tags=["pump", " "])])
    assert result.created == [] and result.rejected == ["c1"]


@pytest.mark.parametrize("bad", [
    {"item_type": "symptom"},
    {"source": "rumour"},
    {"confidence": "certain"},
    {"status": "deleted"},
    {"relations": [{"type": "causes", "target": "c2", "note": "x"}]},
])
def test_bad_enum_value_is_rejected(store, merge, bad):
    result = ingest(store, merge, "pump", [{**cand("c1", "hypothesis", "Impeller damage"), **bad}])
    assert result.created == []
    [entry] = store.get_merge_log(input_id=result.input_id)
    assert entry.decision == "rejected" and entry.details["reason"] == "invalid_structure"


def test_missing_field_is_rejected(store, merge):
    incomplete = cand("c1", "observation", "Discharge pressure fluctuating")
    del incomplete["raw_value"]
    result = ingest(store, merge, "pump", [incomplete])
    assert result.created == [] and result.rejected == ["c1"]


def test_duplicate_temp_id_in_batch_is_rejected(store, merge):
    result = ingest(store, merge, "pump", [cand("c1", "cue", "Smell of hot oil"),
                                          cand("c1", "cue", "Paint blistered on the casing")])
    assert result.created == ["R1"] and result.rejected == ["c1"]


def test_raw_value_rules(store, merge):
    result = ingest(store, merge, "pump", [
        cand("c1", "observation", "Operator reported a rattle", raw_value="n/a"),
        cand("c2", "hypothesis", "Cavitation", raw_value="NPSH margin 0.5 m"),
        cand("c3", "observation", "Suction pressure low", raw_value="0.4 bar"),
    ])
    r1, r2, r3 = (store.get_record(r) for r in result.created)
    assert r1.raw_value == "none"  # an observation without a reading
    assert r2.raw_value == "n/a"  # only observations carry raw values
    assert r3.raw_value == "0.4 bar"
    assert decisions(store, record_id=r1.record_id) == ["created", "coerced", "placed"]
    assert decisions(store, record_id=r3.record_id) == ["created", "placed"]


def test_sentinel_case_is_normalised(store, merge):
    result = ingest(store, merge, "pump", [cand("c1", "observation", "Seal dripping",
                                               raw_value="None", event_time="Unknown")])
    rec = store.get_record(result.created[0])
    assert rec.raw_value == "none" and rec.event_time == "unknown"


def test_turning_point_fields_apply_only_to_turning_points(store, merge):
    result = ingest(store, merge, "pump", [
        cand("c1", "hypothesis", "Soft foot on the motor base", frame_after="structural"),
        cand("c2", "turning_point", "Stopped treating it as alignment", frame_after="n/a"),
    ])
    hyp, tp = (store.get_record(r) for r in result.created)
    assert hyp.frame_after == "n/a"
    assert tp.frame_after == "unknown" and tp.frame_before == "mechanical fault"


def test_agent_inferred_records_wait_for_confirmation(store, merge):
    result = ingest(store, merge, "pump", [cand("c0", "cue", "Vibration dropped with the valve open"),
                                           cand("c1", "turning_point", "Shift to hydraulic explanation",
                                                trigger="c0", source="agent_inferred", status="active")],
                    kind="agent_proposal")
    assert store.get_record(result.created[1]).status == "needs_confirmation"


def test_new_record_cannot_start_as_revised(store, merge):
    result = ingest(store, merge, "pump", [cand("c1", "hypothesis", "Bearing wear", status="revised")])
    assert store.get_record(result.created[0]).status == "active"


# ---------------------------------------------------------------------------
# Relations
# ---------------------------------------------------------------------------


def test_relations_between_records_in_the_same_batch(store, merge):
    ingest(store, merge, "pump", [
        cand("c1", "hypothesis", "Shaft misalignment"),
        cand("c2", "evidence", "Coupling insert worn on one side", relations=[rel("supports", "c1", "wear pattern")]),
    ])
    [r] = store.get_record("R2").relations
    assert (r.source_record_id, r.type, r.target_id, r.target_kind, r.note) == (
        "R2", "supports", "R1", "record", "wear pattern")


def test_relation_to_an_existing_record(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    ingest(store, merge, "pump", [cand("c1", "evidence", "Alignment report", relations=[rel("rules_out", "R2")])])
    assert [(r.type, r.target_id) for r in store.get_record("R7").relations] == [("rules_out", "R2")]


def test_relation_to_a_missing_target_is_dropped_and_the_record_kept(store, merge):
    result = ingest(store, merge, "pump", [cand("c1", "evidence", "Oil analysis clean",
                                               relations=[rel("contradicts", "R99")])])
    assert result.created == ["R1"]
    assert store.get_record("R1").relations == []
    [dropped] = [e for e in store.get_merge_log(record_id="R1") if e.decision == "relation_dropped"]
    assert dropped.details == {"type": "contradicts", "target": "R99", "reason": "target not found"}


@pytest.mark.parametrize("relation, reason", [
    (rel("similar_to", "c1"), "similar_to must point to another case"),
    (rel("supports", "R1"), "supports must stay within the case"),
    (rel("supports", "c2"), "relation to itself"),
    (rel("supports", "c1", "  "), "blank target or note"),
    (rel("triggered", "c1"), "triggered must go from a cue to a turning point"),
    (rel("answers", "Q7"), "answers target is not a question or gap in this case"),
])
def test_invalid_relations_are_dropped(store, merge, relation, reason):
    ingest(store, merge, "other", [cand("c1", "hypothesis", "Unrelated case record")])  # R1, another case
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Bearing wear"),
                                  cand("c2", "evidence", "Bearing temperature normal", relations=[relation])])
    assert store.get_record("R3").relations == []
    [dropped] = [e for e in store.get_merge_log(record_id="R3") if e.decision == "relation_dropped"]
    assert dropped.details["reason"] == reason


def test_cross_case_relation_to_another_case_is_kept(store, merge):
    ingest(store, merge, "pump-a", [cand("c1", "turning_point", "Reframed as recirculation")])
    ingest(store, merge, "pump-b", [cand("c1", "turning_point", "Reframed as soft foot",
                                         relations=[rel("differs_from", "R1", "same symptom, different cause")])])
    [r] = store.get_record("R2").relations
    assert (r.type, r.target_id) == ("differs_from", "R1")


def test_answer_records_are_linked_to_their_question(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    qid = ask(store, "pump", GapRule.missing_cue, "R6")
    result = ingest(store, merge, "pump", [
        cand("a1", "cue", "Vibration dropped whenever the discharge valve was opened further"),
        cand("a2", "observation", "Flow was well below the pump's design point", raw_value="none"),
    ], kind="answer", question_id=qid)
    for rid in result.created:
        assert [(r.type, r.target_id, r.target_kind) for r in store.get_record(rid).relations] == [
            ("answers", qid, "question")]


def test_revises_keeps_both_records_and_marks_the_old_one_revised(store, merge):
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Shaft misalignment", confidence="high")])
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Misalignment unlikely after the laser check",
                                       confidence="low", relations=[rel("revises", "R1")])])
    old, new = store.get_record("R1"), store.get_record("R2")
    assert old.content == "Shaft misalignment" and old.status == "revised"
    assert new.status == "active"
    assert [h["status"] for h in store.get_status_history("R1")] == ["active", "revised"]
    assert "status_changed" in decisions(store, record_id="R1")


def test_turning_point_trigger_resolves_and_adds_triggered_relation(store, merge):
    result = ingest(store, merge, "pump", [
        cand("c1", "cue", "Vibration dropped when the discharge valve opened"),
        cand("c2", "turning_point", "Switched from mechanical to hydraulic explanation", trigger="c1"),
    ])
    cue, tp = result.created
    assert store.get_record(tp).trigger == cue
    assert [(r.type, r.target_id) for r in store.get_record(cue).relations] == [("triggered", tp)]


@pytest.mark.parametrize("trigger", ["R99", "c1"])
def test_unresolvable_trigger_becomes_unknown_and_is_logged(store, merge, trigger):
    result = ingest(store, merge, "pump", [
        cand("c1", "hypothesis", "Recirculation"),  # not a cue
        cand("c2", "turning_point", "Changed approach", trigger=trigger),
    ])
    tp = result.created[1]
    assert store.get_record(tp).trigger == "unknown"
    assert "trigger_unresolved" in decisions(store, record_id=tp)


# ---------------------------------------------------------------------------
# Sequence placement
# ---------------------------------------------------------------------------


def test_unknown_times_follow_input_order(store, merge):
    ingest(store, merge, "pump", PUMP_CASE[:3])
    ingest(store, merge, "pump", PUMP_CASE[3:])
    assert [r.sequence for r in store.get_case_records("pump")] == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    assert placed_rule(store, "R4") == "input order"


def test_known_times_are_ordered_by_time(store, merge):
    ingest(store, merge, "pump", [cand("c1", "observation", "Alarm", event_time="2026-03-01"),
                                  cand("c2", "decision", "Raise min flow", event_time="2026-03-03")])
    ingest(store, merge, "pump", [cand("c1", "action", "Alignment check", event_time="2026-03-02T09:30")])
    assert order(store, "pump") == ["R1", "R3", "R2"]
    assert placed_rule(store, "R3") == "event_time"


def test_a_bare_date_is_not_ordered_against_a_time_on_the_same_day(store, merge):
    # Found in the first live run: "2026-03-14" was treated as midnight and jumped ahead of 22:00.
    ingest(store, merge, "press", [cand("c1", "situation", "Supervisor called", event_time="2026-03-14T22:00"),
                                   cand("c2", "observation", "Cycle time 19 s", event_time="2026-03-14"),
                                   cand("c3", "action", "Valve bench test", event_time="2026-03-14T23:30"),
                                   cand("c4", "action", "Case drain measured", event_time="2026-03-15T06:00")])
    assert order(store, "press") == ["R1", "R2", "R3", "R4"]
    ingest(store, merge, "press", [cand("c1", "observation", "Earlier symptom", event_time="2026-03-13")])
    assert order(store, "press") == ["R5", "R1", "R2", "R3", "R4"]


def test_timed_record_goes_as_late_as_time_order_allows(store, merge):
    ingest(store, merge, "pump", [cand("c1", "observation", "Alarm", event_time="2026-03-01"),
                                  cand("c2", "hypothesis", "Misalignment"),  # untimed
                                  cand("c3", "decision", "Raise min flow", event_time="2026-03-03")])
    ingest(store, merge, "pump", [cand("c1", "action", "Alignment check", event_time="2026-03-02")])
    assert order(store, "pump") == ["R1", "R2", "R4", "R3"]


def test_missing_cue_answer_goes_before_the_decision(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    qid = ask(store, "pump", GapRule.missing_cue, "R6")
    ingest(store, merge, "pump", [
        cand("a1", "cue", "Vibration dropped whenever the discharge valve was opened further"),
        cand("a2", "observation", "Flow well below design point"),
    ], kind="answer", question_id=qid)
    assert order(store, "pump") == ["R1", "R2", "R3", "R4", "R5", "R7", "R8", "R6"]
    assert placed_rule(store, "R7") == "answer to missing_cue: before R6"


def test_untested_hypothesis_answer_goes_after_the_hypothesis(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    qid = ask(store, "pump", GapRule.untested_hypothesis, "R5")
    ingest(store, merge, "pump", [
        cand("a1", "action", "Throttled the discharge valve in steps"),
        cand("a2", "observation", "Vibration fell as flow rose", raw_value="2.4 -> 0.9 mm/s"),
    ], kind="answer", question_id=qid)
    assert order(store, "pump") == ["R1", "R2", "R3", "R4", "R5", "R7", "R8", "R6"]


def test_missing_section_answer_places_constraints_early_and_reflections_last(store, merge):
    ingest(store, merge, "pump", [cand("c1", "situation", "Night shift, plant at full demand"),
                                  cand("c2", "system_context", "Two pumps in parallel"),
                                  cand("c3", "observation", "Vibration alarm"),
                                  cand("c4", "decision", "Raise min flow")])
    qid = ask(store, "pump", GapRule.missing_section, NONE)
    ingest(store, merge, "pump", [
        cand("a1", "constraint", "Pump could not be stopped before morning"),
        cand("a2", "reflection", "I should have checked the flow first"),
        cand("a3", "resolution_criterion", "Below 1 mm/s for a week"),
    ], kind="answer", question_id=qid)
    assert order(store, "pump") == ["R1", "R2", "R5", "R7", "R3", "R4", "R6"]


def test_answer_with_a_real_time_is_placed_by_time(store, merge):
    ingest(store, merge, "pump", [cand("c1", "observation", "Alarm", event_time="2026-03-01"),
                                  cand("c2", "action", "Alignment check", event_time="2026-03-02"),
                                  cand("c3", "decision", "Raise min flow", event_time="2026-03-04")])
    qid = ask(store, "pump", GapRule.missing_cue, "R3")
    ingest(store, merge, "pump", [cand("a1", "cue", "Valve effect", event_time="2026-03-01T12:00")],
           kind="answer", question_id=qid)
    assert order(store, "pump") == ["R1", "R4", "R2", "R3"]


def test_turning_point_with_unknown_time_goes_right_after_its_trigger(store, merge):
    ingest(store, merge, "pump", [cand("c1", "observation", "Alarm"),
                                  cand("c2", "cue", "Vibration dropped with the valve open"),
                                  cand("c3", "hypothesis", "Recirculation")])
    ingest(store, merge, "pump", [cand("p1", "turning_point", "Mechanical to hydraulic", trigger="R2",
                                       source="agent_inferred", status="needs_confirmation")],
           kind="agent_proposal")
    assert order(store, "pump") == ["R1", "R2", "R4", "R3"]


def test_twenty_nested_insertions_keep_order_without_renumbering(store, merge):
    ingest(store, merge, "pump", [cand("c1", "observation", "first"), cand("c2", "decision", "last")])
    target = "R2"
    inserted = []
    for i in range(20):
        qid = ask(store, "pump", GapRule.missing_cue, target)
        result = ingest(store, merge, "pump", [cand("a", "cue", f"cue number {i}")],
                        kind="answer", question_id=qid)
        target = result.created[0]
        inserted.append(target)

    records = store.get_case_records("pump")
    assert [r.record_id for r in records] == ["R1"] + inserted[::-1] + ["R2"]
    sequences = [r.sequence for r in records]
    assert all(a < b for a, b in zip(sequences, sequences[1:]))
    assert (records[0].sequence, records[-1].sequence) == (1.0, 2.0)  # untouched: no renumbering
    assert not any(e.decision == "sequence_tight" for e in store.get_merge_log())


# ---------------------------------------------------------------------------
# Near-duplicates
# ---------------------------------------------------------------------------


def test_near_duplicate_marks_only_the_new_record_disputed(store, merge):
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Shaft misalignment at the coupling")])
    result = ingest(store, merge, "pump", [cand("c1", "hypothesis", "shaft misalignment at the coupling.")])

    assert result.disputed == ["R2"]
    assert store.get_record("R1").status == "active"
    assert store.get_record("R2").status == "disputed"
    assert [h["status"] for h in store.get_status_history("R2")] == ["active", "disputed"]
    [entry] = [e for e in store.get_merge_log(record_id="R2") if e.decision == "disputed"]
    assert entry.details["similar_to"] == "R1" and entry.details["similarity"] >= 0.92
    assert len(store.get_case_records("pump")) == 2  # nothing deleted


def test_near_duplicate_within_one_batch(store, merge):
    result = ingest(store, merge, "pump", [cand("c1", "observation", "Bearing temperature normal"),
                                          cand("c2", "observation", "Bearing temperature normal")])
    assert result.disputed == ["R2"]


def test_revises_link_explains_similarity(store, merge):
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Shaft misalignment at the coupling")])
    result = ingest(store, merge, "pump", [cand("c1", "hypothesis", "Shaft misalignment at the coupling",
                                               confidence="low", relations=[rel("revises", "R1")])])
    assert result.disputed == []
    assert store.get_record("R2").status == "active"
    assert "similarity_explained" in decisions(store, record_id="R2")


def test_records_of_different_types_are_not_compared(store, merge):
    ingest(store, merge, "pump", [cand("c1", "hypothesis", "Recirculation at low flow")])
    result = ingest(store, merge, "pump", [cand("c1", "cue", "Recirculation at low flow")])
    assert result.disputed == []


def test_records_in_other_cases_are_not_compared(store, merge):
    ingest(store, merge, "pump-a", [cand("c1", "hypothesis", "Shaft misalignment")])
    result = ingest(store, merge, "pump-b", [cand("c1", "hypothesis", "Shaft misalignment")])
    assert result.disputed == []


def test_dissimilar_records_are_not_flagged(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    assert not any(e.decision == "disputed" for e in store.get_merge_log())


# ---------------------------------------------------------------------------
# Transactions and the summarizer hook
# ---------------------------------------------------------------------------


class _BrokenEmbedder:
    model_name = "broken"

    def embed(self, texts, context=None):
        raise RuntimeError("embedding service down")


def test_merge_is_all_or_nothing(store, capture_config):
    input_id = store.add_input("pump", "document", "text")
    broken = Merge(store, _BrokenEmbedder(), capture_config.merge)
    with pytest.raises(RuntimeError):
        broken.merge(input_id, PUMP_CASE)
    assert store.get_case_records("pump") == [] and store.get_merge_log() == []
    working = Merge(store, HashingEmbedder(), capture_config.merge)
    assert working.merge(input_id, PUMP_CASE[:1]).created == ["R1"]  # counter rolled back too


def test_on_merged_runs_after_records_are_written(store, capture_config):
    calls = []
    m = Merge(store, HashingEmbedder(), capture_config.merge,
              on_merged=lambda case, inp: calls.append((case, inp, len(store.get_case_records(case)))))
    result = ingest(store, m, "pump", PUMP_CASE[:2])
    assert calls == [("pump", result.input_id, 2)]
    ingest(store, m, "pump", [cand("c1", "hypothesis", "   ")])  # nothing created
    assert len(calls) == 1


def test_embeddings_are_stored_next_to_records(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    ids, matrix = store.get_embeddings("pump", item_type="hypothesis")
    assert ids == ["R2", "R5"]
    assert np.allclose(np.linalg.norm(matrix, axis=1), 1.0)
