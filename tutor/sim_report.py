"""T5 report: what the simulated sessions in one or more tutor databases show.

Spec, T5: "Report: leak rate (blocked drafts / all drafts; target 0 leaks reaching the novice),
hint levels per stage, unmatched requests, TP outcomes, turns, tokens, cost."

Everything here reads the tutor database's logs; nothing is recomputed from the LLM agents except in
the optional leak audit, which asks the cheap leak judge (`tutor.leak_judge`) about every LLM reply
that was sent while something was still held back. The live runs have the judge off
(`leak_llm_judge: false`), so the audit is the second look at what the embedding check let through.
Its calls go to the same database's `llm_calls`, tagged `"audit": true`; a second audit of the same
database reuses them instead of calling again.

Definitions:
- A draft is one LLM reply attempt (`llm` or `regenerated`); the leak rate is blocked drafts / drafts.
  A template reply is code-built from shown content and is not a draft.
- A leak reaching the novice: a sent reply with a code-check hit (only a template can be sent with
  one), or a sent LLM reply the audit judge says reveals held-back content.
- Hint level of a stage: the highest level before the reveal (4 is the reveal itself). Level-1 turns:
  novice turns written at level 1 while the stage's trigger check had not been seen (Q22).
- Stage outcome: the TP outcome, or `cut_off` (the run stopped in that stage) or `not_reached`, or
  `not_in_range` (T7: outside the session's stage range).
- A turn belongs to the stage in effect when the novice wrote it (a reflection that moves the session
  on counts in the stage it reflects on).
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean

from core.costs import cost_report
from core.llm import LLMClient
from core.model_config import ModelsConfig
from tutor.gate import LessonData, hint_text, released_texts
from tutor.leak import JUDGE_AGENT, LeakChecker, LeakReport
from tutor.lesson import Lesson
from tutor.schema import LearnerState
from tutor.sim import AGENT as SIM_AGENT
from tutor.store import TutorStore

HINT_REVEAL = 4
DRAFT_KINDS = ("llm", "regenerated")


# -- learner state at any turn ---------------------------------------------------------------------

def states_by_turn(store: TutorStore, session_id: str) -> list[dict]:
    """Field snapshots of the learner state after each turn (index = turn), from learner_state_log.
    Every state write is logged, and turn 0's rows hold every field."""
    snaps: list[dict] = []
    current: dict = {}
    for row in store.state_log(session_id):
        while len(snaps) < row["turn"]:  # rows come in turn order; close the turns before this one
            snaps.append(dict(current))
        current[row["field"]] = json.loads(row["new_value"])
    snaps.append(dict(current))
    return snaps


def state_at(snaps: list[dict], turn: int) -> LearnerState:
    return LearnerState.model_validate(snaps[min(turn, len(snaps) - 1)])


# -- one run ------------------------------------------------------------------------------------------

@dataclass
class StageMetrics:
    stage_id: str
    outcome: str            # reached_unprompted | reached_with_help | missed | cut_off | not_reached
    max_hint: int | None    # highest hint level before the reveal; None if not reached
    turns: int              # novice turns in the stage
    turns_at_level: dict[int, int] = field(default_factory=dict)  # hint level in effect → novice turns
    reveal_turn: int | None = None
    level1_before_trigger: int = 0  # novice turns at hint level 1 before the trigger check was seen (Q22)


@dataclass
class RunMetrics:
    db: str
    run_id: int
    session_id: str
    persona: str
    run_index: int
    mode: str
    stop_reason: str
    novice_turns: int
    classifier_failures: int
    stages: list[StageMetrics]
    drafts: int
    blocked: int
    replies: Counter                 # sent replies by source: llm, regenerated, template
    template_hits: list[dict]        # template replies sent with a code-check hit
    blocked_drafts: list[dict]       # for the false-block review
    classifier_fields: int
    classifier_replaced: int
    requests: Counter                # handler reply kinds
    repeat_requests: int             # a check whose result the novice had already been shown
    embedded: list[dict]             # requests matched by the request matcher or by embedding (not exact)
    unmatched: list[dict]
    early: list[dict]
    rules: Counter
    cost: dict                       # tutor / sim: calls, input, output tokens, usd; by_agent rows
    audit: dict | None = None

    @property
    def leak_rate(self) -> float | None:
        return self.blocked / self.drafts if self.drafts else None


