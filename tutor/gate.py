"""Disclosure gate (code): builds the Socratic responder's context.

Always in the context:
- the chosen moves and their parameters;
- the released items and check results so far, numbered, with source, confidence and status;
- the memory view: current frame, summary, open items, last raw turns (U1: the current frame first,
  since the summary may be a few turns older);
- the hint text for the current level (1-3).

Only for a `reveal`: that stage's held-back records, the expert's check sequence next to the
novice's, and the novice's full frame history. Modeling mode's `model_step` shows its step's records
(Q14); assessment mode's combined reveal is one `reveal` move per stage. The frame history also goes in for
`reflect_prompt` (spec, memory view). After a reveal the stage's held-back records count as
released, so later turns show them in the released list.

Never: the rubric (except the survival question, which the novice is meant to see), the
content of later stages, or the key terms.

Statuses come from the capture case through retrieval, so a record disputed after the lesson was
written shows as disputed (T1 default: checks carry no status of their own).
"""

from __future__ import annotations

from dataclasses import dataclass

from capture.retrieval import NONE, CaptureReader, RecordView
from tutor import memory
from tutor.lesson import Lesson, ReleasedItem, RequestableCheck, Stage
from tutor.schema import (
    HINT_MAX_BEFORE_REVEAL,
    LearnerState,
    LedgerItem,
    Mode,
    Move,
    NoviceRecord,
    Phase,
)
from tutor.turn import Decision, MoveStep


@dataclass(frozen=True)
class LessonData:
    """The lesson plus the capture records it points to, read once per session through retrieval."""

    lesson: Lesson
    records: dict[str, RecordView]
    items: dict[str, ReleasedItem]
    checks: dict[str, RequestableCheck]

    @classmethod
    def load(cls, lesson: Lesson, reader: CaptureReader) -> LessonData:
        records = {r.record_id: r for r in reader.get_records(sorted(lesson.referenced_record_ids()))}
        items = {i.item_id: i for i in lesson.brief.released}
        items |= {i.item_id: i for s in lesson.stages for i in s.released_at_start}
        checks = {c.check_id: c for s in lesson.stages for c in s.requestable_checks}
        return cls(lesson, records, items, checks)

    def stage(self, stage_id: str) -> Stage:
        return next(s for s in self.lesson.stages if s.stage_id == stage_id)


@dataclass(frozen=True)
class GateContext:
    moves: list[str]
    text: str
    record_ids: list[str]  # capture records whose own text is in the context (revealed or closing)


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------


def _item(d: LessonData, item: ReleasedItem) -> str:
    status = d.records[item.source_record_id].status.value
    return f"[{item.item_id} · {item.source.value} · confidence: {item.confidence.value} · {status}] {item.text}"


def _check(d: LessonData, check: RequestableCheck) -> str:
    status = d.records[check.source_record_id].status.value
    return (f"[{check.check_id} · {check.name} · {check.source.value} · confidence: {check.confidence.value} · "
            f"{status}] {check.result_text}")


def _record(r: RecordView) -> str:
    """A revealed or closing record. Relations are left out: they name records the novice may not have seen."""
    text = r.content
    if r.raw_value not in ("none", "n/a"):
        text += f" (raw: {r.raw_value})"
    if r.event_time != "unknown":
        text += f" (time: {r.event_time})"
    line = f"[{r.record_id} · {r.item_type.value} · {r.source.value} · confidence: {r.confidence.value} · {r.status.value}] {text}"
    if r.item_type.value == "turning_point":
        line += (f"\n   frame before: {r.frame_before} | trigger: {r.trigger} | frame after: {r.frame_after} | "
                 f"behavior change: {r.behavior_change}")
    return line


def _released_line(d: LessonData, rid: str) -> str:
    if rid in d.items:
        return _item(d, d.items[rid])
    if rid in d.checks:
        return _check(d, d.checks[rid])
    return _record(d.records[rid])


# U1: each missing part spelled out; a bare "commitment" was read as "commit to a check" in a live replay.
_FRAME_PARTS = {
    "problem": "what they see as the problem",
    "explanation": "their explanation of what is causing it",
    "first_check": "what they would check first",
    "commitment": ("their commitment: ask them to say they hold their explanation for now (it can change "
                   "later), not which check they would do"),
}


