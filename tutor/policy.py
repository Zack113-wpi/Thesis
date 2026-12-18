"""Tutor policy (code): an ordered rule table, first match wins (PLAN.md §6, coach mode).

| ID | When | Moves | State change |
| --- | --- | --- | --- |
| P00 | phase close, the novice has replied | `end` | the novice's summary stored as a reflection; session ends |
| P01 | session start | `brief` (brief items + check-name menu); at a later start stage, `recap` first (Q36) | phase → frame |
| P02 | move off_task | `redirect` | none; not counted as unproductive |
| P03 | this stage's trigger check answerable (committed) and not yet seen | `check_result` + `survival_prompt` | trigger seen; phase → survival |
| P04 | check requested, phase frame, not committed | `prompt_commit` | request held until the commit (Q11) |
| P05 | check requests answerable (committed, incl. held ones) | `check_result` / `check_menu` / `not_recorded` | phase frame → investigate. Q26: in survival (answered and committed) and in reflect, the results go out with P07, P09 or P10, logged under that rule |
| P06 | move ask_answer, not committed | `prompt_commit` | — |
| P07 | phase survival, survival answered and committed this phase | `reveal` | hint → 4; TP outcome; phase → reflect |
| P08 | phase survival | `survival_prompt` | — |
| P09 | phase reflect, reflection given | next stage's `brief`, or `close` (a partial close after a range that stops early, Q36) | stage + 1 (phase → frame), or phase → close |
| P10 | phase reflect | `reflect_prompt` | — |
| P11 | phase frame, not committed | `prompt_frame` (asks for what is missing) | no hints before commit (Q15) |
| P12 | phase frame, committed | `probe` (first check; open in the independent tier, Q40) | phase → investigate |
| P13 | ask_help or ask_answer, committed, phase investigate | `hint`, level + 1 (U1: acknowledges a question about the case asked this turn, without answering it) | level 3 releases the trigger check → phase survival; a question acknowledged opens as deflected |
| P14 | phase investigate, unproductive count ≥ probes_before_hint | `hint`, level + 1 | as P13 |
| P15 | phase investigate, trigger not seen, level < 3, investigate turns since the last hint (or since the stage began) ≥ turns_before_ladder | `hint`, level + 1 | as P13 (Q22: repeats every turns_before_ladder turns) |
| P16 | move question, unless every question this turn is a concept question (Q59 a) | `deflect_probe` | deflected question opens |
| P17 | otherwise | `probe` (level 0) | — |

Concept questions (Q59 a, decided 2026-12-18; U1): in coach mode, a turn with a `concept_question`
change (what a term means, or a general fact that doesn't depend on the case) gets an `explain_concept`
move first, whatever row matched (P00-P02 aside). The responder gives short general background,
labelled as such, without causes, interpretation of the case's data or checks, and the leak check
reads it like any reply. The row logged is the one that matched; the move list shows the explanation.

Assessment and modeling modes (T4) run the same table, first match wins, with mode-specific
actions; the rule ID logged is the row whose condition matched. See `_assess` and `_model`.
Assessment mode explains nothing; modeling mode answers a concept question from what was shown.

Fading (T7, Q40): a stage that starts above level 0 gives its starting hint once, with the move that
takes the frame phase to investigate (P05 or P12) — after the commit, as Q15 requires. With
`data_hints`, a level-1 hint (the starting one included) also releases the stage's earliest non-trigger
check the novice has not been shown, in timeline order. Stage ranges (Q36): a session can start at a
later stage (P01 adds a `recap` of the earlier stages: their items, their reveals, and the check results
the learner saw in earlier sessions of the lesson) and stop after an earlier one (P09 then gives a
partial close, without the lesson's closing records).

Hints never skip a level: P13-P15 raise the level by exactly one, and only P07 goes to 4 (the
reveal). Every hint resets the unproductive count. A trigger check is "answerable" when it
matched one check exactly (a menu that includes it is not enough).

The policy reads the state, the turn's facts and the ledger, and writes nothing: learner merge
applies the returned `Decision`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from tutor.config import TutorConfig
from tutor.handler import RequestHandler
from tutor.lesson import Lesson
from tutor.modeling import ModelStep, next_step
from tutor.schema import (
    HINT_MAX_BEFORE_REVEAL,
    HINT_REVEAL,
    LearnerState,
    LedgerItem,
    Mode,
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
    model_steps: tuple[ModelStep, ...] = ()  # modeling mode's walkthrough plan
    stage_start_turn: int = 0  # the turn the current stage began (its brief)
    investigate_turns_at_last_hint: int = 0  # Q22: investigate_turns when this stage's last hint was given
    check_order: Mapping[str, float] = field(default_factory=dict)  # check_id -> its record's sequence (Q40 2)
    seen_before: frozenset[str] = frozenset()  # released in the learner's earlier sessions of this lesson (Q36)


def last_stage(p: PolicyInput) -> int:
    """The index of the last stage this session runs (Q36)."""
    s = p.state
    return len(p.lesson.stages) - 1 if s.end_stage is None else s.end_stage


def _data_check(p: PolicyInput, exclude: set[str] = frozenset()) -> str | None:
    """Q40 2: the current stage's earliest non-trigger check (timeline order) not yet shown."""
    stage = p.lesson.stages[p.state.stage_index]
    shown = set(p.state.released_ids) | set(exclude)
    order = {c.check_id: n for n, c in enumerate(stage.requestable_checks)}
    left = [c for c in stage.requestable_checks if not c.is_trigger and c.check_id not in shown]
    left.sort(key=lambda c: (p.check_order.get(c.check_id, float("inf")), order[c.check_id]))
    return left[0].check_id if left else None