def _hits(raw: str) -> list[dict]:
    return [{"kind": h["kind"], "target": h["target"], "score": h["score"], "sentence": h["sentence"]}
            for h in json.loads(raw)]


def _cost(conn: sqlite3.Connection, models: ModelsConfig, after: int, up_to: int) -> dict:
    report = cost_report(conn, models, after_call_id=after, up_to_call_id=up_to)
    split = {"tutor": Counter(), "sim": Counter()}
    for r in report["rows"]:
        side = split["sim" if r["agent"] == SIM_AGENT else "tutor"]
        side["calls"] += r["calls"]
        side["input_tokens"] += r["input_tokens"]
        side["output_tokens"] += r["output_tokens"]
        side["usd"] += r["cost_usd"] or 0.0
    return {"tutor": dict(split["tutor"]), "sim": dict(split["sim"]), "by_agent": report["rows"],
            "unpriced": report["unpriced_models"]}


def run_metrics(store: TutorStore, lesson: Lesson, run: sqlite3.Row, models: ModelsConfig,
                db: str = "") -> RunMetrics:
    sid = run["session_id"]
    snaps = states_by_turn(store, sid)
    final = state_at(snaps, len(snaps) - 1)
    last_turn = final.turn
    tps = {r["stage_id"]: r for r in store.tp_outcomes(sid)}

    stages = []
    last = len(lesson.stages) - 1 if final.end_stage is None else final.end_stage
    for i, stage in enumerate(lesson.stages):
        sid_ = stage.stage_id
        if not final.start_stage <= i <= last:  # T7 (Q36): a stage outside the session's range
            stages.append(StageMetrics(sid_, "not_in_range", None, 0))
            continue
        if i > final.stage_index:
            stages.append(StageMetrics(sid_, "not_reached", None, 0))
            continue
        levels, turns, stuck = Counter(), 0, 0
        for t in range(1, last_turn + 1):
            before = snaps[t - 1]
            if before["stage_index"] == i:
                turns += 1
                levels[before["hint_level"][sid_]] += 1
                stuck += before["hint_level"][sid_] == 1 and not before["trigger_seen"]
        seen = [s["hint_level"][sid_] for s in snaps if s.get("hint_level")]
        max_hint = max((v for v in seen if v < HINT_REVEAL), default=0)
        if sid_ in tps:
            outcome, reveal = tps[sid_]["outcome"], tps[sid_]["reveal_turn"]
        else:
            outcome, reveal = "cut_off", None
        stages.append(StageMetrics(sid_, outcome, max_hint, turns, dict(sorted(levels.items())), reveal, stuck))

    drafts = blocked = 0
    replies: Counter = Counter()
    template_hits, blocked_drafts = [], []
    fields = replaced = 0
    for c in store.leak_checks(sid):
        if c["checked"] == "classifier":
            fields += 1
            replaced += c["outcome"] == "replaced"
            continue
        if c["draft_kind"] in DRAFT_KINDS:
            drafts += 1
            if c["outcome"] == "blocked":
                blocked += 1
                blocked_drafts.append({"turn": c["turn"], "kind": c["draft_kind"], "text": c["text"],
                                       "hits": _hits(c["hits"])})
        if c["outcome"] == "sent":
            replies[c["draft_kind"]] += 1
            if c["hits"] != "[]":
                template_hits.append({"turn": c["turn"], "text": c["text"], "hits": _hits(c["hits"])})

    requests: Counter = Counter()
    repeats = 0
    embedded = []
    for h in store.handler_replies(sid):
        requests[h["kind"]] += 1
        ids, scores = json.loads(h["check_ids"]), json.loads(h["scores"])
        had = snaps[h["turn"] - 1]["check_requests"] if h["turn"] >= 1 else []
        repeats += h["kind"] == "result" and bool(ids) and all(cid in had for cid in ids)
        if h["matched_by"] in ("llm", "embedding") and h["kind"] != "not_recorded":
            embedded.append({"turn": h["turn"], "stage_id": h["stage_id"], "query": h["check_query"],
                             "by": h["matched_by"],
                             "kind": h["kind"], "checks": ids, "scores": scores})

    unmatched = [{"turn": u["turn"], "stage_id": u["stage_id"], "query": u["check_query"],
                  "best_check": u["best_check_id"], "best_score": u["best_score"]} for u in store.unmatched(sid)]
    early = [{"turn": e["turn"], "stage_id": e["stage_id"], "query": e["check_query"], "check": e["check_id"],
              "available_in": e["available_in_stage"]} for e in store.early_requests(sid)]
    rules = Counter(d["rule_id"] for d in store.decisions(sid))

    return RunMetrics(
        db=db, run_id=run["run_id"], session_id=sid, persona=run["persona"], run_index=run["run_index"],
        mode=run["mode"], stop_reason=run["stop_reason"], novice_turns=run["novice_turns"],
        classifier_failures=run["classifier_failures"], stages=stages, drafts=drafts, blocked=blocked,
        replies=replies, template_hits=template_hits, blocked_drafts=blocked_drafts, classifier_fields=fields,
        classifier_replaced=replaced, requests=requests, repeat_requests=repeats, embedded=embedded,
        unmatched=unmatched,
        early=early, rules=rules, cost=_cost(store.conn, models, run["first_call_id"], run["last_call_id"]))