def _reply(d: LessonData, reply: dict) -> str:
    q = reply["query"]
    kind = reply["kind"]
    if kind == "result":
        line = f'"{q}" → {_check(d, d.checks[reply["check_ids"][0]])}'
        if reply.get("partial"):  # U1: they may have asked for more than this one result (a trend)
            line += (" They may have asked for more than this one result (for example how it changed over time). "
                     "Give it as written. If part of what they asked is in neither this result nor 'Released so "
                     "far', say in a few words that that part is not recorded in this case, naming it from their "
                     "request. Do not suggest the rest stayed the same.")
        return line
    if kind == "menu":
        names = "; ".join(d.checks[c].name for c in reply["check_ids"])
        return f'"{q}" matches several checks: {names}. Ask which one they mean.'
    if kind == "not_available":
        return f'"{q}" → Not available at this point.'
    return f'"{q}" → Not recorded in this case.'


def expert_sequence(d: LessonData, stage: Stage) -> tuple[list[str], list[str]]:
    """The lesson's checks the expert made in this stage's stretch of the timeline (after the previous
    turning point, up to this one), and, for the last stage, the checks after its turning point."""
    stages = d.lesson.stages
    i = stages.index(stage)
    lo = d.records[stages[i - 1].turning_point_record_id].sequence if i > 0 else float("-inf")
    hi = d.records[stage.turning_point_record_id].sequence
    checks = sorted(d.checks.values(), key=lambda c: d.records[c.source_record_id].sequence)
    before = [c.name for c in checks if lo < d.records[c.source_record_id].sequence <= hi]
    after = [c.name for c in checks if d.records[c.source_record_id].sequence > hi] if i == len(stages) - 1 else []
    return before, after


# T7: fixed wording the responder is told to use as written (Q37, Q40 4); the templates use it too.
CROSS_CASE_QUESTION = ("This looks like a case you have worked on before. What would you check before assuming "
                       "the same cause?")
EXPLAIN_REASONING = ("This time, explain your reasoning as you go: why you want each check, and what you "
                     "expect it to show.")
PARTIAL_CLOSE = "We'll come back to this case later."


