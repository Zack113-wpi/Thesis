"""Lesson script: the spec's schema (Part B) and its structural checks (T1).

A lesson is JSON, one file per lesson: `data/lessons/<lesson_id>.json`. It points into one
captured case by record ID, and `check_lesson` reads that case through `capture.retrieval`,
the tutor's only way into capture data.

`check_lesson` returns a list of `Problem`s; an empty list means the lesson passes. Codes:

| Code | The lesson fails when |
| --- | --- |
| `trigger_count` | a stage does not have exactly one check with `is_trigger: true` |
| `key_term` | a key term appears in text the novice sees before a reveal: brief and stage-start items, check names and results, hint texts, survival questions |
| `unknown_case` | the lesson's case is not in the capture database |
| `unknown_record` | a referenced record ID is not a record of the lesson's case |
| `duplicate_id` | a stage, check or released-item ID is used twice |
| `wrong_type` | a stage's turning point is not a `turning_point`, a rubric trigger not a `cue`, or a closing ID not an `outcome`, `open_question` or `reflection` |
| `trigger_mismatch` | the rubric's trigger is not the turning point's own trigger, or the trigger check's record is neither the trigger cue nor linked to it while another check's record is (Q48) |
| `turning_point_not_held_back` | a stage's turning point is not in its `held_back_record_ids` |
| `released_too_early` | a record held back in stage k is the source of a brief item, or of an item or check of stage k or earlier |
| `tags_mismatch` | a released item's source, confidence or status, or a check's source or confidence, differs from its record's current value |
| `stage_order` | stages are not in the timeline order of their turning points |
| `unassigned_record` | a record of the case is neither used by the lesson (released, requestable, held back, rubric or closing) nor in `excluded` (spec; Q29) |
| `excluded_used` | a record in `excluded` is also used by the lesson |
| `trigger_position` | Q30: a stage whose turning point's own trigger is unknown has a rubric trigger that does not lie between the previous turning point and its own |

The first three are the checks T1 names. `unassigned_record` is the spec's compiler check ("every
case record is released, requestable, held back, or explicitly excluded with a reason"). The others
are cheap consistency checks on the same data.

Q30 (2026-12-16): when a turning point's own trigger is `unknown`, the rubric's trigger may be a
`cue`, `observation` or `evidence` record before the turning point, and the trigger check need not be
linked to it. `wrong_type` and `trigger_mismatch` relax only for such stages.

Q48 (2026-12-17): when the turning point's trigger is known but no check of the stage is the trigger
cue or linked to it, the trigger check may be any of the stage's own checks (the compiler's LLM picks
it, the compile report flags it, and the reviewer decides). If some check is linked, the trigger check
must be one of those, as before.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from capture.retrieval import (
    UNKNOWN,
    CaptureReader,
    Confidence,
    ItemType,
    RecordView,
    Source,
    Status,
    UnknownCaseError,
    UnknownRecordError,
)

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]  # never blank


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Schema (field names as in the spec)
# ---------------------------------------------------------------------------


class ReleasedItem(_Strict):
    """Neutral data shown to the novice, tagged with its record's source, confidence and status."""

    item_id: Text
    text: Text
    source: Source
    confidence: Confidence
    status: Status
    source_record_id: Text


class RequestableCheck(_Strict):
    """A check the novice can ask for by name or alias. `result_text` is neutral data. Its source and
    confidence are those of `source_record_id`; `more_source_record_ids` are the other records its
    result draws on (an action's other observations, Q29)."""

    check_id: Text
    name: Text
    aliases: list[Text]
    result_text: Text
    source: Source
    confidence: Confidence
    source_record_id: Text
    is_trigger: bool
    more_source_record_ids: list[Text] = Field(default_factory=list)

    @property
    def source_record_ids(self) -> list[str]:
        return [self.source_record_id, *self.more_source_record_ids]


class Rubric(_Strict):
    """For the classifier and the reveal only; never shown before the reveal."""

    frame_before: Text
    trigger_record_id: Text
    frame_after: Text
    behavior_change: Text
    acceptable_alternative_frames: list[Text]
    survival_question: Text


