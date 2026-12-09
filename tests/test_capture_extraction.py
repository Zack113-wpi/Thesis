"""C2: ingest -> extractor -> merge -> summarizer, with a scripted backend."""

import json

import pytest

from capture.extractor import NEW_CASE, split_into_chunks
from capture.runtime import build_capture
from core.embeddings import HashingEmbedder
from core.render import render_records
from tests.capture_helpers import cand, rel
from tests.fakes import FakeBackend

REPORT = """Press 4 cycle time went from 12 s to 19 s; pressure peaked at 182 bar against a 210 bar setpoint.
My first thought was the relief valve. We bench-tested it and it cracked at 212 bar, so it was fine."""


def extraction(*records):
    return {"records": list(records)}


def summary(text, cited):
    return {"summary": text, "cited_record_ids": cited}


FIRST_RECORDS = extraction(
    cand("c1", "observation", "Cycle time slowed badly", raw_value="12 s -> 19 s", source="documented"),
    cand("c2", "observation", "Pressure never reached setpoint", raw_value="peak 182 bar vs 210 bar setpoint",
         source="documented"),
    cand("c3", "hypothesis", "Main relief valve leaking", source="documented"),
    cand("c4", "evidence", "Relief valve cracked at 212 bar on the bench", source="documented",
         relations=[rel("rules_out", "c3", "valve tested fine")]),
)


@pytest.fixture
def backend():
    return FakeBackend()


@pytest.fixture
def capture(backend):
    return build_capture(":memory:", backend=backend, embedder=HashingEmbedder())


def test_ingest_stores_records_raw_values_and_a_summary(capture, backend):
    backend.add("capture.extractor", FIRST_RECORDS)
    backend.add("capture.summarizer", summary("Expert suspected the relief valve [R3], ruled out by test [R4].",
                                              ["R3", "R4"]))
    result = capture.pipeline.ingest("press4", REPORT, "document", source_path="report.md")

    assert result.created == ["R1", "R2", "R3", "R4"] and result.failed_chunks == 0
    records = capture.store.get_case_records("press4")
    assert [r.raw_value for r in records if r.item_type == "observation"] == [
        "12 s -> 19 s", "peak 182 bar vs 210 bar setpoint"]
    assert [(rel.type, rel.target_id) for rel in records[3].relations] == [("rules_out", "R3")]

    s = capture.store.get_summary("press4")
    assert s.version == 1 and s.cited_record_ids == ["R3", "R4"] and s.input_id == result.input_id

    extractor_call = backend.calls_for("capture.extractor")[0]["messages"][1]["content"]
    assert NEW_CASE in extractor_call and "relief valve" in extractor_call
    summarizer_call = backend.calls_for("capture.summarizer")[0]["messages"][1]["content"]
    assert "[R3 · hypothesis · documented" in summarizer_call and "(new)" in summarizer_call

    rows = capture.call_log.rows()
    assert [(r["agent"], r["status"]) for r in rows] == [("capture.extractor", "ok"), ("capture.summarizer", "ok")]
    assert all(json.loads(r["context"])["case_id"] == "press4" for r in rows)


def test_second_input_sees_the_summary_and_creates_version_two(capture, backend):
    backend.add("capture.extractor", FIRST_RECORDS,
                extraction(cand("c1", "cue", "Pump whined when holding pressure", source="expert_testimony")))
    backend.add("capture.summarizer", summary("Relief valve suspected [R3].", ["R3"]),
                summary("Relief valve ruled out [R4]; pump whine noticed [R5].", ["R4", "R5"]))
    capture.pipeline.ingest("press4", REPORT, "document")
    capture.pipeline.ingest("press4", "It whined when holding pressure.", "transcript")

    assert capture.store.get_summary("press4").version == 2
    second_extractor_prompt = backend.calls_for("capture.extractor")[1]["messages"][1]["content"]
    assert "Relief valve suspected [R3]." in second_extractor_prompt
    assert capture.store.get_record("R5").source == "expert_testimony"


def test_extractor_failing_twice_skips_the_chunk(capture, backend):
    backend.add("capture.extractor", '{"records": [{"temp_id": "c1"}]}', "garbage")
    result = capture.pipeline.ingest("press4", REPORT, "document")
    assert result.created == [] and result.failed_chunks == 1
    assert capture.store.get_input(result.input_id).text == REPORT  # the raw input is kept
    assert capture.store.get_summary("press4") is None
    assert [r["status"] for r in capture.call_log.rows()] == ["invalid", "invalid"]


