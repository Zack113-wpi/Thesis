"""Learner-state merge (code): the only writer of novice records and learner state.

Two steps per turn:
- `apply_changes` writes the classifier's changes as novice records (PLAN.md §6, "Learner-state
  merge"), links revisions, flags contradictions, feeds the ledger and returns `TurnFacts`.
- `apply_decision` writes what the policy decided: released results and items, phase and hint
  level, the turning-point outcome at a reveal, the next stage, the end of the session.

| change_type | Record written | Relations / status |
| --- | --- | --- |
| new_hypothesis | hypothesis | — |
| revise_hypothesis | hypothesis | `revises` target; target → revised |
| drop_hypothesis | (none) | target → dropped |
| check_request | check_request | `tests` target, if given |
| (code) released reply | check_result | `answers` the request; `tests` matching open predictions |
| prediction | prediction | `tests` target, if given |
| evidence_cited | evidence_cited | `supports` or `contradicts` target, by its stance (Q9) |
| commitment | commitment | `supports` target, if given |
| question / reflection | question / reflection | — |
| concept_question (Q59 a) | question | — |

Targets must be hypotheses of this session; a relation to anything else is rejected and logged
(the record itself is kept). Released IDs the novice has not been shown are dropped and logged.
A contradiction is flagged when a new record supports or tests a hypothesis the novice already
dropped or revised.

Every change to the learner state is logged to `learner_state_log` with the turn and its cause
(`start`, `merge` or the policy rule ID), so the snapshot can be rebuilt from the log.
"""

from __future__ import annotations

import json
from typing import Any

from capture.retrieval import NONE
from tutor.handler import HandlerReply
from tutor.ledger import Ledger
from tutor.lesson import Lesson
from tutor.schema import (
    AccountsForTrigger,
    ChangeType,
    ClassifierOutput,
    FrameMatch,
    LearnerState,
    LedgerKind,
    Mode,
    MoveType,
    NoviceRecord,
    NoviceRecordType,
    NoviceRelationType,
    NoviceStatus,
    Phase,
    ReplyKind,
    Stance,
    Support,
    SurvivalResponse,
    TPComparison,
    TPOutcome,
)
from tutor.store import TutorStore
from tutor.turn import Decision, Request, TurnFacts

NOT_RECORDED_TEXT = "Not recorded in this case."
CLOSE = "close"  # early_requests.available_in_stage for a closing outcome (Q43)

_RECORD_TYPE = {
    ChangeType.new_hypothesis: NoviceRecordType.hypothesis,
    ChangeType.revise_hypothesis: NoviceRecordType.hypothesis,
    ChangeType.check_request: NoviceRecordType.check_request,
    ChangeType.prediction: NoviceRecordType.prediction,
    ChangeType.evidence_cited: NoviceRecordType.evidence_cited,
    ChangeType.commitment: NoviceRecordType.commitment,
    ChangeType.question: NoviceRecordType.question,
    ChangeType.concept_question: NoviceRecordType.question,
    ChangeType.reflection: NoviceRecordType.reflection,
}

# U1: changes after which the session summary is out of date (the summarizer runs this turn).
_FRAME_CHANGES = {ChangeType.new_hypothesis, ChangeType.revise_hypothesis, ChangeType.drop_hypothesis}

# Changes that make an investigate turn productive (spec: a new hypothesis, a revision or a check
# request; a drop counts as a revision of the frame). Citing a released item not cited before also does.
_PRODUCTIVE = {ChangeType.new_hypothesis, ChangeType.revise_hypothesis, ChangeType.drop_hypothesis,
               ChangeType.check_request}

_PRE_REVEAL = {Phase.frame, Phase.investigate, Phase.survival}


def counts_as_reframe(phase: Phase, tp: TPComparison) -> bool:
    """Q8: a turn before the reveal whose frame matches frame_after or an acceptable alternative and
    accounts for the trigger. Only the first such turn of a stage is recorded (see apply_changes)."""
    return (phase in _PRE_REVEAL and tp.frame_match in (FrameMatch.frame_after, FrameMatch.alternative)
            and tp.accounts_for_trigger == AccountsForTrigger.yes)


