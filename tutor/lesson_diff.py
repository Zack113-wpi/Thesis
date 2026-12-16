"""Compare two lessons of the same case, record by record (T6, Q31).

`tutor lesson diff <lesson> <other lesson>` prints the comparison as markdown. Records are matched by
ID, so both lessons must point into the same case. The report has:

- **Placement:** where each record goes in each lesson (brief, start of a stage, check, held back,
  closing, excluded), the records placed differently, and how many agree.
- **Stages and triggers:** per stage, the turning point, the rubric's trigger record and the trigger check.
- **Checks:** checks matched by a shared source record, with names and results side by side; checks
  with no counterpart.
- **Released texts:** the text each lesson shows for the same record.
- **Rubrics and hints:** side by side per stage.
- **Key terms:** in both, only in one, only in the other.
"""

from __future__ import annotations

from capture.retrieval import RecordView
from tutor.lesson import Lesson, RequestableCheck


def _cell(text: object, limit: int | None = None) -> str:
    text = " ".join(str(text).split()).replace("|", "\\|")
    return text if limit is None or len(text) <= limit else text[: limit - 1] + "…"


def _where(lesson: Lesson) -> dict[str, str]:
    """A readable place per record: "brief b3", "s1 start s1-1", "s1 check s1-alignment", "s2 held", ..."""
    labels: dict[str, str] = {}
    for i in lesson.brief.released:
        labels.setdefault(i.source_record_id, f"brief {i.item_id}")
    for s in lesson.stages:
        for i in s.released_at_start:
            labels.setdefault(i.source_record_id, f"{s.stage_id} start {i.item_id}")
        for c in s.requestable_checks:
            for rid in c.source_record_ids:
                labels.setdefault(rid, f"{s.stage_id} check {c.check_id}")
        for rid in s.held_back_record_ids:
            labels.setdefault(rid, f"{s.stage_id} held")
    for rid in lesson.closing.outcome_ids + lesson.closing.open_question_ids + lesson.closing.reflection_ids:
        labels.setdefault(rid, "closing")
    for e in lesson.excluded:
        labels.setdefault(e.record_id, "excluded")
    return labels


def _texts(lesson: Lesson) -> dict[str, str]:
    out = {i.source_record_id: i.text for i in lesson.brief.released}
    out |= {i.source_record_id: i.text for s in lesson.stages for i in s.released_at_start}
    return out


def _checks(lesson: Lesson) -> list[tuple[str, RequestableCheck]]:
    return [(s.stage_id, c) for s in lesson.stages for c in s.requestable_checks]