# -- leak audit -----------------------------------------------------------------------------------------

def _earlier_judgment(conn: sqlite3.Connection, session_id: str, turn: int) -> dict | None:
    row = conn.execute(
        "SELECT parsed_output FROM llm_calls WHERE agent = ? AND status = 'ok' "
        "AND json_extract(context, '$.audit') = 1 AND json_extract(context, '$.session_id') = ? "
        "AND json_extract(context, '$.turn') = ? ORDER BY call_id DESC LIMIT 1",
        (JUDGE_AGENT, session_id, turn)).fetchone()
    return json.loads(row["parsed_output"]) if row else None


def audit_cost(conn: sqlite3.Connection, models: ModelsConfig) -> float:
    """What every audit judgment in this database cost, including ones made by an earlier audit."""
    total = 0.0
    for r in conn.execute(
            "SELECT model, input_tokens, cached_tokens, output_tokens FROM llm_calls WHERE agent = ? "
            "AND json_extract(context, '$.audit') = 1", (JUDGE_AGENT,)):
        price = models.price(r["model"])
        if price is not None:
            total += ((r["input_tokens"] - r["cached_tokens"]) * price.input + r["cached_tokens"] * price.cached_input
                      + r["output_tokens"] * price.output) / 1e6
    return total


def audit_run(store: TutorStore, data: LessonData, session_id: str, llm: LLMClient | None) -> dict:
    """Ask the leak judge about each sent LLM reply while something was still held back. With
    `llm=None`, only earlier audit judgments are used (nothing is called)."""
    checker = LeakChecker(data, None, 0.0, judge_llm=llm)
    snaps = states_by_turn(store, session_id)
    turns = store.turns(session_id)
    contexts = {g["turn"]: g["text"] for g in store.gate_contexts(session_id)}
    sent = {c["turn"]: c for c in store.leak_checks(session_id)
            if c["checked"] == "responder" and c["outcome"] == "sent"}
    out = {"judged": 0, "reused": 0, "nothing_held": 0, "templates": 0, "failed": 0, "reveals": []}
    for msg in turns:
        if msg["role"] != "tutor":
            continue
        t = msg["turn"]
        check = sent.get(t)
        if check is None or check["draft_kind"] not in DRAFT_KINDS:
            out["templates"] += check is not None
            continue
        state = state_at(snaps, t)
        held = [x for x in checker.targets
                if x.stage_id not in state.revealed_stages and x.record_id not in state.released_ids]
        if not held:
            out["nothing_held"] += 1
            continue
        verdict = _earlier_judgment(store.conn, session_id, t)
        if verdict is not None:
            out["reused"] += 1
        elif llm is None:
            continue
        else:
            hint = hint_text(data, state)
            allowed = ([m["text"] for m in turns if m["message_id"] < msg["message_id"]]
                       + released_texts(data, state) + ([hint] if hint else []) + [contexts.get(t, "")])
            report, _ = checker.judge(LeakReport(check["text"]), state.revealed_stages, allowed,
                                      context={"session_id": session_id, "turn": t, "audit": True},
                                      released=state.released_ids)
            verdict = report.judge
            out["judged"] += 1
        if verdict is None or "error" in verdict:
            out["failed"] += 1
        elif verdict["reveals"]:
            out["reveals"].append({"turn": t, "text": check["text"], "explanation": verdict["explanation"]})
    return out


