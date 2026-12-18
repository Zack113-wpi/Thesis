"""What a reviewer looks at before `tutor lesson approve` (P2).

`stage_start_flags` is the flag for the Q49 pattern: context released before a check can be asked for
(in the brief or at a stage start) that came from the same answer as that check's observations. In
the T8 lesson, R24-R26 ("throttled back for days" and its reasons) came from the answer that also gave
the flow reading, and released at the stage start they gave the new frame away. The compiler adds
the flag to its report; it is a flag for the reviewer, not a rule (Q55 a).

Only answers count. An answer is the expert's reply to one follow-up question, so what it holds was
told together. A document or transcript holds a whole account, and sharing one says nothing.

`review_sheet` renders one lesson for review: the structural checks, these flags and the late-check
flag, then the brief and each stage as the novice and the classifier would meet them, and a checklist.
"""

from __future__ import annotations

from pathlib import Path

from capture.retrieval import CaptureReader, InputKind, RecordView, UnknownCaseError
from tutor.lesson import Lesson, ReleasedItem, RequestableCheck, Stage, check_lesson


def stage_start_flags(lesson: Lesson, records: dict[str, RecordView]) -> list[str]:
    """One flag per released item (brief or stage start) that came from the same answer as a check the
    novice can only ask for later: a check of the item's own stage or of a later one."""
    out = []
    released: list[tuple[str, int, ReleasedItem]] = [("the brief", 0, i) for i in lesson.brief.released]
    released += [(f"stage {s.stage_id}'s start", k, i)
                 for k, s in enumerate(lesson.stages) for i in s.released_at_start]
    for where, first_stage, item in released:
        rec = records.get(item.source_record_id)
        if rec is None or rec.input_kind != InputKind.answer:
            continue
        same = [(check, rid) for stage in lesson.stages[first_stage:] for check in stage.requestable_checks
                for rid in check.source_record_ids
                if rid in records and records[rid].input_id == rec.input_id and rid != rec.record_id]
        if not same:
            continue
        checks = ", ".join(dict.fromkeys(f"{c.check_id} ({rid})" for c, rid in same))
        out.append(f"{rec.record_id}, released at {where} (item {item.item_id}), came from the same answer "
                   f"({rec.input_id}) as check {checks}. The expert may have learned it from that check: if it "
                   "points to the next frame, move it into the check's result (as Q49 did).")
    return out


def late_check_flags(stage: Stage, records: dict[str, RecordView]) -> list[str]:
    """Checks whose records come after the stage's turning point in the case (the compiler's flag)."""
    tp = records.get(stage.turning_point_record_id)
    if tp is None:
        return []
    out = []
    for c in stage.requestable_checks:
        late = [r for r in c.source_record_ids if r in records and records[r].sequence > tp.sequence]
        if late:
            out.append(f"Check {c.check_id} ({', '.join(late)}) comes after turning point {tp.record_id} in the case, "
                       f"but the novice can ask for it before stage {stage.stage_id}'s turning point. Hold it back if "
                       "it gives the turning point away.")
    return out


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def _rec(records: dict[str, RecordView], rid: str) -> str:
    r = records.get(rid)
    if r is None:
        return f"{rid} (not in the case)"
    return f"{rid} ({r.item_type.value}, {r.input_kind.value} {r.input_id}): \"{_cell(r.content)}\""


def _items(items: list[ReleasedItem], records: dict[str, RecordView]) -> list[str]:
    if not items:
        return ["None."]
    rows = ["| Item | Text shown | Record | From |", "| --- | --- | --- | --- |"]
    for i in items:
        r = records.get(i.source_record_id)
        src = f"{r.input_kind.value} {r.input_id}" if r else "?"
        rows.append(f"| {i.item_id} | {_cell(i.text)} | {i.source_record_id} | {src} |")
    return rows


def _checks(checks: list[RequestableCheck], tp: RecordView | None, records: dict[str, RecordView]) -> list[str]:
    rows = ["| Check | Name the novice sees (aliases) | Result text | Records | Trigger |",
            "| --- | --- | --- | --- | --- |"]
    for c in checks:
        recs = []
        for rid in c.source_record_ids:
            r = records.get(rid)
            note = "" if r is None or tp is None or r.sequence <= tp.sequence else ", after the turning point"
            recs.append(f"{rid} ({r.input_kind.value} {r.input_id}{note})" if r else f"{rid} (?)")
        aliases = f" ({', '.join(c.aliases)})" if c.aliases else ""
        rows.append(f"| {c.check_id} | **{_cell(c.name)}**{_cell(aliases)} | {_cell(c.result_text)} | "
                    f"{'; '.join(recs)} | {'yes' if c.is_trigger else ''} |")
    return rows


CHECKLIST = [
    "Nothing in the brief or at a stage start gives the next frame away (T8 §9: R24–R26).",
    "No check name says what changed or names the next frame (T8 §11: \"Vibration after valve opening\").",
    "The trigger check is the observation that changed the expert's mind.",
    ("A check that comes after the turning point in the case doesn't give the turning point away; hold it back "
     "if it does (T8: the throttle test)."),
    "Result texts are data with no interpretation, and each carries the right source and confidence.",
    "The hints climb from general to specific, and none states the expert's frame after.",
    "The frame before, frame after and acceptable alternatives are what the classifier should match.",
]


