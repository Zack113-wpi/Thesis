"""C6: the synthetic-expert harness (scenario files, matching, recovery, the round runner and report)."""

from pathlib import Path

import pytest
import yaml

from capture.config import HarnessConfig, load_capture_config
from capture.harness import (DONT_RECALL, PASSAGE_SELECTOR, PassageSelector, SyntheticExpert, load_scenario,
                             measure_recovery, run_harness, write_report)
from capture.runtime import build_capture
from capture.schema import NONE, GapRule
from core.embeddings import HashingEmbedder
from tests.capture_helpers import PUMP_CASE, cand
from tests.fakes import FakeBackend

EXTRACTOR, SUMMARIZER = "capture.extractor", "capture.summarizer"
TPD, QW = "capture.turning_point_detector", "capture.question_writer"
REPO = Path(__file__).resolve().parent.parent
CFG = HarnessConfig(rounds=2, matcher="embedding", expert_match_threshold=0.55, recovery_threshold=0.65,
                    near_miss_floor=0.5)

VALVE = "When I opened the discharge valve the vibration dropped right away."
BEARING = "For a while I also wondered whether the drive-end bearing was going."
SURE = "I was fairly sure it was misalignment, maybe seventy percent."
ALARM = "The alarm came in at two in the morning, like I wrote."

STORY = {
    "scenario": "mini", "case_id": "mini-case",
    "passages": [
        {"id": "valve", "reveals": ["H1"], "asked_as": ["What did you notice when the discharge valve was opened?"],
         "text": VALVE},
        {"id": "bearing", "reveals": ["H2"], "asked_as": ["What else did you consider?"], "text": BEARING},
        {"id": "reframe", "reveals": ["H3"], "asked_as": ["When did your view of the problem change?"],
         "text": "That is when I stopped thinking mechanical and saw it was low flow."},
        {"id": "how_sure", "reveals": ["H4"], "asked_as": ["How sure were you about the misalignment?"],
         "text": SURE},
        {"id": "alarm_again", "reveals": ["K1"], "asked_as": ["Tell me about the alarm."], "text": ALARM},
    ],
}
KEY = {
    "scenario": "mini", "case_id": "mini-case",
    "hidden": [
        {"id": "H1", "kind": "cue", "types": ["cue", "observation"],
         "key": "Vibration dropped when the discharge valve was opened", "found_by": "missing_cue"},
        {"id": "H2", "kind": "alternative", "types": ["alternative", "hypothesis"],
         "key": "The drive-end bearing might be failing", "found_by": "untested_hypothesis"},
        {"id": "H3", "kind": "turning_point", "types": ["turning_point"],
         "key": "Stopped treating it as mechanical and saw low flow", "found_by": "needs_confirmation"},
        {"id": "H4", "kind": "confidence", "types": ["hypothesis"], "key": "Shaft misalignment at the coupling",
         "found_by": "unstated_confidence", "stated_confidence": True},
    ],
    "known": [{"id": "K1", "first_pass": "Vibration alarm on pump P-101"}],
}
QUESTIONS = ["What did you notice when the discharge valve was opened?", "What else did you consider?",
             "How sure were you about the misalignment?", "Tell me about the alarm.",
             "Which vibration analyser model did you use?"]


def write_scenario(directory: Path, story=STORY, key=KEY, first_pass="Pump P-101 alarm; alignment was fine."):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "first_pass.md").write_text(first_pass, encoding="utf-8")
    (directory / "full_story.yaml").write_text(yaml.safe_dump(story), encoding="utf-8")
    (directory / "answer_key.yaml").write_text(yaml.safe_dump(key), encoding="utf-8")
    return directory


def summary(text="Mini pump case."):
    return {"summary": text, "cited_record_ids": []}


def extraction(*records):
    return {"records": list(records), "confirmations": []}


# ---------------------------------------------------------------------------
# Scenario files
# ---------------------------------------------------------------------------