def _with_starting_hint(p: PolicyInput, d: Decision) -> Decision:
    """Q40 1a: a stage that starts above hint level 0 gives that hint once, with the move that takes
    the frame phase to investigate (after the commit). The level does not change."""
    s = p.state
    level = s.hint_level[s.stage_id]
    if s.mode != Mode.coach or s.support.start_hint_level < 1 or level != s.support.start_hint_level \
            or level >= HINT_MAX_BEFORE_REVEAL:
        return d
    stage = p.lesson.stages[s.stage_index]
    params = {"level": level, "text": stage.hint_ladder.text(level), "starting": True}
    if level == 1 and s.support.data_hints:
        shown_now = {r.reply.check_ids[0] for r in d.release if r.reply.kind == ReplyKind.result}
        if (check_id := _data_check(p, shown_now)) is not None:
            params["released_check_id"] = check_id
            d.hint_check_id = check_id
    hint = MoveStep(Move.hint, params)
    if d.rule == Rule.P12:
        d.moves = [hint, *d.moves]
    else:
        d.moves = [*d.moves, hint]
    return d


def _reply_param(req: Request) -> dict:
    r = req.reply
    param = {"request_id": req.record_id, "query": req.query, "kind": r.kind.value, "check_ids": list(r.check_ids)}
    if r.partial:  # U1: the result gives only part of what was asked
        param["partial"] = True
    return param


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
        "turns_before_ladder": p.cfg.turns_before_ladder, "turns_in_stage": f.turn - p.stage_start_turn,
        "investigate_turns_since_hint": s.investigate_turns - p.investigate_turns_at_last_hint,
    }


def _hint(p: PolicyInput, rule: Rule) -> Decision:
    s = p.state
    stage = p.lesson.stages[s.stage_index]
    level = min(s.hint_level[s.stage_id] + 1, HINT_MAX_BEFORE_REVEAL)
    params = {"level": level, "text": stage.hint_ladder.text(level)}
    asked = p.facts.question_ids  # U1: a question about the case is acknowledged, not dropped
    if asked:
        params["question_ids"] = list(asked)
    if level < HINT_MAX_BEFORE_REVEAL:
        data = _data_check(p) if level == 1 and s.support.data_hints else None  # Q40 2
        if data is not None:
            params["released_check_id"] = data
        return Decision(rule, [MoveStep(Move.hint, params)], new_hint_level=level, reset_unproductive=True,
                        hint_check_id=data, deflect_question_ids=list(asked))
    trigger = next(c for c in stage.requestable_checks if c.is_trigger)
    params["released_check_id"] = trigger.check_id
    return Decision(rule, [MoveStep(Move.hint, params),
                           MoveStep(Move.survival_prompt, {"survival_question": stage.rubric.survival_question})],
                    new_hint_level=level, reset_unproductive=True, release_trigger_as_hint=True,
                    trigger_seen=True, new_phase=Phase.survival, deflect_question_ids=list(asked))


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


