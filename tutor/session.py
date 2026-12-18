"""Turn loop: wires the steps of a tutor turn together.

    classify (LLM) → leak-check its text fields → handle check requests
    → [transaction] learner merge → ledger → policy.decide → apply the decision
    → summarize (LLM, every N turns or on a stage change)
    → gate.build_context → responder (LLM) → leak check (regenerate once → template)
    → [transaction] store the tutor's reply and the leak checks

LLM and embedding calls run outside the turn's transaction: they log to llm_calls (and the embedding
cache), and those writes commit. The code steps that change the learner state run in one transaction,
so a turn's records, state and decision are written together or not at all.

The summarizer runs after the decision, not before it as PLAN §6's diagram has it: the policy never
reads the summary, and this way the responder gets a summary that includes this turn (on a stage
change, the reflection that ended the stage).

`step(message, output)` takes a scripted classifier output (T2 tests); `step(message)` calls the
classifier. A session started without an LLM client has no classifier, summarizer or responder, and
its turns end at the gate context, as in T2.

Modes (T4): coach, assessment (coaching off) and model (a walkthrough of the expert's investigation,
see `tutor/modeling.py`). Assessment and modeling start at hint level 0 whatever the support says,
since neither gives hints. In modeling mode a check the walkthrough has not shown yet gets "not
available at this point" (logged as an early request), like a later stage's check in coach mode.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace

from capture.retrieval import CaptureReader
from core.embeddings import Embedder
from core.llm import LLMClient
from tutor.classifier import Classifier, ClassifyResult
from tutor.config import TutorConfig
from tutor.gate import GateContext, LessonData, build_context, hint_text, released_texts
from tutor.handler import HandlerReply, RequestHandler
from tutor.leak import LeakChecker
from tutor.learner_merge import LearnerMerge, SessionEnded, held_requests
from tutor.lesson import Lesson
from tutor.memory import NO_SUMMARY
from tutor.modeling import ModelStep, model_steps
from tutor.policy import PolicyInput, decide
from tutor.request_matcher import RequestMatcher
from tutor.responder import Reply, Responder
from tutor.schema import (
    ChangeType,
    ClassifierOutput,
    LearnerState,
    Mode,
    ReplyKind,
    Support,
)
from tutor.store import TutorStore
from tutor.summarizer import SessionSummarizer
from tutor.turn import Decision, TurnFacts


@dataclass(frozen=True)
class TurnResult:
    turn: int
    decision: Decision
    facts: TurnFacts
    context: GateContext
    reply: Reply | None = None
    classification: ClassifyResult | None = None
    summary_version: int | None = None

    @property
    def rule(self) -> str:
        return self.decision.rule.value

    @property
    def moves(self) -> list[str]:
        return self.decision.move_names

    @property
    def text(self) -> str | None:
        return self.reply.text if self.reply else None


@dataclass
class Agents:
    classifier: Classifier
    summarizer: SessionSummarizer
    responder: Responder
    checker: LeakChecker

    @classmethod
    def build(cls, llm: LLMClient, store: TutorStore, data: LessonData, cfg: TutorConfig,
              embedder: Embedder | None) -> Agents:
        checker = LeakChecker(data, embedder, cfg.leak_threshold, judge_llm=llm if cfg.leak_llm_judge else None)
        return cls(Classifier(llm, checker),
                   SessionSummarizer(llm, store, cfg.summary_max_words, cfg.summarize_every_n_turns,
                                     cfg.summarize_on_frame_change),
                   Responder(llm, checker, use_judge=cfg.leak_llm_judge),
                   checker)


class TutorSession:
    def __init__(self, store: TutorStore, data: LessonData, handler: RequestHandler, cfg: TutorConfig,
                 merge: LearnerMerge, agents: Agents | None = None, seen_before: frozenset[str] = frozenset()):
        self.store = store
        self.seen_before = seen_before  # Q36: what the learner was shown in earlier sessions of this lesson
        self.data = data
        self.lesson = data.lesson
        self.handler = handler
        self.cfg = cfg
        self.merge = merge
        self.agents = agents
        self.steps: list[ModelStep] = model_steps(data) if merge.state.mode == Mode.model else []
        # Q40 2 and Q36: checks in timeline order (their first source record's sequence)
        self.check_order = {cid: data.records[c.source_record_id].sequence for cid, c in data.checks.items()
                            if c.source_record_id in data.records}

    @classmethod
    def start(cls, store: TutorStore, lesson: Lesson, reader: CaptureReader, cfg: TutorConfig,
              learner_id: str, mode: Mode = Mode.coach, embedder: Embedder | None = None,
              support: Support | None = None, llm: LLMClient | None = None,
              leak_embedder: Embedder | None = None, start_stage: int = 0, end_stage: int | None = None,
              cross_case: bool = False) -> tuple[TutorSession, TurnResult]:
        """Open a session and run turn 0: the brief. `support` defaults to the config's counts; fading
        (T7, `tutor/fading.py`) sets it from the learner's history. With `llm`, the session has the
        classifier, summarizer and responder; the leak checker embeds with `leak_embedder` (default:
        `embedder`). The sequencer's options (T7): the stage range (Q36; not in modeling mode, whose
        walkthrough covers the whole case) and the cross-case question (Q37)."""
        partial = start_stage > 0 or (end_stage is not None and end_stage < len(lesson.stages) - 1)
        if mode == Mode.model and partial:
            raise ValueError("modeling mode runs the whole lesson; a stage range needs coach or assessment mode")
        data = LessonData.load(lesson, reader)
        outcomes = {rid: data.records[rid].content for rid in lesson.closing.outcome_ids if rid in data.records}
        handler = RequestHandler(lesson, cfg, embedder, matcher=RequestMatcher(llm) if llm else None,
                                 outcomes=outcomes)  # Q43
        support = support or Support(start_hint_level=0, probes_before_hint=cfg.probes_before_hint)
        if mode != Mode.coach:  # no hints or fading in assessment or modeling (Q39)
            support = Support(start_hint_level=0, probes_before_hint=support.probes_before_hint)
        agents = Agents.build(llm, store, data, cfg, leak_embedder or embedder) if llm else None
        seen = _seen_before(store, learner_id, lesson.lesson_id) if start_stage > 0 else frozenset()
        with store.transaction():
            merge = LearnerMerge.start(store, lesson, learner_id, mode, support, start_stage, end_stage, cross_case)
            session = cls(store, data, handler, cfg, merge, agents, seen)
            facts = TurnFacts(turn=0, session_start=True)
            decision = session._decide(facts, None, "")
        return session, session._finish(decision, facts, None)

    @property
    def state(self) -> LearnerState:
        return self.merge.state

    @property
    def session_id(self) -> str:
        return self.merge.state.session_id

    def step(self, message: str, output: ClassifierOutput | None = None, source: str = "scripted") -> TurnResult:
        """One novice turn. Without `output`, the classifier labels the message (raises ClassifierFailed,
        with nothing written but the llm_calls rows, if it fails)."""
        if not message.strip():
            raise ValueError("the novice's message is empty")
        if self.state.ended:
            raise SessionEnded(f"session {self.session_id} has ended")
        classification = None
        if output is None:
            if self.agents is None:
                raise ValueError("no classifier: pass a scripted output, or start the session with an LLM client")
            state = self.state
            classification = self.agents.classifier.classify(
                message, state=state, data=self.data, records=self.store.records(state.session_id),
                ledger_items=self.merge.ledger.open_items(), turns=self.store.turns(state.session_id),
                allowed=[*self._shown(state), message])
            output, source = classification.output, "llm"

        replies = [self._match(c.check_query, message) if c.change_type == ChangeType.check_request else None
                   for c in output.changes]
        with self.store.transaction():
            facts, msg_id = self.merge.apply_changes(output, message, replies, source)
            if classification is not None:
                self._log_classifier_checks(classification, facts.turn)
            decision = self._decide(facts, msg_id, message)
        return self._finish(decision, facts, classification)

    # -- steps -------------------------------------------------------------------

    def _decide(self, facts: TurnFacts, msg_id: int | None, message: str) -> Decision:
        """Policy decision and its state changes (inside the turn's transaction)."""
        state = self.state
        ledger = self.merge.ledger
        p = PolicyInput(state=state, facts=facts, open_items=ledger.open_items(),
                        held=held_requests(self.store, state), records=self.store.records(state.session_id),
                        lesson=self.lesson, handler=self.handler, cfg=self.cfg, model_steps=tuple(self.steps),
                        stage_start_turn=self._stage_start_turn(),
                        investigate_turns_at_last_hint=self._investigate_turns_at_last_hint(),
                        check_order=self.check_order, seen_before=self.seen_before)
        decision = decide(p)
        self.store.add_decision(state.session_id, facts.turn, state.stage_id, state.phase.value,
                                decision.rule.value, [m.as_dict() for m in decision.moves], decision.inputs)
        self.merge.apply_decision(decision, facts, msg_id, message)
        self.merge.save()
        return decision

    def _finish(self, decision: Decision, facts: TurnFacts, classification: ClassifyResult | None) -> TurnResult:
        """Summary (if due), gate context, reply."""
        sid = self.session_id
        summary_version = None
        summary = NO_SUMMARY
        if self.agents is not None:
            reason = self.agents.summarizer.reason(facts.turn, decision.next_stage, facts.frame_changed)
            if reason:
                summary_version = self.agents.summarizer.update(sid, facts.turn, self.state.stage_id, reason)
            summary = self.agents.summarizer.current(sid)

        after = self.state
        with self.store.transaction():
            context = build_context(decision, after, self.data, self.merge.ledger.open_items(),
                                    self.store.records(sid), self.store.turns(sid), self.cfg.raw_turns_in_memory,
                                    summary=summary)
            self.store.add_gate_context(sid, facts.turn, context.moves, context.record_ids, context.text)

        reply = None
        if self.agents is not None:
            reply = self.agents.responder.reply(context, decision, after, self.data, self._shown(after), facts.turn)
            with self.store.transaction():
                self.store.add_turn(sid, facts.turn, "tutor", reply.text)
                for a in reply.attempts:
                    judge = dict(a.report.judge or {})
                    if a.judge_call_ids:
                        judge["call_ids"] = a.judge_call_ids
                    self.store.add_leak_check(
                        session_id=sid, turn=facts.turn, stage_id=after.stage_id, checked="responder",
                        draft_kind=a.kind, text=a.text, hits=[h.as_dict() for h in a.report.hits],
                        exempt=[h.as_dict() for h in a.report.exempt], judge=judge,
                        outcome="blocked" if a.kind != "template" and a.blocked else "sent",
                        reason=a.reason, llm_call_id=a.call_id)
        return TurnResult(facts.turn, decision, facts, context, reply, classification, summary_version)

    # -- helpers -----------------------------------------------------------------

    def _stage_start_turn(self) -> int:
        """The turn the current stage began: the last stage change in the state log, or 0."""
        row = self.store.conn.execute(
            "SELECT MAX(turn) FROM learner_state_log WHERE session_id = ? AND field = 'stage_index' "
            "AND cause <> 'start'", (self.session_id,)).fetchone()
        return row[0] or 0

    def _investigate_turns_at_last_hint(self) -> int:
        """Q22: the current stage's investigate-turn count when its hint level last changed (0 if it
        has not changed in this stage). P15 counts the turns since then."""
        stage = self.state.stage_id
        last_hint = None
        rows = self.store.conn.execute(
            "SELECT turn, field, old_value, new_value FROM learner_state_log WHERE session_id = ? "
            "AND field IN ('hint_level', 'investigate_turns') AND cause <> 'start' ORDER BY log_id",
            (self.session_id,)).fetchall()
        for r in rows:
            if r["field"] == "hint_level" and (json.loads(r["old_value"]) or {}).get(stage) != \
                    (json.loads(r["new_value"]) or {}).get(stage):
                last_hint = r["turn"]
        if last_hint is None:
            return 0
        count = 0
        for r in rows:
            if r["field"] == "investigate_turns" and r["turn"] <= last_hint:
                count = json.loads(r["new_value"])
        return count

    def _match(self, query: str, message: str = "") -> HandlerReply:
        """The handler's reply. Modeling mode matches every stage's checks, and a check the walkthrough
        has not shown yet is "not available at this point". Runs before the turn's transaction: the
        request matcher may call the LLM."""
        state = self.state
        ctx = {"session_id": state.session_id, "turn": state.turn + 1, "stage_id": state.stage_id}
        if state.mode != Mode.model:
            return self.handler.match(query, state.stage_index, message, ctx)
        reply = self.handler.match(query, len(self.lesson.stages) - 1, message, ctx)
        if reply.kind == ReplyKind.result and reply.check_ids[0] not in state.released_ids:
            return replace(reply, kind=ReplyKind.not_available)
        return reply

    def _shown(self, state: LearnerState) -> list[str]:
        """What the novice has said or been shown: every message so far, the released items and check
        results, and the current hint text. The leak checker's allowed texts."""
        hint = hint_text(self.data, state)
        return ([t["text"] for t in self.store.turns(state.session_id)] + released_texts(self.data, state)
                + ([hint] if hint else []))

    def _log_classifier_checks(self, c: ClassifyResult, turn: int) -> None:
        state = self.state
        for f in c.checks:
            self.store.add_leak_check(
                session_id=state.session_id, turn=turn, stage_id=state.stage_id, checked="classifier",
                draft_kind=f.field, text=f.original, hits=[h.as_dict() for h in f.report.hits],
                exempt=[h.as_dict() for h in f.report.exempt], judge=None,
                outcome="replaced" if f.replaced else "kept",
                reason=f"change {f.change_index}" + (": replaced by the novice's exact message" if f.replaced else ""),
                llm_call_id=c.call_ids[-1] if c.call_ids else -1)


def _seen_before(store: TutorStore, learner_id: str, lesson_id: str) -> frozenset[str]:
    """Everything released to the learner in their earlier sessions of this lesson (Q36: the recap at a
    later start stage shows the check results they saw on the first visit)."""
    return frozenset(rid for row in store.learner_sessions(learner_id) if row["lesson_id"] == lesson_id
                     for rid in store.load_state(row["session_id"]).released_ids)
