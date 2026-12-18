"""T8: the combined report of an end-to-end run (capture recovery, the lesson, tutor metrics, costs).

Built from the run folder: the capture part is the harness report written when capture finished (it
needs the per-round snapshots), the lesson part is read from the lesson file and the compile report,
and the session part is rebuilt from tutor.db with T5's `tutor sim-report` code, so its numbers are
counted as at T5. `e2e report` can write it again at any time without LLM calls. P4 adds the follow-up
rounds (`e2e follow-up`) to §4 and their costs to §5.
"""

from __future__ import annotations

import json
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
from e2e.pipeline import (
    CAPTURE_REPORT,
    Factories,
    FollowUpPhase,
    Run,
    SimsPhase,
    latest_compile,
    shown,
)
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


def _split(conn: sqlite3.Connection, models: ModelsConfig, after: int | None, up_to: int | None) -> dict:
    """Capture-side calls in a call_id range: the system's and the measuring instrument's (harness.*)."""
    out = defaultdict(lambda: [0, 0.0])
    for r in cost_report(conn, models, after_call_id=after, up_to_call_id=up_to)["rows"]:
        side = out["instrument" if r["agent"].startswith("harness.") else "system"]
        side[0] += r["calls"]
        side[1] += r["cost_usd"] or 0.0
    return out


def _costs(run: Run, models: ModelsConfig) -> list[tuple[str, int, float]]:
    """(phase, calls, USD) rows, in the order the phases ran (a follow-up round after its set)."""
    rows: list[tuple[str, int, float]] = []
    s = run.state
    cap = connect(run.capture_db, read_only=True) if s.capture and run.capture_db.exists() else None
    tut = connect(run.tutor_db, read_only=True) if run.tutor_db.exists() else None
    try:
        if cap is not None:
            first = _split(cap, models, None, s.capture.last_call_id)
            rows += [("Capture: the capture agent", *first["system"]),
                     ("Capture: the harness (synthetic expert's passage choice, answer-key scoring)",
                      *first["instrument"])]
        if tut is None:
            return rows
        if s.compile:
            rep = cost_report(tut, models, after_call_id=s.compile.first_call_id, up_to_call_id=s.compile.last_call_id)
            rows.append(("Compile", sum(r["calls"] for r in rep["rows"]), rep["total_cost_usd"]))
        sets = session_sets(run)
        for n, sims in enumerate(sets, 1):
            rep = cost_report(tut, models, after_call_id=sims.first_call_id, up_to_call_id=sims.last_call_id or None)
            tutor = [r for r in rep["rows"] if r["agent"] != SIM_AGENT]
            sim = [r for r in rep["rows"] if r["agent"] == SIM_AGENT]
            label = f"Sessions, set {n}{_version_note(sims)}" if len(sets) > 1 or s.follow_ups else "Sessions"
            rows.append((f"{label}: the tutor", sum(r["calls"] for r in tutor),
                         sum(r["cost_usd"] or 0.0 for r in tutor)))
            rows.append((f"{label}: the simulated novice", sum(r["calls"] for r in sim),
                         sum(r["cost_usd"] or 0.0 for r in sim)))
            for f in (f for f in s.follow_ups if f.after_set == n):
                if cap is not None and f.capture_last_call_id:
                    part = _split(cap, models, f.capture_first_call_id, f.capture_last_call_id)
                    rows += [(f"Follow-up {f.number}: the capture agent", *part["system"]),
                             (f"Follow-up {f.number}: the harness (synthetic expert, answer-key scoring)",
                              *part["instrument"])]
                if f.compile:
                    rep = cost_report(tut, models, after_call_id=f.tutor_first_call_id,
                                      up_to_call_id=f.compile.last_call_id)
                    rows.append((f"Follow-up {f.number}: request export and recompile",
                                 sum(r["calls"] for r in rep["rows"]), rep["total_cost_usd"]))
    finally:
        for conn in (cap, tut):
            if conn is not None:
                conn.close()
    return rows


