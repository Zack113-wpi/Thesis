"""Socratic responder (LLM, cheap tier): phrases the moves the policy chose, from the gate context only
(spec: "Socratic responder"). Output `{message}`.

Every draft goes through the leak checker (PLAN §6):
    draft → blocked? → regenerate once with a note on what leaked → blocked? → template
A responder call that fails after its validation retry also falls back to the template. The optional
LLM judge (`leak_llm_judge`) looks at drafts the code check passed.

"One question at a time" is in the prompt but not enforced: some lesson texts the responder is given
(hint level 2, the stage 2 survival question in the mock lesson) hold two questions themselves, so a
hard rule would push those turns to the template. `question_count` is there for the analysis.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict

from core.llm import LLMClient
from tutor import templates
from tutor.gate import GateContext, LessonData
from tutor.leak import LeakChecker, LeakReport
from tutor.schema import LearnerState
from tutor.turn import Decision

AGENT = "tutor.responder"
_QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”")


class ResponderOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str


def question_count(text: str) -> int:
    """Question marks outside quoted text (a quoted novice question doesn't count)."""
    return _QUOTED.sub("", text).count("?")


@dataclass
class Attempt:
    kind: str                 # llm | regenerated | template
    text: str
    report: LeakReport
    call_id: int              # the responder call that produced it; -1 for the template
    judge_call_ids: list[int] = field(default_factory=list)
    reason: str = ""          # why a template was used

    @property
    def blocked(self) -> bool:
        return self.report.blocked


@dataclass
class Reply:
    text: str
    source: str               # llm | regenerated | template
    attempts: list[Attempt]

    @property
    def blocked_drafts(self) -> int:
        return sum(1 for a in self.attempts if a.kind != "template" and a.blocked)


class Responder:
    def __init__(self, llm: LLMClient, checker: LeakChecker, use_judge: bool = False):
        self.llm = llm
        self.checker = checker
        self.use_judge = use_judge

    def reply(self, context: GateContext, decision: Decision, state: LearnerState, data: LessonData,
              allowed: list[str], turn: int) -> Reply:
        """`state` is the learner state after the decision; `allowed` is what the novice has said or been
        shown (the gate context is added here)."""
        allowed = [*allowed, context.text]
        log_ctx = {"session_id": state.session_id, "turn": turn, "stage_id": state.stage_id,
                   "moves": context.moves}
        attempts: list[Attempt] = []
        note = ""
        reason = ""
        for kind in ("llm", "regenerated"):
            result = self.llm.call(AGENT, ResponderOutput,
                                   {"context": context.text, "revision_note": note},
                                   context={**log_ctx, "draft": kind}, check=_not_blank)
            if result.value is None:
                reason = f"responder failed ({kind}): " + "; ".join(result.problems)
                break
            text = result.value.message.strip()
            report = self.checker.check(text, state.revealed_stages, allowed, state.released_ids)
            judge_ids: list[int] = []
            if self.use_judge:
                report, judge_ids = self.checker.judge(report, state.revealed_stages, allowed,
                                                       context={**log_ctx, "draft": kind},
                                                       released=state.released_ids)
            attempts.append(Attempt(kind, text, report, result.call_ids[-1], judge_ids))
            if not report.blocked:
                return Reply(text, kind, attempts)
            note = report.note()
            reason = f"{kind} draft blocked"
        text = templates.render(decision, data, state)
        report = self.checker.check(text, state.revealed_stages, allowed, state.released_ids)
        attempts.append(Attempt("template", text, report, -1, reason=reason or "regenerated draft blocked"))
        return Reply(text, "template", attempts)


def _not_blank(out: ResponderOutput) -> list[str]:
    return [] if out.message.strip() else ["the message is empty"]
