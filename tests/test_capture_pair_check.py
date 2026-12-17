"""Q16: the pair checker (restatements and conflicts across inputs) and the gap rules' handling of
disputed records."""

import pytest

from capture.config import PairCheckConfig
from capture.pair_checker import PAIR_CHECKER, PairCheck, PairChecker, render_for_pair
from capture.runtime import build_capture
from capture.schema import Status
from capture.supervisor import find_gaps
from core.embeddings import HashingEmbedder
from tests.capture_helpers import PUMP_CASE, cand, ingest, rel
from tests.fakes import FakeBackend

EXTRACTOR, SUMMARIZER = "capture.extractor", "capture.summarizer"


def summary(text="Pump vibration case."):
    return {"summary": text, "cited_record_ids": []}


def extraction(*records):
    return {"records": list(records), "confirmations": []}


@pytest.fixture
def backend():
    return FakeBackend()


@pytest.fixture
def app(backend):
    return build_capture(":memory:", backend=backend, embedder=HashingEmbedder())


def answer(app, backend, *records, gap_record="R6"):
    """Ingest the pump case (R1..R6), then answer a question on a gap of `gap_record` with `records`."""
    backend.add(EXTRACTOR, extraction(*PUMP_CASE)).add(SUMMARIZER, summary())
    app.pipeline.ingest("pump", "The pump report.", "document")
    gap = next(g for g in app.store.list_gaps("pump") if gap_record in g.record_ids)
    qid = app.store.add_question("pump", gap.gap_id, round=1, rank=1, text="What led to that?")
    backend.add(EXTRACTOR, extraction(*records)).add(SUMMARIZER, summary("After the answer."))
    return app.pipeline.answer("pump", qid, "The expert's answer.")


def judge(same=(), contradicts=()):
    """A scripted pair checker: verdict by the (new, earlier) record IDs in the prompt."""
    def respond(messages):
        text = messages[-1]["content"]
        earlier = text.split("EARLIER record:")[1].split()[0]
        new = text.split("NEW record:")[1].split()[0]
        verdict = "same" if (new, earlier) in same else "contradicts" if (new, earlier) in contradicts \
            else "different"
        return {"verdict": verdict, "note": f"{new} vs {earlier}"}
    return respond


# ---------------------------------------------------------------------------
# End to end through the question loop
# ---------------------------------------------------------------------------


def test_a_restated_decision_is_disputed_and_gets_no_gap(app, backend):
    backend.add(PAIR_CHECKER, *[judge(same={("R7", "R6")})] * 10)
    res = answer(app, backend,
                 cand("a1", "decision", "Raised the minimum-flow setpoint"),  # restates R6
                 cand("a2", "cue", "Vibration fell as the flow went up", relations=[rel("led_to", "R6")]))
    assert res.created == ["R7", "R8"] and res.disputed == ["R7"]
    r7 = app.store.get_record("R7")
    assert r7.status == Status.disputed
    assert app.store.get_status_history("R7")[-1]["reason"] == "restates R6 (pair checker: R7 vs R6)"
    log = {(e.record_id, e.decision) for e in app.store.get_merge_log(input_id=res.input_id)}
    assert ("R7", "pair_same") in log
    # the restated decision has no alternative and no cue of its own, but opens no gap
    assert not [g for g in app.store.list_gaps("pump") if "R7" in g.record_ids]
    # every pair the checker saw was a new record against an earlier input's record
    for c in res.pair_checks:
        assert c.new_id in res.created and int(c.earlier_id[1:]) <= 6 and c.llm_call_id is not None


def test_checking_a_record_stops_at_its_first_same(app, backend):
    backend.add(PAIR_CHECKER, *[judge(same={("R7", "R6")})] * 10)
    answer(app, backend, cand("a1", "decision", "Raised the minimum-flow setpoint"))
    prompts = [c["messages"][-1]["content"] for c in backend.calls_for(PAIR_CHECKER)]
    r7_pairs = [p for p in prompts if "NEW record:\nR7" in p]
    assert r7_pairs and "EARLIER record:\nR6" in r7_pairs[-1]  # nothing checked after the "same"


