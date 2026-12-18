"""Template replies: the fallback when the responder's draft and its one regeneration are both blocked
by the leak checker, or the responder fails.

Built only from the move, its parameters and the hint ladder text, so a template shows nothing the
gate didn't already put in front of the responder. The wording is generic (no domain terms), so the
templates work for any case.
"""

from __future__ import annotations

from tutor.gate import (
    CROSS_CASE_QUESTION,
    EXPLAIN_REASONING,
    PARTIAL_CLOSE,
    LessonData,
    expert_sequence,
)
from tutor.schema import LearnerState, Move
from tutor.turn import Decision, MoveStep

_MISSING = {
    "problem": "what you think the problem is",
    "explanation": "what you think explains it",
    "first_check": "what you would check first",
}


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _record_text(data: LessonData, rid: str) -> str:
    r = data.records[rid]
    text = r.content
    if r.raw_value not in ("none", "n/a"):
        text += f" ({r.raw_value})"
    return text


def _reply_line(data: LessonData, reply: dict) -> str:
    q, kind = reply["query"], reply["kind"]
    if kind == "result":  # result texts name their own check ("Flow meter on P-101: ...")
        text = data.checks[reply["check_ids"][0]].result_text
        if reply.get("partial"):  # U1
            text += " That one result is all the case records for this check."
        return text
    if kind == "menu":
        names = [data.checks[c].name for c in reply["check_ids"]]
        return f'"{q}" could mean more than one check: {_join(names)}. Which one do you want?'
    if kind == "not_available":
        return f'"{q}": not available at this point.'
    return f'"{q}": not recorded in this case.'