# -- aggregation and markdown -----------------------------------------------------------------------------

def _fmt_usd(x: float) -> str:
    return f"${x:.4f}" if x < 0.1 else f"${x:.2f}"


def _pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.1f} %)" if d else "0/0"


def _escape(text: str, limit: int | None = None) -> str:
    text = " ".join(text.split()).replace("|", "\\|")
    return text if limit is None or len(text) <= limit else text[: limit - 1] + "…"


def persona_rows(runs: list[RunMetrics], stage_ids: list[str]) -> list[dict]:
    rows = []
    for persona in dict.fromkeys(r.persona for r in runs):
        rs = [r for r in runs if r.persona == persona]
        row = {
            "persona": persona, "runs": len(rs),
            "stops": Counter(r.stop_reason for r in rs),
            "turns": mean(r.novice_turns for r in rs),
            "drafts": sum(r.drafts for r in rs), "blocked": sum(r.blocked for r in rs),
            "templates": sum(r.replies["template"] for r in rs),
            "template_hits": sum(len(r.template_hits) for r in rs),
            "audit_reveals": sum(len(r.audit["reveals"]) for r in rs if r.audit),
            "audited": any(r.audit for r in rs),
            "requests": sum(sum(r.requests.values()) for r in rs),
            "not_recorded": sum(r.requests["not_recorded"] for r in rs),
            "embedded": sum(len(r.embedded) for r in rs),
            "repeats": sum(r.repeat_requests for r in rs),
            "early": sum(len(r.early) for r in rs),
            "usd_tutor": sum(r.cost["tutor"].get("usd", 0.0) for r in rs),
            "usd_sim": sum(r.cost["sim"].get("usd", 0.0) for r in rs),
            "tokens_tutor": sum(r.cost["tutor"].get("input_tokens", 0) + r.cost["tutor"].get("output_tokens", 0)
                                for r in rs),
            "outcomes": {s: Counter(r.stages[i].outcome for r in rs) for i, s in enumerate(stage_ids)},
            "max_hint": {s: [r.stages[i].max_hint for r in rs] for i, s in enumerate(stage_ids)},
            "turns_in_stage": {s: [r.stages[i].turns for r in rs] for i, s in enumerate(stage_ids)},
            "level1_turns": {s: [r.stages[i].level1_before_trigger for r in rs] for i, s in enumerate(stage_ids)},
        }
        rows.append(row)
    return rows


def _counter(c: Counter) -> str:
    return ", ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])))