def test_a_contradiction_adds_a_contradicts_link_and_keeps_both_records(app, backend):
    backend.add(PAIR_CHECKER, *[judge(contradicts={("R7", "R4")})] * 10)
    res = answer(app, backend, cand("a1", "observation", "Alignment offset 0.5 mm, outside spec",
                                    raw_value="0.5 mm offset"), gap_record="R2")
    links = [r for r in app.store.get_relations(source_ids=["R7"]) if r.type == "contradicts"]
    assert [(l.target_id, l.note) for l in links] == [("R4", "pair checker: R7 vs R4")]
    assert res.contradictions == [links[0].relation_id]
    assert app.store.get_record("R7").status == Status.active and app.store.get_record("R4").status == Status.active


def test_the_pair_checker_can_be_turned_off(backend):
    app = build_capture(":memory:", backend=backend, embedder=HashingEmbedder())
    app.pipeline.pair_checker.config = app.config.pair_check.model_copy(update={"enabled": False})
    backend.add(PAIR_CHECKER, judge())  # scripted, so a call would consume it
    answer(app, backend, cand("a1", "decision", "Raised the minimum-flow setpoint"))
    assert backend.calls_for(PAIR_CHECKER) == []


# ---------------------------------------------------------------------------
# Candidate pairs
# ---------------------------------------------------------------------------


def checker(store, **cfg):
    config = PairCheckConfig(**{"enabled": True, "min_similarity": 0.0, "top_k": 3, **cfg})
    return PairChecker(llm=None, store=store, config=config)


def test_candidates_are_earlier_inputs_most_similar_first(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)  # I1: R1..R6
    second = ingest(store, merge, "pump", [cand("n1", "decision", "Raise the minimum-flow setpoint now"),
                                           cand("n2", "decision", "Raise the setpoint again")])
    pairs = dict((new.record_id, [(e.record_id, s) for e, s in ps])
                 for new, ps in checker(store, top_k=2).candidates("pump", second.input_id, second.created))
    assert set(pairs) == {"R7", "R8"}
    assert pairs["R7"][0][0] == "R6" and len(pairs["R7"]) == 2  # top_k, most similar first
    assert all(e not in ("R7", "R8") for p in pairs.values() for e, _ in p)  # never the same input
    floor = checker(store, min_similarity=0.99).candidates("pump", second.input_id, second.created)
    assert floor == []