class HintLadder(_Strict):
    """Hint texts for levels 1-3, under the JSON keys "1", "2" and "3". Level 0 is an open probe
    and level 4 the reveal, so neither has lesson text."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    level_1: Text = Field(alias="1")
    level_2: Text = Field(alias="2")
    level_3: Text = Field(alias="3")

    def text(self, level: int) -> str:
        return {1: self.level_1, 2: self.level_2, 3: self.level_3}[level]


class Stage(_Strict):
    stage_id: Text
    turning_point_record_id: Text
    released_at_start: list[ReleasedItem]
    requestable_checks: list[RequestableCheck]
    held_back_record_ids: list[Text]
    rubric: Rubric
    hint_ladder: HintLadder


class Brief(_Strict):
    released: list[ReleasedItem]


class Closing(_Strict):
    outcome_ids: list[Text]
    open_question_ids: list[Text]
    reflection_ids: list[Text]


class Excluded(_Strict):
    """A case record the lesson leaves out, and why (Q29)."""

    record_id: Text
    reason: Text


class Lesson(_Strict):
    lesson_id: Text
    case_id: Text
    version: int = Field(ge=1)
    reviewed: bool
    key_terms: list[Text]
    brief: Brief
    stages: list[Stage] = Field(min_length=1)  # one per turning point, in order
    closing: Closing
    excluded: list[Excluded] = Field(default_factory=list)  # Q29: records left out, with a reason

    def novice_text_before_reveal(self) -> Iterator[tuple[str, str]]:
        """(where, text) for everything the novice can see before a stage's reveal."""
        for item in self.brief.released:
            yield f"brief · item {item.item_id}", item.text
        for stage in self.stages:
            at = f"stage {stage.stage_id}"
            for item in stage.released_at_start:
                yield f"{at} · item {item.item_id}", item.text
            for check in stage.requestable_checks:
                yield f"{at} · check {check.check_id} · name", check.name
                yield f"{at} · check {check.check_id} · result", check.result_text
            for level in (1, 2, 3):
                yield f"{at} · hint {level}", stage.hint_ladder.text(level)
            yield f"{at} · survival question", stage.rubric.survival_question

    def referenced_record_ids(self) -> set[str]:
        """Every record ID the lesson uses: released, requestable, held back, rubric and closing."""
        ids = {item.source_record_id for item in self.brief.released}
        for stage in self.stages:
            ids |= {stage.turning_point_record_id, stage.rubric.trigger_record_id, *stage.held_back_record_ids}
            ids |= {item.source_record_id for item in stage.released_at_start}
            ids |= {rid for check in stage.requestable_checks for rid in check.source_record_ids}
        return ids | {*self.closing.outcome_ids, *self.closing.open_question_ids, *self.closing.reflection_ids}

    def placements(self) -> dict[str, tuple[str, int | None]]:
        """Where each record goes: (kind, stage index) with kind `brief`, `start`, `check`, `held`,
        `closing` or `excluded`; the stage index is None for brief, closing and excluded. A record
        used twice keeps its first place (`check_lesson` reports such lessons)."""
        out: dict[str, tuple[str, int | None]] = {}
        for item in self.brief.released:
            out.setdefault(item.source_record_id, ("brief", None))
        for k, stage in enumerate(self.stages):
            for item in stage.released_at_start:
                out.setdefault(item.source_record_id, ("start", k))
            for check in stage.requestable_checks:
                for rid in check.source_record_ids:
                    out.setdefault(rid, ("check", k))
            for rid in stage.held_back_record_ids:
                out.setdefault(rid, ("held", k))
        for rid in (*self.closing.outcome_ids, *self.closing.open_question_ids, *self.closing.reflection_ids):
            out.setdefault(rid, ("closing", None))
        for e in self.excluded:
            out.setdefault(e.record_id, ("excluded", None))
        return out


def load_lesson(path: str | Path) -> Lesson:
    """Read and validate a lesson file. The file must be named after its lesson_id."""
    p = Path(path)
    lesson = Lesson.model_validate_json(p.read_text(encoding="utf-8"))
    if p.stem != lesson.lesson_id:
        raise ValueError(f"{p.name} holds lesson {lesson.lesson_id!r}; name it {lesson.lesson_id}.json")
    return lesson