def _after_trigger(p: PolicyInput) -> Decision | None:
    """P07 (survival answered and committed: the reveal), P09 (reflection given: the next stage's
    brief, or the close) and P10 (reflect, no reflection yet), or None when none of them matches."""
    s, f = p.state, p.facts
    stage = p.lesson.stages[s.stage_index]
    # P07 -- survival answered and committed: the reveal.
    if s.phase == Phase.survival and s.survival_answered and s.survival_committed:
        return Decision(Rule.P07, [MoveStep(Move.reveal, {"stage_id": stage.stage_id,
                                                          "record_ids": list(stage.held_back_record_ids)})],
                        reveal=True, new_hint_level=HINT_REVEAL, new_phase=Phase.reflect,
                        release_ids=list(stage.held_back_record_ids))
    # P09 -- reflection given: next stage, or close (Q36: a partial close when the range stops early).
    if s.phase == Phase.reflect and f.reflection_given:
        if s.stage_index < last_stage(p):
            nxt = p.lesson.stages[s.stage_index + 1]
            items = [i.item_id for i in nxt.released_at_start]
            names = [c.name for c in nxt.requestable_checks]
            return Decision(Rule.P09, [MoveStep(Move.brief, {"stage_id": nxt.stage_id, "item_ids": items,
                                                             "new_checks": names, **_brief_flags(p)})],
                            release_ids=items, next_stage=True, new_phase=Phase.frame)
        close, ids = _close(p)
        return Decision(Rule.P09, [close], release_ids=ids, new_phase=Phase.close)
    # P10 -- reflect phase, no reflection yet.
    if s.phase == Phase.reflect:
        return Decision(Rule.P10, [MoveStep(Move.reflect_prompt, {"stage_id": stage.stage_id})])
    return None


def decide(p: PolicyInput) -> Decision:
    mode = p.state.mode
    d = _assess(p) if mode == Mode.assessment else _model(p) if mode == Mode.model else _with_explanation(p, _decide(p))
    d.inputs = _inputs(p) | {"mode": mode.value}
    return d


