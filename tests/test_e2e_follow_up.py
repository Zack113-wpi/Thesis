"""P4 (Q51 a): `e2e follow-up`, offline. A finished end-to-end run (tests/test_e2e.py's stand-ins) gets
"not recorded" requests; the follow-up sends them back through capture to the synthetic expert, recompiles
the lesson as v2 and stops for review; `resume` then runs set 2 and the report shows the round."""

from __future__ import annotations

import json
import re

import pytest
from typer.testing import CliRunner

from e2e import cli as e2e_cli
from e2e import pipeline
from e2e.follow_up import follow_up, group_key
from e2e.pipeline import E2EError, FollowUpPhase, FollowUpQA, Run
from e2e.report import answered_by_follow_up, combined_report
from tests.capture_helpers import cand
from tests.fakes import FakeBackend
from tests.test_capture_harness import EXTRACTOR, QW, SUMMARIZER, extraction, summary
from tests.test_compiler import FAKE_TERMS, fake_stage, fake_texts
from tests.test_e2e import SCENARIO, approve, c6_harness, fake_factories, tutor_backend
from tutor.compiler import STAGE_AGENT, TERMS_AGENT, TEXTS_AGENT
from tutor.lesson import load_lesson
from tutor.store import TutorStore

SELECTOR = "harness.passage_selector"
REQUESTS = [(0, "drive-end bearing temperature"), (0, "drive-end bearing temperature"),
            (1, "drive end bearing temperature reading"), (1, "discharge pressure")]


def quiet(*_):
    pass


def ask_request_gaps(messages):
    gaps = re.findall(r"^Gap (G\d+) \[novice_request\]", messages[-1]["content"], re.MULTILINE)
    return {"questions": [{"gap_id": g, "question": f"Question about {g}?"} for g in gaps], "vague_records": []}


def script_follow_up(backend: FakeBackend, capture: FakeBackend) -> None:
    capture.add(QW, ask_request_gaps)
    capture.add(SELECTOR, {"passage_id": "bearings", "reason": "the bearings passage"},
                {"passage_id": "none", "reason": "not in the story"})
    capture.add(EXTRACTOR, extraction(cand("a1", "alternative", "The drive-end bearing might be failing")),
                extraction())
    capture.add(SUMMARIZER, summary(), summary())
    script_compile(backend)


def script_compile(backend: FakeBackend) -> None:
    backend.add(TEXTS_AGENT, fake_texts(interpretive={"R58"}))
    backend.add(TERMS_AGENT, {"key_terms": FAKE_TERMS})
    backend.add(STAGE_AGENT, fake_stage(new_explanation=False))


@pytest.fixture
def base(tmp_path, monkeypatch):
    """A run through its first set of sessions (reviewed lesson v1)."""
    monkeypatch.setattr(pipeline, "run_harness", c6_harness)
    backend, capture = tutor_backend(), FakeBackend()
    factories = fake_factories(backend, capture)
    run = Run.create(SCENARIO, tmp_path / "run", rounds=1, personas=["passive", "reasonable"], sessions=1,
                     max_turns=3)
    report = tmp_path / "report.md"
    assert pipeline.advance(run, factories, report, log=quiet) == "stopped_for_review"
    assert approve(run.folder).exit_code == 0
    assert pipeline.advance(run, factories, report, log=quiet) == "done"
    return run, factories, backend, capture, report


@pytest.fixture
def finished(base):
    """The same, with "not recorded" requests logged in both sessions."""
    run, factories, backend, capture, report = base
    sessions = [s.session_id for s in run.state.sims.sessions]
    lesson = load_lesson(run.lesson_path)
    store = TutorStore.open(run.tutor_db)
    with store.conn:
        for turn, (i, text) in enumerate(REQUESTS, start=2):
            store.add_unmatched(sessions[i], lesson.lesson_id, lesson.case_id, turn, "s1", "N1", text,
                                lesson.stages[0].requestable_checks[0].check_id, 0.4 + turn / 100)
    store.conn.close()
    return run, factories, backend, capture, report