def _move(d: LessonData, step: MoveStep, state: LearnerState, records: list[NoviceRecord]) -> tuple[str, list[str]]:
    """The move and its parameters as the responder reads them, and the capture records it shows."""
    p, m = step.params, step.move
    shown: list[str] = []
    if m == Move.brief:
        lines = [f"Stage {p['stage_id']} begins. Present this data:"]
        lines += [f"- {_item(d, d.items[i])}" for i in p["item_ids"]] or ["- (no new data)"]
        if "menu" in p:
            lines.append("Checks the novice can ask for (names only): " + "; ".join(p["menu"]))
        if p.get("new_checks"):
            lines.append("New checks the novice can now ask for (names only): " + "; ".join(p["new_checks"]))
        if p.get("explain_reasoning"):
            lines.append(f'Tell them, as written: "{EXPLAIN_REASONING}"')
        if "walkthrough_steps" in p:
            lines.append(f"Then say you will walk them through how the expert investigated, in "
                         f"{p['walkthrough_steps']} steps: they send any message to go on, and can ask questions "
                         "along the way.")
        elif p.get("cross_case"):
            lines.append(f'Then ask this question, as written, and nothing else: "{CROSS_CASE_QUESTION}" '
                         "Do not say which earlier case, or how it might differ.")
        else:
            lines.append("Then ask for the problem, an explanation and a first check.")
        body = "\n".join(lines)
    elif m == Move.recap:
        lines = [("The novice has worked on this case before, up to an earlier turning point. Recap the story so "
                  "far, briefly: the data they had, the checks and their results, and what the expert did at each "
                  "earlier turning point, with source and confidence. Then the case continues.")]
        lines += [f"- {_item(d, d.items[i])}" for i in p["item_ids"]]
        lines += [f"- {_check(d, d.checks[c])}" for c in p["check_ids"]]
        recs = [d.records[r] for r in p["record_ids"]]
        lines += [f"- {_record(r)}" for r in recs]
        body = "\n".join(lines)
        shown = [r.record_id for r in recs]
    elif m == Move.prompt_frame:
        wanted = [_FRAME_PARTS.get(x, x) for x in p["missing"]]
        body = "Ask the novice for what is missing from their frame: " + "; ".join(wanted) + "."
    elif m == Move.prompt_commit:
        held = p["held_requests"]
        body = "Ask the novice to commit to a view first: what the problem is and their explanation."
        if held:
            body += (" They asked for: " + "; ".join(f'"{h["query"]}"' for h in held)
                     + ". Say the result comes once they have committed.")
    elif m == Move.probe:
        body = ("Ask what they will check first, and why." if p["focus"] == "first_check"
                else "Ask an open question about their current explanation and the data so far.")
        if state.support.open_probes:  # Q40 3: the independent tier
            body = ("Ask one short, open question about their own plan or reasoning. Do not point at any item, "
                    "check or part of the system, and do not ask them to justify a check.")
    elif m == Move.explain_concept:  # Q59 (a)
        qs = [r.content for r in records if r.record_id in p["question_ids"]]
        body = ("Answer the novice's question in one to three sentences, from general engineering knowledge, and "
                "say it is general background, not something from this case (for example, \"In general, ...\"). "
                "Explain the term or state the general fact only: do not name possible causes of this case's "
                "problem, do not say what this case's data means or points to, and do not suggest a check. If you "
                "cannot answer without doing one of those, say it is something to work out from the case's data.")
        if qs:
            body += " Their question: " + " / ".join(f'"{q}"' for q in qs)
    elif m == Move.deflect_probe:
        qs = [r.content for r in records if r.record_id in p["question_ids"]]
        body = "Turn the novice's question back to them with a probe; do not answer it."
        if qs:
            body += " Their question: " + " / ".join(f'"{q}"' for q in qs)
    elif m in (Move.check_result, Move.check_menu, Move.not_recorded):
        body = "Reply to the check requests:\n" + "\n".join(f"- {_reply(d, r)}" for r in p["replies"])
    elif m == Move.hint:
        body = f"Give hint level {p['level']}: {p['text']}"
        if p.get("starting"):
            body = f"Give this hint now, after their commitment (hint level {p['level']}): {p['text']}"
        if "released_check_id" in p:
            body += f"\nRelease this check result with the hint:\n- {_check(d, d.checks[p['released_check_id']])}"
        qs = [r.content for r in records if r.record_id in p.get("question_ids", [])]
        if qs:  # U1: a question about the case asked this turn is acknowledged, not answered
            body = ("First acknowledge their question in a few words without answering it (it is theirs to work "
                    "out from the data); then the hint. Their question: " + " / ".join(f'"{q}"' for q in qs)
                    + "\n" + body)
    elif m == Move.survival_prompt:
        body = f"Ask the survival question: {p['survival_question']}"
        if p.get("answered") and not p.get("committed"):
            body += " They have answered; ask them to commit: keep, change or drop their explanation."
    elif m == Move.reveal:
        stage = d.stage(p["stage_id"])
        recs = [d.records[r] for r in p["record_ids"]]
        before, after = expert_sequence(d, stage)
        novice = [d.checks[c].name for c in state.stage_checks[stage.stage_id]]
        intro = ("Reveal what the expert did at this point, with source and confidence. Do not call it the "
                 "correct answer: say what the expert did and how well it is supported.")
        if "part" in p:
            intro = f"Part {p['part']} of {p['parts']} of the combined reveal. " + intro
        lines = [intro, "Expert's records for this stage:"]
        lines += [f"- {_record(r)}" for r in recs]
        lines.append("Expert's checks in this stretch: " + ("; ".join(before) or "(none)"))
        if after:
            lines.append("Expert's checks after the turning point: " + "; ".join(after))
        lines.append("Novice's checks in this stage: " + ("; ".join(novice) or "(none)"))
        body = "\n".join(lines)
        shown = [r.record_id for r in recs]
    elif m == Move.reflect_prompt:
        body = ("Ask where the novice's thinking split from the expert's, and which check they would do "
                "differently.")
    elif m == Move.close and p.get("partial"):
        body = _with_question(p, records, (
            f'Close this part of the case without saying how it ends. Say, as written: "{PARTIAL_CLOSE}" '
            "Then ask the novice for a short summary of how the problem changed for them so far."))
    elif m == Move.close:
        ids = [*p["outcome_ids"], *p["open_question_ids"], *p["reflection_ids"]]
        lines = [("Close the case: the outcome, open questions and the expert's retrospective. Then ask the "
                  "novice for a short summary of how the problem changed.")]
        lines += [f"- {_record(d.records[r])}" for r in ids]
        body = _with_question(p, records, "\n".join(lines))
        shown = ids
    elif m == Move.model_step:
        lines = [(f"Walkthrough step {p['step']} of {p['of']}: tell the novice what the expert did next, in this "
                  "order: what they checked and found, what they thought, and what they did, with source and "
                  "confidence. Annotate the reasoning only with what these records say (the expert's hypotheses, "
                  "cues and turning point); do not add reasons they don't give, and don't ask the novice to "
                  "solve anything. End by inviting a question or a message to go on."),
                 "This step's records:"]
        lines += [f"- {_released_line(d, i)}" for i in p["ids"]]
        body = _with_question(p, records, "\n".join(lines))
        shown = [i for i in p["ids"] if i in d.records]
    elif m == Move.ack and p.get("time_up"):
        body = ("Tell the novice, in one sentence and without judging, that the time for this part of the case "
                "is up and the case moves on.")
    elif m == Move.ack:
        body = ("Acknowledge the novice's message in a few words. This is an assessment: no coaching, so no "
                "hints, no probing questions, no comments on their reasoning and no answers.")
        if p["declined"]:
            body += " They asked for help, an answer or information: say that isn't available in the assessment."
        if p["held_requests"]:
            body += (" They asked for: " + "; ".join(f'"{h["query"]}"' for h in p["held_requests"])
                     + ". Say the result comes once they have committed to a view.")
        body += (" Then say you are waiting for them to commit to a view: what the problem is and what explains it."
                 if p["expecting"] == "commitment" else " Then say they can ask for any check they want.")
    elif m == Move.end:
        body = "Thank the novice. The session is over."
    elif m == Move.redirect:
        body = "Briefly bring the novice back to the case."
    else:
        raise ValueError(f"the gate has no rendering for move {m.value}")
    return f"### {m.value}\n{body}", shown


