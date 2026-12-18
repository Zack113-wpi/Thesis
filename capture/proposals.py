"""Merge for specialist proposals that are not records (code, no LLM).

The question writer and the case linker propose; this module checks each
proposal on its own, writes the ones that pass, and stores every proposal with
what happened to it in the `proposals` table. (Turning points are records, so
they go through `capture.merge.Merge` as an agent_proposal input.)

Questions (PLAN §5):
- the gap ID must be an open gap in this case, with one question per gap;
- at most `max_timing_questions_per_round` questions on timeline gaps;
- at most `max_questions_per_round` questions, kept in the writer's order
  (rank 1 = most important); anything past the limit is cut;
- each accepted question moves its gap to "asked".

Vague-record flags: the record must be in this case and the reason must not be
blank; a record is flagged once (a repeat in a later round is dropped).

Links: `similar_to` / `differs_from` from a turning point in this case to a
turning point in one of the other cases the linker was shown, with a
non-blank reason. A link that already exists is not added again.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict

from capture.config import QuestionsConfig
from capture.schema import (
    NONE,
    GapRule,
    GapState,
    InputKind,
    ItemType,
    ProposalKind,
    ProposalOutcome,
    Question,
    RelationType,
    TargetKind,
    VagueFlag,
)
from capture.store import CaptureStore
from capture.supervisor import Supervisor

QUESTION_WRITER = "capture.question_writer"
CASE_LINKER = "capture.case_linker"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuestionProposal(_Strict):
    gap_id: str
    question: str


class VagueRecordFlag(_Strict):
    record_id: str
    reason: str


class LinkProposal(_Strict):
    source_record_id: str  # a turning point in this case
    type: Literal["similar_to", "differs_from"]
    target_record_id: str  # a turning point in another case
    reason: str


@dataclass
class Rejection:
    proposal: dict
    reason: str


@dataclass
class QuestionRound:
    case_id: str
    round: int
    questions: list[Question] = field(default_factory=list)
    flags: list[VagueFlag] = field(default_factory=list)
    rejected: list[Rejection] = field(default_factory=list)


@dataclass
class LinkResult:
    case_id: str
    input_id: str = NONE
    relation_ids: list[str] = field(default_factory=list)
    rejected: list[Rejection] = field(default_factory=list)


class ProposalMerge:
    def __init__(self, store: CaptureStore, supervisor: Supervisor, config: QuestionsConfig):
        self.store = store
        self.supervisor = supervisor
        self.config = config

    # -- questions and vague-record flags -------------------------------------

    def accept_questions(self, case_id: str, questions: list[QuestionProposal], flags: list[VagueRecordFlag],
                         llm_call_id: int, only_gaps: set[str] | None = None) -> QuestionRound:
        """`only_gaps`: the gaps the writer was shown, when it was shown only some (P4's follow-up round);
        a question for another open gap is dropped."""
        cfg = self.config
        result = QuestionRound(case_id, self.store.next_question_round(case_id))
        open_gaps = {g.gap_id: g for g in self.supervisor.open_gaps(case_id)}
        accepted: list[tuple[str, str]] = []  # (gap_id, question text) in rank order
        timing = 0

        for q in questions:
            gap_id, text = q.gap_id.strip(), q.question.strip()
            gap = open_gaps.get(gap_id)
            if not text:
                reason = "blank question"
            elif gap is None:
                reason = self._why_not_open(case_id, gap_id)
            elif only_gaps is not None and gap_id not in only_gaps:
                reason = "not one of the gaps this round was about"
            elif gap_id in {g for g, _ in accepted}:
                reason = "second question for the same gap"
            elif len(accepted) >= cfg.max_questions_per_round:
                reason = f"past the limit of {cfg.max_questions_per_round} questions per round"
            elif gap.rule == GapRule.timeline_gap and timing >= cfg.max_timing_questions_per_round:
                reason = f"past the limit of {cfg.max_timing_questions_per_round} timing questions per round"
            else:
                accepted.append((gap_id, text))
                timing += gap.rule == GapRule.timeline_gap
                continue
            self._reject(result.rejected, case_id, QUESTION_WRITER, ProposalKind.question, q, llm_call_id, reason)

        for rank, (gap_id, text) in enumerate(accepted, start=1):
            question_id = self.store.add_question(case_id, gap_id, result.round, rank, text)
            self.supervisor.mark_asked(gap_id, question_id)
            self.store.add_proposal(case_id, QUESTION_WRITER, ProposalKind.question,
                                    {"gap_id": gap_id, "question": text}, llm_call_id,
                                    ProposalOutcome.accepted, result_id=question_id, reason=f"rank {rank}")
            result.questions.append(self.store.get_question(question_id))

        case_records = {r.record_id for r in self.store.get_case_records(case_id)}
        flagged = {f.record_id: f.round for f in self.store.get_vague_flags(case_id)}
        for f in flags:
            record_id, reason_text = f.record_id.strip(), f.reason.strip()
            if not reason_text:
                reason = "blank reason"
            elif record_id not in case_records:
                reason = "not a record in this case"
            elif record_id in flagged:
                when = "this round" if flagged[record_id] == result.round else f"in round {flagged[record_id]}"
                reason = f"record already flagged {when}"
            else:
                flagged[record_id] = result.round
                flag_id = self.store.add_vague_flag(case_id, record_id, reason_text, result.round, llm_call_id)
                self.store.add_proposal(case_id, QUESTION_WRITER, ProposalKind.vague_flag, f.model_dump(),
                                        llm_call_id, ProposalOutcome.accepted, result_id=f"F{flag_id}")
                continue
            self._reject(result.rejected, case_id, QUESTION_WRITER, ProposalKind.vague_flag, f, llm_call_id, reason)
        result.flags = self.store.get_vague_flags(case_id, result.round)
        return result

    def _why_not_open(self, case_id: str, gap_id: str) -> str:
        gap = self.store.get_gap(gap_id)
        if gap is None:
            return "unknown gap"
        if gap.case_id != case_id:
            return "gap belongs to another case"
        return f"gap is {gap.state.value}, not open" if gap.state != GapState.open else "gap is not open"

    # -- cross-case links -----------------------------------------------------

    def accept_links(self, case_id: str, links: list[LinkProposal], shown_case_ids: list[str],
                     llm_call_id: int) -> LinkResult:
        result = LinkResult(case_id)
        if not links:
            return result
        result.input_id = self.store.add_input(
            case_id, InputKind.agent_proposal, json.dumps({"links": [link.model_dump() for link in links]}),
            source_path=CASE_LINKER)
        shown = set(shown_case_ids) - {case_id}
        for link in links:
            source, target, note = link.source_record_id.strip(), link.target_record_id.strip(), link.reason.strip()
            src, tgt = self.store.record_brief(source), self.store.record_brief(target)
            rel_type = RelationType(link.type)
            if not note:
                reason = "blank reason"
            elif src is None or src["case_id"] != case_id or src["item_type"] != ItemType.turning_point:
                reason = "source is not a turning point in this case"
            elif tgt is None or tgt["item_type"] != ItemType.turning_point:
                reason = "target is not a turning point"
            elif tgt["case_id"] == case_id:
                reason = f"{rel_type.value} must point to another case"
            elif tgt["case_id"] not in shown:
                reason = "target is in a case the linker was not shown"
            elif any(r.type == rel_type and r.target_id == target for r in self.store.get_relations([source])):
                reason = "link already exists"
            else:
                with self.store.transaction():
                    relation_id = self.store.insert_relation(source, rel_type, target, TargetKind.record, note,
                                                             result.input_id)
                    self.store.log_merge(result.input_id, source, "relation_added",
                                         {"type": rel_type.value, "target": target, "reason": "case linker",
                                          "relation_id": relation_id})
                self.store.add_proposal(case_id, CASE_LINKER, ProposalKind.link, link.model_dump(), llm_call_id,
                                        ProposalOutcome.accepted, result_id=relation_id, input_id=result.input_id)
                result.relation_ids.append(relation_id)
                continue
            with self.store.transaction():
                self.store.log_merge(result.input_id, source or NONE, "relation_dropped",
                                     {"type": rel_type.value, "target": target, "reason": reason})
            self._reject(result.rejected, case_id, CASE_LINKER, ProposalKind.link, link, llm_call_id, reason,
                         result.input_id)
        return result

    # -- shared ---------------------------------------------------------------

    def _reject(self, rejected: list[Rejection], case_id: str, agent: str, kind: ProposalKind, proposal: BaseModel,
                llm_call_id: int, reason: str, input_id: str = NONE) -> None:
        payload = proposal.model_dump()
        self.store.add_proposal(case_id, agent, kind, payload, llm_call_id, ProposalOutcome.rejected,
                                reason=reason, input_id=input_id)
        rejected.append(Rejection(payload, reason))