def test_the_follow_up_sends_requests_back_recompiles_and_stops_for_review(finished, monkeypatch):
    run, factories, backend, capture, report = finished
    script_follow_up(backend, capture)
    monkeypatch.setattr(e2e_cli, "factories", lambda: factories)
    result = CliRunner().invoke(e2e_cli.app, ["follow-up", str(run.folder), "--quiet"])
    assert result.exit_code == 0, result.output
    assert "follow-up 1: 4 'not recorded' request(s) of set 1 in 2 group(s)" in result.output
    assert "is now v2 (not reviewed)" in result.output and "The run stops here for your review" in result.output
    assert "compile_report_v2.md" in result.output

    run = Run.load(run.folder)
    [f] = run.state.follow_ups
    assert (f.after_set, f.lesson_version_before, f.groups, f.requests, len(f.gaps_opened)) == (1, 1, 2, 4, 2)
    data = json.loads((run.folder / f.requests_file).read_text())
    assert [g["key"] for g in data["groups"]] == ["drive-end-bearing-temperature", "discharge-pressure"]
    assert [(q.group_key, q.passage_id, len(q.created)) for q in f.questions] == [
        ("drive-end-bearing-temperature", "bearings", 1), ("discharge-pressure", "none", 0)]
    assert "H4" in f.recovered_after and "H4" not in f.recovered_before   # the bearing alternative
    assert f.capture_last_call_id > f.capture_first_call_id and f.finished

    # the lesson: v2 unreviewed, v1 kept as it was reviewed, the compile report and the diff
    assert (load_lesson(run.lesson_path).version, load_lesson(run.lesson_path).reviewed) == (2, False)
    kept = load_lesson(run.folder / "lesson_v1/pump_p101_e2e.json")
    assert (kept.version, kept.reviewed) == (1, True)
    assert (run.folder / "compile_report_v2.md").read_text().startswith("# Compile report: pump_p101_e2e")
    assert "Version 2, reviewed: false" in (run.folder / "compile_report_v2.md").read_text()
    assert (run.folder / "lesson_diff_v1_v2.md").exists()
    # the set is kept and the review cleared: the next set waits for the review of v2
    assert run.state.sims is None and run.state.review is None and len(run.state.earlier_sims) == 1
    assert run.next_phase() == "review"
    assert "Set 2 (lesson v2): not run yet. Earlier set(s), kept in `run.json`" in combined_report(run)

    refused = CliRunner().invoke(e2e_cli.app, ["resume", str(run.folder), "--quiet"])
    assert refused.exit_code == 1 and "has not been reviewed" in refused.output
    assert approve(run.folder).exit_code == 0
    done = CliRunner().invoke(e2e_cli.app, ["resume", str(run.folder), "--quiet"])
    assert done.exit_code == 0, done.output
    run = Run.load(run.folder)
    assert run.state.sims.lesson_version == 2 and len(run.state.sims.sessions) == 2

    text = report.read_text()
    assert "- **Follow-up round 1** (after set 1): 2 request group(s) → 2 gap(s) → 2 question(s), 1 answered " \
           "from the story; 1 record(s) added; recovery" in text
    assert "### Follow-up round 1 (after set 1, lesson v1)" in text
    assert "| 1 | 1 | 2 | 4 | 3 | 2 | round 1 |" in text and "| 2 | 2 | 2 | 0 | 0 | 0 | – |" in text
    assert "| `drive-end-bearing-temperature` | passage `bearings` |" in text
    assert "| `discharge-pressure` | \"I don't recall that.\" | – |" in text
    assert "newly recovered: H4" in text and "Recompiled as v2:" in text
    assert "In set 2, 0 check request(s) got a result drawn on a record the follow-up answers created." in text
    costs = [line.split(" |")[0] for line in text.split("## 5. Cost per phase")[1].splitlines() if line.startswith("| ")]
    assert costs[5:11] == ["| Sessions, set 1 (lesson v1): the tutor", "| Sessions, set 1 (lesson v1): the simulated novice",
                          "| Follow-up 1: the capture agent",
                          "| Follow-up 1: the harness (synthetic expert, answer-key scoring)",
                          "| Follow-up 1: request export and recompile", "| Sessions, set 2 (lesson v2): the tutor"]
    assert "full compile report: `" in text and "compile_report_v2.md`. Recompiled after follow-up round 1" in text


def test_a_follow_up_that_stops_at_the_recompile_carries_on_there(finished):
    run, factories, backend, capture, _ = finished
    script_follow_up(backend, capture)
    backend.scripts[TEXTS_AGENT] = [{"items": [], "checks": []}] * 2     # no valid draft: the compile stops
    with pytest.raises(E2EError, match="The recompile stopped, the lesson is unchanged"):
        follow_up(run, factories, log=quiet)
    [f] = run.state.follow_ups
    assert f.compile.error and not f.finished and f.questions[0].answered
    assert load_lesson(run.lesson_path).version == 1 and run.state.sims is not None

    asked = len(capture.calls_for(QW))
    script_compile(backend)
    follow_up(run, factories, log=quiet)
    assert len(capture.calls_for(QW)) == asked     # the capture part is not run again
    assert run.state.follow_ups[0].finished and load_lesson(run.lesson_path).version == 2
    assert len(run.state.follow_ups) == 1 and run.next_phase() == "review"


