"""Plain data passed between the code steps of one turn.

    learner merge (changes)  → TurnFacts
    policy                   → Decision (rule ID, moves, state changes)
    learner merge (decision) → writes the state changes, releases, ledger events
    gate                     → responder context
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tutor.handler import HandlerReply
from tutor.schema import Move, MoveType, Phase, Rule


@dataclass(frozen=True)
class Request:
    """One check request (a novice check_request record) and the handler's reply to it."""

    record_id: str
    query: str
    reply: HandlerReply
    turn: int
    target_id: str  # the hypothesis it tests, or "none"


@dataclass
class TurnFacts:
    """What learner merge found in this turn's classifier output. The policy reads only this and the state."""

    turn: int
    session_start: bool = False
    novice_replied: bool = False
    move_type: MoveType | None = None
    new_record_ids: list[str] = field(default_factory=list)
    requests: list[Request] = field(default_factory=list)  # new check requests this turn
    question_ids: list[str] = field(default_factory=list)  # questions about the case
    concept_question_ids: list[str] = field(default_factory=list)  # Q59 (a): about a term or general fact
    reflection_ids: list[str] = field(default_factory=list)
    committed_now: bool = False  # a commitment in the frame phase
    productive: bool = False
    counted_as_unproductive: bool = False
    reflection_given: bool = False
    reframed_now: bool = False
    frame_changed: bool = False  # U1: a hypothesis stated, revised or dropped this turn (a summary is due)


@dataclass(frozen=True)
class MoveStep:
    move: Move
    params: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {"move": self.move.value, "params": self.params}


@dataclass
class Decision:
    """The policy's choice for one turn. Learner merge applies the state changes; the policy writes nothing."""

    rule: Rule
    moves: list[MoveStep]
    release: list[Request] = field(default_factory=list)  # replies the novice gets this turn
    hold: list[Request] = field(default_factory=list)  # Q11: held until the novice commits
    release_ids: list[str] = field(default_factory=list)  # brief / stage-start items, revealed and closing records
    new_phase: Phase | None = None
    new_hint_level: int | None = None
    release_trigger_as_hint: bool = False  # hint level 3 releases the trigger check
    hint_check_id: str | None = None  # T7 (Q40 2): a level-1 data hint releases this check's result
    trigger_seen: bool = False
    reset_unproductive: bool = False
    deflect_question_ids: list[str] = field(default_factory=list)
    reveal: bool = False  # coach: score this stage's turning point and reveal it
    score_stage: bool = False  # assessment: score this stage's turning point at its end (revealed later)
    reveal_stage_ids: list[str] = field(default_factory=list)  # assessment: the combined reveal
    next_stage: bool = False
    close: bool = False
    end: bool = False
    inputs: dict[str, Any] = field(default_factory=dict)  # what the rule looked at (policy_decisions)

    @property
    def move_names(self) -> list[str]:
        return [m.move.value for m in self.moves]
