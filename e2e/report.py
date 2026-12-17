"""T8: the combined report of an end-to-end run (capture recovery, the lesson, tutor metrics, costs).

Built from the run folder: the capture part is the harness report written when capture finished (it
needs the per-round snapshots), the lesson part is read from the lesson file and the compile report,
and the session part is rebuilt from tutor.db with T5's `tutor sim-report` code, so its numbers are
counted as at T5. `e2e report` can write it again at any time without LLM calls.
"""

from __future__ import annotations

import re
import sqlite3
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

from capture.retrieval import CaptureReader
from core.config import REPO_ROOT
from core.costs import cost_report
from core.db import connect
from core.model_config import ModelsConfig, load_models_config
from e2e.pipeline import CAPTURE_REPORT, COMPILE_REPORT, Factories, Run, shown
from tutor.lesson import Lesson, check_lesson, load_lesson
from tutor.sim import AGENT as SIM_AGENT
from tutor.sim_report import _escape, format_report, run_metrics
from tutor.store import TutorStore

OUTCOME_SHORT = {"reached_unprompted": "unprompted", "reached_with_help": "with help", "missed": "missed",
                 "cut_off": "cut off", "not_reached": "not reached"}


def demote(text: str, levels: int = 1) -> str:
    """Push every markdown heading down `levels` levels (outside code fences)."""
    out, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        out.append("#" * levels + line if not fenced and re.match(r"#{1,5} ", line) else line)
    return "\n".join(out)


def sections(text: str, titles: tuple[str, ...]) -> str:
    """The `## title` sections of a markdown text whose titles start with one of `titles`, in order."""
    parts = re.split(r"(?m)^(?=## )", text)
    return "\n".join(p.rstrip() + "\n" for p in parts if p.startswith("## ") and p[3:].startswith(titles))


def _usd(x: float | None) -> str:
    return "n/a" if x is None else (f"${x:.4f}" if x < 0.1 else f"${x:.2f}")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


# ---------------------------------------------------------------------------
# Parts
# ---------------------------------------------------------------------------


def _version_note(s) -> str:
    return f" (lesson v{s.lesson_version})" if s.lesson_version else ""


def _costs(run: Run, models: ModelsConfig) -> list[tuple[str, int, float]]:
    """(phase, calls, USD) rows."""
    rows: list[tuple[str, int, float]] = []
    if run.state.capture and run.capture_db.exists():
        conn = connect(run.capture_db, read_only=True)
        try:
            split = defaultdict(lambda: [0, 0.0])
            for r in cost_report(conn, models)["rows"]:
                side = split["instrument" if r["agent"].startswith("harness.") else "system"]
                side[0] += r["calls"]
                side[1] += r["cost_usd"] or 0.0
        finally:
            conn.close()
        rows += [("Capture: the capture agent", *split["system"]),
                 ("Capture: the harness (synthetic expert's passage choice, answer-key scoring)", *split["instrument"])]
    if run.tutor_db.exists():
        conn = connect(run.tutor_db, read_only=True)
        try:
            c = run.state.compile
            if c:
                rep = cost_report(conn, models, after_call_id=c.first_call_id, up_to_call_id=c.last_call_id)
                rows.append(("Compile", sum(r["calls"] for r in rep["rows"]), rep["total_cost_usd"]))
            sets = [*run.state.earlier_sims, *([run.state.sims] if run.state.sims else [])]
            for n, s in enumerate(sets, 1):
                rep = cost_report(conn, models, after_call_id=s.first_call_id,
                                  up_to_call_id=s.last_call_id or None)
                tutor = [r for r in rep["rows"] if r["agent"] != SIM_AGENT]
                sim = [r for r in rep["rows"] if r["agent"] == SIM_AGENT]
                label = f"Sessions, set {n}{_version_note(s)}" if len(sets) > 1 else "Sessions"
                rows.append((f"{label}: the tutor", sum(r["calls"] for r in tutor),
                             sum(r["cost_usd"] or 0.0 for r in tutor)))
                rows.append((f"{label}: the simulated novice", sum(r["calls"] for r in sim),
                             sum(r["cost_usd"] or 0.0 for r in sim)))
        finally:
            conn.close()
    return rows