def _with_question(p: dict, records: list[NoviceRecord], body: str) -> str:
    """Modeling mode: a question is answered from what the novice has been shown, before the step."""
    if not p.get("question"):
        return body
    qs = [r.content for r in records if r.record_id in p.get("question_ids", [])]
    ask = ("First answer the novice's question, using only the items and records in 'Released so far'. If the "
           "answer isn't there, say the walkthrough hasn't reached it yet or the case doesn't record it.")
    if qs:
        ask += " Their question: " + " / ".join(f'"{q}"' for q in qs)
    return ask + "\nThen:\n" + body


# ---------------------------------------------------------------------------
# what the novice has been shown (also the leak checker's allowed texts)
# ---------------------------------------------------------------------------


def released_texts(data: LessonData, state: LearnerState) -> list[str]:
    """The released items, check results and revealed records so far, rendered as in the context."""
    return [_released_line(data, rid) for rid in state.released_ids]


def hint_text(data: LessonData, state: LearnerState) -> str | None:
    """The current stage's hint text at the current level (1-3), once it has been given. No hint is
    given in the frame phase (Q15), so a stage that starts above level 0 (fading, T7) has its starting
    hint only from the move after the commit (Q40 1a)."""
    level = state.hint_level[state.stage_id]
    if state.phase in (Phase.brief, Phase.frame):
        return None
    if 1 <= level <= HINT_MAX_BEFORE_REVEAL:
        return data.stage(state.stage_id).hint_ladder.text(level)
    return None


# ---------------------------------------------------------------------------
# context
# ---------------------------------------------------------------------------


_MODE_NOTE = {
    Mode.model: ("Modeling: you are walking a new learner through the expert's investigation of this case. "
                 "Show and explain what the moves give you; the learner is not asked to solve the case."),
    Mode.assessment: ("Assessment: coaching is off. Give data and check results as written, ask the prompts in "
                      "the moves, and nothing else: no hints, no probing, no feedback."),
}


def build_context(decision: Decision, state: LearnerState, data: LessonData, open_items: list[LedgerItem],
                  records: list[NoviceRecord], turns: list, raw_turns_in_memory: int,
                  summary: str = memory.NO_SUMMARY) -> GateContext:
    """`state` is the learner state after the decision was applied."""
    parts = ["## Mode", _MODE_NOTE[state.mode]] if state.mode in _MODE_NOTE else []
    parts.append("## Moves")
    shown: list[str] = []
    for step in decision.moves:
        text, ids = _move(data, step, state, records)
        parts.append(text)
        shown += ids

    released = [rid for rid in state.released_ids]
    lines = [f"{n}. {_released_line(data, rid)}" for n, rid in enumerate(released, start=1)]
    parts += ["## Released so far", "\n".join(lines) if lines else "(nothing yet)"]
    shown += [rid for rid in released if rid in data.records]

    # U1: the current frame is up to date; the summary may be a few turns old, so it comes second.
    summary_line = f"Summary (may be older; where it differs from the current frame, the current frame is right): {summary}"
    parts += ["## Memory", "Current frame (up to date):", memory.current_frame(records), summary_line,
              "Open items:", memory.open_items(open_items),
              "Last turns:", memory.raw_turns(turns, raw_turns_in_memory)]

    hint = hint_text(data, state)
    if hint is not None:
        parts += ["## Current hint", f"Level {state.hint_level[state.stage_id]}: {hint}"]

    if any(s.move in (Move.reveal, Move.reflect_prompt) for s in decision.moves):
        parts += ["## Novice's frame history", memory.frame_history(records)]

    return GateContext(decision.move_names, "\n".join(parts), sorted(set(shown) - {NONE}))