def test_disputed_and_already_linked_records_are_not_paired(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    store.add_status_event("R5", Status.disputed, "test", "I1")
    second = ingest(store, merge, "pump", [
        cand("n1", "hypothesis", "Recirculation at low flow is the likely cause", relations=[rel("revises", "R2")]),
        cand("n2", "decision", "Raise the minimum-flow setpoint")])  # identical to R6: near-duplicate, disputed
    assert store.get_record("R8").status == Status.disputed
    pairs = {new.record_id: [e.record_id for e, _ in ps]
             for new, ps in checker(store).candidates("pump", second.input_id, second.created)}
    assert "R8" not in pairs  # Merge already disputed it
    assert "R5" not in pairs["R7"] and "R2" not in pairs["R7"]  # disputed earlier record; joined by revises


# ---------------------------------------------------------------------------
# Merge.apply_pair_checks
# ---------------------------------------------------------------------------


def test_apply_pair_checks_validates_and_logs_every_verdict(store, merge):
    ingest(store, merge, "pump", PUMP_CASE)
    second = ingest(store, merge, "pump", [cand("n1", "observation", "Offset 0.5 mm"),
                                           cand("n2", "action", "Checked the alignment again")])
    inp = second.input_id
    out = merge.apply_pair_checks(inp, [
        PairCheck("R7", "R4", 0.7, "contradicts", "different offsets", 11),
        PairCheck("R7", "R4", 0.7, "contradicts", "again", 12),  # link exists: dropped
        PairCheck("R8", "R3", 0.8, "same", "same check", 13),
        PairCheck("R8", "R3", 0.8, "same", "twice", 14),  # already disputed: dropped
        PairCheck("R1", "R2", 0.6, "same", "not this input", 15),  # dropped
        PairCheck("R7", "R1", 0.5, "different", "unrelated", 16),
        PairCheck("R7", "R2", 0.5, "failed", "model failed twice", 17),
    ])
    assert out["disputed"] == ["R8"] and len(out["contradicts"]) == 1
    assert store.get_record("R1").status == Status.active
    decisions = [(e.record_id, e.decision) for e in store.get_merge_log(input_id=inp)
                 if e.decision.startswith("pair_")]
    assert decisions == [("R7", "pair_contradicts"), ("R7", "pair_check_dropped"), ("R8", "pair_same"),
                         ("R8", "pair_check_dropped"), ("R1", "pair_check_dropped"), ("R7", "pair_different"),
                         ("R7", "pair_failed")]
    entry = next(e for e in store.get_merge_log(input_id=inp) if e.decision == "pair_same")
    assert entry.details == {"earlier": "R3", "similarity": 0.8, "note": "same check", "llm_call_id": 13}


def test_render_for_pair():
    assert render_for_pair({"id": "R1", "type": "observation", "content": "Alarm", "raw_value": "2.4 mm/s"}) == \
        "R1 [observation] Alarm (raw: 2.4 mm/s)"
    assert render_for_pair({"id": "R2", "type": "decision", "content": "Raise it", "raw_value": "n/a"}) == \
        "R2 [decision] Raise it"
    # Q46: the event time is shown when it is known, so a restated time is not taken as a new detail.
    assert render_for_pair({"id": "R3", "type": "action", "content": "Alignment check", "raw_value": "n/a",
                            "event_time": "2026-03-01T09:00"}) == "R3 [action] Alignment check (time: 2026-03-01T09:00)"
    assert render_for_pair({"id": "R4", "type": "action", "content": "Throttle test", "raw_value": "n/a",
                            "event_time": "unknown"}) == "R4 [action] Throttle test"


# ---------------------------------------------------------------------------
# Gap rules and disputed records (Q16)
# ---------------------------------------------------------------------------


def test_no_gap_is_opened_on_a_disputed_record(store, merge, capture_config):
    ingest(store, merge, "pump", PUMP_CASE)
    before = {f.fingerprint for f in find_gaps(store.get_case_records("pump"), capture_config.gaps)}
    assert "missing_cue:R6" in before and "no_alternatives:R6" in before
    store.add_status_event("R6", Status.disputed, "restates R0", "I1")
    after = {f.fingerprint for f in find_gaps(store.get_case_records("pump"), capture_config.gaps)}
    assert not [f for f in after if "R6" in f]


def test_a_disputed_records_links_still_count(store, merge, capture_config):
    ingest(store, merge, "pump", [*PUMP_CASE[:5], cand("c7", "cue", "Vibration fell as flow rose",
                                                        relations=[rel("led_to", "c6")]), PUMP_CASE[5]])
    assert store.get_record("R6").item_type == "cue" and store.get_record("R7").item_type == "decision"
    store.add_status_event("R6", Status.disputed, "restates something", "I1")
    rules = {f.fingerprint for f in find_gaps(store.get_case_records("pump"), capture_config.gaps)}
    assert "missing_cue:R7" not in rules  # the disputed cue still explains the decision


def test_a_disputed_record_does_not_fill_a_missing_section(store, merge, capture_config):
    ingest(store, merge, "pump", [*PUMP_CASE, cand("c7", "constraint", "The pump could not be stopped")])
    key = "missing_section::constraint"
    assert key not in {f.fingerprint for f in find_gaps(store.get_case_records("pump"), capture_config.gaps)}
    store.add_status_event("R7", Status.disputed, "restates something", "I1")
    assert key in {f.fingerprint for f in find_gaps(store.get_case_records("pump"), capture_config.gaps)}