def _lesson_part(run: Run, lesson: Lesson, problems: list[str]) -> list[str]:
    s = run.state
    review = s.review
    status = ("reviewed and approved by you" + (f" (version {review.lesson_version})" if review else "")
              if lesson.reviewed else "**not reviewed** (the run allowed an unreviewed lesson)")
    out = ["## 2. The lesson", "",
           (f"`{lesson.lesson_id}` v{lesson.version}, compiled from case `{lesson.case_id}` by T6's compiler: "
            f"{status}. File: `{shown(run.lesson_path)}`; full compile report: "
            f"`{shown(run.folder / COMPILE_REPORT)}`."),
           "", "| Stage | Turning point | Trigger | Trigger check | Checks | Frame before | Frame after |",
           "| --- | --- | --- | --- | ---: | --- | --- |"]
    for st in lesson.stages:
        trig = next((c for c in st.requestable_checks if c.is_trigger), None)
        out.append(f"| {st.stage_id} | {st.turning_point_record_id} | {st.rubric.trigger_record_id} | "
                   f"{_escape(trig.name) if trig else '–'} | {len(st.requestable_checks)} | "
                   f"{_escape(st.rubric.frame_before, 120)} | {_escape(st.rubric.frame_after, 120)} |")
    compile_text = _read(run.folder / COMPILE_REPORT)
    picked = sections(compile_text, ("For the reviewer",))
    if picked:
        out += ["", demote(picked, 1).rstrip()]
    out += ["", "### Structural checks", "",
            "Run on the lesson as it is now (it may have been edited and rules may have changed since the compile): "
            + ("all pass." if not problems else f"{len(problems)} problem(s).")]
    out += [f"- {_escape(p)}" for p in problems]
    return out


def structural_problems(run: Run, lesson: Lesson) -> list[str]:
    """The lesson's structural problems now (the file may have changed since the compile)."""
    if not run.capture_db.exists():
        return []
    with CaptureReader(run.capture_db) as reader:
        return [str(p) for p in check_lesson(lesson, reader)]


def _outcomes_text(run: Run, s) -> str:
    store = TutorStore.open(run.tutor_db)
    try:
        c = Counter(OUTCOME_SHORT.get(o["outcome"], o["outcome"]) for x in s.sessions for o in store.tp_outcomes(x.session_id))
    finally:
        store.conn.close()
    return ", ".join(f"{k} {v}" for k, v in c.most_common()) or "none"


def _sessions_part(run: Run, lesson: Lesson, models: ModelsConfig, problems: list[str]) -> list[str]:
    s = run.state.sims
    if not s or not s.sessions or not run.tutor_db.exists():
        return ["## 3. Simulated sessions", "",
                "Not run: the lesson fails its structural checks (see the summary)." if problems else "Not run yet."]
    store = TutorStore.open(run.tutor_db)
    try:
        ours = {x.session_id for x in s.sessions}
        metrics = [run_metrics(store, lesson, r, models, db=run.tutor_db.stem) for r in store.sim_runs()
                   if r["session_id"] in ours]
        outcomes = Counter(OUTCOME_SHORT.get(o["outcome"], o["outcome"])
                           for sid in ours for o in store.tp_outcomes(sid))
    finally:
        store.conn.close()
    earlier = run.state.earlier_sims
    sets_note = ([f"Session set {len(earlier) + 1}{_version_note(s)}. Earlier set(s), kept in `run.json` and "
                  f"`tutor.db` and counted in §5: " + "; ".join(
                      f"set {n}{_version_note(e)}, {len(e.sessions)} sessions, turning-point outcomes "
                      + _outcomes_text(run, e) for n, e in enumerate(earlier, 1)) + ".", ""] if earlier else [])
    head = ["## 3. Simulated sessions", "", *sets_note,
            (f"{len(s.sessions)} coach-mode sessions: {', '.join(run.state.personas)} × "
             f"{run.state.sessions_per_persona} (Q47 a), with T5's harness. Turning-point outcomes over all stages: "
             + (", ".join(f"{k} {v}" for k, v in outcomes.most_common()) or "none") + ".")]
    body = format_report(metrics, lesson, [])
    return head + ["", demote(body, 1).strip()]


