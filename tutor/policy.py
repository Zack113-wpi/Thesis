"""Tutor policy (code): an ordered rule table, first match wins (PLAN.md §6, coach mode).

| ID | When | Moves | State change |
| --- | --- | --- | --- |
| P00 | phase close, the novice has replied | `end` | the novice's summary stored as a reflection; session ends |
| P01 | session start | `brief` (brief items + check-name menu) | phase → frame |
| P02 | move off_task | `redirect` | none; not counted as unproductive |
| P03 | this stage's trigger check answerable (committed) and not yet seen | `check_result` + `survival_prompt` | trigger seen; phase → survival |
| P04 | check requested, phase frame, not committed | `prompt_commit` | request held until the commit (Q11) |
| P05 | check requests answerable (committed, incl. held ones) | `check_result` / `check_menu` / `not_recorded` | phase frame → investigate |
| P06 | move ask_answer, not committed | `prompt_commit` | — |
| P07 | phase survival, survival answered and committed this phase | `reveal` | hint → 4; TP outcome; phase → reflect |
| P08 | phase survival | `survival_prompt` | — |
| P09 | phase reflect, reflection given | next stage's `brief`, or `close` | stage + 1 (phase → frame), or phase → close |
| P10 | phase reflect | `reflect_prompt` | — |
| P11 | phase frame, not committed | `prompt_frame` (asks for what is missing) | no hints before commit (Q15) |
| P12 | phase frame, committed | `probe` (first check) | phase → investigate |
| P13 | ask_help or ask_answer, committed, phase investigate | `hint`, level + 1 | level 3 releases the trigger check → phase survival |
| P14 | phase investigate, unproductive count ≥ probes_before_hint | `hint`, level + 1 | as P13 |
| P15 | phase investigate, investigate turns ≥ turns_before_ladder, trigger not seen, level 0 | `hint` level 1 | — |
| P16 | move question | `deflect_probe` | deflected question opens |
| P17 | otherwise | `probe` (level 0) | — |

Hints never skip a level: P13-P15 raise the level by exactly one, and only P07 goes to 4 (the
reveal). Every hint resets the unproductive count. A trigger check is "answerable" when it
matched one check exactly (a menu that includes it is not enough).

The policy reads the state, the turn's facts and the ledger, and writes nothing: learner merge
applies the returned `Decision`.
"""

from __future__ import annotations

from dataclasses import dataclass

from tutor.config import TutorConfig
from tutor.handler import RequestHandler
from tutor.lesson import Lesson
from tutor.schema import (
    HINT_MAX_BEFORE_REVEAL,
    HINT_REVEAL,
    LearnerState,
    LedgerItem,
    Move,
    MoveType,
    NoviceRecord,
    NoviceRecordType,
    NoviceStatus,
    Phase,
    ReplyKind,
    Rule,
)
from tutor.turn import Decision, MoveStep, Request, TurnFacts


@dataclass(frozen=True)
class PolicyInput:
    state: LearnerState
    facts: TurnFacts
    open_items: list[LedgerItem]
    held: list[Request]  # Q11: requests waiting for a commit
    records: list[NoviceRecord]  # the session's novice records, current status
    lesson: Lesson
    handler: RequestHandler
    cfg: TutorConfig


def _reply_param(req: Request) -> dict:
    r = req.reply
    return {"request_id": req.record_id, "query": req.query, "kind": r.kind.value, "check_ids": list(r.check_ids)}


def _reply_moves(requests: list[Request]) -> list[MoveStep]:
    """One move for the turn's replies: a result if any reply is one, else a menu, else not_recorded
    (which also carries any "not available at this point" replies, Q12)."""
    kinds = {r.reply.kind for r in requests}
    move = (Move.check_result if ReplyKind.result in kinds else
            Move.check_menu if ReplyKind.menu in kinds else Move.not_recorded)
    return [MoveStep(move, {"replies": [_reply_param(r) for r in requests]})]