def test_the_pump_scenario_is_valid():
    sc = load_scenario(REPO / "data/cases/pump_low_flow")
    assert sc.case_id == "pump-p101"
    assert len(sc.key.hidden) == 10 and len(sc.key.known) == 5
    assert {h.kind for h in sc.key.hidden} >= {"cue", "alternative", "turning_point"}
    assert all(p.asked_as for p in sc.story.passages)
    # every gap rule the answer key expects is one the supervisor has
    assert {h.found_by for h in sc.key.hidden} <= set(GapRule)


@pytest.mark.parametrize("change, message", [
    (lambda s, k: s["passages"][0].update(reveals=["H9"]), "passages reveal unknown items: ['H9']"),
    (lambda s, k: s["passages"][1].update(reveals=["K1"]), "hidden items no passage reveals: ['H2']"),
    (lambda s, k: s["passages"][1].update(id="valve"), "duplicate passage IDs: ['valve']"),
    (lambda s, k: k["hidden"].pop(2), "missing ['turning_point']"),
    (lambda s, k: s.update(case_id="other"), "name different scenarios or cases"),
])
def test_scenario_mistakes_are_caught(tmp_path, change, message):
    import copy
    story, key = copy.deepcopy(STORY), copy.deepcopy(KEY)
    change(story, key)
    with pytest.raises(ValueError, match=message.replace("[", r"\[").replace("]", r"\]")):
        load_scenario(write_scenario(tmp_path / "s", story, key))


def test_unknown_fields_and_item_types_are_rejected(tmp_path):
    import copy
    key = copy.deepcopy(KEY)
    key["hidden"][0]["types"] = ["clue"]
    with pytest.raises(ValueError):
        load_scenario(write_scenario(tmp_path / "s", key=key))


# ---------------------------------------------------------------------------
# Synthetic expert
# ---------------------------------------------------------------------------


def test_expert_answers_with_the_closest_passage_verbatim(tmp_path):
    sc = load_scenario(write_scenario(tmp_path / "s"))
    expert = SyntheticExpert(sc.story.passages, HashingEmbedder(), threshold=0.55)
    a = expert.answer("What did you notice when the discharge valve was opened?")
    assert (a.passage_id, a.text) == ("valve", VALVE)
    assert a.score == pytest.approx(1.0, abs=1e-5)
    assert a.runner_up[0] != "valve" and a.runner_up[1] < a.score


def test_expert_does_not_recall_below_the_threshold(tmp_path):
    sc = load_scenario(write_scenario(tmp_path / "s"))
    expert = SyntheticExpert(sc.story.passages, HashingEmbedder(), threshold=0.55)
    a = expert.answer("Which vibration analyser model did you use?")
    assert (a.passage_id, a.text) == (NONE, DONT_RECALL)
    assert a.score < 0.55
    assert a.runner_up[0] in {p.id for p in sc.story.passages}  # the best passage it turned down


def test_llm_matcher_answers_with_the_chosen_passage_verbatim(tmp_path):
    sc = load_scenario(write_scenario(tmp_path / "s"))
    backend = FakeBackend().add(PASSAGE_SELECTOR, {"passage_id": "bearing", "reason": "asks about other causes"},
                                {"passage_id": "none", "reason": "nothing about the analyser"},
                                {"passage_id": "gearbox", "reason": "x"}, {"passage_id": "gearbox", "reason": "x"})
    app = build_capture(":memory:", backend=backend, embedder=HashingEmbedder())
    expert = SyntheticExpert(sc.story.passages, HashingEmbedder(), 0.55, PassageSelector(app.llm, sc.story.passages))
    # the selector decides, even against the embedding's favourite
    a = expert.answer("What did you notice when the discharge valve was opened?")
    assert (a.passage_id, a.text, a.reason) == ("bearing", BEARING, "asks about other causes")
    assert a.runner_up[0] == "valve"  # embedding's best other passage, kept for the report
    prompt = backend.calls_for(PASSAGE_SELECTOR)[0]["messages"][-1]["content"]
    assert all(f"[{p.id}]" in prompt for p in sc.story.passages)
    assert expert.answer("Which vibration analyser model did you use?").text == DONT_RECALL
    # an unknown passage ID fails validation twice: logged, and the expert doesn't recall
    failed = expert.answer("What gearbox?")
    assert (failed.passage_id, failed.text) == (NONE, DONT_RECALL) and failed.reason.startswith("selector failed")