def test_one_bad_record_does_not_sink_the_batch(capture, backend):
    bad = cand("c5", "hypothesis", "   ")
    backend.add("capture.extractor", extraction(*FIRST_RECORDS["records"], bad))
    backend.add("capture.summarizer", summary("Relief valve ruled out [R4].", ["R4"]))
    result = capture.pipeline.ingest("press4", REPORT, "document")
    assert len(result.created) == 4 and result.rejected == ["c5"]


def test_summary_citing_unknown_ids_is_retried_then_previous_kept(capture, backend):
    backend.add("capture.extractor", FIRST_RECORDS, extraction(cand("c1", "outcome", "Pump replaced")))
    backend.add("capture.summarizer", summary("Relief valve suspected [R3].", ["R3"]),
                summary("Mentions [R99].", []), summary("Still mentions [R42].", ["R42"]))
    capture.pipeline.ingest("press4", REPORT, "document")
    capture.pipeline.ingest("press4", "The pump was replaced.", "document")

    current = capture.store.get_summary("press4")
    assert current.version == 1 and current.text == "Relief valve suspected [R3]."
    failed = [r for r in capture.call_log.rows("capture.summarizer") if r["status"] == "invalid"]
    assert len(failed) == 2 and "R99" in failed[0]["error"]


def test_overlong_summary_is_retried(capture, backend):
    backend.add("capture.extractor", FIRST_RECORDS)
    backend.add("capture.summarizer", summary("word " * 400, []), summary("Short [R3].", ["R3"]))
    capture.pipeline.ingest("press4", REPORT, "document")
    assert capture.store.get_summary("press4").text == "Short [R3]."


def test_long_input_is_processed_chunk_by_chunk_with_fresh_summaries(backend):
    capture = build_capture(":memory:", backend=backend, embedder=HashingEmbedder())
    capture.config.extractor.max_input_chars = 500
    text = "\n\n".join(f"Paragraph {i}: " + "x" * 300 for i in range(3))
    backend.add("capture.extractor", *[extraction(cand("c1", "observation", f"Reading {i}")) for i in range(3)])
    backend.add("capture.summarizer", *[summary(f"Summary after chunk {i} [R{i + 1}].", [f"R{i + 1}"])
                                        for i in range(3)])
    result = capture.pipeline.ingest("press4", text, "document")
    assert result.chunks == 3 and result.created == ["R1", "R2", "R3"]
    prompts = [c["messages"][1]["content"] for c in backend.calls_for("capture.extractor")]
    assert NEW_CASE in prompts[0] and "Summary after chunk 0" in prompts[1] and "Summary after chunk 1" in prompts[2]
    assert capture.store.get_summary("press4").version == 3


def test_ingest_refuses_answers(capture):
    with pytest.raises(ValueError, match="question loop"):
        capture.pipeline.ingest("press4", "text", "answer")


@pytest.mark.parametrize("text, limit, expected", [
    ("one\n\ntwo\n\nthree", 100, ["one\n\ntwo\n\nthree"]),
    ("aaaa\n\nbbbb\n\ncccc", 10, ["aaaa\n\nbbbb", "cccc"]),
    ("First sentence here. Second sentence here.", 25, ["First sentence here.", "Second sentence here."]),
    ("x" * 25, 10, ["x" * 10, "x" * 10, "x" * 5]),
])
def test_split_into_chunks(text, limit, expected):
    chunks = split_into_chunks(text, limit)
    assert chunks == expected and all(len(c) <= limit for c in chunks)


def test_render_shows_ids_tags_raw_values_and_relations(capture, backend):
    backend.add("capture.extractor", FIRST_RECORDS)
    backend.add("capture.summarizer", summary("ok [R1].", ["R1"]))
    capture.pipeline.ingest("press4", REPORT, "document")
    text = render_records(capture.store.get_case_records("press4"))
    lines = text.splitlines()
    assert lines[0] == ("1. [R1 · observation · documented · confidence: unstated · active] "
                        "Cycle time slowed badly (raw: 12 s -> 19 s)")
    assert lines[3].endswith("Relief valve cracked at 212 bar on the bench {rules_out R3}")