def _inputs(p: PolicyInput) -> dict:
    s, f = p.state, p.facts
    return {
        "phase": s.phase.value, "stage_id": s.stage_id, "committed": s.committed,
        "hint_level": s.hint_level[s.stage_id], "unproductive_count": s.unproductive_count,
        "investigate_turns": s.investigate_turns, "trigger_seen": s.trigger_seen,
        "survival_answered": s.survival_answered, "survival_committed": s.survival_committed,
        "move_type": f.move_type.value if f.move_type else "none", "session_start": f.session_start,
        "committed_now": f.committed_now, "productive": f.productive,
        "reflection_given": f.reflection_given,
        "requests": [_reply_param(r) for r in f.requests], "held": [r.record_id for r in p.held],
        "open_items": len(p.open_items), "probes_before_hint": s.support.probes_before_hint,
        "turns_before_ladder": p.cfg.turns_before_ladder,
    }


def _hint(p: PolicyInput, rule: Rule) -> Decision:
    s = p.state
    stage = p.lesson.stages[s.stage_index]
    level = min(s.hint_level[s.stage_id] + 1, HINT_MAX_BEFORE_REVEAL)
    params = {"level": level, "text": stage.hint_ladder.text(level)}
    if level < HINT_MAX_BEFORE_REVEAL:
        return Decision(rule, [MoveStep(Move.hint, params)], new_hint_level=level, reset_unproductive=True)
    trigger = next(c for c in stage.requestable_checks if c.is_trigger)
    params["released_check_id"] = trigger.check_id
    return Decision(rule, [MoveStep(Move.hint, params),
                           MoveStep(Move.survival_prompt, {"survival_question": stage.rubric.survival_question})],
                    new_hint_level=level, reset_unproductive=True, release_trigger_as_hint=True,
                    trigger_seen=True, new_phase=Phase.survival)


def _missing_for_frame(p: PolicyInput) -> list[str]:
    """P11: which of the problem, an explanation and a first check the novice has not given yet
    (the commitment is always asked for). Explanation: no active hypothesis in the session.
    First check: no check request in this stage. Problem: nothing said in this stage at all."""
    s = p.state
    in_stage = [r for r in p.records if r.stage_id == s.stage_id]
    missing = []
    if not in_stage:
        missing.append("problem")
    if not any(r.record_type == NoviceRecordType.hypothesis and r.status == NoviceStatus.active for r in p.records):
        missing.append("explanation")
    if not any(r.record_type == NoviceRecordType.check_request for r in in_stage):
        missing.append("first_check")
    return missing + ["commitment"]


def decide(p: PolicyInput) -> Decision:
    d = _decide(p)
    d.inputs = _inputs(p)
    return d