def test_a_follow_up_needs_a_finished_set_with_requests(base, tmp_path):
    run, factories, *_ = base
    with pytest.raises(E2EError, match="Nothing to send back: no 'not recorded' requests in 2 session"):
        follow_up(run, factories, log=quiet)
    assert run.state.follow_ups == [] and not (run.folder / "requests_1.json").exists()
    fresh = Run.create(SCENARIO, tmp_path / "fresh")
    with pytest.raises(E2EError, match="needs a finished set of sessions"):
        follow_up(fresh, factories, log=quiet)


def test_replies_drawing_on_follow_up_records_are_counted(finished):
    run, *_ = finished
    lesson = load_lesson(run.lesson_path)
    check = lesson.stages[0].requestable_checks[0]
    sims = run.state.sims
    store = TutorStore.open(run.tutor_db)
    session, novice = sims.sessions[0].session_id, "N1"
    store.conn.execute("PRAGMA foreign_keys = OFF")  # the scripted sessions made no novice records to point at
    with store.conn:
        store.add_handler_reply(session, 2, "s1", novice, "the check", "result", [check.check_id], [0.9], "exact")
        store.add_handler_reply(session, 3, "s1", novice, "nothing", "not_recorded", [], [], "llm")
    store.conn.close()
    phase = FollowUpPhase(number=1, after_set=1, lesson_version_before=1, started="", sessions=[],
                          requests_file="", groups=0, requests=0, tutor_first_call_id=0,
                          questions=[FollowUpQA(question_id="Q9", gap_id="G1", group_key="k", question="?",
                                                answered=True, created=[check.source_record_id, "R999"])])
    [hit] = answered_by_follow_up(run, lesson, sims, phase)
    assert (hit["request"], hit["check"], hit["records"]) == ("the check", check.name, [check.source_record_id])
    assert "## 4. Follow-up questions" in combined_report(run)


def test_group_keys_come_from_gap_fingerprints():
    assert group_key("novice_request:R14:whether-the-coupling-is-secure") == "whether-the-coupling-is-secure"
    assert group_key("novice_request::other-clues") == "other-clues"


def test_recompile_replaces_the_follow_ups_lesson_until_a_session_runs_on_it(finished, monkeypatch):
    run, factories, backend, capture, _ = finished
    monkeypatch.setattr(e2e_cli, "factories", lambda: factories)
    invoke = lambda *a: CliRunner().invoke(e2e_cli.app, [str(x) for x in a])
    refused = invoke("follow-up", run.folder, "--recompile")
    assert refused.exit_code == 1 and "No finished follow-up round to recompile" in refused.output

    script_follow_up(backend, capture)
    assert invoke("follow-up", run.folder, "--quiet").exit_code == 0
    script_compile(backend)
    result = invoke("follow-up", run.folder, "--recompile", "--reason", "Q58 (a)", "--quiet")
    assert result.exit_code == 0, result.output
    assert "v2 as compiled before moved to superseded_v2_1/" in result.output
    assert "The run stops here for your review" in result.output
    run = Run.load(run.folder)
    [f] = run.state.follow_ups
    [old] = f.superseded
    assert (old.folder, old.reason) == ("superseded_v2_1", "Q58 (a)") and f.compile.first_call_id >= old.compile.last_call_id
    assert sorted(p.name for p in (run.folder / "superseded_v2_1").iterdir()) == [
        "compile_report_v2.md", "lesson_diff_v1_v2.md", "pump_p101_e2e.json"]
    assert (run.folder / "compile_report_v2.md").exists() and load_lesson(run.lesson_path).version == 2
    assert len(capture.calls_for(QW)) == 1  # the expert is not asked again
    assert "was replaced before any session ran on it (Q58 (a)); its lesson, compile report and diff are in" \
        in combined_report(run)

    assert approve(run.folder).exit_code == 0 and invoke("resume", run.folder, "--quiet").exit_code == 0
    late = invoke("follow-up", run.folder, "--recompile")
    assert late.exit_code == 1 and "Sessions have run on the follow-up's lesson" in late.output