def _lesson_part(run: Run, lesson: Lesson, problems: list[str]) -> list[str]:
    s = run.state
    review = s.review
    status = ("reviewed and approved by you" + (f" (version {review.lesson_version})" if review else "")
              if lesson.reviewed else "**not reviewed**" + (" (the run allowed an unreviewed lesson)"
                                                             if s.allow_unreviewed else ""))
    report_path = latest_compile(run)[1]
    again = (f" Recompiled after follow-up round {s.follow_ups[-1].number} (§4)."
             if s.follow_ups and s.follow_ups[-1].compile and not s.follow_ups[-1].compile.error else "")
    out = ["## 2. The lesson", "",
           (f"`{lesson.lesson_id}` v{lesson.version}, compiled from case `{lesson.case_id}` by T6's compiler: "
            f"{status}. File: `{shown(run.lesson_path)}`; full compile report: "
            f"`{shown(report_path)}`.{again}"),
           "", "| Stage | Turning point | Trigger | Trigger check | Checks | Frame before | Frame after |",
           "| --- | --- | --- | --- | ---: | --- | --- |"]
    for st in lesson.stages:
        trig = next((c for c in st.requestable_checks if c.is_trigger), None)
        out.append(f"| {st.stage_id} | {st.turning_point_record_id} | {st.rubric.trigger_record_id} | "
                   f"{_escape(trig.name) if trig else '–'} | {len(st.requestable_checks)} | "
                   f"{_escape(st.rubric.frame_before, 120)} | {_escape(st.rubric.frame_after, 120)} |")
    compile_text = _read(report_path)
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
    earlier = run.state.earlier_sims
    if not s or not s.sessions or not run.tutor_db.exists():
        why = "Not run: the lesson fails its structural checks (see the summary)." if problems else "Not run yet."
        if earlier and run.tutor_db.exists():
            why = (f"Set {len(earlier) + 1} (lesson v{lesson.version}): {why[0].lower()}{why[1:]} Earlier set(s), "
                   "kept in `run.json` and `tutor.db` and counted in §5: " + "; ".join(
                       f"set {n}{_version_note(e)}, {len(e.sessions)} sessions, turning-point outcomes "
                       + _outcomes_text(run, e) for n, e in enumerate(earlier, 1)) + ".")
        return ["## 3. Simulated sessions", "", why]
    store = TutorStore.open(run.tutor_db)
    try:
        ours = {x.session_id for x in s.sessions}
        metrics = [run_metrics(store, lesson, r, models, db=run.tutor_db.stem) for r in store.sim_runs()
                   if r["session_id"] in ours]
        outcomes = Counter(OUTCOME_SHORT.get(o["outcome"], o["outcome"])
                           for sid in ours for o in store.tp_outcomes(sid))
    finally:
        store.conn.close()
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


def session_sets(run: Run) -> list[SimsPhase]:
    return [*run.state.earlier_sims, *([run.state.sims] if run.state.sims else [])]


def follow_up_rows(run: Run, lesson: Lesson, sims: SimsPhase | None = None) -> list[dict]:
    """The novices' "not recorded" requests of a session set (default: the current one), grouped by request
    text (case and spacing ignored)."""
    sims = sims or run.state.sims
    if not sims or not run.tutor_db.exists():
        return []
    persona = {x.session_id: x.persona for x in sims.sessions}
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


