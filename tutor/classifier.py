"""Frame classifier (LLM, stateless, strong tier): labels what the novice did this turn and what changed
in their thinking (spec: "Frame classifier output (per turn)").

Context: the novice's message, the released items so far, the memory view (current frame, active
hypothesis IDs, open items) and the current stage's rubric, as the spec has it. Three additions, all
things the novice has already seen or said, so none of them leaks: the phase, the tutor's last message
(which "yes", "keep it" or "the second one" answer), and the list of all the novice's hypotheses with
their status (revise and drop targets can be inactive ones).

Validation: Pydantic, including the change rules in `tutor.schema.Change`; one retry. Targets and
released IDs are not validated here: learner merge rejects bad ones and logs them, which keeps the
rest of the output.

The rubric is the only held-back content the classifier sees, so every `content` and `check_query`
field goes through the leak checker before it is stored. A field that leaks is replaced by the
novice's exact message (PLAN §6).

If the call fails after its retry, `ClassifierFailed` is raised before anything is written to the
session (the llm_calls rows stay); the caller asks the novice to send the message again.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from core.llm import LLMClient
from tutor import memory
from tutor.gate import LessonData, released_texts
from tutor.leak import LeakChecker, LeakReport
from tutor.schema import (
    ClassifierOutput,
    LearnerState,
    LedgerItem,
    NoviceRecord,
    NoviceRecordType,
)

AGENT = "tutor.frame_classifier"


class ClassifierFailed(RuntimeError):
    pass


@dataclass
class FieldCheck:
    change_index: int
    field: str          # content | check_query
    original: str
    report: LeakReport
    replaced: bool


@dataclass
class ClassifyResult:
    output: ClassifierOutput      # after any leak fallback; this is what merge stores
    raw: ClassifierOutput         # as the model returned it
    call_ids: list[int]
    checks: list[FieldCheck] = field(default_factory=list)

    @property
    def replaced(self) -> list[FieldCheck]:
        return [c for c in self.checks if c.replaced]


def render_rubric(data: LessonData, state: LearnerState) -> str:
    stage = data.stage(state.stage_id)
    r = stage.rubric
    cue = data.records[r.trigger_record_id]
    cue_text = cue.content + (f" ({cue.raw_value})" if cue.raw_value not in ("none", "n/a") else "")
    alternatives = "\n".join(f"  - {a}" for a in r.acceptable_alternative_frames) or "  - (none)"
    return (f"- Expert's frame before the turning point: {r.frame_before}\n"
            f"- Trigger cue: {cue_text}\n"
            f"- Has the novice been shown the trigger cue: {'yes' if state.trigger_seen else 'no'}\n"
            f"- Expert's frame after: {r.frame_after}\n"
            f"- What the expert did differently: {r.behavior_change}\n"
            f"- Acceptable alternative frames:\n{alternatives}\n"
            f"- Survival question: {r.survival_question}")


def _released(data: LessonData, state: LearnerState) -> str:
    lines = [f"- {t}" for t in released_texts(data, state)]
    return "\n".join(lines) if lines else "- (nothing yet)"


def _hypotheses(records: list[NoviceRecord]) -> str:
    lines = [f"- {r.record_id} (turn {r.turn}, stage {r.stage_id}, {r.status.value}): {r.content}"
             for r in records if r.record_type == NoviceRecordType.hypothesis]
    return "\n".join(lines) if lines else "- (none)"


class Classifier:
    def __init__(self, llm: LLMClient, checker: LeakChecker):
        self.llm = llm
        self.checker = checker

    def classify(self, message: str, *, state: LearnerState, data: LessonData, records: list[NoviceRecord],
                 ledger_items: list[LedgerItem], turns: list, allowed: list[str]) -> ClassifyResult:
        """`state` is the learner state before this turn; `allowed` is what the novice has said or been
        shown, for the leak check (this message included)."""
        tutor_last = next((t["text"] for t in reversed(turns) if t["role"] == "tutor"), "(none)")
        turn = state.turn + 1
        result = self.llm.call(
            AGENT, ClassifierOutput,
            {"phase": state.phase.value, "stage_id": state.stage_id,
             "rubric": render_rubric(data, state),
             "released": _released(data, state),
             "current_frame": memory.current_frame(records),
             "active_hypothesis_ids": ", ".join(memory.active_hypothesis_ids(records)) or "(none)",
             "hypotheses": _hypotheses(records),
             "open_items": memory.open_items(ledger_items),
             "tutor_last_message": tutor_last,
             "message": message},
            context={"session_id": state.session_id, "turn": turn, "stage_id": state.stage_id})
        if result.value is None:
            raise ClassifierFailed("the frame classifier failed: " + "; ".join(result.problems))
        return self.screen(result.value, message, state, allowed, result.call_ids)

    def screen(self, raw: ClassifierOutput, message: str, state: LearnerState, allowed: list[str],
               call_ids: list[int] | None = None) -> ClassifyResult:
        """Leak-check every content and check_query field; a field that leaks becomes the novice's
        exact message."""
        fields = [(i, name, getattr(ch, name)) for i, ch in enumerate(raw.changes)
                  for name in ("content", "check_query") if getattr(ch, name) != "none"]
        reports = self.checker.check_many([text for _, _, text in fields], state.revealed_stages, allowed,
                                          state.released_ids)
        checks = [FieldCheck(i, name, text, rep, rep.blocked) for (i, name, text), rep in zip(fields, reports)]
        changes = [ch.model_copy() for ch in raw.changes]
        for c in checks:
            if c.replaced:
                changes[c.change_index] = changes[c.change_index].model_copy(update={c.field: message.strip()})
        output = raw.model_copy(update={"changes": changes})
        return ClassifyResult(ClassifierOutput.model_validate(output.model_dump()), raw, list(call_ids or []), checks)
