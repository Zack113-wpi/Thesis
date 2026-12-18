"""Specialists (LLM): turning-point detector, question writer, case linker.

Each one gets its context from the Supervisor (records filtered by type and
order only), proposes, and hands its proposals to code that checks and writes
them. Nothing a specialist says is stored as-is:

- Turning points become `agent_inferred` / `needs_confirmation` candidate
  records and go through Merge as an agent_proposal input. A trigger that is
  not a cue in the case gets the proposal rejected.
- Questions and vague-record flags go through `ProposalMerge.accept_questions`.
- Links go through `ProposalMerge.accept_links`.

Every proposal, and what happened to it, is stored in the `proposals` table
with the ID of the LLM call that produced it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict

from capture.config import CaptureConfig
from capture.merge import Merge
from capture.proposals import (
    CASE_LINKER,
    QUESTION_WRITER,
    LinkProposal,
    LinkResult,
    ProposalMerge,
    QuestionProposal,
    QuestionRound,
    Rejection,
    VagueRecordFlag,
)
from capture.schema import (
    NA,
    NONE,
    CandidateRecord,
    Confidence,
    GapRule,
    InputKind,
    ItemType,
    ProposalKind,
    ProposalOutcome,
    Source,
    Status,
)
from capture.store import CaptureStore
from capture.supervisor import Supervisor
from core.llm import LLMClient

TURNING_POINT_DETECTOR = "capture.turning_point_detector"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Output models (what each specialist returns)
# ---------------------------------------------------------------------------


class TurningPointProposal(_Strict):
    content: str  # one sentence naming the change of understanding
    frame_before: str
    trigger: str  # record ID of the cue that triggered the change
    frame_after: str
    behavior_change: str
    event_time: str
    context_tags: list[str]
    rationale: str  # one line: which records show each part


class TurningPointOutput(_Strict):
    turning_points: list[TurningPointProposal]


class QuestionWriterOutput(_Strict):
    questions: list[QuestionProposal]  # most important first
    vague_records: list[VagueRecordFlag]


class LinkerOutput(_Strict):
    links: list[LinkProposal]


# ---------------------------------------------------------------------------
# Run results
# ---------------------------------------------------------------------------


@dataclass
class TurningPointRun:
    case_id: str
    skipped: str = NONE  # why no call was made
    failed: bool = False  # the model failed twice (see llm_calls)
    input_id: str = NONE
    created: list[str] = field(default_factory=list)
    disputed: list[str] = field(default_factory=list)
    rejected: list[Rejection] = field(default_factory=list)


@dataclass
class QuestionRun:
    case_id: str
    skipped: str = NONE
    failed: bool = False
    round: QuestionRound | None = None


@dataclass
class LinkRun:
    case_id: str
    skipped: str = NONE
    failed: bool = False
    similar_cases: list[tuple[str, float]] = field(default_factory=list)
    result: LinkResult | None = None


# ---------------------------------------------------------------------------
# Specialists
# ---------------------------------------------------------------------------


class TurningPointDetector:
    def __init__(self, llm: LLMClient, store: CaptureStore, supervisor: Supervisor, merge: Merge):
        self.llm = llm
        self.store = store
        self.supervisor = supervisor
        self.merge = merge

    def run(self, case_id: str) -> TurningPointRun:
        run = TurningPointRun(case_id)
        ctx = self.supervisor.turning_point_context(case_id)
        if not any(r.item_type == ItemType.cue for r in ctx.records):
            run.skipped = "no cue records, so no possible trigger"
            return run
        result = self.llm.call(TURNING_POINT_DETECTOR, TurningPointOutput,
                               {"case_summary": ctx.summary, "records": ctx.text},
                               context={"case_id": case_id, "purpose": "turning points"})
        if result.value is None:
            run.failed = True
            return run
        call_id = result.call_ids[-1]
        proposals = result.value.turning_points
        if not proposals:
            return run

        run.input_id = self.store.add_input(case_id, InputKind.agent_proposal, result.value.model_dump_json(),
                                            source_path=TURNING_POINT_DETECTOR)
        candidates, temp_ids = [], []
        for i, p in enumerate(proposals, start=1):
            temp_id = f"tp{i}"
            temp_ids.append(temp_id)
            if not p.rationale.strip():
                continue  # rejected below, never sent to Merge
            candidates.append(_turning_point_candidate(temp_id, p))
        merged = self.merge.merge(run.input_id, candidates, source_call_ids=result.call_ids)
        run.created, run.disputed = merged.created, merged.disputed

        reasons = {e.details.get("temp_id"): _rejection_reason(e.details)
                   for e in self.store.get_merge_log(input_id=run.input_id) if e.decision == "rejected"}
        for temp_id, p in zip(temp_ids, proposals):
            payload = p.model_dump()
            record_id = merged.temp_ids.get(temp_id)
            if record_id:
                note = "marked disputed: near-duplicate of an existing turning point" \
                    if record_id in merged.disputed else NONE
                self.store.add_proposal(case_id, TURNING_POINT_DETECTOR, ProposalKind.turning_point, payload,
                                        call_id, ProposalOutcome.accepted, result_id=record_id, reason=note,
                                        input_id=run.input_id)
            else:
                reason = "blank rationale" if not p.rationale.strip() else reasons.get(temp_id, "rejected by Merge")
                self.store.add_proposal(case_id, TURNING_POINT_DETECTOR, ProposalKind.turning_point, payload,
                                        call_id, ProposalOutcome.rejected, reason=reason, input_id=run.input_id)
                run.rejected.append(Rejection(payload, reason))
        return run


def _turning_point_candidate(temp_id: str, p: TurningPointProposal) -> CandidateRecord:
    return CandidateRecord(
        temp_id=temp_id, item_type=ItemType.turning_point, content=p.content, raw_value=NA,
        event_time=p.event_time, source=Source.agent_inferred, confidence=Confidence.unstated,
        status=Status.needs_confirmation, context_tags=p.context_tags, relations=[],
        frame_before=p.frame_before, trigger=p.trigger.strip(), frame_after=p.frame_after,
        behavior_change=p.behavior_change)


def _rejection_reason(details: dict) -> str:
    reason = details.get("reason", "rejected")
    extra = details.get("detail") or details.get("fields") or details.get("errors")
    return f"{reason}: {extra}" if extra else reason


class QuestionWriter:
    def __init__(self, llm: LLMClient, supervisor: Supervisor, proposal_merge: ProposalMerge,
                 config: CaptureConfig):
        self.llm = llm
        self.supervisor = supervisor
        self.proposal_merge = proposal_merge
        self.config = config

    def run(self, case_id: str, rules: set[GapRule] | None = None) -> QuestionRun:
        """A round of questions on the open gaps (only those of `rules`, when given: P4's follow-up round)."""
        run = QuestionRun(case_id)
        gaps = [g for g in self.supervisor.open_gaps(case_id) if rules is None or g.rule in rules]
        if not gaps:
            run.skipped = "no open gaps" + (f" of rule {', '.join(sorted(r.value for r in rules))}" if rules else "")
            return run
        ctx = self.supervisor.question_writer_context(case_id, gaps)
        q = self.config.questions
        result = self.llm.call(QUESTION_WRITER, QuestionWriterOutput,
                               {"case_summary": ctx.summary, "gaps": ctx.text,
                                "max_questions": q.max_questions_per_round,
                                "max_timing_questions": q.max_timing_questions_per_round},
                               context={"case_id": case_id, "purpose": "follow-up round" if rules else "question round"})
        if result.value is None:
            run.failed = True
            return run
        run.round = self.proposal_merge.accept_questions(case_id, result.value.questions,
                                                         result.value.vague_records, result.call_ids[-1],
                                                         only_gaps={g.gap_id for g in gaps} if rules else None)
        return run


class CaseLinker:
    def __init__(self, llm: LLMClient, store: CaptureStore, supervisor: Supervisor, proposal_merge: ProposalMerge):
        self.llm = llm
        self.store = store
        self.supervisor = supervisor
        self.proposal_merge = proposal_merge

    def run(self, case_id: str) -> LinkRun:
        run = LinkRun(case_id)
        run.similar_cases = self.supervisor.similar_cases(case_id)
        others = [c for c, _ in run.similar_cases]
        ctx = self.supervisor.case_linker_context(case_id, others)
        if not any(r.case_id == case_id for r in ctx.records):
            run.skipped = "this case has no turning points"
            return run
        if not any(r.case_id != case_id for r in ctx.records):
            run.skipped = "no similar case has turning points" if others else "no other case has a summary"
            return run
        result = self.llm.call(CASE_LINKER, LinkerOutput,
                               {"case_summary": ctx.summary, "turning_points": ctx.text},
                               context={"case_id": case_id, "purpose": "case links", "other_cases": others})
        if result.value is None:
            run.failed = True
            return run
        run.result = self.proposal_merge.accept_links(case_id, result.value.links, others, result.call_ids[-1])
        return run