# ---------------------------------------------------------------------------
# Recovery
# ---------------------------------------------------------------------------


def test_recovery_counts_only_loop_records_of_a_fitting_type(tmp_path):
    sc = load_scenario(write_scenario(tmp_path / "s"))
    backend = FakeBackend()
    app = build_capture(":memory:", backend=backend, embedder=HashingEmbedder())
    # the first pass already states H1's key word for word: it must not count as recovered
    backend.add(EXTRACTOR, extraction(*PUMP_CASE, cand("c7", "observation",
                                                       "Vibration dropped when the discharge valve was opened")))
    backend.add(SUMMARIZER, summary())
    first = app.pipeline.ingest(sc.case_id, sc.first_pass, "document")
    gap = app.store.list_gaps(sc.case_id)[0]
    qid = app.store.add_question(sc.case_id, gap.gap_id, round=1, rank=1, text="Anything else?")
    backend.add(EXTRACTOR, extraction(
        cand("a1", "observation", "Stopped treating it as mechanical and saw low flow"),  # wrong type for H3
        cand("a2", "hypothesis", "Shaft misalignment at the coupling", context_tags=["again"]),  # unstated
    )).add(SUMMARIZER, summary())
    app.pipeline.answer(sc.case_id, qid, "An answer.")

    rec = {r.item_id: r for r in measure_recovery(app, sc, HashingEmbedder(), CFG, first.input_id)}
    assert not any(r.recovered for r in rec.values())
    assert rec["H1"].best_first_pass.score == pytest.approx(1.0, abs=1e-5)
    assert rec["H3"].best is None  # an observation can't be a turning point
    assert rec["H4"].best is None and rec["H4"].best_first_pass is None  # no stated confidence anywhere

    backend.add(EXTRACTOR, extraction(cand("a3", "hypothesis", "Shaft misalignment at the coupling",
                                           confidence="high"))).add(SUMMARIZER, summary())
    qid2 = app.store.add_question(sc.case_id, app.store.list_gaps(sc.case_id)[1].gap_id, 1, 2, "How sure?")
    app.pipeline.answer(sc.case_id, qid2, "Fairly sure.")
    rec = {r.item_id: r for r in measure_recovery(app, sc, HashingEmbedder(), CFG, first.input_id)}
    assert rec["H4"].recovered and rec["H4"].best.score == pytest.approx(1.0, abs=1e-5)


# ---------------------------------------------------------------------------
# Rounds end to end
# ---------------------------------------------------------------------------


def answer_records(messages):
    """The extractor's reply to each scripted passage (what a model would plausibly pull out)."""
    text = messages[-1]["content"]
    if VALVE in text:
        return extraction(cand("a1", "cue", "Vibration dropped when the discharge valve was opened"))
    if BEARING in text:
        return extraction(cand("a1", "alternative", "The drive-end bearing might be failing"))
    if SURE in text:
        return extraction(cand("a1", "hypothesis", "Shaft misalignment at the coupling", confidence="medium"))
    if ALARM in text:
        return extraction(cand("a1", "observation", "Vibration alarm on pump P-101",  # a restatement
                               raw_value="0.8 -> 2.4 mm/s over 3 h"))
    return extraction()  # "I don't recall that."


@pytest.fixture
def harness_run(tmp_path):
    sc = load_scenario(write_scenario(tmp_path / "s"))
    backend = FakeBackend()
    app = build_capture(":memory:", backend=backend, embedder=HashingEmbedder())
    backend.add(EXTRACTOR, extraction(*PUMP_CASE), *[answer_records] * 5)
    backend.add(SUMMARIZER, *[summary()] * 10)

    def round_one(messages):
        gaps = [g for g in app.store.list_gaps(sc.case_id) if g.state == "open" and g.rule != "timeline_gap"]
        return {"questions": [{"gap_id": g.gap_id, "question": q} for g, q in zip(gaps, QUESTIONS)],
                "vague_records": []}

    backend.add(QW, round_one, {"questions": [], "vague_records": []})
    backend.add(TPD, {"turning_points": []})  # round 2 only: round 1 has no cue yet, so no call
    run = run_harness(app, sc, CFG, HashingEmbedder(), log=lambda *a: None)
    return app, sc, run, backend