def tp_outcome(reframe_turn: int | None, reframe_hint_level: int | None) -> TPOutcome:
    """Spec: reached_unprompted (reframed before the reveal and below hint level 3),
    reached_with_help (reframed before the reveal at hint level 3 or higher), missed (no reframe).
    A reframe is a turn before the reveal with frame_match frame_after or alternative and
    accounts_for_trigger yes (Q8); the level is the one in force on the first such turn."""
    if reframe_turn is None:
        return TPOutcome.missed
    return TPOutcome.reached_unprompted if reframe_hint_level < 3 else TPOutcome.reached_with_help


class SessionEnded(RuntimeError):
    pass


class LearnerMerge:
    def __init__(self, store: TutorStore, lesson: Lesson, state: LearnerState):
        self.store = store
        self.lesson = lesson
        self.state = state
        self.ledger = Ledger(store, state.session_id)
        self._check_ids = {c.check_id for st in lesson.stages for c in st.requestable_checks}

    # -- session start -------------------------------------------------------------

    @classmethod
    def start(cls, store: TutorStore, lesson: Lesson, learner_id: str, mode: Mode, support: Support,
              start_stage: int = 0, end_stage: int | None = None, cross_case: bool = False) -> LearnerMerge:
        """`start_stage`/`end_stage` (Q36) and `cross_case` (Q37) are the sequencer's session options."""
        last = len(lesson.stages) - 1
        if not 0 <= start_stage <= last or (end_stage is not None and not start_stage <= end_stage <= last):
            raise ValueError(f"stage range {start_stage}..{end_stage} is outside the lesson's stages 0..{last}")
        if end_stage == last:
            end_stage = None
        session_id = store.add_session(learner_id, lesson.lesson_id, lesson.version, lesson.case_id, mode.value,
                                       lesson_reviewed=lesson.reviewed)
        first = lesson.stages[start_stage]
        state = LearnerState(
            session_id=session_id, learner_id=learner_id, lesson_id=lesson.lesson_id, mode=mode, turn=0,
            stage_index=start_stage, stage_id=first.stage_id, phase=Phase.brief, committed=False,
            hint_level={s.stage_id: support.start_hint_level for s in lesson.stages},
            unproductive_count=0, investigate_turns=0, trigger_seen=False, survival_answered=False,
            survival_committed=False, released_ids=[], cited_ids=[], check_requests=[],
            stage_checks={s.stage_id: [] for s in lesson.stages}, held_request_ids=[], reframe_turn={},
            reframe_hint_level={}, tp_outcomes={}, revealed_stages=[], support=support, ended=False,
            start_stage=start_stage, end_stage=end_stage, cross_case=cross_case)
        for field, value in state.model_dump(mode="json").items():
            store.log_state_change(session_id, 0, field, None, value, "start")
        store.save_state(state)
        return cls(store, lesson, state)

    # -- state writes (every one logged) -------------------------------------------------

    def _set(self, field: str, value: Any, cause: str) -> None:
        old = self.state.model_dump(mode="json")[field]
        updated = LearnerState.model_validate({**self.state.model_dump(), field: value})
        new = updated.model_dump(mode="json")[field]
        if old != new:
            turn = new if field == "turn" else self.state.turn  # a new turn is logged under its own number
            self.store.log_state_change(self.state.session_id, turn, field, old, new, cause)
            self.state = updated

    def _append(self, field: str, values: list[str], cause: str) -> None:
        current = getattr(self.state, field)
        self._set(field, current + [v for v in values if v not in current], cause)

    def _set_key(self, field: str, key: str, value: Any, cause: str) -> None:
        self._set(field, {**getattr(self.state, field), key: value}, cause)

    def save(self) -> None:
        self.store.save_state(self.state)

    @property
    def stage(self):
        return self.lesson.stages[self.state.stage_index]

    def _log(self, decision: str, record_id: str, details: str) -> None:
        self.store.log_merge(self.state.session_id, self.state.turn, decision, record_id, details)

    # -- step 1: the classifier's changes ----------------------------------------------------

    def apply_changes(self, output: ClassifierOutput, message: str, replies: list[HandlerReply | None],
                      source: str = "scripted") -> tuple[TurnFacts, int]:
        """Write this turn's changes. `replies[i]` is the handler's reply for change i (check requests only).
        Returns the facts the policy needs and the novice message's ID."""
        if self.state.ended:
            raise SessionEnded(f"session {self.state.session_id} has ended")
        s0 = self.state
        turn = s0.turn + 1
        self._set("turn", turn, "merge")
        msg_id = self.store.add_turn(s0.session_id, turn, "novice", message)
        self.store.add_classifier_output(s0.session_id, turn, output.model_dump_json(), source)
        facts = TurnFacts(turn=turn, novice_replied=True, move_type=output.move_type)
        phase = s0.phase
        newly_cited: list[str] = []
        productive = False

        for i, ch in enumerate(output.changes):
            released = self._released_ids(ch.released_item_ids)
            newly_cited += [r for r in released if r not in s0.cited_ids and r not in newly_cited]
            productive |= ch.change_type in _PRODUCTIVE
            if ch.change_type in _FRAME_CHANGES:
                facts.frame_changed = True
            if ch.change_type == ChangeType.drop_hypothesis:
                self._drop(ch.target_record_id, turn)
                continue
            rec = self._write(_RECORD_TYPE[ch.change_type], ch.content, ch.confidence.value, msg_id, released)
            facts.new_record_ids.append(rec.record_id)
            target = self._target(ch.target_record_id, rec.record_id) if ch.target_record_id != NONE else None
            if ch.change_type == ChangeType.new_hypothesis:
                self.ledger.hypothesis_stated(rec, turn)
            elif ch.change_type == ChangeType.revise_hypothesis:
                if target:
                    self._relate(rec, NoviceRelationType.revises, target)
                    if target.status == NoviceStatus.active:
                        self.store.add_status_event(target.record_id, NoviceStatus.revised,
                                                    f"revised by {rec.record_id}", turn)
                    else:
                        self._log("status_unchanged", target.record_id, f"already {target.status.value}")
                self.ledger.hypothesis_stated(rec, turn, revised_target=target.record_id if target else None)
            elif ch.change_type == ChangeType.check_request:
                if target:
                    self._relate(rec, NoviceRelationType.tests, target)
                    self.ledger.hypothesis_tested(target.record_id, rec.record_id, turn)
                reply = replies[i]
                if reply is None:
                    raise ValueError(f"change {i} is a check request but has no handler reply")
                req = Request(rec.record_id, ch.check_query, reply, turn, target.record_id if target else NONE)
                self._log_reply(req)
                self.ledger.check_requested(rec, list(reply.check_ids), turn)
                facts.requests.append(req)
            elif ch.change_type == ChangeType.prediction:
                if target:
                    self._relate(rec, NoviceRelationType.tests, target)
                self.ledger.prediction_made(rec, target.record_id if target else None, turn)
            elif ch.change_type == ChangeType.evidence_cited:
                if target:
                    rel = NoviceRelationType.supports if ch.stance == Stance.supports else NoviceRelationType.contradicts
                    self._relate(rec, rel, target)
                    self.ledger.hypothesis_tested(target.record_id, rec.record_id, turn)
            elif ch.change_type == ChangeType.commitment:
                if target:
                    self._relate(rec, NoviceRelationType.supports, target)
                if phase == Phase.frame:
                    facts.committed_now = True
                elif phase == Phase.survival:
                    self._set("survival_committed", True, "merge")
            elif ch.change_type == ChangeType.question:
                facts.question_ids.append(rec.record_id)
            elif ch.change_type == ChangeType.concept_question:
                facts.concept_question_ids.append(rec.record_id)
            elif ch.change_type == ChangeType.reflection:
                facts.reflection_ids.append(rec.record_id)

        if output.move_type == MoveType.question and not facts.question_ids and not facts.concept_question_ids:
            self._log("question_without_record", NONE, "move_type question but no question change")
        self._append("cited_ids", newly_cited, "merge")
        if facts.committed_now:
            self._set("committed", True, "merge")

        if phase == Phase.survival and output.tp_comparison.survival_response != SurvivalResponse.not_applicable:
            self._set("survival_answered", True, "merge")

        if phase == Phase.investigate and output.move_type != MoveType.off_task:
            self._set("investigate_turns", s0.investigate_turns + 1, "merge")
            facts.productive = productive or bool(newly_cited)
            facts.counted_as_unproductive = not facts.productive
            self._set("unproductive_count", 0 if facts.productive else s0.unproductive_count + 1, "merge")

        facts.reflection_given = phase == Phase.reflect and (
            output.move_type == MoveType.reflect or bool(facts.reflection_ids))

        tp = output.tp_comparison
        if s0.stage_id not in s0.reframe_turn and counts_as_reframe(phase, tp):
            facts.reframed_now = True
            self._set_key("reframe_turn", s0.stage_id, turn, "merge")
            self._set_key("reframe_hint_level", s0.stage_id, s0.hint_level[s0.stage_id], "merge")
        return facts, msg_id

    def _released_ids(self, ids: list[str]) -> list[str]:
        ok = []
        for item_id in ids:
            if item_id in self.state.released_ids:
                ok.append(item_id)
            else:
                self._log("released_id_rejected", NONE, f"{item_id} has not been released to the novice")
        return ok

    def _write(self, record_type: NoviceRecordType, content: str, confidence: str, msg_id: int,
               released: list[str]) -> NoviceRecord:
        s = self.state
        record_id = self.store.add_record(
            session_id=s.session_id, learner_id=s.learner_id, lesson_id=s.lesson_id, turn=s.turn,
            stage_id=s.stage_id, record_type=record_type, content=content,
            confidence=confidence, raw_message_id=msg_id, released_item_ids=released)
        return self.store.record(record_id)

    def _target(self, target_id: str, source_id: str) -> NoviceRecord | None:
        rec = self.store.record(target_id)
        if rec is None or rec.session_id != self.state.session_id:
            self._log("relation_rejected", source_id, f"{target_id} is not a record of this session")
            return None
        if rec.record_type != NoviceRecordType.hypothesis:
            self._log("relation_rejected", source_id, f"{target_id} is a {rec.record_type.value}, not a hypothesis")
            return None
        return rec

    def _relate(self, rec: NoviceRecord, rel: NoviceRelationType, target: NoviceRecord) -> None:
        self.store.add_relation(rec.record_id, rel, target.record_id, self.state.turn)
        if rel in (NoviceRelationType.supports, NoviceRelationType.tests) and target.status != NoviceStatus.active:
            self.ledger.contradiction(rec, target.record_id, target.status.value, self.state.turn)
            self._log("contradiction", rec.record_id,
                      f"{rel.value} {target.record_id}, which is {target.status.value}")

    def _drop(self, target_id: str, turn: int) -> None:
        target = self._target(target_id, NONE)
        if target is None:
            return
        if target.status != NoviceStatus.active:
            self._log("status_unchanged", target.record_id, f"drop of a hypothesis already {target.status.value}")
            return
        self.store.add_status_event(target.record_id, NoviceStatus.dropped, f"dropped at turn {turn}", turn)
        self.ledger.hypothesis_dropped(target.record_id, turn)

    def _log_reply(self, req: Request) -> None:
        s, r = self.state, req.reply
        self.store.add_handler_reply(s.session_id, s.turn, s.stage_id, req.record_id, req.query, r.kind.value,
                                     list(r.check_ids), list(r.scores), r.matched_by)
        if r.kind == ReplyKind.not_recorded:
            self.store.add_unmatched(s.session_id, s.lesson_id, self.lesson.case_id, s.turn, s.stage_id,
                                     req.record_id, req.query, r.best_check_id, r.best_score)
        elif r.kind == ReplyKind.not_available:  # a later stage's check (Q12) or a closing outcome (Q43)
            stage = next((st.stage_id for st in self.lesson.stages
                          if any(c.check_id == r.check_ids[0] for c in st.requestable_checks)), CLOSE)
            self.store.add_early_request(s.session_id, s.turn, s.stage_id, req.record_id, req.query,
                                         r.check_ids[0], stage)

    # -- step 2: the policy's decision -------------------------------------------------------

    def apply_decision(self, decision: Decision, facts: TurnFacts, msg_id: int | None, message: str = "") -> None:
        cause = decision.rule.value
        s = self.state
        stage = self.stage

        if decision.hold:
            self._append("held_request_ids", [r.record_id for r in decision.hold], cause)
        for req in decision.release:
            self._release_reply(req, msg_id, cause)
        if decision.release:
            released = {r.record_id for r in decision.release}
            self._set("held_request_ids", [h for h in self.state.held_request_ids if h not in released], cause)
        if decision.release_trigger_as_hint:
            trigger = next(c for c in stage.requestable_checks if c.is_trigger)
            self._release_result(trigger.check_id, None, msg_id, cause)
        if decision.hint_check_id is not None:  # T7 (Q40 2): a level-1 data hint
            self._release_result(decision.hint_check_id, None, msg_id, cause)
        if decision.trigger_seen:
            self._set("trigger_seen", True, cause)
        if decision.reset_unproductive:
            self._set("unproductive_count", 0, cause)
        for qid in decision.deflect_question_ids:
            rec = self.store.record(qid) if qid != NONE else None
            self.ledger.question_deflected(qid, rec.content if rec else message or "(question)", s.stage_id, s.turn)

        if decision.reveal:
            self._score(cause)
            self._mark_revealed([s.stage_id], cause)
        elif decision.score_stage:
            self._score(cause)
        if decision.reveal_stage_ids:
            self._mark_revealed(decision.reveal_stage_ids, cause)
        if decision.new_hint_level is not None:
            self._set_key("hint_level", s.stage_id, decision.new_hint_level, cause)
        if decision.release_ids:
            self._append("released_ids", decision.release_ids, cause)
            # a check result shown by a modeling step, or a closing outcome shown by the close (Q43),
            # closes the novice's pending requests for it
            outcomes = set(self.lesson.closing.outcome_ids)
            for item_id in (i for i in decision.release_ids if i in self._check_ids or i in outcomes):
                self.ledger.result_released(item_id, s.turn)
        if decision.next_stage:
            self._next_stage(cause)
        if decision.new_phase is not None:
            if decision.new_phase == Phase.survival and self.state.phase != Phase.survival:
                self._set("survival_answered", False, cause)
                self._set("survival_committed", False, cause)
            self._set("phase", decision.new_phase, cause)
        if decision.end:
            if not facts.reflection_ids and msg_id is not None:
                rec = self._write(NoviceRecordType.reflection, message or "(no summary given)", "unstated", msg_id, [])
                self._log("closing_summary", rec.record_id, "the novice's closing summary, stored as a reflection")
            self._set("ended", True, cause)

    def _release_reply(self, req: Request, msg_id: int | None, cause: str) -> None:
        kind = req.reply.kind
        self.ledger.reply_released(req.record_id, kind.value, self.state.turn)
        if kind == ReplyKind.result:
            self._release_result(req.reply.check_ids[0], req, msg_id, cause)
        elif kind == ReplyKind.not_recorded:
            rec = self._write(NoviceRecordType.check_result, NOT_RECORDED_TEXT, "unstated", msg_id, [])
            self.store.add_relation(rec.record_id, NoviceRelationType.answers, req.record_id, self.state.turn)

    def _release_result(self, check_id: str, req: Request | None, msg_id: int | None, cause: str) -> None:
        """Write the check_result record, link it to the request and matching open predictions,
        and add the check to what the novice has been shown."""
        s = self.state
        check = next(c for st in self.lesson.stages for c in st.requestable_checks if c.check_id == check_id)
        rec = self._write(NoviceRecordType.check_result, check.result_text, check.confidence.value,
                          msg_id if msg_id is not None else self._last_message_id(), [check_id])
        predictions: list[str] = []
        if req is not None:
            self.store.add_relation(rec.record_id, NoviceRelationType.answers, req.record_id, s.turn)
            for item in self.ledger.open_items():
                if item.kind != LedgerKind.prediction:
                    continue
                pred = self.store.record(item.record_id)
                same_turn = pred.turn == req.turn
                same_target = req.target_id != NONE and req.target_id in item.related_ids
                if same_turn or same_target:
                    self.store.add_relation(rec.record_id, NoviceRelationType.tests, pred.record_id, s.turn)
                    predictions.append(pred.record_id)
            self.ledger.predictions_answered(predictions, rec.record_id, s.turn)
        self.ledger.result_released(check_id, s.turn)
        self._append("released_ids", [check_id], cause)
        self._set("check_requests", self.state.check_requests + [check_id], cause)
        self._set_key("stage_checks", s.stage_id, self.state.stage_checks[s.stage_id] + [check_id], cause)

    def _last_message_id(self) -> int:
        rows = [t for t in self.store.turns(self.state.session_id) if t["role"] == "novice"]
        return rows[-1]["message_id"]

    def _score(self, cause: str) -> None:
        """The current stage's turning-point outcome. Coach mode scores at the reveal; assessment mode at
        the end of the stage, when survival passes (the row's reveal_turn is then that turn)."""
        s, stage = self.state, self.stage
        outcome = tp_outcome(s.reframe_turn.get(s.stage_id), s.reframe_hint_level.get(s.stage_id))
        self.store.add_tp_outcome(s.session_id, s.stage_id, stage.turning_point_record_id, outcome.value,
                                  s.reframe_turn.get(s.stage_id, -1), s.reframe_hint_level.get(s.stage_id, -1),
                                  s.hint_level[s.stage_id], s.turn)
        self._set_key("tp_outcomes", s.stage_id, outcome, cause)

    def _mark_revealed(self, stage_ids: list[str], cause: str) -> None:
        self._append("revealed_stages", stage_ids, cause)
        for stage_id in stage_ids:
            self.ledger.stage_revealed(stage_id, self.state.turn)

    def _next_stage(self, cause: str) -> None:
        index = self.state.stage_index + 1
        nxt = self.lesson.stages[index]
        self._set("stage_index", index, cause)
        self._set("stage_id", nxt.stage_id, cause)
        for field, value in (("committed", False), ("trigger_seen", False), ("survival_answered", False),
                             ("survival_committed", False), ("unproductive_count", 0), ("investigate_turns", 0),
                             ("held_request_ids", [])):
            self._set(field, value, cause)


def held_requests(store: TutorStore, state: LearnerState) -> list[Request]:
    """Rebuild the held check requests (Q11) from the handler log, in request order."""
    out = []
    for rid in state.held_request_ids:
        row = store.conn.execute(
            "SELECT * FROM handler_replies WHERE request_record_id = ? ORDER BY reply_id DESC LIMIT 1",
            (rid,)).fetchone()
        rec = store.record(rid)
        target = next((r.target_id for r in rec.relations if r.type == NoviceRelationType.tests), NONE)
        reply = HandlerReply(ReplyKind(row["kind"]), tuple(json.loads(row["check_ids"])),
                             tuple(json.loads(row["scores"])), row["matched_by"], "none", 0.0)
        out.append(Request(rid, row["check_query"], reply, rec.turn, target))
    return out