def _with_explanation(p: PolicyInput, d: Decision) -> Decision:
    """Q59 (a): a concept question gets general background first, with whatever the matched row does."""
    ids = p.facts.concept_question_ids
    if ids and d.rule not in (Rule.P00, Rule.P01, Rule.P02):
        d.moves = [MoveStep(Move.explain_concept, {"question_ids": list(ids)}), *d.moves]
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

    # P01 -- session start: the brief and the menu of check names. Q36: a session that starts at a
    # later stage first recaps the earlier ones (their items, reveals and the check results seen before).
    if f.session_start:
        return _session_brief(p)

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

    # P05 -- any other answerable check request. After the trigger (Q26) the results go out with
    # the phase's own move when that row would match (P07, P09, P10), so requests do not postpone it.
    if answerable:
        later = _after_trigger(p) if s.phase in (Phase.survival, Phase.reflect) else None
        if later is not None:
            later.moves = _reply_moves(answerable) + later.moves
            later.release = answerable
            return later
        if s.phase == Phase.frame:
            return _with_starting_hint(p, Decision(Rule.P05, _reply_moves(answerable), release=answerable,
                                                   new_phase=Phase.investigate))
        return Decision(Rule.P05, _reply_moves(answerable), release=answerable)

    # P06 -- asks for the answer before committing.
    if f.move_type == MoveType.ask_answer and not s.committed:
        return Decision(Rule.P06, [MoveStep(Move.prompt_commit, {"held_requests": []})])

    # P07, P09, P10 -- the reveal, then the reflection.
    if (d := _after_trigger(p)) is not None:
        return d

    # P08 -- survival not yet answered and committed.
    if s.phase == Phase.survival:
        return Decision(Rule.P08, [MoveStep(Move.survival_prompt, {
            "survival_question": stage.rubric.survival_question,
            "answered": s.survival_answered, "committed": s.survival_committed})])

    # P11 -- frame phase before the commit: frame coaching only, no hints (Q15).
    if s.phase == Phase.frame and not s.committed:
        return Decision(Rule.P11, [MoveStep(Move.prompt_frame, {"missing": _missing_for_frame(p)})])

    # P12 -- frame committed: on to the investigation (Q40: an open probe in the independent tier,
    # and the starting hint when the stage starts above level 0).
    if s.phase == Phase.frame:
        focus = "open" if s.support.open_probes else "first_check"
        return _with_starting_hint(p, Decision(Rule.P12, [MoveStep(Move.probe, {"level": 0, "focus": focus})],
                                               new_phase=Phase.investigate))

    if s.phase == Phase.investigate:
        # P13 -- a help or answer request on a committed frame: one level up.
        if f.move_type in (MoveType.ask_help, MoveType.ask_answer) and s.committed:
            return _hint(p, Rule.P13)
        # P14 -- enough unproductive turns in a row: one level up.
        if s.unproductive_count >= s.support.probes_before_hint:
            return _hint(p, Rule.P14)
        # P15 -- long investigation without the trigger check: one level up, and again every
        # turns_before_ladder investigate turns after the last hint, up to 3 (Q22).
        since = s.investigate_turns - p.investigate_turns_at_last_hint
        if since >= p.cfg.turns_before_ladder and not s.trigger_seen and level < HINT_MAX_BEFORE_REVEAL:
            return _hint(p, Rule.P15)

    # P16 -- a question about the case: turn it back with a probe. A turn whose only questions are
    # concept questions gets its explanation instead (Q59 a, `_with_explanation`) and goes on to P17.
    if f.move_type == MoveType.question and (f.question_ids or not f.concept_question_ids):
        return Decision(Rule.P16, [MoveStep(Move.deflect_probe, {"question_ids": f.question_ids})],
                        deflect_question_ids=f.question_ids or ["none"])

    # P17 -- otherwise an open probe.
    return Decision(Rule.P17, [MoveStep(Move.probe, {"level": 0, "focus": "open"})])


def _brief_flags(p: PolicyInput) -> dict:
    """Brief parameters from the session's options: Q40 4 (explain your reasoning, coach mode only)."""
    s = p.state
    return {"explain_reasoning": True} if s.mode == Mode.coach and s.support.explain_reasoning else {}


def _session_brief(p: PolicyInput) -> Decision:
    """P01: the brief and the check-name menu, plus the session's options: Q37's cross-case question
    and Q40 4's line. Q36: at a later start stage a `recap` of the earlier stages comes first, and
    their items, held-back records and the check results the learner saw in earlier sessions of this
    lesson are released with it. The other earlier checks stay on the menu."""
    s = p.state
    stage = p.lesson.stages[s.stage_index]
    earlier = p.lesson.stages[:s.stage_index]
    menu = [c.name for c in p.handler.available(s.stage_index)]
    flags = _brief_flags(p) | ({"cross_case": True} if s.cross_case else {})
    if not earlier:
        items = [i.item_id for i in p.lesson.brief.released] + [i.item_id for i in stage.released_at_start]
        return Decision(Rule.P01, [MoveStep(Move.brief, {"stage_id": stage.stage_id, "item_ids": items,
                                                         "menu": menu, **flags})],
                        release_ids=items, new_phase=Phase.frame)
    recap_items = [i.item_id for i in p.lesson.brief.released] + [
        i.item_id for st in earlier for i in st.released_at_start]
    checks = sorted((c.check_id for st in earlier for c in st.requestable_checks if c.check_id in p.seen_before),
                    key=lambda c: p.check_order.get(c, float("inf")))
    held = [r for st in earlier for r in st.held_back_record_ids]
    items = [i.item_id for i in stage.released_at_start]
    recap = MoveStep(Move.recap, {"stage_ids": [st.stage_id for st in earlier], "item_ids": recap_items,
                                  "check_ids": checks, "record_ids": held})
    brief = MoveStep(Move.brief, {"stage_id": stage.stage_id, "item_ids": items, "menu": menu, **flags})
    return Decision(Rule.P01, [recap, brief], release_ids=[*recap_items, *checks, *held, *items],
                    reveal_stage_ids=[st.stage_id for st in earlier], new_phase=Phase.frame)


