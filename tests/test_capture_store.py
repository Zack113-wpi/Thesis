"""C1: storage guarantees that hold even if Merge has a bug."""

import sqlite3

import pytest

from capture.config import CaptureConfig, load_capture_config
from core.config import load_yaml
from capture.schema import GapRule
from tests.capture_helpers import PUMP_CASE, ask, ingest, rel


def test_config_loads_with_every_gap_rule_placed():
    cfg = load_capture_config()
    assert set(cfg.merge.answer_placement) == set(GapRule)
    assert cfg.questions.max_questions_per_round == 5


def test_config_missing_a_placement_is_rejected():
    raw = load_yaml("capture.yaml")
    del raw["merge"]["answer_placement"]["missing_cue"]
    with pytest.raises(ValueError, match="missing_cue"):
        CaptureConfig.model_validate(raw)


@pytest.mark.parametrize("table, column", [
    ("records", "content"),
    ("relations", "note"),
    ("status_events", "status"),
    ("merge_log", "decision"),
    ("inputs", "text"),
    ("gaps", "description"),
    ("gap_events", "state"),
    ("questions", "text"),
    ("vague_flags", "reason"),
    ("proposals", "outcome"),
])
def test_append_only_tables_reject_update_and_delete(store, merge, table, column):
    alarm_led_to_check = {**PUMP_CASE[0], "relations": [rel("led_to", "c3")]}
    result = ingest(store, merge, "pump", [alarm_led_to_check] + PUMP_CASE[1:3])
    ask(store, "pump", GapRule.missing_cue, result.created[2])
    store.add_vague_flag("pump", result.created[0], "no location given", 1, llm_call_id=0)
    store.add_proposal("pump", "capture.question_writer", "question", {"gap_id": "G1"}, 0, "rejected",
                       reason="unknown gap")
    assert store.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] > 0

    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        with store.conn:
            store.conn.execute(f"UPDATE {table} SET {column} = 'changed'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        with store.conn:
            store.conn.execute(f"DELETE FROM {table}")


def test_database_rejects_blank_fields_even_without_merge(store, merge):
    ingest(store, merge, "pump", PUMP_CASE[:1])
    with pytest.raises(sqlite3.IntegrityError):
        with store.conn:
            store.conn.execute(
                """INSERT INTO records SELECT 'R99', case_id, input_id, item_type, '   ', raw_value,
                   event_time, recorded_time, 9.0, source, confidence, context_tags, frame_before,
                   "trigger", frame_after, behavior_change, embedding, embedding_model
                   FROM records WHERE record_id = 'R1'""")


def test_answer_input_needs_an_existing_question(store):
    with pytest.raises(ValueError, match="existing question"):
        store.add_input("pump", "answer", "some answer", question_id="Q42")


def test_gap_with_same_fingerprint_is_not_duplicated(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    a = store.add_gap("pump", GapRule.missing_cue, ["R6"], "R6", "no cue before R6", "missing_cue:R6")
    b = store.add_gap("pump", GapRule.missing_cue, ["R6"], "R6", "no cue before R6", "missing_cue:R6")
    assert a == b
    assert store.get_gap(a).state == "open"
    store.set_gap_state(a, "asked", "question Q1 written")
    assert store.get_gap(a).state == "asked"