def follow_up_rows(run: Run, lesson: Lesson) -> list[dict]:
    """The novices' "not recorded" requests, grouped by request text (case and spacing ignored)."""
    if not run.state.sims or not run.tutor_db.exists():
        return []
    persona = {x.session_id: x.persona for x in run.state.sims.sessions}
    checks = {c.check_id: c.name for st in lesson.stages for c in st.requestable_checks}
    conn = sqlite3.connect(f"file:{run.tutor_db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = [r for r in conn.execute("SELECT * FROM unmatched_requests ORDER BY id") if r["session_id"] in persona]
    finally:
        conn.close()
    groups: dict[str, dict] = {}
    for r in rows:
        key = " ".join(r["check_query"].lower().split())
        g = groups.setdefault(key, {"request": r["check_query"], "times": 0, "personas": Counter(), "stages": set(),
                                    "best": (r["best_check_id"], r["best_score"])})
        g["times"] += 1
        g["personas"][persona[r["session_id"]]] += 1
        g["stages"].add(r["stage_id"])
        if r["best_score"] > g["best"][1]:
            g["best"] = (r["best_check_id"], r["best_score"])
    out = sorted(groups.values(), key=lambda g: (-g["times"], g["request"].lower()))
    for g in out:
        cid, score = g["best"]
        g["closest"] = f"{checks.get(cid, cid)} ({score:.2f})" if cid and cid != "none" else "–"
    return out


def _follow_up_part(run: Run, lesson: Lesson) -> list[str]:
    rows = follow_up_rows(run, lesson)
    out = ["## 4. Follow-up questions for the expert", "",
           ("What the simulated novices asked for that the case does not record (\"not recorded\" replies), "
            "grouped by request. The spec says these become follow-up questions for the capture side later; "
            "sending them back to the synthetic expert would need a new input path into the question loop, so "
            "that is left for after T8. Closest check = the lesson's check nearest the request, with its "
            "embedding score."), ""]
    if not rows:
        return out + ["None."]
    out += ["| Request | Times | Personas | Stage | Closest check |", "| --- | ---: | --- | --- | --- |"]
    for g in rows:
        out.append(f"| {_escape(g['request'], 140)} | {g['times']} | "
                   f"{', '.join(f'{p} {n}' for p, n in g['personas'].most_common())} | "
                   f"{', '.join(sorted(g['stages']))} | {_escape(g['closest'])} |")
    return out


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


def _now_and_then(now: int, at_compile: int, unit: str) -> str:
    """A count in the lesson as it is now, and the compile's count when the review changed it."""
    return f"{now} {unit}" + ("" if now == at_compile else f" ({at_compile} at the compile)")


def combined_report(run: Run, models: ModelsConfig | None = None) -> str:
    models = models or load_models_config()
    s = run.state
    lesson = load_lesson(run.lesson_path) if run.lesson_path.exists() else None
    unreviewed = lesson is not None and s.sims is not None and s.review is not None and not s.review.reviewed
    today = datetime.now(UTC).date().isoformat()
    title = f"# T8 end-to-end run: {s.scenario_name} ({today})"
    out = [title + (" — LESSON NOT REVIEWED (--allow-unreviewed)" if unreviewed else ""), ""]
    costs = _costs(run, models)
    total = sum(c for _, _, c in costs)
    system = sum(c for name, _, c in costs if "harness" not in name and "simulated novice" not in name)
    out += ["**Setup**",
            f"- Run folder `{shown(run.folder)}` (`run.json` records each phase), started {s.created}.",
            f"- Scenario `{s.scenario}`, case `{s.case_id}`, {s.rounds} question round(s) (the C6 harness).",
            (f"- Lesson `{s.lesson_id}` compiled into the run folder; sessions: {', '.join(s.personas)} × "
             f"{s.sessions_per_persona}, coach mode" + (f", at most {s.max_turns} novice turns" if s.max_turns else "")
             + "."), ""]
    summary = ["## Summary", ""]
    if s.capture:
        c = s.capture
        summary.append(f"- **Capture:** {c.recovered_by_round[-1]}/{c.hidden_items} hidden items recovered after "
                       f"{c.rounds} round(s) (by round: {' → '.join(map(str, c.recovered_by_round))}), "
                       f"{c.questions} questions asked. Recovered: {', '.join(c.recovered_items) or 'none'}.")
    problems: list[str] = []
    if s.compile:
        c = s.compile
        problems = structural_problems(run, lesson) if lesson is not None and not c.error else []
        summary.append(f"- **Lesson:** compile failed: {c.error}" if c.error else
                       f"- **Lesson:** {_now_and_then(len(lesson.stages) if lesson else c.stages, c.stages, 'stage(s)')}, "
                       + _now_and_then(sum(len(st.requestable_checks) for st in lesson.stages) if lesson else c.checks,
                                       c.checks, "checks")
                       + f", {c.flags} flag(s) for the reviewer; "
                       f"structural checks: {len(problems) or 'all'} {'problem(s)' if problems else 'pass'} now "
                       f"({c.problems} at the compile); "
                       + ("reviewed by you." if lesson and lesson.reviewed else "not reviewed."))
    if problems and not (s.sims and s.sims.sessions):
        summary.append(f"- **Stopped before the sessions:** the lesson fails {len(problems)} structural check(s); "
                       "fix the file, approve it, then resume: " + "; ".join(f"`{_escape(p)}`" for p in problems))
    if s.sims and s.sims.sessions:
        stops = Counter(x.stop_reason for x in s.sims.sessions)
        summary.append(f"- **Sessions:** {len(s.sims.sessions)} ({', '.join(f'{k} {v}' for k, v in stops.items())})"
                       + (f"; this is set {len(s.earlier_sims) + 1}{_version_note(s.sims)}, earlier set(s) in §3."
                          if s.earlier_sims else "."))
    if lesson is not None and s.sims:
        n = sum(g["times"] for g in follow_up_rows(run, lesson))
        summary.append(f"- **Not recorded:** {n} request(s) the case does not answer (§4).")
    summary.append(f"- **Cost:** {_usd(total)} in all; the system itself (capture agent, compiler, tutor) "
                   f"{_usd(system)}, the rest is the measuring instruments (§5).")
    out += summary + [""]

    capture_text = _read(run.folder / CAPTURE_REPORT)
    out += ["## 1. Capture", ""]
    if capture_text:
        body = capture_text.split("\n", 1)[1] if capture_text.startswith("# ") else capture_text
        out += [f"The C6 harness report for this run (also in `{shown(run.folder / CAPTURE_REPORT)}`).", "",
                demote(body.strip(), 1), ""]
    else:
        out += ["Not run yet.", ""]
    if lesson is not None:
        out += _lesson_part(run, lesson, problems) + [""]
        out += _sessions_part(run, lesson, models, problems) + [""]
        out += _follow_up_part(run, lesson) + [""]
    out += ["## 5. Cost per phase", "", "| Phase | Calls | Cost |", "| --- | ---: | ---: |"]
    out += [f"| {name} | {calls} | {_usd(usd)} |" for name, calls, usd in costs]
    out += [f"| **Total** | {sum(n for _, n, _ in costs)} | **{_usd(total)}** |", "",
            "Estimated from logged tokens and the prices in `config/models.yaml` (unverified).", ""]
    return "\n".join(out)


def default_report_path() -> Path:
    return REPO_ROOT / "reports" / f"t8_{datetime.now(UTC).date().isoformat()}_e2e.md"


def write_combined_report(run: Run, factories: Factories | None = None, path: Path | None = None,
                          remember: bool = True) -> Path:
    """Write the report. With `remember`, run.json keeps the path for later phases; `e2e report --out`
    writes a one-off copy and leaves it unchanged."""
    path = Path(path) if path else (REPO_ROOT / run.state.report if run.state.report else default_report_path())
    path.write_text(combined_report(run), encoding="utf-8")
    if remember:
        run.state.report = shown(path)
        run.save()
    return path
