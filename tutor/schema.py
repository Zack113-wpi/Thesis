"""Tutor-side vocabulary and models: classifier output, novice records, ledger items, learner state.

Everything in this file comes from the thesis design (spec Part B and PLAN.md §6, §9). Do not
add, remove or rename a value without the author's approval. Numbers belong in
config/tutor.yaml, not here.

Two additions approved as defaults on 2026-12-09:
- Q9: a classifier change carries `stance` (supports | contradicts) for `evidence_cited`,
  and "n/a" for every other change type.
- Q10: novice records store `released_item_ids`, the released data the novice relied on.

Approved with Q59 (a) on 2026-12-18 (U1): the change type `concept_question` (a question about a term
or a general fact, not about the case; stored as a `question` record) and the move `explain_concept`.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from capture.retrieval import NA, NONE, Confidence

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]  # never blank


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Frame classifier output (spec: "Frame classifier output (per turn)")
# ---------------------------------------------------------------------------


class MoveType(StrEnum):
    """What the novice did this turn, as the classifier labels it."""

    frame = "frame"
    elaborate = "elaborate"
    question = "question"
    preserve = "preserve"
    compare = "compare"
    reframe = "reframe"
    request_check = "request_check"
    ask_help = "ask_help"
    ask_answer = "ask_answer"
    reflect = "reflect"
    off_task = "off_task"


class ChangeType(StrEnum):
    new_hypothesis = "new_hypothesis"
    revise_hypothesis = "revise_hypothesis"
    drop_hypothesis = "drop_hypothesis"
    check_request = "check_request"
    prediction = "prediction"
    evidence_cited = "evidence_cited"
    commitment = "commitment"
    question = "question"
    concept_question = "concept_question"  # Q59 (a): a term or general fact, not about this case
    reflection = "reflection"


class Stance(StrEnum):
    """Q9: which way cited evidence points at its target hypothesis."""

    supports = "supports"
    contradicts = "contradicts"
    na = NA


class AccountsForTrigger(StrEnum):
    yes = "yes"
    partial = "partial"
    no = "no"
    not_applicable = "not_applicable"


class FrameMatch(StrEnum):
    frame_before = "frame_before"
    frame_after = "frame_after"
    alternative = "alternative"
    other = "other"
    not_applicable = "not_applicable"


class SurvivalResponse(StrEnum):
    preserve = "preserve"
    elaborate = "elaborate"
    question = "question"
    reframe = "reframe"
    not_applicable = "not_applicable"


class ReflectionQuality(StrEnum):
    names_cue = "names_cue"
    names_strategy = "names_strategy"
    neither = "neither"
    not_applicable = "not_applicable"


class Change(_Strict):
    change_type: ChangeType
    content: Text  # the novice's own words, quoted or closely paraphrased
    confidence: Confidence
    target_record_id: Text  # an existing novice record (N…) for revise / drop / tests / supports, else "none"
    released_item_ids: list[Text]  # released data the novice relied on
    check_query: Text  # for check_request, else "none"
    stance: Stance  # Q9: supports | contradicts for evidence_cited, else "n/a"

    @model_validator(mode="after")
    def _fields_fit_the_type(self) -> Change:
        if self.change_type == ChangeType.check_request and self.check_query == NONE:
            raise ValueError("a check_request needs a check_query")
        if self.change_type != ChangeType.check_request and self.check_query != NONE:
            raise ValueError(f"check_query must be 'none' for {self.change_type.value}")
        if self.change_type == ChangeType.evidence_cited and self.stance == Stance.na:
            raise ValueError("evidence_cited needs a stance: supports or contradicts")
        if self.change_type != ChangeType.evidence_cited and self.stance != Stance.na:
            raise ValueError(f"stance must be 'n/a' for {self.change_type.value}")
        if self.change_type in (ChangeType.revise_hypothesis, ChangeType.drop_hypothesis) \
                and self.target_record_id == NONE:
            raise ValueError(f"{self.change_type.value} needs the target_record_id of a hypothesis")
        return self


class TPComparison(_Strict):
    accounts_for_trigger: AccountsForTrigger
    frame_match: FrameMatch
    survival_response: SurvivalResponse


class ClassifierOutput(_Strict):
    move_type: MoveType
    changes: list[Change]
    tp_comparison: TPComparison
    reflection_quality: ReflectionQuality


# ---------------------------------------------------------------------------
# Novice records (spec: "Novice records and learner state")
# ---------------------------------------------------------------------------


class NoviceRecordType(StrEnum):
    hypothesis = "hypothesis"
    check_request = "check_request"
    check_result = "check_result"
    prediction = "prediction"
    evidence_cited = "evidence_cited"
    commitment = "commitment"
    question = "question"
    reflection = "reflection"


class NoviceStatus(StrEnum):
    active = "active"
    revised = "revised"
    dropped = "dropped"


class NoviceRelationType(StrEnum):
    revises = "revises"
    supports = "supports"
    contradicts = "contradicts"
    tests = "tests"
    answers = "answers"


class NoviceRelation(_Strict):
    type: NoviceRelationType
    target_id: Text


class NoviceRecord(_Strict):
    record_id: Text
    session_id: Text
    learner_id: Text
    lesson_id: Text
    turn: int
    stage_id: Text
    record_type: NoviceRecordType
    content: Text
    confidence: Confidence
    status: NoviceStatus
    raw_message_id: int  # the novice message (turns table) this record came from
    released_item_ids: list[Text]  # Q10
    relations: list[NoviceRelation]
    created_time: Text


# ---------------------------------------------------------------------------
# Session, policy and ledger vocabulary
# ---------------------------------------------------------------------------


class Phase(StrEnum):
    brief = "brief"
    frame = "frame"
    investigate = "investigate"
    survival = "survival"
    reveal = "reveal"
    reflect = "reflect"
    close = "close"


class Mode(StrEnum):
    coach = "coach"
    model = "model"
    assessment = "assessment"


class Move(StrEnum):
    """What the responder is asked to phrase. The policy chooses; the responder never does."""

    brief = "brief"
    prompt_frame = "prompt_frame"
    prompt_commit = "prompt_commit"
    probe = "probe"
    deflect_probe = "deflect_probe"
    check_result = "check_result"
    check_menu = "check_menu"
    not_recorded = "not_recorded"
    hint = "hint"
    survival_prompt = "survival_prompt"
    reveal = "reveal"
    reflect_prompt = "reflect_prompt"
    close = "close"
    end = "end"
    redirect = "redirect"
    model_step = "model_step"  # modeling mode (T4)
    ack = "ack"  # assessment mode (T4)
    recap = "recap"  # T7 (Q36): the story so far, when a session starts at a later stage
    explain_concept = "explain_concept"  # Q59 (a): general background for a concept question (coach mode)


class Rule(StrEnum):
    """Policy rules, PLAN.md §6. First match wins. P00-P17 are the coach table, which assessment and
    modeling modes also run (with their own actions); A01 is assessment mode's only row of its own (Q25)."""

    P00 = "P00"
    P01 = "P01"
    P02 = "P02"
    P03 = "P03"
    P04 = "P04"
    P05 = "P05"
    P06 = "P06"
    P07 = "P07"
    P08 = "P08"
    P09 = "P09"
    P10 = "P10"
    P11 = "P11"
    P12 = "P12"
    P13 = "P13"
    P14 = "P14"
    P15 = "P15"
    P16 = "P16"
    P17 = "P17"
    A01 = "A01"  # assessment: the stage's turn limit reached before the trigger check (Q25)