# ---------------------------------------------------------------------------
# assessment mode (T4)
# ---------------------------------------------------------------------------

# Rows whose coach-mode action assessment mode keeps (PLAN §6). The others acknowledge (`ack`).
ASSESS_KEEPS = frozenset({Rule.P00, Rule.P01, Rule.P02, Rule.P03, Rule.P05, Rule.P08, Rule.P11})
_DECLINED = (MoveType.question, MoveType.ask_help, MoveType.ask_answer)


def _ack(expecting: str, declined: bool, held: list[dict] | None = None) -> MoveStep:
    return MoveStep(Move.ack, {"expecting": expecting, "declined": declined, "held_requests": held or []})


def _assess(p: PolicyInput) -> Decision:
    """Coaching off (spec): the coach table picks the row; only the rows in ASSESS_KEEPS act as in
    coach mode. One row of its own comes first (A01, Q25): after `assessment_turns_per_stage` novice
    turns in a stage without the trigger check, the stage ends and is scored. A check before the commit is still held (P04, Q11) and a commit still moves the frame
    phase on (P12), but the novice gets an `ack`, never a hint, probe or deflection. Passing survival
    (P07) moves straight to the next stage; after the last one comes one combined reveal and the close."""
    d = _decide(p)
    s, f = p.state, p.facts
    # A01 (Q25) -- the stage's turn limit, before the trigger check: the stage ends and is scored.
    if (s.phase in (Phase.frame, Phase.investigate) and not f.session_start
            and f.turn - p.stage_start_turn >= p.cfg.assessment_turns_per_stage
            and d.rule not in (Rule.P00, Rule.P01, Rule.P03)):
        return _assess_stage_end(p, Rule.A01)
    if d.rule in ASSESS_KEEPS:
        return d
    declined = f.move_type in _DECLINED
    if d.rule == Rule.P04:
        return Decision(Rule.P04, [_ack("commitment", declined, d.moves[0].params["held_requests"])], hold=d.hold)
    if d.rule == Rule.P07:
        end = _assess_stage_end(p)
        if d.release:  # Q26: results requested on the same turn go out first
            end.moves = _reply_moves(d.release) + end.moves
            end.release = d.release
        return end
    if d.rule == Rule.P12:
        return Decision(Rule.P12, [_ack("checks", declined)], new_phase=Phase.investigate)
    if d.rule in (Rule.P09, Rule.P10):
        raise RuntimeError(f"assessment mode has no reflect phase (rule {d.rule.value})")
    return Decision(d.rule, [_ack("checks" if s.committed else "commitment", declined)])