def test_harness_rounds_ask_answer_and_measure(harness_run):
    app, sc, run, backend = harness_run
    assert [s.round for s in run.rounds] == [0, 1, 2]
    assert [qa.answer.passage_id for qa in run.qa] == ["valve", "bearing", "how_sure", "alarm_again", NONE]
    # the "don't recall" answer is stored like any other and still closes its gap
    last = run.qa[-1]
    assert app.store.get_input(last.input_id).text == DONT_RECALL and last.created == []
    assert app.store.get_gap(last.gap_id).state == "answered"
    assert len(backend.calls_for(TPD)) == 1  # skipped in round 1, called in round 2 once the cue exists

    recovered = [{r.item_id for r in s.recovery if r.recovered} for s in run.rounds]
    assert recovered == [set(), {"H1", "H2", "H4"}, {"H1", "H2", "H4"}]
    assert run.rounds[1].last_call_id > run.rounds[0].last_call_id > run.start_call_id


def test_harness_refuses_a_case_that_already_exists(harness_run):
    app, sc, _, _ = harness_run
    with pytest.raises(ValueError, match="fresh"):
        run_harness(app, sc, CFG, HashingEmbedder(), log=lambda *a: None)


def test_report_has_the_tables_and_the_q16_q18_measurements(harness_run):
    app, sc, run, _ = harness_run
    report = write_report(app, run, CFG)
    for heading in ["## Recovery per round", "## Matches for a manual check", "## Questions asked",
                    "## Turning points", "## Q18", "## Q16", "## Gaps after each round", "## Tokens and cost"]:
        assert heading in report
    assert "| **Recovered** | | | | **0/4** | **3/4** | **3/4** |" in report
    assert "- 1 of 5 questions were answered with a passage that only restates the first pass: Q4." in report
    assert f"- 1 got \"{DONT_RECALL}\": Q5." in report
    assert "- 0 of 5 questions were about gaps on records that answers added." in report
    assert "Matcher `embedding`" in report and "| Runner-up |" in report
    # the restated alarm is a near-duplicate of the first-pass record, so Merge marked it disputed
    restated = run.qa[3].created[0]
    assert app.store.get_record(restated).status == "disputed"
    assert (f"| {restated} | observation | Vibration alarm on pump P-101 | R1 observation: Vibration alarm on "
            "pump P-101 (1.00) | disputed | – |") in report


def test_harness_with_the_llm_matcher(tmp_path):
    sc = load_scenario(write_scenario(tmp_path / "s"))
    backend = FakeBackend()
    app = build_capture(":memory:", backend=backend, embedder=HashingEmbedder())
    backend.add(EXTRACTOR, extraction(*PUMP_CASE), *[answer_records] * 2).add(SUMMARIZER, *[summary()] * 4)
    backend.add(QW, lambda messages: {"questions": [
        {"gap_id": g.gap_id, "question": q} for g, q in zip(
            [g for g in app.store.list_gaps(sc.case_id) if g.rule != "timeline_gap"],
            ["What made you change your mind?", "Anything else?"])], "vague_records": []})
    backend.add(PASSAGE_SELECTOR, {"passage_id": "valve", "reason": "the valve changed it"},
                {"passage_id": "none", "reason": "too vague"})
    cfg = CFG.model_copy(update={"matcher": "llm", "rounds": 1})
    run = run_harness(app, sc, cfg, HashingEmbedder(), log=lambda *a: None)
    assert [(qa.answer.passage_id, qa.answer.reason) for qa in run.qa] == [("valve", "the valve changed it"),
                                                                          (NONE, "too vague")]
    assert {r.item_id for r in run.rounds[1].recovery if r.recovered} == {"H1"}
    report = write_report(app, run, cfg)
    assert "Matcher `llm`" in report and "| Selector's reason |" in report and "the valve changed it" in report


def test_harness_thresholds_are_in_config():
    cfg = load_capture_config().harness
    assert cfg.rounds == 3 and cfg.matcher == "embedding"  # PLAN.md C6; "llm" is Q19
    assert 0 < cfg.near_miss_floor < cfg.recovery_threshold <= 1