# Hint ladder levels (spec): 0 open probe, 1 point to a data region or an unrequested check,
# 2 contrast prompt, 3 name the cue (releases the trigger check), 4 reveal.
HINT_PROBE, HINT_MAX_BEFORE_REVEAL, HINT_REVEAL = 0, 3, 4


class LedgerKind(StrEnum):
    check_request = "check_request"
    prediction = "prediction"
    untested_hypothesis = "untested_hypothesis"
    deflected_question = "deflected_question"
    contradiction = "contradiction"


class TPOutcome(StrEnum):
    reached_unprompted = "reached_unprompted"
    reached_with_help = "reached_with_help"
    missed = "missed"


class ReplyKind(StrEnum):
    """What the request handler returns for one check query."""

    result = "result"  # one check matched: its result_text with its source tag
    menu = "menu"  # several close matches: a short menu of names to pick from
    not_recorded = "not_recorded"  # "Not recorded in this case"; logged to unmatched_requests
    not_available = "not_available"  # Q12: a later stage's check; "not available at this point"


class LedgerItem(_Strict):
    item_id: Text
    session_id: Text
    kind: LedgerKind
    record_id: Text  # the novice record the item is about
    related_ids: list[Text]  # novice records, check IDs or closing outcome IDs (Q43) it depends on
    description: Text
    stage_id: Text
    opened_turn: int
    closed: bool
    closed_turn: int  # -1 while open
    close_reason: str  # "" while open