def _replies(run: Run, sims: SimsPhase) -> list[sqlite3.Row]:
    ours = {x.session_id for x in sims.sessions}
    conn = sqlite3.connect(f"file:{run.tutor_db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        return [r for r in conn.execute("SELECT * FROM handler_replies ORDER BY reply_id") if r["session_id"] in ours]
    finally:
        conn.close()


def answered_by_follow_up(run: Run, lesson: Lesson, sims: SimsPhase, phase: FollowUpPhase) -> list[dict]:
    """Check replies in a set that gave a result drawn on a record the follow-up round's answers created."""
    created = {rid for qa in phase.questions for rid in qa.created}
    sources = {c.check_id: (c.name, set(c.source_record_ids)) for st in lesson.stages for c in st.requestable_checks}
    out = []
    for r in _replies(run, sims) if created and run.tutor_db.exists() else []:
        if r["kind"] != "result":
            continue
        for cid in json.loads(r["check_ids"]):
            name, rids = sources.get(cid, ("", set()))
            if rids & created:
                out.append({"session_id": r["session_id"], "request": r["check_query"], "check": name,
                            "records": sorted(rids & created)})
    return out


def _sets_table(run: Run, lesson: Lesson) -> list[str]:
    sets = session_sets(run)
    after = {f.after_set: f for f in run.state.follow_ups}
    head = ("| Set | Lesson version | Sessions | \"Not recorded\" requests | Distinct requests | Sessions with any | "
            "Follow-up round after it |")
    out = [head, "| --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for n, sims in enumerate(sets, 1):
        rows = follow_up_rows(run, lesson, sims)
        conn = sqlite3.connect(f"file:{run.tutor_db}?mode=ro", uri=True)
        try:
            ours = [x.session_id for x in sims.sessions]
            with_any = conn.execute(
                f"SELECT COUNT(DISTINCT session_id) FROM unmatched_requests WHERE session_id IN "
                f"({','.join('?' * len(ours))})", ours).fetchone()[0] if ours else 0
        finally:
            conn.close()
        f = after.get(n)
        out.append(f"| {n} | {sims.lesson_version or '–'} | {len(sims.sessions)} | {sum(g['times'] for g in rows)} | "
                   f"{len(rows)} | {with_any} | {f'round {f.number}' if f else '–'} |")
    return out


def _follow_up_round(run: Run, lesson: Lesson, f: FollowUpPhase) -> list[str]:
    out = [f"### Follow-up round {f.number} (after set {f.after_set}, lesson v{f.lesson_version_before})", ""]
    out.append(f"`tutor requests` grouped set {f.after_set}'s {f.requests} \"not recorded\" request(s) into "
               f"{f.groups} group(s) (`{shown(run.folder / f.requests_file)}`). `capture requests` added the file "
               f"as input {f.input_id or '–'}, opening {len(f.gaps_opened)} `novice_request` gap(s)"
               + (f"; the follow-up round asked {len(f.questions)} question(s)" if f.round_done else "")
               + (f", {f.rejected_questions} rejected" if f.rejected_questions else "")
               + (f" ({f.skipped})" if f.skipped else "") + ".")
    if f.questions:
        out += ["", "| Question | Request group | The synthetic expert's answer | Records |",
                "| --- | --- | --- | --- |"]
        for qa in f.questions:
            answer = ("not answered yet" if not qa.answered else
                      "\"I don't recall that.\"" if qa.passage_id == "none" else f"passage `{qa.passage_id}`")
            out.append(f"| {qa.question_id}: {_escape(qa.question, 200)} | `{qa.group_key}` | {answer} | "
                       f"{', '.join(qa.created) or '–'} |")
    if f.capture_last_call_id:
        gained = [i for i in f.recovered_after if i not in f.recovered_before]
        lost = [i for i in f.recovered_before if i not in f.recovered_after]
        out += ["", f"Answer-key recovery (C6's measure): {len(f.recovered_before)} → {len(f.recovered_after)} of "
                f"{f.hidden_items} hidden items" + (f"; newly recovered: {', '.join(gained)}" if gained else "")
                + (f"; no longer recovered: {', '.join(lost)}" if lost else "") + "."]
    c = f.compile
    if c and c.error:
        out += ["", f"The recompile failed: {_escape(c.error)}. The lesson is unchanged."]
    elif c:
        text = (f"Recompiled as v{f.lesson_version_before + 1}: {c.stages} stage(s), {c.checks} checks, "
                f"{c.problems} structural problem(s) at the compile, {c.flags} flag(s) for the reviewer. Compile "
                f"report `{shown(run.folder / f.compile_report)}`; changes from v{f.lesson_version_before} "
                f"(kept as `{shown(run.folder / f.previous_lesson)}`): `{shown(run.folder / f.lesson_diff)}`.")
        out += ["", text]
    for old in f.superseded:
        out += ["", f"An earlier compile of v{f.lesson_version_before + 1} ({old.compile.checks} checks, "
                f"{old.compile.flags} flag(s)) was replaced before any session ran on it"
                + (f" ({_escape(old.reason)})" if old.reason else "")
                + f"; its lesson, compile report and diff are in `{shown(run.folder / old.folder)}`."]
    sets = session_sets(run)
    if c and not c.error and len(sets) > f.after_set:
        nxt = sets[f.after_set]
        hits = answered_by_follow_up(run, lesson, nxt, f) if nxt.lesson_version == lesson.version else []
        out += ["", f"In set {f.after_set + 1}, {len(hits)} check request(s) got a result drawn on a record the "
                "follow-up answers created" + (":" if hits else ".")]
        out += [f"- {h['session_id']}: \"{_escape(h['request'], 120)}\" → {_escape(h['check'])} "
                f"({', '.join(h['records'])})" for h in hits]
    return out


def _follow_up_part(run: Run, lesson: Lesson) -> list[str]:
    rows = follow_up_rows(run, lesson)
    s = run.state
    out = ["## 4. Follow-up questions for the expert", "",
           ("What the simulated novices asked for that the case does not record (\"not recorded\" replies), "
            "grouped by request. `e2e follow-up` (P4) sends a finished set's requests back to the synthetic "
            "expert: one `novice_request` gap per group of similar requests, one follow-up round of questions on "
            "those gaps only, the answers merged, and the lesson recompiled as the next version. Closest check = "
            "the lesson's check nearest the request, with its embedding score."), ""]
    current = f"set {len(s.earlier_sims) + 1}" if s.earlier_sims or s.follow_ups else "the sessions"
    out += [f"Requests in {current}:", ""]
    if not rows:
        out += ["None." if s.sims else "No sessions in this set yet."]
    else:
        out += ["| Request | Times | Personas | Stage | Closest check |", "| --- | ---: | --- | --- | --- |"]
        for g in rows:
            out.append(f"| {_escape(g['request'], 140)} | {g['times']} | "
                       f"{', '.join(f'{p} {n}' for p, n in g['personas'].most_common())} | "
                       f"{', '.join(sorted(g['stages']))} | {_escape(g['closest'])} |")
    if s.follow_ups or s.earlier_sims:
        out += ["", "\"Not recorded\" requests by session set:", "", *_sets_table(run, lesson)]
    for f in s.follow_ups:
        out += ["", *_follow_up_round(run, lesson, f)]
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
        c = s.compile if s.compile.error else latest_compile(run)[0]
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
    for f in s.follow_ups:
        answered = sum(qa.answered and qa.passage_id != "none" for qa in f.questions)
        summary.append(f"- **Follow-up round {f.number}** (after set {f.after_set}): {f.groups} request group(s) → "
                       f"{len(f.gaps_opened)} gap(s) → {len(f.questions)} question(s), {answered} answered from the "
                       f"story; {sum(len(qa.created) for qa in f.questions)} record(s) added; recovery "
                       f"{len(f.recovered_before)} → {len(f.recovered_after)}/{f.hidden_items}"
                       + (f"; lesson recompiled as v{f.lesson_version_before + 1}" if f.compile and not f.compile.error
                          else "") + " (§4).")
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
