"""Modeling mode's walkthrough plan (code): the expert's investigation cut into steps.

PLAN §6: "each novice turn advances `model_step`"; Q14: each step counts as a reveal of its expert
records. The plan is built once per session from the lesson and the capture timeline:

- The records are the lesson's, in timeline order, except the brief (already shown at the start)
  and the closing (shown by `close`).
- Each record is shown as what the lesson makes of it: a requestable check as its result, a
  stage-start item as its text, a held-back record as the record itself.
- A step ends after a record of a type in STEP_ENDS (the expert acted, decided, noticed a cue or
  reframed), so each step is "what the expert saw and thought, then what they did".
- Each step belongs to the stage whose stretch of the timeline holds its first record: after the
  previous stage's turning point, up to this stage's (the last stage runs to the end). A turning
  point always ends a step, so a step never spans two stages.

Where the walkthrough is: the first step whose IDs are not all in the learner state's
`released_ids`. Steps release their IDs, so the state needs no step counter of its own.
"""

from __future__ import annotations

from dataclasses import dataclass

from tutor.gate import LessonData

# Item types after which a step ends.
STEP_ENDS = frozenset({"action", "decision", "cue", "turning_point"})


@dataclass(frozen=True)
class ModelStep:
    number: int  # 1-based
    stage_index: int
    stage_id: str
    ids: tuple[str, ...]  # what the step releases: check IDs, item IDs and held-back record IDs
    record_ids: tuple[str, ...]  # the capture records behind them, in timeline order


def model_steps(data: LessonData) -> list[ModelStep]:
    lesson = data.lesson
    brief = {i.item_id for i in lesson.brief.released} | {i.item_id for i in lesson.stages[0].released_at_start}
    closing = {*lesson.closing.outcome_ids, *lesson.closing.open_question_ids, *lesson.closing.reflection_ids}
    held = {rid for s in lesson.stages for rid in s.held_back_record_ids}
    checks_by_record: dict[str, list[str]] = {}
    for c in data.checks.values():
        checks_by_record.setdefault(c.source_record_id, []).append(c.check_id)
    items_by_record: dict[str, list[str]] = {}
    for s in lesson.stages[1:]:
        for i in s.released_at_start:
            items_by_record.setdefault(i.source_record_id, []).append(i.item_id)

    tp_seq = [data.records[s.turning_point_record_id].sequence for s in lesson.stages]

    def stage_of(seq: int) -> int:
        return next((k for k, hi in enumerate(tp_seq) if seq <= hi), len(tp_seq) - 1)

    steps: list[ModelStep] = []
    ids: list[str] = []
    recs: list[str] = []
    for r in sorted(data.records.values(), key=lambda r: r.sequence):
        if r.record_id in closing:
            continue
        own = [*checks_by_record.get(r.record_id, []), *items_by_record.get(r.record_id, [])]
        if r.record_id in held:
            own.append(r.record_id)
        own = [i for i in own if i not in brief and i not in ids]
        if not own:
            continue
        ids += own
        recs.append(r.record_id)
        if r.item_type.value in STEP_ENDS:
            steps.append(_step(len(steps) + 1, ids, recs, data, stage_of))
            ids, recs = [], []
    if ids:
        steps.append(_step(len(steps) + 1, ids, recs, data, stage_of))
    return steps


def _step(number: int, ids: list[str], recs: list[str], data: LessonData, stage_of) -> ModelStep:
    k = stage_of(data.records[recs[0]].sequence)
    return ModelStep(number, k, data.lesson.stages[k].stage_id, tuple(ids), tuple(recs))


def next_step(steps: list[ModelStep], released_ids: list[str]) -> ModelStep | None:
    """The first step not yet fully shown, or None when the walkthrough is done."""
    shown = set(released_ids)
    return next((s for s in steps if not set(s.ids) <= shown), None)