# ---------------------------------------------------------------------------
# Learner state (one snapshot per session; every change is logged)
# ---------------------------------------------------------------------------


class FadingTier(StrEnum):
    """Q13/Q39: the support tier fading sets from the learner's last sessions (T7)."""

    supported = "supported"  # mostly missed: start at hint level 1, level-1 hints release data
    default = "default"
    independent = "independent"  # mostly reached unprompted: probes + 1, open probes, explain reasoning


class Support(_Strict):
    """Per-session support level. Fading across sessions (Q13, Q39, Q40; T7) sets these at session start.

    - `start_hint_level`: the stage's hint level at its start; a starting hint above 0 is given once,
      with the first move after the commit (Q40 1a).
    - `data_hints`: a level-1 hint releases the stage's earliest non-trigger check the novice has not
      asked for (Q40 2).
    - `open_probes`: probes stay open and point at nothing (Q40 3).
    - `explain_reasoning`: each stage's brief asks the novice to explain their reasoning as they go (Q40 4).
    - `tier` and `basis`: which tier set these, and the outcomes it was set from (for `tutor state`)."""

    start_hint_level: int = Field(ge=0, le=HINT_MAX_BEFORE_REVEAL - 1)
    probes_before_hint: int = Field(ge=1)
    data_hints: bool = False
    open_probes: bool = False
    explain_reasoning: bool = False
    tier: FadingTier = FadingTier.default
    basis: str = ""


class LearnerState(_Strict):
    session_id: Text
    learner_id: Text
    lesson_id: Text
    mode: Mode
    turn: int  # 0 is the session start (the brief); novice message n is turn n
    stage_index: int  # 0-based index into lesson.stages
    stage_id: Text
    phase: Phase
    committed: bool  # the novice has committed a frame in this stage
    hint_level: dict[str, int]  # per stage
    unproductive_count: int  # consecutive unproductive investigate turns
    investigate_turns: int  # investigate turns in this stage (off-task turns not counted)
    trigger_seen: bool  # this stage's trigger check result has been released
    survival_answered: bool
    survival_committed: bool
    released_ids: list[str]  # released item IDs, check IDs and revealed record IDs, in release order
    cited_ids: list[str]  # released IDs the novice has cited
    check_requests: list[str]  # check IDs whose results were released, in order (all stages)
    stage_checks: dict[str, list[str]]  # per stage: check IDs released in that stage, in order
    held_request_ids: list[str]  # Q11: check_request records waiting for the novice to commit
    reframe_turn: dict[str, int]  # per stage: first turn that counts as a reframe (Q8)
    reframe_hint_level: dict[str, int]  # per stage: the hint level at that turn
    tp_outcomes: dict[str, TPOutcome]
    revealed_stages: list[str]
    support: Support
    ended: bool
    # T7 (Q36): the stage range this session runs (0-based; end None = the lesson's last stage), and
    # Q37: the brief opens with the cross-case question (a differs_from pick).
    start_stage: int = 0
    end_stage: int | None = None
    cross_case: bool = False