def _decide(p: PolicyInput) -> Decision:
    s, f = p.state, p.facts
    stage = p.lesson.stages[s.stage_index]
    trigger = next(c for c in stage.requestable_checks if c.is_trigger)
    level = s.hint_level[s.stage_id]
    answerable = (p.held + f.requests) if s.committed else []

    # P00 -- the novice's closing reply ends the session.
    if s.phase == Phase.close and f.novice_replied:
        return Decision(Rule.P00, [MoveStep(Move.end, {})], end=True)

    # P01 -- session start: the brief and the menu of check names.
    if f.session_start:
        items = [i.item_id for i in p.lesson.brief.released] + [i.item_id for i in stage.released_at_start]
        menu = [c.name for c in p.handler.available(s.stage_index)]
        return Decision(Rule.P01, [MoveStep(Move.brief, {"stage_id": stage.stage_id, "item_ids": items,
                                                         "menu": menu})],
                        release_ids=items, new_phase=Phase.frame)

    # P02 -- off task: a brief redirect, no escalation.
    if f.move_type == MoveType.off_task:
        return Decision(Rule.P02, [MoveStep(Move.redirect, {})])

    # P03 -- the trigger check, on a committed frame: its result, then the survival question.
    if not s.trigger_seen and any(r.reply.kind == ReplyKind.result and r.reply.check_ids[0] == trigger.check_id
                                  for r in answerable):
        moves = _reply_moves(answerable) + [
            MoveStep(Move.survival_prompt, {"survival_question": stage.rubric.survival_question})]
        return Decision(Rule.P03, moves, release=answerable, trigger_seen=True, new_phase=Phase.survival)

    # P04 -- a check before the first commit: noted, result held until the commit (Q11).
    if f.requests and s.phase == Phase.frame and not s.committed:
        return Decision(Rule.P04, [MoveStep(Move.prompt_commit, {
            "held_requests": [_reply_param(r) for r in p.held + f.requests]})], hold=f.requests)

    # P05 -- any other answerable check request.
    if answerable:
        new_phase = Phase.investigate if s.phase == Phase.frame else None
        return Decision(Rule.P05, _reply_moves(answerable), release=answerable, new_phase=new_phase)

    # P06 -- asks for the answer before committing.
    if f.move_type == MoveType.ask_answer and not s.committed:
        return Decision(Rule.P06, [MoveStep(Move.prompt_commit, {"held_requests": []})])

    # P07 -- survival answered and committed: the reveal.
    if s.phase == Phase.survival and s.survival_answered and s.survival_committed:
        return Decision(Rule.P07, [MoveStep(Move.reveal, {"stage_id": stage.stage_id,
                                                          "record_ids": list(stage.held_back_record_ids)})],
                        reveal=True, new_hint_level=HINT_REVEAL, new_phase=Phase.reflect,
                        release_ids=list(stage.held_back_record_ids))

    # P08 -- survival not yet answered and committed.
    if s.phase == Phase.survival:
        return Decision(Rule.P08, [MoveStep(Move.survival_prompt, {
            "survival_question": stage.rubric.survival_question,
            "answered": s.survival_answered, "committed": s.survival_committed})])

    # P09 -- reflection given: next stage, or close.
    if s.phase == Phase.reflect and f.reflection_given:
        if s.stage_index + 1 < len(p.lesson.stages):
            nxt = p.lesson.stages[s.stage_index + 1]
            items = [i.item_id for i in nxt.released_at_start]
            names = [c.name for c in nxt.requestable_checks]
            return Decision(Rule.P09, [MoveStep(Move.brief, {"stage_id": nxt.stage_id, "item_ids": items,
                                                             "new_checks": names})],
                            release_ids=items, next_stage=True, new_phase=Phase.frame)
        c = p.lesson.closing
        ids = [*c.outcome_ids, *c.open_question_ids, *c.reflection_ids]
        return Decision(Rule.P09, [MoveStep(Move.close, {"outcome_ids": c.outcome_ids,
                                                         "open_question_ids": c.open_question_ids,
                                                         "reflection_ids": c.reflection_ids})],
                        release_ids=ids, new_phase=Phase.close)

    # P10 -- reflect phase, no reflection yet.
    if s.phase == Phase.reflect:
        return Decision(Rule.P10, [MoveStep(Move.reflect_prompt, {"stage_id": stage.stage_id})])

    # P11 -- frame phase before the commit: frame coaching only, no hints (Q15).
    if s.phase == Phase.frame and not s.committed:
        return Decision(Rule.P11, [MoveStep(Move.prompt_frame, {"missing": _missing_for_frame(p)})])

    # P12 -- frame committed: on to the investigation.
    if s.phase == Phase.frame:
        return Decision(Rule.P12, [MoveStep(Move.probe, {"level": 0, "focus": "first_check"})],
                        new_phase=Phase.investigate)

    if s.phase == Phase.investigate:
        # P13 -- a help or answer request on a committed frame: one level up.
        if f.move_type in (MoveType.ask_help, MoveType.ask_answer) and s.committed:
            return _hint(p, Rule.P13)
        # P14 -- enough unproductive turns in a row: one level up.
        if s.unproductive_count >= s.support.probes_before_hint:
            return _hint(p, Rule.P14)
        # P15 -- long investigation without the trigger check: start the ladder.
        if s.investigate_turns >= p.cfg.turns_before_ladder and not s.trigger_seen and level == 0:
            return _hint(p, Rule.P15)

    # P16 -- a question: turn it back with a probe.
    if f.move_type == MoveType.question:
        return Decision(Rule.P16, [MoveStep(Move.deflect_probe, {"question_ids": f.question_ids})],
                        deflect_question_ids=f.question_ids or ["none"])

    # P17 -- otherwise an open probe.
    return Decision(Rule.P17, [MoveStep(Move.probe, {"level": 0, "focus": "open"})])