def save_lesson(lesson: Lesson, path: str | Path) -> None:
    """Write the lesson as JSON. Fields left at their default (an empty `excluded` or
    `more_source_record_ids`, added at T6) are omitted, so earlier lessons keep their shape. The folder
    is made if it doesn't exist (a new lessons folder for a new system)."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(lesson.model_dump(mode="json", by_alias=True, exclude_defaults=True), indent=2,
                      ensure_ascii=False)
    Path(path).write_text(text + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Key terms
# ---------------------------------------------------------------------------


def _normalize(text: str) -> str:
    text = re.sub(r"[\-‐‑‒–—_/]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def key_terms_in(text: str, key_terms: list[str]) -> list[str]:
    """The key terms that occur in `text`: case-insensitive, whole words, hyphens and spaces alike
    ("minimum flow" finds "Minimum-flow"), with an optional plural "s" or "es"."""
    norm = _normalize(text)
    return [term for term in key_terms
            if re.search(rf"(?<![a-z0-9]){re.escape(_normalize(term))}(?:e?s)?(?![a-z0-9])", norm)]


# ---------------------------------------------------------------------------
# Structural checks
# ---------------------------------------------------------------------------


class Problem(BaseModel):
    code: str
    where: str
    message: str

    def __str__(self) -> str:
        return f"[{self.code}] {self.where}: {self.message}"


def check_lesson(lesson: Lesson, reader: CaptureReader) -> list[Problem]:
    """Every structural problem in `lesson`, read against its case in the capture database."""
    problems = _duplicate_ids(lesson) + _trigger_counts(lesson) + _key_terms(lesson)
    try:
        records = {r.record_id: r for r in reader.get_timeline(lesson.case_id)}
    except UnknownCaseError:
        return problems + [Problem(code="unknown_case", where="lesson",
                                   message=f"case {lesson.case_id!r} is not in the capture database")]
    problems += _unknown_records(lesson, records, reader)
    problems += _types(lesson, records)
    problems += _triggers(lesson, records)
    problems += _held_back(lesson)
    problems += _tags(lesson, records)
    problems += _stage_order(lesson, records)
    problems += _coverage(lesson, records)
    return problems


def _duplicate_ids(lesson: Lesson) -> list[Problem]:
    kinds = {
        "stage": [s.stage_id for s in lesson.stages],
        "check": [c.check_id for s in lesson.stages for c in s.requestable_checks],
        "released item": [i.item_id for i in lesson.brief.released]
                         + [i.item_id for s in lesson.stages for i in s.released_at_start],
    }
    return [Problem(code="duplicate_id", where="lesson", message=f"{kind} ID {value!r} is used {n} times")
            for kind, values in kinds.items() for value, n in Counter(values).items() if n > 1]


def _trigger_counts(lesson: Lesson) -> list[Problem]:
    out = []
    for stage in lesson.stages:
        triggers = [c.check_id for c in stage.requestable_checks if c.is_trigger]
        if len(triggers) != 1:
            out.append(Problem(code="trigger_count", where=f"stage {stage.stage_id}",
                               message=f"{len(triggers)} trigger checks ({', '.join(triggers) or 'none'}); "
                                       "exactly one is needed"))
    return out


def _key_terms(lesson: Lesson) -> list[Problem]:
    return [Problem(code="key_term", where=where, message=f"key term {term!r} in {text!r}")
            for where, text in lesson.novice_text_before_reveal()
            for term in key_terms_in(text, lesson.key_terms)]


def _references(lesson: Lesson) -> Iterator[tuple[str, str]]:
    for item in lesson.brief.released:
        yield f"brief · item {item.item_id}", item.source_record_id
    for stage in lesson.stages:
        at = f"stage {stage.stage_id}"
        yield f"{at} · turning point", stage.turning_point_record_id
        yield f"{at} · rubric trigger", stage.rubric.trigger_record_id
        for item in stage.released_at_start:
            yield f"{at} · item {item.item_id}", item.source_record_id
        for check in stage.requestable_checks:
            for record_id in check.source_record_ids:
                yield f"{at} · check {check.check_id}", record_id
        for record_id in stage.held_back_record_ids:
            yield f"{at} · held back", record_id
    for name in ("outcome_ids", "open_question_ids", "reflection_ids"):
        for record_id in getattr(lesson.closing, name):
            yield f"closing · {name}", record_id
    for ex in lesson.excluded:
        yield "excluded", ex.record_id


def _unknown_records(lesson: Lesson, records: dict[str, RecordView], reader: CaptureReader) -> list[Problem]:
    out = []
    for where, record_id in _references(lesson):
        if record_id in records:
            continue
        try:
            [elsewhere] = reader.get_records([record_id])
            detail = f"it is a record of case {elsewhere.case_id!r}"
        except UnknownRecordError:
            detail = "no such record"
        out.append(Problem(code="unknown_record", where=where,
                           message=f"{record_id} is not a record of case {lesson.case_id!r} ({detail})"))
    return out


# Q30: the rubric trigger of a turning point whose own trigger is unknown may be one of these.
UNKNOWN_TRIGGER_TYPES = (ItemType.cue, ItemType.observation, ItemType.evidence)


def _trigger_unknown(stage: Stage, records: dict[str, RecordView]) -> bool:
    tp = records.get(stage.turning_point_record_id)
    return tp is not None and tp.item_type == ItemType.turning_point and tp.trigger == UNKNOWN


def _types(lesson: Lesson, records: dict[str, RecordView]) -> list[Problem]:
    expected: list[tuple[str, str, tuple[ItemType, ...]]] = []
    for stage in lesson.stages:
        expected.append((f"stage {stage.stage_id} · turning point", stage.turning_point_record_id,
                         (ItemType.turning_point,)))
        trigger_types = UNKNOWN_TRIGGER_TYPES if _trigger_unknown(stage, records) else (ItemType.cue,)
        expected.append((f"stage {stage.stage_id} · rubric trigger", stage.rubric.trigger_record_id, trigger_types))
    for name, item_type in (("outcome_ids", ItemType.outcome), ("open_question_ids", ItemType.open_question),
                            ("reflection_ids", ItemType.reflection)):
        expected += [(f"closing · {name}", record_id, (item_type,)) for record_id in getattr(lesson.closing, name)]
    return [Problem(code="wrong_type", where=where,
                    message=f"{record_id} is a {records[record_id].item_type.value}, not a "
                            f"{' or '.join(t.value for t in types)}")
            for where, record_id, types in expected
            if record_id in records and records[record_id].item_type not in types]


def _linked(a: RecordView, b_id: str) -> bool:
    return any(rel.target_id == b_id for rel in a.relations) or any(
        rel.source_record_id == b_id for rel in a.referenced_by)


def _check_linked(check: RequestableCheck, trigger_id: str, records: dict[str, RecordView]) -> bool:
    """The check's record is the trigger cue or linked to it (an unknown record never is)."""
    source = records.get(check.source_record_id)
    return source is not None and (source.record_id == trigger_id or _linked(source, trigger_id))


