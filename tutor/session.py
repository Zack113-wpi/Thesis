"""Turn loop: wires the code steps of a tutor turn together.

    classify → handle check request → learner_merge → ledger → (summarize every N / on stage change)
    → policy.decide → gate.build_context → responder → leak check → store turn

T2 builds the code core: the classifier output is given (scripted), and the turn ends at the gate
context. T3 adds the classifier, summarizer, responder and leak checker around it; T4 the CLI and
the assessment and modeling modes.
"""

from __future__ import annotations

from dataclasses import dataclass

from capture.retrieval import CaptureReader
from core.embeddings import Embedder
from tutor.config import TutorConfig
from tutor.gate import GateContext, LessonData, build_context
from tutor.handler import RequestHandler
from tutor.learner_merge import LearnerMerge, held_requests
from tutor.lesson import Lesson
from tutor.policy import PolicyInput, decide
from tutor.schema import ChangeType, ClassifierOutput, LearnerState, Mode, Support
from tutor.store import TutorStore
from tutor.turn import Decision, TurnFacts


@dataclass(frozen=True)
class TurnResult:
    turn: int
    decision: Decision
    facts: TurnFacts
    context: GateContext

    @property
    def rule(self) -> str:
        return self.decision.rule.value

    @property
    def moves(self) -> list[str]:
        return self.decision.move_names


class TutorSession:
    def __init__(self, store: TutorStore, data: LessonData, handler: RequestHandler, cfg: TutorConfig,
                 merge: LearnerMerge):
        self.store = store
        self.data = data
        self.lesson = data.lesson
        self.handler = handler
        self.cfg = cfg
        self.merge = merge

    @classmethod
    def start(cls, store: TutorStore, lesson: Lesson, reader: CaptureReader, cfg: TutorConfig,
              learner_id: str, mode: Mode = Mode.coach, embedder: Embedder | None = None,
              support: Support | None = None) -> tuple[TutorSession, TurnResult]:
        """Open a session and run turn 0: the brief. `support` defaults to the config's counts
        (fading across sessions, T7, will set it from the learner's history)."""
        if mode != Mode.coach:
            raise NotImplementedError("assessment and modeling modes arrive with T4")
        data = LessonData.load(lesson, reader)
        handler = RequestHandler(lesson, cfg, embedder)
        support = support or Support(start_hint_level=0, probes_before_hint=cfg.probes_before_hint)
        with store.transaction():
            merge = LearnerMerge.start(store, lesson, learner_id, mode, support)
            session = cls(store, data, handler, cfg, merge)
            result = session._decide_and_apply(TurnFacts(turn=0, session_start=True), None, "")
        return session, result

    @property
    def state(self) -> LearnerState:
        return self.merge.state

    @property
    def session_id(self) -> str:
        return self.merge.state.session_id

    def step(self, message: str, output: ClassifierOutput, source: str = "scripted") -> TurnResult:
        """One novice turn with a given classifier output."""
        with self.store.transaction():
            stage_index = self.state.stage_index
            replies = [self.handler.match(c.check_query, stage_index) if c.change_type == ChangeType.check_request
                       else None for c in output.changes]
            facts, msg_id = self.merge.apply_changes(output, message, replies, source)
            return self._decide_and_apply(facts, msg_id, message)

    def _decide_and_apply(self, facts: TurnFacts, msg_id: int | None, message: str) -> TurnResult:
        state = self.state
        ledger = self.merge.ledger
        p = PolicyInput(state=state, facts=facts, open_items=ledger.open_items(),
                        held=held_requests(self.store, state), records=self.store.records(state.session_id),
                        lesson=self.lesson, handler=self.handler, cfg=self.cfg)
        decision = decide(p)
        self.store.add_decision(state.session_id, facts.turn, state.stage_id, state.phase.value,
                                decision.rule.value, [m.as_dict() for m in decision.moves], decision.inputs)
        self.merge.apply_decision(decision, facts, msg_id, message)
        self.merge.save()
        after = self.state
        context = build_context(decision, after, self.data, ledger.open_items(),
                                self.store.records(after.session_id), self.store.turns(after.session_id),
                                self.cfg.raw_turns_in_memory)
        self.store.add_gate_context(after.session_id, facts.turn, context.moves, context.record_ids, context.text)
        return TurnResult(facts.turn, decision, facts, context)
