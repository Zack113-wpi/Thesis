"""Capture-side vocabulary and record models.

Everything in this file comes from the thesis design. Do not add, remove or
rename a value without the author's approval (see PLAN.md, "How I want you to
work", rule 4). Numbers belong in config/capture.yaml, not here.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

# Explicit defaults: no field is ever blank.
UNKNOWN = "unknown"  # event_time not stated; trigger not resolved
NONE = "none"  # observation with no raw value in the input; "no question"
NA = "n/a"  # field does not apply to this item type


class ItemType(StrEnum):
    situation = "situation"
    system_context = "system_context"
    problem_formulation = "problem_formulation"
    observation = "observation"
    cue = "cue"
    assumption = "assumption"
    hypothesis = "hypothesis"
    evidence = "evidence"
    decision = "decision"
    action = "action"
    alternative = "alternative"
    turning_point = "turning_point"
    constraint = "constraint"
    resolution_criterion = "resolution_criterion"
    outcome = "outcome"
    open_question = "open_question"
    reflection = "reflection"


class Source(StrEnum):
    expert_testimony = "expert_testimony"
    documented = "documented"
    verified_evidence = "verified_evidence"
    agent_inferred = "agent_inferred"


class Confidence(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    unstated = "unstated"


class Status(StrEnum):
    active = "active"
    disputed = "disputed"
    revised = "revised"
    open = "open"
    needs_confirmation = "needs_confirmation"


class RelationType(StrEnum):
    # within a case
    supports = "supports"
    contradicts = "contradicts"
    revises = "revises"
    rules_out = "rules_out"
    alternative_to = "alternative_to"
    triggered = "triggered"  # cue -> turning point
    led_to = "led_to"
    answers = "answers"  # answer -> question or gap
    # across cases
    similar_to = "similar_to"
    differs_from = "differs_from"


CROSS_CASE_RELATIONS = {RelationType.similar_to, RelationType.differs_from}
WITHIN_CASE_RELATIONS = set(RelationType) - CROSS_CASE_RELATIONS - {RelationType.answers}


class TargetKind(StrEnum):
    record = "record"
    question = "question"
    gap = "gap"


class InputKind(StrEnum):
    document = "document"
    transcript = "transcript"
    answer = "answer"
    agent_proposal = "agent_proposal"  # specialist output (turning points, links)
    novice_requests = "novice_requests"  # P4 / Q51 (a): a tutor's "not recorded" requests (core.handoff); no records


class GapRule(StrEnum):
    missing_cue = "missing_cue"
    untested_hypothesis = "untested_hypothesis"
    no_alternatives = "no_alternatives"
    timeline_gap = "timeline_gap"
    unstated_confidence = "unstated_confidence"
    missing_section = "missing_section"
    needs_confirmation = "needs_confirmation"
    missing_frame = "missing_frame"  # Q45 (b), added at T8 with the author's approval
    novice_request = "novice_request"  # Q51 (a), added at P4 with the author's approval


class GapState(StrEnum):
    open = "open"
    asked = "asked"
    answered = "answered"


TURNING_POINT_FIELDS = ("frame_before", "trigger", "frame_after", "behavior_change")


# ---------------------------------------------------------------------------
# Proposals (what LLM agents hand to Merge)
# ---------------------------------------------------------------------------


class CandidateRelation(BaseModel):
    """A relation proposed by an agent. `target` is a temp_id from the same
    batch, an existing record ID, or (for `answers`) a question or gap ID."""

    model_config = ConfigDict(extra="forbid")

    type: RelationType
    target: str
    note: str


class CandidateRecord(BaseModel):
    """A record as proposed by the extractor or a specialist.

    Structure only: every field is required, and Merge applies the content
    rules (no blanks, raw_value, turning-point fields, statuses) record by
    record, so one bad record never sinks the rest of the batch.
    """

    model_config = ConfigDict(extra="forbid")

    temp_id: str
    item_type: ItemType
    content: str
    raw_value: str
    event_time: str
    source: Source
    confidence: Confidence
    status: Status
    context_tags: list[str]
    relations: list[CandidateRelation]
    frame_before: str
    trigger: str
    frame_after: str
    behavior_change: str


# ---------------------------------------------------------------------------
# Stored objects (what the store returns)
# ---------------------------------------------------------------------------


class Relation(BaseModel):
    relation_id: str
    source_record_id: str
    type: RelationType
    target_id: str
    target_kind: TargetKind
    note: str
    input_id: str
    created_time: str


class Record(BaseModel):
    """A stored record with its current status and outgoing relations.

    The embedding is stored next to the record; fetch it with
    `CaptureStore.get_embeddings` rather than carrying it on every object.
    """

    record_id: str
    case_id: str
    input_id: str
    item_type: ItemType
    content: str
    raw_value: str
    event_time: str
    recorded_time: str
    sequence: float
    source: Source
    confidence: Confidence
    status: Status
    context_tags: list[str]
    relations: list[Relation]
    frame_before: str
    trigger: str
    frame_after: str
    behavior_change: str
    embedding_model: str


class Input(BaseModel):
    input_id: str
    case_id: str
    kind: InputKind
    text: str
    source_path: str
    question_id: str
    created_time: str


class Gap(BaseModel):
    gap_id: str
    case_id: str
    rule: GapRule
    record_ids: list[str]
    target_record_id: str  # the record the gap points to; "none" for missing_section
    description: str
    fingerprint: str
    state: GapState
    created_time: str


class Question(BaseModel):
    question_id: str
    case_id: str
    gap_id: str
    round: int
    rank: int
    text: str
    created_time: str


class ProposalKind(StrEnum):
    """What a specialist proposed (bookkeeping for the `proposals` table, not record vocabulary)."""

    turning_point = "turning_point"
    question = "question"
    vague_flag = "vague_flag"
    link = "link"


class ProposalOutcome(StrEnum):
    accepted = "accepted"
    rejected = "rejected"


class Proposal(BaseModel):
    """One specialist proposal and what the code did with it."""

    proposal_id: int
    case_id: str
    agent: str
    kind: ProposalKind
    payload: dict  # the proposal exactly as the agent gave it
    llm_call_id: int
    input_id: str  # the agent_proposal input for record and relation writes; "none" otherwise
    outcome: ProposalOutcome
    result_id: str  # record, question, relation or flag ID; "none" when rejected
    reason: str  # why it was rejected, or a note; "none" otherwise
    created_time: str


class VagueFlag(BaseModel):
    """A record the question writer found too vague to be useful."""

    flag_id: int
    case_id: str
    record_id: str
    reason: str
    round: int
    llm_call_id: int
    created_time: str


class CaseSummary(BaseModel):
    case_id: str
    version: int
    text: str
    cited_record_ids: list[str]
    input_id: str
    llm_call_id: int
    created_time: str


class MergeLogEntry(BaseModel):
    log_id: int
    input_id: str
    record_id: str
    decision: str
    details: dict
    created_time: str