def _triggers(lesson: Lesson, records: dict[str, RecordView]) -> list[Problem]:
    out = []
    previous = None
    for stage in lesson.stages:
        at = f"stage {stage.stage_id}"
        trigger_id = stage.rubric.trigger_record_id
        tp = records.get(stage.turning_point_record_id)
        prev_tp, previous = previous, tp
        if tp is not None and tp.item_type == ItemType.turning_point and tp.trigger not in (UNKNOWN, trigger_id):
            out.append(Problem(code="trigger_mismatch", where=f"{at} · rubric trigger",
                               message=f"{trigger_id} is not the trigger of {tp.record_id} ({tp.trigger})"))
        if _trigger_unknown(stage, records):  # Q30: proposed by the compiler; it must lie in the stage
            trig = records.get(trigger_id)
            if trig is not None and not (trig.sequence < tp.sequence
                                         and (prev_tp is None or trig.sequence > prev_tp.sequence)):
                out.append(Problem(code="trigger_position", where=f"{at} · rubric trigger",
                                   message=f"{trigger_id} does not come after the previous turning point and "
                                           f"before {tp.record_id}"))
            continue  # the trigger check need not be linked to a proposed trigger
        if trigger_id not in records:
            continue
        if not any(_check_linked(c, trigger_id, records) for c in stage.requestable_checks):
            continue  # Q48: no check is linked to the cue; the trigger check may be any of the stage's own
        for check in stage.requestable_checks:
            if check.is_trigger and check.source_record_id in records \
                    and not _check_linked(check, trigger_id, records):
                out.append(Problem(code="trigger_mismatch", where=f"{at} · check {check.check_id}",
                                   message=f"the trigger check's record {check.source_record_id} is neither the "
                                           f"trigger cue {trigger_id} nor linked to it"))
    return out