def review_sheet(lesson: Lesson, reader: CaptureReader, lesson_path: str, capture_db: str,
                 compile_report: str | None = None) -> str:
    """A markdown review sheet for one lesson, read against its case."""
    try:
        records = {r.record_id: r for r in reader.get_timeline(lesson.case_id)}
    except UnknownCaseError:
        records = {}
    problems = check_lesson(lesson, reader)
    flags = stage_start_flags(lesson, records)
    late = [f for s in lesson.stages for f in late_check_flags(s, records)]
    status = "reviewed" if lesson.reviewed else "NOT reviewed"
    found = f" ({len(records)} records)." if records else " (case NOT FOUND)."
    checks = sum(len(s.requestable_checks) for s in lesson.stages)
    report = (f"- Compile report: `{compile_report}` (its \"For the reviewer\" flags, including the LLM's choices "
              "and the similarity hits, are not repeated here).") if compile_report else \
        "- No compile report found (a hand-built lesson, or compiled elsewhere)."
    count = "none." if not flags else f"{len(flags)}:"
    out = [f"# Review sheet: {lesson.lesson_id} v{lesson.version}", "",
           f"- Lesson file `{lesson_path}` ({status}); case `{lesson.case_id}`, read from `{capture_db}`{found}",
           (f"- {len(lesson.stages)} stage(s), {checks} checks, {len(lesson.brief.released)} brief items, "
            f"{len(lesson.excluded)} records excluded."),
           report, "", "## Checks before approval", "",
           f"**Structural checks:** {'all pass.' if not problems else f'{len(problems)} problem(s):'}"]
    out += [f"- {p}" for p in problems]
    out += ["", f"**Released context from the same answer as a later check (P2):** {count}"]
    out += [f"- {f}" for f in flags]
    out += ["", f"**Checks from after the turning point:** {'none.' if not late else f'{len(late)}:'}"]
    out += [f"- {f}" for f in late]
    out += ["", "**To check by reading:**"] + [f"- [ ] {c}" for c in CHECKLIST]
    out += ["", "## Brief (shown at the session start)", ""] + _items(lesson.brief.released, records)
    for s in lesson.stages:
        tp = records.get(s.turning_point_record_id)
        r = s.rubric
        out += ["", f"## Stage {s.stage_id}", "",
                f"- **Turning point:** {_rec(records, s.turning_point_record_id)}",
                f"- **Frame before:** {_cell(r.frame_before)}",
                f"- **Trigger:** {_rec(records, r.trigger_record_id)}",
                f"- **Frame after:** {_cell(r.frame_after)}",
                f"- **Behaviour change:** {_cell(r.behavior_change)}",
                f"- **Acceptable alternative frames:** {'; '.join(_cell(a) for a in r.acceptable_alternative_frames) or 'none'}",
                f"- **Survival question:** {_cell(r.survival_question)}",
                "", "**Released at the stage start:**", ""] + _items(s.released_at_start, records)
        out += ["", "**Checks the novice can ask for:**", ""] + _checks(s.requestable_checks, tp, records)
        out += ["", "**Hints:**"] + [f"{n}. {_cell(s.hint_ladder.text(n))}" for n in (1, 2, 3)]
        held = ", ".join(s.held_back_record_ids) or "none"
        out += ["", f"**Held back until the reveal:** {len(s.held_back_record_ids)} records: {held}."]
    c = lesson.closing
    closing = (f"- Closing: outcomes {', '.join(c.outcome_ids) or 'none'}; open questions "
               f"{', '.join(c.open_question_ids) or 'none'}; reflections {', '.join(c.reflection_ids) or 'none'}.")
    terms = ", ".join(lesson.key_terms) or "none"
    out += ["", "## Closing and exclusions", "", closing,
            f"- Key terms (kept out of everything the novice sees before a reveal): {terms}."]
    out += [f"- Excluded {e.record_id}: {_cell(e.reason)}" for e in lesson.excluded]
    out += ["", "When it reads right: `tutor lesson approve " + lesson_path + f" --capture-db {capture_db}`."]
    return "\n".join(out) + "\n"


def find_compile_report(lesson_id: str, reports_dir: str | Path = "reports") -> str | None:
    """The newest committed compile report for the lesson (`reports/*compile_<lesson_id>.md`), if any."""
    found = sorted(Path(reports_dir).glob(f"*compile_{lesson_id}.md"))
    return f"{Path(reports_dir).name}/{found[-1].name}" if found else None


def local_compile_report(lesson_path: str | Path, version: int) -> Path | None:
    """A compile report next to the lesson file, as an end-to-end run folder keeps them (P4): the one for
    this version (`compile_report_v<n>.md`), else `compile_report.md`."""
    folder = Path(lesson_path).parent
    for name in (f"compile_report_v{version}.md", "compile_report.md"):
        if (folder / name).exists():
            return folder / name
    return None