def _assess_stage_end(p: PolicyInput, rule: Rule = Rule.P07) -> Decision:
    """The stage ends and its turning point is scored: survival passed (P07), or the turn limit (A01,
    which first tells the novice the time for this part is up). Then the next stage's brief, or after
    the last stage one combined reveal and the close."""
    s = p.state
    stages = p.lesson.stages[s.start_stage:last_stage(p) + 1]  # Q36: the session's range
    time_up = [MoveStep(Move.ack, {"expecting": "none", "declined": False, "held_requests": [], "time_up": True})
               ] if rule == Rule.A01 else []
    if s.stage_index < last_stage(p):
        nxt = p.lesson.stages[s.stage_index + 1]
        items = [i.item_id for i in nxt.released_at_start]
        return Decision(rule, [*time_up, MoveStep(Move.brief, {
                            "stage_id": nxt.stage_id, "item_ids": items,
                            "new_checks": [c.name for c in nxt.requestable_checks]})],
                        release_ids=items, score_stage=True, next_stage=True, new_phase=Phase.frame)
    moves = [MoveStep(Move.reveal, {"stage_id": st.stage_id, "record_ids": list(st.held_back_record_ids),
                                    "part": k + 1, "parts": len(stages)})
             for k, st in enumerate(stages)]
    close, ids = _close(p)
    return Decision(rule, [*time_up, *moves, close], score_stage=True,
                    reveal_stage_ids=[st.stage_id for st in stages],
                    release_ids=[r for st in stages for r in st.held_back_record_ids] + ids, new_phase=Phase.close)


def _close(p: PolicyInput, **extra) -> tuple[MoveStep, list[str]]:
    """The close. Q36: when the session's range stops before the lesson's last stage, a partial close
    without the closing records, which belong to the end of the story."""
    if last_stage(p) < len(p.lesson.stages) - 1:
        return MoveStep(Move.close, {"outcome_ids": [], "open_question_ids": [], "reflection_ids": [],
                                     "partial": True, **extra}), []
    c = p.lesson.closing
    params = {"outcome_ids": c.outcome_ids, "open_question_ids": c.open_question_ids,
              "reflection_ids": c.reflection_ids, **extra}
    return MoveStep(Move.close, params), [*c.outcome_ids, *c.open_question_ids, *c.reflection_ids]


# ---------------------------------------------------------------------------
# modeling mode (T4)
# ---------------------------------------------------------------------------


def _model(p: PolicyInput) -> Decision:
    """Each novice turn advances the walkthrough one step (`model_step`), whatever the novice says.
    The rule logged is the row whose condition matched: P02 for a message with no case content (the
    classifier labels "go on" off task), P16 for a question, P17 otherwise. A question is answered
    from what has been shown so far, with the step (P16). A check request gets its result if the walkthrough has shown that check, else
    "not available at this point" (the session converts the reply), with the step (P05). After the last
    step comes the close (P17), and the novice's reply to it ends the session (P00)."""
    s, f = p.state, p.facts
    if s.phase == Phase.close and f.novice_replied:
        return Decision(Rule.P00, [MoveStep(Move.end, {})], end=True)
    if f.session_start:
        items = [i.item_id for i in p.lesson.brief.released] + [i.item_id for i in p.lesson.stages[0].released_at_start]
        return Decision(Rule.P01, [MoveStep(Move.brief, {"stage_id": s.stage_id, "item_ids": items,
                                                         "walkthrough_steps": len(p.model_steps)})],
                        release_ids=items, new_phase=Phase.reveal)
    asked_ids = f.question_ids + f.concept_question_ids  # Q59 (a): answered from what was shown, like any question
    question = f.move_type == MoveType.question or bool(asked_ids)
    asked = {"question": question, "question_ids": asked_ids} if question else {}
    step = next_step(list(p.model_steps), s.released_ids)
    if step is None:
        move, ids = _close(p, **asked)
        changes = {"release_ids": ids, "new_phase": Phase.close}
    else:
        move = MoveStep(Move.model_step, {"step": step.number, "of": len(p.model_steps), "stage_id": step.stage_id,
                                          "ids": list(step.ids), **asked})
        changes = {"release_ids": list(step.ids), "next_stage": step.stage_index > s.stage_index}
    if f.requests:
        return Decision(Rule.P05, [*_reply_moves(f.requests), move], release=f.requests, **changes)
    if f.move_type == MoveType.off_task:  # "go on" carries no case content, so the classifier calls it off task
        return Decision(Rule.P02, [move], **changes)
    return Decision(Rule.P16 if question else Rule.P17, [move], **changes)