def _held_back(lesson: Lesson) -> list[Problem]:
    out = []
    for k, stage in enumerate(lesson.stages):
        at = f"stage {stage.stage_id}"
        if stage.turning_point_record_id not in stage.held_back_record_ids:
            out.append(Problem(code="turning_point_not_held_back", where=at,
                               message=f"turning point {stage.turning_point_record_id} is not held back"))
        held = set(stage.held_back_record_ids)
        released = [(f"brief · item {i.item_id}", i.source_record_id) for i in lesson.brief.released]
        for earlier in lesson.stages[:k + 1]:
            released += [(f"stage {earlier.stage_id} · item {i.item_id}", i.source_record_id)
                         for i in earlier.released_at_start]
            released += [(f"stage {earlier.stage_id} · check {c.check_id}", rid)
                         for c in earlier.requestable_checks for rid in c.source_record_ids]
        out += [Problem(code="released_too_early", where=where,
                        message=f"{record_id} is held back until the reveal of stage {stage.stage_id}")
                for where, record_id in released if record_id in held]
    return out


def _tags(lesson: Lesson, records: dict[str, RecordView]) -> list[Problem]:
    out = []
    items = [(f"brief · item {i.item_id}", i) for i in lesson.brief.released]
    items += [(f"stage {s.stage_id} · item {i.item_id}", i) for s in lesson.stages for i in s.released_at_start]
    for where, item in items:
        record = records.get(item.source_record_id)
        if record is None:
            continue
        for tag in ("source", "confidence", "status"):
            if getattr(item, tag) != getattr(record, tag):
                out.append(Problem(code="tags_mismatch", where=where,
                                   message=f"{tag} is {getattr(item, tag).value}, but {record.record_id}'s is "
                                           f"{getattr(record, tag).value}"))
    for stage in lesson.stages:
        for check in stage.requestable_checks:
            record = records.get(check.source_record_id)
            if record is None:
                continue
            for tag in ("source", "confidence"):
                if getattr(check, tag) != getattr(record, tag):
                    out.append(Problem(code="tags_mismatch", where=f"stage {stage.stage_id} · check {check.check_id}",
                                       message=f"{tag} is {getattr(check, tag).value}, but {record.record_id}'s is "
                                               f"{getattr(record, tag).value}"))
    return out


def _stage_order(lesson: Lesson, records: dict[str, RecordView]) -> list[Problem]:
    tps = [(s.stage_id, records[s.turning_point_record_id]) for s in lesson.stages
           if s.turning_point_record_id in records]
    return [Problem(code="stage_order", where=f"stage {b_id}",
                    message=f"its turning point {b.record_id} comes before {a.record_id} (stage {a_id}) "
                            "in the case timeline")
            for (a_id, a), (b_id, b) in pairwise(tps) if b.sequence <= a.sequence]


def _coverage(lesson: Lesson, records: dict[str, RecordView]) -> list[Problem]:
    """Spec: every case record is released, requestable, held back, or explicitly excluded with a
    reason. The rubric's trigger and the closing IDs count as used."""
    used = lesson.referenced_record_ids()
    excluded = [ex.record_id for ex in lesson.excluded]
    out = [Problem(code="unassigned_record", where="lesson",
                   message=f"{rid} ({records[rid].item_type.value}) is not used by the lesson and not excluded")
           for rid in records if rid not in used and rid not in excluded]
    out += [Problem(code="excluded_used", where="excluded", message=f"{rid} is excluded but also used")
            for rid in excluded if rid in used]
    out += [Problem(code="duplicate_id", where="excluded", message=f"{rid} is excluded {n} times")
            for rid, n in Counter(excluded).items() if n > 1]
    return out
