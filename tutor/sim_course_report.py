"""T7 report: what the multi-session simulations in one or more tutor databases show (Q41).

One row per simulated session, in each learner's order: the sequencer's pick (step, lesson, stage
range, reason), the support fading set at the start (tier, starting hint level, probes before a hint,
flags), and what happened (turning-point outcomes, the highest hint level before each reveal, novice
turns, how the run stopped, cost). Per-session metrics come from T5's `run_metrics`, so outcomes and
hint levels are counted the same way. Also reported: whether the starting hint was given and which
checks the level-1 data hints released, read from the logged policy decisions.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from core.config import resolve_path
from core.model_config import ModelsConfig
from tutor.lesson import Lesson, load_lesson
from tutor.sim_report import RunMetrics, _escape, _fmt_usd, run_metrics
from tutor.store import TutorStore

OUTCOME_SHORT = {"reached_unprompted": "unprompted", "reached_with_help": "with help", "missed": "missed",
                 "cut_off": "cut off", "not_reached": "not reached"}


@dataclass
class SessionRow:
    db: str
    learner: str
    persona: str
    number: int  # the learner's session number
    session_id: str
    step: str
    lesson_id: str
    stages: str
    cross_case: bool
    reason: str
    support: dict
    metrics: RunMetrics
    starting_hint: bool = False
    data_hint_checks: list[str] = field(default_factory=list)

    @property
    def outcomes(self) -> list[tuple[str, str, int | None]]:
        """(stage_id, outcome, highest hint level before the reveal) for the stages in range."""
        return [(s.stage_id, s.outcome, s.max_hint) for s in self.metrics.stages if s.outcome != "not_in_range"]

    @property
    def usd(self) -> float:
        c = self.metrics.cost
        return c["tutor"].get("usd", 0.0) + c["sim"].get("usd", 0.0)


def _hint_moves(store: TutorStore, session_id: str) -> tuple[bool, list[str]]:
    starting, data = False, []
    for d in store.decisions(session_id):
        for m in json.loads(d["moves_json"]):
            if m["move"] != "hint":
                continue
            p = m["params"]
            starting |= bool(p.get("starting"))
            if p.get("level") == 1 and p.get("released_check_id"):
                data.append(p["released_check_id"])
    return starting, data


def collect_course(paths: list[Path], models: ModelsConfig, lessons_dir: str) -> list[SessionRow]:
    """Every simulated session that the sequencer picked, in the given databases."""
    lessons: dict[str, Lesson] = {}
    rows = []
    for path in paths:
        store = TutorStore.open(path)
        try:
            rows += _collect_db(store, path, models, lessons_dir, lessons)
        finally:
            store.conn.close()
    return rows


def _collect_db(store: TutorStore, path: Path, models: ModelsConfig, lessons_dir: str,
                lessons: dict[str, Lesson]) -> list[SessionRow]:
    rows = []
    runs = {r["session_id"]: r for r in store.sim_runs()}
    learners = sorted({p["learner_id"] for p in store.conn.execute("SELECT learner_id FROM sequencer_picks")})
    for learner in learners:
        for n, pick in enumerate(store.picks(learner), start=1):
            sid = pick["session_id"]
            if sid not in runs:
                continue
            lesson = lessons.setdefault(pick["lesson_id"], load_lesson(resolve_path(lessons_dir)
                                                                       / f"{pick['lesson_id']}.json"))
            metrics = run_metrics(store, lesson, runs[sid], models, db=path.stem)
            n_stages = len(lesson.stages)
            start, end = pick["start_stage"], (n_stages - 1 if pick["end_stage"] < 0 else pick["end_stage"])
            stages = ("whole" if start == 0 and end == n_stages - 1 else
                      f"stage {start + 1}" if start == end else f"stages {start + 1}–{end + 1}")
            starting, data = _hint_moves(store, sid)
            rows.append(SessionRow(path.stem, learner, runs[sid]["persona"], n, sid, pick["step"],
                                   pick["lesson_id"], stages, bool(pick["cross_case"]), pick["reason"],
                                   json.loads(pick["support_json"]), metrics, starting, data))
    return rows


def _outcome_text(row: SessionRow) -> str:
    return "; ".join(f"{OUTCOME_SHORT.get(o, o)} (hint {h if h is not None else '–'})" for _, o, h in row.outcomes)


def _tier_text(s: dict) -> str:
    flags = [f for f, on in (("data hints", s.get("data_hints")), ("open probes", s.get("open_probes")),
                             ("explain", s.get("explain_reasoning"))) if on]
    return f"{s.get('tier', 'default')} · L{s['start_hint_level']} · P{s['probes_before_hint']}" + (
        f" · {', '.join(flags)}" if flags else "")


def format_course_report(rows: list[SessionRow], header: list[str]) -> str:
    out = [*header, ""]
    by_learner: dict[str, list[SessionRow]] = defaultdict(list)
    for r in rows:
        by_learner[r.learner].append(r)
    learners = sorted(by_learner, key=lambda name: (by_learner[name][0].persona, name))

    # -- summary ---------------------------------------------------------------------------------
    outcomes = Counter(o for r in rows for _, o, _ in r.outcomes)
    steps = Counter(r.step for r in rows)
    tiers = Counter(r.support.get("tier", "default") for r in rows)
    usd = sum(r.usd for r in rows)
    def counts(c: Counter, short: bool = False) -> str:
        return ", ".join(f"{OUTCOME_SHORT.get(k, k) if short else k} {v}" for k, v in sorted(c.items()))
    tutor_usd = sum(r.metrics.cost["tutor"].get("usd", 0.0) for r in rows)
    sim_usd = sum(r.metrics.cost["sim"].get("usd", 0.0) for r in rows)
    per_session = _fmt_usd(usd / len(rows)) if rows else "–"
    out += ["## Summary", "",
            f"- {len(learners)} simulated learner(s), {len(rows)} session(s). Steps: {counts(steps)}.",
            f"- Turning-point outcomes: {counts(outcomes, short=True)}.",
            f"- Support tier at session start: {counts(tiers)}.",
            f"- Stop reasons: {counts(Counter(r.metrics.stop_reason for r in rows))}.",
            (f"- Cost: {_fmt_usd(usd)} in all (tutor {_fmt_usd(tutor_usd)}, simulated novice {_fmt_usd(sim_usd)}); "
             f"{per_session} per session."), ""]

    # -- starting hint level by session ---------------------------------------------------------------
    most = max((len(v) for v in by_learner.values()), default=0)
    out += ["## Starting support by session", "",
            ("Tier and starting hint level (L) at each session's start, set by fading from the learner's last "
             "finished sessions. S = supported, D = default, I = independent."), "",
            "| Learner | Persona | " + " | ".join(f"#{n}" for n in range(1, most + 1)) + " |",
            "| --- | --- | " + " | ".join("---" for _ in range(most)) + " |"]
    for name in learners:
        cells = [f"{r.support.get('tier', 'default')[0].upper()} L{r.support['start_hint_level']}"
                 for r in by_learner[name]]
        out.append(f"| {name} | {by_learner[name][0].persona} | " + " | ".join(cells + [""] * (most - len(cells)))
                   + " |")
    out.append("")

    # -- outcomes by step ---------------------------------------------------------------------------------
    out += ["## Outcomes by plan step", "", "| Step | Sessions | Unprompted | With help | Missed | Cut off |",
            "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for step in ("anchor", "differs_from", "similar_to", "return", "remedial"):
        rs = [r for r in rows if r.step == step]
        if not rs:
            continue
        c = Counter(o for r in rs for _, o, _ in r.outcomes)
        out.append(f"| {step} | {len(rs)} | {c['reached_unprompted']} | {c['reached_with_help']} | {c['missed']} | "
                   f"{c['cut_off']} |")
    out.append("")

    # -- outcomes by tier ---------------------------------------------------------------------------------
    out += ["## Outcomes by starting tier", "",
            "| Tier | Sessions | Unprompted | With help | Missed | Cut off | Starting hint given | Data hints |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for tier in ("supported", "default", "independent"):
        rs = [r for r in rows if r.support.get("tier", "default") == tier]
        if not rs:
            continue
        c = Counter(o for r in rs for _, o, _ in r.outcomes)
        out.append(f"| {tier} | {len(rs)} | {c['reached_unprompted']} | {c['reached_with_help']} | {c['missed']} | "
                   f"{c['cut_off']} | {sum(r.starting_hint for r in rs)} | {sum(len(r.data_hint_checks) for r in rs)} |")
    out.append("")

    # -- per learner ------------------------------------------------------------------------------------
    out += ["## Each learner's sessions", ""]
    for name in learners:
        rs = by_learner[name]
        out += [f"### {name} ({rs[0].persona}, `{rs[0].db}`)", "",
                "| # | Session | Step | Lesson | Support at start | Outcome (highest hint) | Turns | Stop | Cost |",
                "| ---: | --- | --- | --- | --- | --- | ---: | --- | ---: |"]
        for r in rs:
            lesson = f"{r.lesson_id} ({r.stages})" + (" · cross-case question" if r.cross_case else "")
            extra = []
            if r.starting_hint:
                extra.append("starting hint given")
            if r.data_hint_checks:
                extra.append("data hint: " + ", ".join(r.data_hint_checks))
            outcome = _outcome_text(r) + (f" · {'; '.join(extra)}" if extra else "")
            out.append(f"| {r.number} | {r.session_id} | {r.step} | {lesson} | {_tier_text(r.support)} | {outcome} | "
                       f"{r.metrics.novice_turns} | {r.metrics.stop_reason} | {_fmt_usd(r.usd)} |")
        out.append("")
        out.append("Why each pick:")
        out += [f"{r.number}. {_escape(r.reason)}" for r in rs]
        out.append("")
    return "\n".join(out)