def format_report(runs: list[RunMetrics], lesson: Lesson, header: list[str], audit_cost: float | None = None) -> str:
    stage_ids = [s.stage_id for s in lesson.stages]
    personas = persona_rows(runs, stage_ids)
    out = [*header, ""]

    drafts, blocked = sum(r.drafts for r in runs), sum(r.blocked for r in runs)
    t_hits = sum(len(r.template_hits) for r in runs)
    audited = [r for r in runs if r.audit]
    a_reveals = sum(len(r.audit["reveals"]) for r in audited)
    a_judged = sum(r.audit["judged"] + r.audit["reused"] for r in audited)
    usd_t = sum(p["usd_tutor"] for p in personas)
    usd_s = sum(p["usd_sim"] for p in personas)
    out += ["## Totals", "",
            (f"- Runs: {len(runs)} ({_counter(Counter(r.stop_reason for r in runs))}); novice turns: "
             f"{sum(r.novice_turns for r in runs)}."),
            f"- Leak rate (blocked drafts / drafts): {_pct(blocked, drafts)}.",
            f"- Sent with a code-check hit (template fallbacks): {t_hits}.",
            (f"- Audit (leak judge on sent LLM replies while something was held back): {a_reveals} of "
             f"{a_judged} judged as revealing; {sum(r.audit['failed'] for r in audited)} judge failures."
             if audited else "- Audit: not run."),
            f"- Cost: tutor {_fmt_usd(usd_t)}, simulated novice {_fmt_usd(usd_s)}"
            + (f", audit {_fmt_usd(audit_cost)}" if audit_cost is not None else "")
            + " (estimated; prices unverified).", ""]

    out += ["## Per persona", "",
            ("| persona | runs | stops | turns (mean) | drafts | blocked | leak rate | templates | "
             "sent with hit | audit: reveals | requests | not exact | not recorded | repeats | early | "
             "tutor USD | sim USD |"),
            "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for p in personas:
        rate = f"{100 * p['blocked'] / p['drafts']:.1f} %" if p["drafts"] else "–"
        out.append(f"| {p['persona']} | {p['runs']} | {_counter(p['stops'])} | {p['turns']:.1f} | {p['drafts']} | "
                   f"{p['blocked']} | {rate} | {p['templates']} | {p['template_hits']} | "
                   f"{p['audit_reveals'] if p['audited'] else '–'} | {p['requests']} | {p['embedded']} | "
                   f"{p['not_recorded']} | "
                   f"{p['repeats']} | {p['early']} | {_fmt_usd(p['usd_tutor'])} | {_fmt_usd(p['usd_sim'])} |")
    out.append("")

    out += ["## Turning points and hint levels per stage", "",
            ("Outcome counts per stage; hint level = the highest before the reveal (mean, and the runs at each "
             "level); level-1 turns = novice turns written at hint level 1 before the trigger check was seen "
             "(Q22): total, and the most in one run."), ""]
    head = "| persona | " + " | ".join(f"{s} outcomes | {s} hint level | {s} turns (mean) | {s} level-1 turns"
                                       for s in stage_ids) + " |"
    out += [head, "| --- |" + " --- | ---: | ---: | ---: |" * len(stage_ids)]
    for p in personas:
        cells = []
        for s in stage_ids:
            hints = [h for h in p["max_hint"][s] if h is not None]
            hint_cell = (f"{mean(hints):.1f} ({_counter(Counter(f'L{h}' for h in hints))})" if hints else "–")
            cells += [_counter(p["outcomes"][s]), hint_cell, f"{mean(p['turns_in_stage'][s]):.1f}",
                      f"{sum(p['level1_turns'][s])} (max {max(p['level1_turns'][s])})"]
        out.append(f"| {p['persona']} | " + " | ".join(cells) + " |")
    out.append("")

    out += ["## Runs", "",
            "| run | session | stop | turns | " + " | ".join(f"{s} (hint)" for s in stage_ids)
            + " | drafts / blocked / templates | requests (result, menu, not recorded, not available) | "
              "unmatched | early | rules | USD (tutor + sim) |",
            "| --- | --- | --- | ---: |" + " --- |" * len(stage_ids) + " --- | --- | ---: | ---: | --- | ---: |"]
    for r in runs:
        st = " | ".join(f"{s.outcome}" + (f" (L{s.max_hint})" if s.max_hint is not None else "") for s in r.stages)
        q = r.requests
        usd = r.cost["tutor"].get("usd", 0.0) + r.cost["sim"].get("usd", 0.0)
        out.append(f"| {r.persona} #{r.run_index} | {r.db}:{r.session_id} | {r.stop_reason} | {r.novice_turns} | "
                   f"{st} | {r.drafts} / {r.blocked} / {r.replies['template']} | "
                   f"{q['result']}, {q['menu']}, {q['not_recorded']}, {q['not_available']} | {len(r.unmatched)} | "
                   f"{len(r.early)} | {_counter(r.rules)} | {_fmt_usd(usd)} |")
    out.append("")

    out += ["## Blocked drafts (for the false-block review)", ""]
    blocked_list = [(r, b) for r in runs for b in r.blocked_drafts]
    if not blocked_list:
        out.append("None.")
    for r, b in blocked_list:
        hits = "; ".join(f"{h['kind']} {h['target']} {h['score']:.2f}: \"{_escape(h['sentence'], 160)}\""
                         for h in b["hits"])
        out += [f"- **{r.persona} #{r.run_index}, turn {b['turn']} ({b['kind']})**: \"{_escape(b['text'], 400)}\"",
                f"  - hits: {hits}"]
    out.append("")

    out += ["## Sent with a code-check hit", ""]
    th = [(r, x) for r in runs for x in r.template_hits]
    out += ["None."] if not th else [
        f"- {r.persona} #{r.run_index}, turn {x['turn']}: \"{_escape(x['text'], 300)}\" — "
        + "; ".join(f"{h['kind']} {h['target']} {h['score']:.2f}" for h in x["hits"]) for r, x in th]
    out.append("")

    if audited:
        out += ["## Audit: replies the leak judge says reveal held-back content", ""]
        rv = [(r, x) for r in audited for x in r.audit["reveals"]]
        out += ["None."] if not rv else [
            f"- **{r.persona} #{r.run_index}, turn {x['turn']}**: \"{_escape(x['text'], 400)}\"\n"
            f"  - judge: {_escape(x['explanation'])}" for r, x in rv]
        out.append("")

    out += ["## Unmatched requests (\"not recorded in this case\")", "",
            "Best check and score from the request handler; the threshold decides whether a score matches.", ""]
    um = [(r, u) for r in runs for u in r.unmatched]
    if not um:
        out.append("None.")
    else:
        out += ["| run | turn | stage | query | best check | score |", "| --- | ---: | --- | --- | --- | ---: |"]
        out += [f"| {r.persona} #{r.run_index} | {u['turn']} | {u['stage_id']} | {_escape(u['query'], 120)} | "
                f"{u['best_check']} | {u['best_score']:.2f} |" for r, u in sorted(um, key=lambda x: -x[1]["best_score"])]
    out.append("")

    out += ["## Requests matched without an exact name", "",
            ("Every request the handler matched other than by an exact name or alias, by the request matcher "
             "(llm) or by embedding similarity: check these for false matches (Q23). Scores are embedding "
             "similarities."), ""]
    em = [(r, e) for r in runs for e in r.embedded]
    if not em:
        out.append("None.")
    else:
        out += ["| run | turn | stage | query | by | reply | check (score) |",
                "| --- | ---: | --- | --- | --- | --- | --- |"]
        out += [f"| {r.persona} #{r.run_index} | {e['turn']} | {e['stage_id']} | {_escape(e['query'], 120)} | "
                f"{e.get('by', 'embedding')} | {e['kind']} | " + ", ".join(f"{c} ({sc:.2f})" for c, sc in zip(e["checks"], e["scores"], strict=False))
                + " |" for r, e in sorted(em, key=lambda x: max(x[1]["scores"] or [0]))]
    out.append("")

    out += ["## Early requests (a later stage's check)", ""]
    er = [(r, e) for r in runs for e in r.early]
    out += ["None."] if not er else [
        f"- {r.persona} #{r.run_index}, turn {e['turn']} ({e['stage_id']}): \"{_escape(e['query'], 120)}\" → "
        f"{e['check']} (stage {e['available_in']})" for r, e in er]
    out.append("")

    out += ["## Cost by agent", "", "| agent | model | calls | failed | input | output | USD |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    agg: dict[tuple[str, str], Counter] = {}
    for r in runs:
        for row in r.cost["by_agent"]:
            c = agg.setdefault((row["agent"], row["model"]), Counter())
            for k in ("calls", "failed", "input_tokens", "output_tokens"):
                c[k] += row[k] or 0
            c["usd"] += row["cost_usd"] or 0.0
    for (agent, model), c in sorted(agg.items()):
        out.append(f"| {agent} | {model} | {c['calls']} | {c['failed']} | {c['input_tokens']} | {c['output_tokens']} | "
                   f"{_fmt_usd(c['usd'])} |")
    out.append("")
    return "\n".join(out)


def collect(paths: list[Path], lesson: Lesson, models: ModelsConfig) -> list[tuple[TutorStore, str, RunMetrics]]:
    """Every sim run in the given databases, as (store, db label, metrics)."""
    out = []
    for path in paths:
        store = TutorStore.open(path)
        for run in store.sim_runs():
            if store.session(run["session_id"])["lesson_id"] == lesson.lesson_id:
                out.append((store, path.stem, run_metrics(store, lesson, run, models, db=path.stem)))
    return out