def _step(data: LessonData, step: MoveStep, state: LearnerState, last: bool) -> str:
    p, m = step.params, step.move
    if m == Move.brief:
        lines = []
        if p["item_ids"]:
            lines.append("Here is the data:")
            lines += [f"- {data.items[i].text}" for i in p["item_ids"]]
        if p.get("menu"):
            lines.append("Checks you can ask for: " + "; ".join(p["menu"]) + ".")
        if p.get("new_checks"):
            lines.append("New checks you can now ask for: " + "; ".join(p["new_checks"]) + ".")
        if p.get("explain_reasoning"):
            lines.append(EXPLAIN_REASONING)
        if "walkthrough_steps" in p:
            lines.append(f"Next I'll walk you through how the expert investigated, in {p['walkthrough_steps']} steps. "
                         "Send any message to go on, or ask a question along the way.")
        elif p.get("cross_case"):
            lines.append(CROSS_CASE_QUESTION)
        else:
            lines.append("What do you think the problem is, what might explain it, and what would you check first?")
        return "\n".join(lines)
    if m == Move.recap:
        lines = ["Where we left this case last time:"]
        lines += [f"- {data.items[i].text}" for i in p["item_ids"]]
        lines += [f"- {data.checks[c].result_text}" for c in p["check_ids"]]
        lines += [f"- {_record_text(data, r)}" for r in p["record_ids"]]
        return "\n".join(lines)
    if m == Move.prompt_frame:
        wanted = [_MISSING[x] for x in p["missing"] if x in _MISSING]
        if wanted:
            return f"Before we go further, tell me {_join(wanted)}. Then commit to that view."
        return "Before we go further, commit to a view: what is the problem, and what explains it?"
    if m == Move.prompt_commit:
        text = "Before I show any results, commit to a view: what is the problem, and what is your explanation?"
        held = p["held_requests"]
        if held:
            text += (" I have noted your request for " + _join([f'"{h["query"]}"' for h in held])
                     + "; the result comes once you have committed.")
        return text
    if m == Move.probe:
        if state.support.open_probes:
            return "Where are you going with this?"
        if p["focus"] == "first_check":
            return "What will you check first, and why?"
        return "How does the data so far fit your explanation?"
    if m == Move.deflect_probe:
        return "That's a fair question. What do you think, given the data so far?"
    if m == Move.explain_concept:  # Q59 (a): the explanation was blocked; say so without content
        text = "That's general background I can't go into here without getting ahead of the case."
        return text + (" What do you think it means, given the data so far?" if last else "")
    if m in (Move.check_result, Move.check_menu, Move.not_recorded):
        lines = [_reply_line(data, r) for r in p["replies"]]
        if last and m == Move.check_result:
            lines.append("What do you make of that?")
        elif last and m == Move.not_recorded:
            lines.append("What else would you check?")
        return "\n".join(lines)
    if m == Move.hint:
        text = p["text"]
        if p.get("question_ids"):  # U1: the question is acknowledged, not answered
            text = "Good question; that one is yours to work out from the data. " + text
        if "released_check_id" in p:
            text += "\n" + data.checks[p["released_check_id"]].result_text
        return text
    if m == Move.survival_prompt:
        if p.get("answered") and not p.get("committed"):
            return "Thanks. Now commit: do you keep, change or drop your explanation?"
        return p["survival_question"]
    if m == Move.reveal:
        stage = data.stage(p["stage_id"])
        lines = [f"Part {p['part']} of {p['parts']}: what the expert did." if "part" in p
                 else "Here is what the expert did at this point:"]
        lines += [f"- {_record_text(data, r)}" for r in p["record_ids"]]
        before, after = expert_sequence(data, stage)
        lines.append("The expert's checks in this part: " + ("; ".join(before) or "none") + ".")
        if after:
            lines.append("The expert's checks after that: " + "; ".join(after) + ".")
        novice = [data.checks[c].name for c in state.stage_checks.get(stage.stage_id, [])]
        lines.append("Your checks in this part: " + ("; ".join(novice) or "none") + ".")
        return "\n".join(lines)
    if m == Move.reflect_prompt:
        return "Where did your thinking split from the expert's, and which check would you do differently?"
    if m == Move.close and p.get("partial"):
        return _question_line(p) + PARTIAL_CLOSE + " In a few sentences, how did the problem change for you so far?"
    if m == Move.close:
        ids = [*p["outcome_ids"], *p["open_question_ids"], *p["reflection_ids"]]
        lines = ["The case closes here:"] + [f"- {_record_text(data, r)}" for r in ids]
        lines.append("In a few sentences, how did the problem change for you as the case went on?")
        return _question_line(p) + "\n".join(lines)
    if m == Move.model_step:
        lines = [f"Step {p['step']} of {p['of']} of the expert's investigation:"]
        lines += [f"- {_shown_text(data, i)}" for i in p["ids"]]
        lines.append("Send any message to go on, or ask a question.")
        return _question_line(p) + "\n".join(lines)
    if m == Move.ack and p.get("time_up"):
        return "That's the time for this part of the case; let's move on."
    if m == Move.ack:
        text = "I can't help with that during the assessment." if p["declined"] else "Noted."
        if p["held_requests"]:
            text += (" I have noted your request for " + _join([f'"{h["query"]}"' for h in p["held_requests"]])
                     + "; the result comes once you have committed to a view.")
        if p["expecting"] == "commitment":
            return text + " When you are ready, commit to a view: what the problem is and what explains it."
        return text + " Ask for any check you want."
    if m == Move.end:
        return "Thank you. The session is over."
    if m == Move.redirect:
        return "Let's get back to the case. What is your current explanation?"
    raise ValueError(f"no template for move {m.value}")


def _shown_text(data: LessonData, rid: str) -> str:
    """A walkthrough step's item: a check's result, a stage-start item's text, or a record's content."""
    if rid in data.checks:
        return data.checks[rid].result_text
    if rid in data.items:
        return data.items[rid].text
    return _record_text(data, rid)


def _question_line(p: dict) -> str:
    """Modeling mode: a template can't answer a question, so it says so before the step."""
    return "I can only go by what the case shows, so keep that question in mind as we go on.\n" if p.get("question") else ""


def render(decision: Decision, data: LessonData, state: LearnerState) -> str:
    """`state` is the learner state after the decision was applied."""
    n = len(decision.moves)
    return "\n\n".join(_step(data, s, state, i == n - 1) for i, s in enumerate(decision.moves))
