"""P4 (Q51 a), capture side: the novice-requests file (core.handoff), `capture requests`, the ninth gap
rule `novice_request`, and the follow-up round that asks only those gaps. Offline."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from capture import cli
from capture.runtime import build_capture
from capture.schema import GapRule, GapState, InputKind, Status
from capture.supervisor import find_gaps, rule_novice_request
from core.embeddings import HashingEmbedder
from core.handoff import NoviceRequestsFile, dump_requests, parse_requests, request_key
from tests.capture_helpers import PUMP_CASE
from tests.fakes import FakeBackend
from tests.test_capture_loop import (
    EXTRACTOR,
    QW,
    SUMMARIZER,
    extraction,
    ingest_pump,
    summary,
)


def group(text: str, *more: tuple[str, int], times: int = 1, record: str | None = "R3", sessions=("S11",),
          check: str = "Laser alignment check") -> dict:
    requests = [{"text": text, "times": times}] + [{"text": t, "times": n} for t, n in more]
    return {"key": request_key(text), "requests": requests, "times": sum(r["times"] for r in requests),
            "sessions": list(sessions), "stages": ["s1"],
            "closest": None if record is None else {"check_id": "s1-x", "name": check, "score": 0.6,
                                                     "record_id": record}}


def requests_file(*groups: dict, case_id: str = "pump") -> str:
    return json.dumps({"format": "novice_requests/1", "case_id": case_id, "lesson_id": "pump_e2e",
                       "lesson_version": 2, "sessions": ["S11", "S12"], "created": "2026-12-18T00:00:00+00:00",
                       "group_threshold": 0.7, "groups": list(groups)})


COUPLING = group("whether the coupling is secure", ("coupling fasteners", 1), times=3)
BEARING = group("drive-end bearing temperature", record="R4", check="Alignment result")
VAGUE = group("other clues or readings", record=None)


@pytest.fixture
def backend():
    return FakeBackend()


@pytest.fixture
def app(backend):
    return build_capture(":memory:", backend=backend, embedder=HashingEmbedder())


# ---------------------------------------------------------------------------
# the file
# ---------------------------------------------------------------------------


def test_the_file_round_trips_and_checks_itself():
    data = parse_requests(requests_file(COUPLING, BEARING))
    assert parse_requests(dump_requests(data)) == data
    assert data.groups[0].times == 4 and data.groups[0].key == "whether-the-coupling-is-secure"
    bad = json.loads(requests_file(COUPLING))
    bad["groups"][0]["times"] = 9
    with pytest.raises(ValidationError, match="add up"):
        NoviceRequestsFile.model_validate(bad)
    with pytest.raises(ValidationError, match="unique"):
        parse_requests(requests_file(COUPLING, COUPLING))
    with pytest.raises(ValidationError):
        parse_requests(requests_file(COUPLING).replace("novice_requests/1", "novice_requests/2"))


def test_request_keys_are_slugs():
    assert request_key("P-101’s discharge pressure at both readings!") == "p-101-s-discharge-pressure-at-both-readings"
    assert request_key("???") == "request"
    assert len(request_key("x " * 100)) <= 60


# ---------------------------------------------------------------------------
# the rule
# ---------------------------------------------------------------------------


def test_one_gap_per_group_targeted_at_the_closest_checks_record(app, backend):
    ingest_pump(app, backend)
    records_before = len(app.store.get_case_records("pump"))
    result = app.pipeline.add_requests("pump", requests_file(COUPLING, BEARING, VAGUE), source_path="r.json")
    assert (result.groups, result.requests) == (3, 6) and len(result.gaps.opened) == 3
    assert len(app.store.get_case_records("pump")) == records_before          # no records
    assert app.store.get_input(result.input_id).kind == InputKind.novice_requests
    gaps = {g.fingerprint: g for g in map(app.store.get_gap, result.gaps.opened)}
    coupling = gaps["novice_request:R3:whether-the-coupling-is-secure"]
    assert coupling.rule == GapRule.novice_request and coupling.target_record_id == "R3"
    assert '"whether the coupling is secure" (3 times); "coupling fasteners"' in coupling.description
    assert "4 time(s) in 1 session(s)" in coupling.description and "Laser alignment check" in coupling.description
    vague = gaps["novice_request::other-clues-or-readings"]
    assert vague.record_ids == [] and vague.target_record_id == "none"
    assert "nothing close" in vague.description


def test_a_group_already_in_an_earlier_file_is_not_asked_again(app, backend):
    ingest_pump(app, backend)
    first = app.pipeline.add_requests("pump", requests_file(COUPLING))
    again = app.pipeline.add_requests("pump", requests_file(COUPLING, BEARING))
    assert len(first.gaps.opened) == 1 and len(again.gaps.opened) == 1
    assert first.gaps.opened[0] in again.gaps.still_firing
    gap = app.store.get_gap(first.gaps.opened[0])
    assert gap.state == GapState.open


def test_a_disputed_target_gives_a_gap_without_a_target(app, backend):
    ingest_pump(app, backend)
    records = app.store.get_case_records("pump")
    records = [r.model_copy(update={"status": Status.disputed}) if r.record_id == "R3" else r for r in records]
    [finding] = rule_novice_request(records, [parse_requests(requests_file(COUPLING))])
    assert finding.target_record_id == "none" and finding.record_ids == ()
    assert find_gaps(records, requests=[parse_requests(requests_file(COUPLING))])[-1] == finding


def test_a_bad_file_or_another_case_writes_nothing(app, backend):
    ingest_pump(app, backend)
    inputs = len(app.store.get_inputs("pump"))
    with pytest.raises(ValueError, match="for case 'other'"):
        app.pipeline.add_requests("pump", requests_file(COUPLING, case_id="other"))
    with pytest.raises(ValidationError):
        app.pipeline.add_requests("pump", "{}")
    with pytest.raises(ValueError, match="no records"):
        app.pipeline.add_requests("empty", requests_file(COUPLING, case_id="empty"))
    assert len(app.store.get_inputs("pump")) == inputs


# ---------------------------------------------------------------------------
# the follow-up round and the answer
# ---------------------------------------------------------------------------


def test_the_follow_up_round_asks_only_request_gaps_and_the_answer_lands_next_to_the_check(app, backend):
    ingest_pump(app, backend)
    other_open = [g for g in app.supervisor.open_gaps("pump")]
    added = app.pipeline.add_requests("pump", requests_file(COUPLING, BEARING))
    coupling, bearing = added.gaps.opened
    seen = {}

    def writer(messages):
        seen["gaps"] = messages[-1]["content"]
        return {"questions": [{"gap_id": coupling, "question": "Did you look at the coupling bolts?"},
                              {"gap_id": other_open[0].gap_id, "question": "A question for another gap?"},
                              {"gap_id": bearing, "question": "Did you check the bearing temperature?"}],
                "vague_records": []}

    backend.add(QW, writer)
    result = app.pipeline.follow_up_round("pump")
    assert result.turning_points is None
    assert "[novice_request]" in seen["gaps"] and f"Gap {other_open[0].gap_id} " not in seen["gaps"]
    rnd = result.questions.round
    assert [q.gap_id for q in rnd.questions] == [coupling, bearing]
    assert [r.reason for r in rnd.rejected] == ["not one of the gaps this round was about"]
    assert app.store.get_gap(other_open[0].gap_id).state == GapState.open

    q = rnd.questions[1]
    backend.add(EXTRACTOR, extraction({**PUMP_CASE[3], "temp_id": "n1", "content": "Bearing temperature was 42 C",
                                       "raw_value": "42 C"})).add(SUMMARIZER, summary())
    answered = app.pipeline.answer("pump", q.question_id, "The bearing was at 42 degrees.")
    assert app.store.get_gap(bearing).state == GapState.answered
    order = [r.record_id for r in app.store.get_case_records("pump")]
    assert answered.created == ["R7"] and order[order.index("R4") + 1] == "R7"    # after_target: next to R4
    assert app.store.get_gap(coupling).state == GapState.asked      # still waiting for its answer

    backend.add(QW, lambda m: {"questions": [], "vague_records": []})
    assert app.pipeline.follow_up_round("pump").questions.skipped == "no open gaps of rule novice_request"


def test_answer_context_quotes_the_requests(app, backend):
    ingest_pump(app, backend)
    [gap_id] = app.pipeline.add_requests("pump", requests_file(COUPLING)).gaps.opened
    backend.add(QW, lambda m: {"questions": [{"gap_id": gap_id, "question": "Q?"}], "vague_records": []})
    [q] = app.pipeline.follow_up_round("pump").questions.round.questions
    context = app.pipeline.answer_context(q)
    assert "whether the coupling is secure" in context and "R3" in context


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_cli_requests_then_a_requests_only_round(app, backend, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "_build", lambda db: app)
    runner = CliRunner()
    ingest_pump(app, backend)
    path = tmp_path / "requests.json"
    path.write_text(requests_file(COUPLING, BEARING), encoding="utf-8")
    out = runner.invoke(cli.app, ["requests", "--case", "pump", "--file", str(path)])
    assert out.exit_code == 0, out.output
    assert "2 request group(s), 5 request(s)" in out.output and "Gaps: 2 opened" in out.output
    assert "--requests-only" in out.output

    gap_id = app.store.find_gap("pump", "novice_request:R3:whether-the-coupling-is-secure").gap_id
    backend.add(QW, lambda m: {"questions": [{"gap_id": gap_id, "question": "The bolts?"}], "vague_records": []})
    out = runner.invoke(cli.app, ["questions", "--case", "pump", "--new-round", "--requests-only"])
    assert out.exit_code == 0, out.output
    assert "no turning-point detector" in out.output and "The bolts?" in out.output

    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    out = runner.invoke(cli.app, ["requests", "--case", "pump", "--file", str(bad)])
    assert out.exit_code == 1 and "not a novice-requests file" in out.output