def diff_lessons(a: Lesson, b: Lesson, records: dict[str, RecordView] | None = None) -> str:
    records = records or {}
    out = [f"# Lesson diff: {a.lesson_id} and {b.lesson_id}", ""]
    if a.case_id != b.case_id:
        out += [(f"The lessons are for different cases ({a.case_id}, {b.case_id}); record IDs do not "
                 "correspond, so only the stages, checks, rubrics and key terms are compared."), ""]
    else:
        out += [(f"Case `{a.case_id}`. A = `{a.lesson_id}` (v{a.version}, reviewed: {str(a.reviewed).lower()}), "
                 f"B = `{b.lesson_id}` (v{b.version}, reviewed: {str(b.reviewed).lower()})."), ""]

    pa, pb = a.placements(), b.placements()
    wa, wb = _where(a), _where(b)
    ids = list(records) if records else sorted(set(pa) | set(pb), key=lambda r: (len(r), r))
    ids += [r for r in sorted(set(pa) | set(pb)) if r not in ids]
    same = [r for r in ids if pa.get(r) == pb.get(r)]
    out += ["## Placement", "",
            f"{len(same)} of {len(ids)} records are placed alike (same kind and stage; check and item IDs aside).", ""]
    differ = [r for r in ids if pa.get(r) != pb.get(r)]
    if differ:
        out += ["| Record | Type | A | B | Content |", "| --- | --- | --- | --- | --- |"]
        for r in differ:
            rec = records.get(r)
            out.append(f"| {r} | {rec.item_type.value if rec else ''} | {wa.get(r, '(not used)')} | "
                       f"{wb.get(r, '(not used)')} | {_cell(rec.content, 90) if rec else ''} |")
        out.append("")

    out += ["## Stages and triggers", "",
            "| Stage | Turning point (A / B) | Trigger record (A / B) | Trigger check A | Trigger check B |",
            "| --- | --- | --- | --- | --- |"]
    for k in range(max(len(a.stages), len(b.stages))):
        sa = a.stages[k] if k < len(a.stages) else None
        sb = b.stages[k] if k < len(b.stages) else None

        def trig(s):
            c = next((c for c in s.requestable_checks if c.is_trigger), None) if s else None
            return f"{c.check_id} ({', '.join(c.source_record_ids)})" if c else "-"

        out.append(f"| {k + 1} | {sa.turning_point_record_id if sa else '-'} / {sb.turning_point_record_id if sb else '-'} "
                   f"| {sa.rubric.trigger_record_id if sa else '-'} / {sb.rubric.trigger_record_id if sb else '-'} "
                   f"| {trig(sa)} | {trig(sb)} |")

    ca, cb = _checks(a), _checks(b)
    out += ["", "## Checks", "", "Matched by a shared source record.", "",
            "| A check | B check | A name | B name | A result | B result |", "| --- | --- | --- | --- | --- | --- |"]
    matched_b: set[str] = set()
    for sid, c in ca:
        other = next(((s2, c2) for s2, c2 in cb if set(c.source_record_ids) & set(c2.source_record_ids)), None)
        if other:
            matched_b.add(other[1].check_id)
            out.append(f"| {c.check_id} ({', '.join(c.source_record_ids)}) | {other[1].check_id} "
                       f"({', '.join(other[1].source_record_ids)}) | {_cell(c.name)} | {_cell(other[1].name)} "
                       f"| {_cell(c.result_text)} | {_cell(other[1].result_text)} |")
        else:
            out.append(f"| {c.check_id} ({', '.join(c.source_record_ids)}) | - | {_cell(c.name)} | | "
                       f"{_cell(c.result_text)} | |")
    for sid, c in cb:
        if c.check_id not in matched_b:
            out.append(f"| - | {c.check_id} ({', '.join(c.source_record_ids)}) | | {_cell(c.name)} | | "
                       f"{_cell(c.result_text)} |")

    ta, tb = _texts(a), _texts(b)
    both = [r for r in ids if r in ta and r in tb]
    out += ["", "## Released texts", "", f"{len(both)} records are released by both lessons.", ""]
    if both:
        out += ["| Record | A | B |", "| --- | --- | --- |"]
        out += [f"| {r} | {_cell(ta[r])} | {_cell(tb[r])} |" for r in both]

    out += ["", "## Rubrics and hints"]
    fields = [("Frame before", lambda s: s.rubric.frame_before), ("Frame after", lambda s: s.rubric.frame_after),
              ("Behavior change", lambda s: s.rubric.behavior_change),
              ("Alternative frames", lambda s: "; ".join(s.rubric.acceptable_alternative_frames)),
              ("Survival question", lambda s: s.rubric.survival_question),
              *((f"Hint {n}", lambda s, n=n: s.hint_ladder.text(n)) for n in (1, 2, 3))]
    for k in range(max(len(a.stages), len(b.stages))):
        sa = a.stages[k] if k < len(a.stages) else None
        sb = b.stages[k] if k < len(b.stages) else None
        out += ["", f"### Stage {k + 1}", "", "| Field | A | B |", "| --- | --- | --- |"]
        out += [f"| {name} | {_cell(get(sa)) if sa else '-'} | {_cell(get(sb)) if sb else '-'} |" for name, get in fields]

    ka, kb = {t.lower(): t for t in a.key_terms}, {t.lower(): t for t in b.key_terms}
    out += ["", "## Key terms", "",
            "- In both: " + (", ".join(ka[t] for t in ka if t in kb) or "none"),
            "- Only in A: " + (", ".join(ka[t] for t in ka if t not in kb) or "none"),
            "- Only in B: " + (", ".join(kb[t] for t in kb if t not in ka) or "none")]
    return "\n".join(out) + "\n"
