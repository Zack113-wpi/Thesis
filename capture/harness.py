"""C6 harness: a synthetic expert answers the capture agent's questions from a scripted full story.

    python -m capture.harness data/cases/pump_low_flow [--rounds 3] [--db path] [--report path]

A scenario directory holds:
- first_pass.md: the expert's first account, which leaves things out;
- full_story.yaml: scripted passages in the expert's voice, each with the
  answer-key items it reveals and `asked_as` lines (generic questions it answers);
- answer_key.yaml: the hidden items and how to recognise them as records.

The synthetic expert answers each question with a scripted passage, verbatim, or
"I don't recall that.". It never generates text, so it cannot invent facts. How it
picks the passage is `harness.matcher` in capture.yaml:
- llm (the default since Q19): `harness.passage_selector` picks a passage ID or
  "none". Embedding scores are still computed and reported;
- embedding (the original C6 method): the passage closest to the question (best
  similarity to the passage text or one of its `asked_as` lines); below
  `expert_match_threshold` it doesn't recall.

After each round, each hidden item counts as recovered when a record added by
the question loop (an answer or a specialist proposal), of a fitting type,
scores at or above `recovery_threshold` against the item's key text. Every
best match is listed for a manual check.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, model_validator

from capture.config import HarnessConfig
from capture.runtime import CaptureApp, build_capture
from core.llm import LLMClient
from capture.schema import NONE, Confidence, GapRule, InputKind, ItemType, Record
from core.config import REPO_ROOT
from core.costs import cost_report
from core.embeddings import Embedder, OpenAIEmbedder, cosine

DONT_RECALL = "I don't recall that."
PASSAGE_SELECTOR = "harness.passage_selector"
LOOP_INPUTS = (InputKind.answer, InputKind.agent_proposal)


# ---------------------------------------------------------------------------
# Scenario files
# ---------------------------------------------------------------------------


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Passage(_Strict):
    id: str
    reveals: list[str]
    asked_as: list[str]
    text: str


class FullStory(_Strict):
    scenario: str
    case_id: str
    passages: list[Passage]


class HiddenItem(_Strict):
    id: str
    kind: str
    types: list[ItemType]
    key: str
    found_by: GapRule
    stated_confidence: bool = False


class KnownItem(_Strict):
    id: str
    first_pass: str


class AnswerKey(_Strict):
    scenario: str
    case_id: str
    hidden: list[HiddenItem]
    known: list[KnownItem]


class Scenario(_Strict):
    path: str
    first_pass: str
    story: FullStory
    key: AnswerKey

    @model_validator(mode="after")
    def _consistent(self) -> "Scenario":
        problems = []
        if (self.story.scenario, self.story.case_id) != (self.key.scenario, self.key.case_id):
            problems.append("full_story.yaml and answer_key.yaml name different scenarios or cases")
        for label, ids in [("passage", [p.id for p in self.story.passages]),
                           ("answer-key item", [h.id for h in self.key.hidden] + [k.id for k in self.key.known])]:
            dupes = [i for i, n in Counter(ids).items() if n > 1]
            if dupes:
                problems.append(f"duplicate {label} IDs: {dupes}")
        item_ids = {h.id for h in self.key.hidden} | {k.id for k in self.key.known}
        revealed = {i for p in self.story.passages for i in p.reveals}
        if revealed - item_ids:
            problems.append(f"passages reveal unknown items: {sorted(revealed - item_ids)}")
        unrevealed = sorted({h.id for h in self.key.hidden} - revealed)
        if unrevealed:
            problems.append(f"hidden items no passage reveals: {unrevealed}")
        kinds = {h.kind for h in self.key.hidden}
        missing = {"cue", "alternative", "turning_point"} - kinds
        if missing:
            problems.append(f"the answer key needs hidden cues, alternatives and turning points; missing {sorted(missing)}")
        if not self.first_pass.strip():
            problems.append("first_pass.md is empty")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    @property
    def case_id(self) -> str:
        return self.key.case_id

    def passage(self, passage_id: str) -> Passage:
        return next(p for p in self.story.passages if p.id == passage_id)


def load_scenario(directory: str | Path) -> Scenario:
    d = Path(directory)
    return Scenario(
        path=str(d),
        first_pass=(d / "first_pass.md").read_text(encoding="utf-8"),
        story=FullStory.model_validate(yaml.safe_load((d / "full_story.yaml").read_text(encoding="utf-8"))),
        key=AnswerKey.model_validate(yaml.safe_load((d / "answer_key.yaml").read_text(encoding="utf-8"))),
    )


# ---------------------------------------------------------------------------
# Synthetic expert
# ---------------------------------------------------------------------------


@dataclass
class ExpertAnswer:
    question: str
    passage_id: str  # "none" when the expert doesn't recall
    score: float  # embedding similarity of the question to the chosen passage (the best passage if none)
    runner_up: tuple[str, float]  # best embedding match among the other passages
    text: str
    reason: str = ""  # the selector's reason (matcher: llm)


class PassageChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passage_id: str
    reason: str


class PassageSelector:
    """matcher: llm. An LLM picks the passage that answers the question, or "none" (Q19)."""

    def __init__(self, llm: LLMClient, passages: list[Passage]):
        self.llm = llm
        self.ids = [p.id for p in passages]
        self.listing = "\n\n".join(f"[{p.id}]\n{p.text}" for p in passages)

    def choose(self, question: str) -> tuple[str, str]:
        allowed = self.ids + [NONE]
        res = self.llm.call(PASSAGE_SELECTOR, PassageChoice, {"passages": self.listing, "question": question},
                            context={"purpose": "harness: choose passage"},
                            check=lambda v: [] if v.passage_id in allowed else
                            [f"passage_id must be one of {allowed}"])
        if res.value is None:  # failed twice: logged in llm_calls; the expert doesn't recall
            return NONE, "selector failed: " + "; ".join(res.problems)
        return res.value.passage_id, res.value.reason


class SyntheticExpert:
    """Answers with a scripted passage, verbatim, or "I don't recall that."."""

    def __init__(self, passages: list[Passage], embedder: Embedder, threshold: float,
                 selector: PassageSelector | None = None):
        self.passages = passages
        self.embedder = embedder
        self.threshold = threshold
        self.selector = selector
        texts, owners = [], []
        for p in passages:
            for t in [p.text, *p.asked_as]:
                texts.append(t)
                owners.append(p.id)
        self._owners = np.array(owners)
        self._vectors = embedder.embed(texts, context={"purpose": "harness: index passages"})

    def answer(self, question: str) -> ExpertAnswer:
        scores = cosine(self.embedder.embed([question], context={"purpose": "harness: match question"})[0],
                        self._vectors)
        best = sorted(((float(scores[self._owners == p.id].max()), p.id) for p in self.passages), reverse=True)
        by_id = {pid: sc for sc, pid in best}
        if self.selector is not None:
            pid, reason = self.selector.choose(question)
            other = next(((p, sc) for sc, p in best if p != pid), (NONE, 0.0))
            if pid == NONE:
                return ExpertAnswer(question, NONE, best[0][0], (best[0][1], best[0][0]), DONT_RECALL, reason)
            text = next(p.text for p in self.passages if p.id == pid)
            return ExpertAnswer(question, pid, by_id[pid], other, text, reason)
        (score, pid), (score2, pid2) = best[0], best[1] if len(best) > 1 else (0.0, NONE)
        if score < self.threshold:
            return ExpertAnswer(question, NONE, score, (pid, score), DONT_RECALL)
        text = next(p.text for p in self.passages if p.id == pid)
        return ExpertAnswer(question, pid, score, (pid2, score2), text)


# ---------------------------------------------------------------------------
# Recovery
# ---------------------------------------------------------------------------


@dataclass
class Match:
    record_id: str
    item_type: str
    source: str
    status: str
    input_id: str
    content: str
    score: float


@dataclass
class ItemRecovery:
    item_id: str
    recovered: bool
    best: Match | None  # best fitting record from the question loop
    best_first_pass: Match | None  # best fitting record from the first pass (should be low)


def measure_recovery(app: CaptureApp, scenario: Scenario, embedder: Embedder, cfg: HarnessConfig,
                     first_input_id: str) -> list[ItemRecovery]:
    store = app.store
    records = store.get_case_records(scenario.case_id)
    kinds = {i.input_id: i.kind for i in store.get_inputs(scenario.case_id)}
    ids, matrix = store.get_embeddings(scenario.case_id)
    vectors = dict(zip(ids, matrix))
    keys = embedder.embed([h.key for h in scenario.key.hidden], context={"purpose": "harness: answer key"})
    out = []
    for item, key_vec in zip(scenario.key.hidden, keys):
        fitting = [r for r in records if r.item_type in item.types
                   and (not item.stated_confidence or r.confidence != Confidence.unstated)]
        loop = [r for r in fitting if kinds.get(r.input_id) in LOOP_INPUTS]
        first = [r for r in fitting if r.input_id == first_input_id]
        best = _best(loop, key_vec, vectors)
        out.append(ItemRecovery(item.id, best is not None and best.score >= cfg.recovery_threshold, best,
                                _best(first, key_vec, vectors)))
    return out


def _best(records: list[Record], key_vec: np.ndarray, vectors: dict) -> Match | None:
    if not records:
        return None
    scores = cosine(key_vec, np.vstack([vectors[r.record_id] for r in records]))
    i = int(np.argmax(scores))
    r = records[i]
    return Match(r.record_id, r.item_type.value, r.source.value, r.status.value, r.input_id, r.content,
                 float(scores[i]))


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------


@dataclass
class QA:
    round: int
    rank: int
    question_id: str
    gap_id: str
    rule: str
    question: str
    answer: ExpertAnswer
    input_id: str = NONE
    created: list[str] = field(default_factory=list)
    confirmations: list[dict] = field(default_factory=list)


@dataclass
class RoundSnapshot:
    round: int
    recovery: list[ItemRecovery]
    gaps: dict[str, Counter]  # state -> Counter(rule)
    last_call_id: int
    proposed_turning_points: list[str] = field(default_factory=list)
    rejected_turning_points: int = 0
    skipped: str = NONE


@dataclass
class HarnessRun:
    scenario: Scenario
    db_path: str
    first_input_id: str
    start_call_id: int
    rounds: list[RoundSnapshot] = field(default_factory=list)
    qa: list[QA] = field(default_factory=list)


def _last_call_id(app: CaptureApp) -> int:
    return app.store.conn.execute("SELECT COALESCE(MAX(call_id), 0) FROM llm_calls").fetchone()[0]


def _gap_counts(app: CaptureApp, case_id: str) -> dict[str, Counter]:
    counts: dict[str, Counter] = {"open": Counter(), "asked": Counter(), "answered": Counter()}
    for g in app.store.list_gaps(case_id):
        counts[g.state.value][g.rule.value] += 1
    return counts


def run_harness(app: CaptureApp, scenario: Scenario, cfg: HarnessConfig, harness_embedder: Embedder,
                rounds: int | None = None, db_path: str = ":memory:", log=print) -> HarnessRun:
    case = scenario.case_id
    if app.store.get_inputs(case):
        raise ValueError(f"case {case!r} already exists in this database; the harness needs a fresh one")
    selector = PassageSelector(app.llm, scenario.story.passages) if cfg.matcher == "llm" else None
    expert = SyntheticExpert(scenario.story.passages, harness_embedder, cfg.expert_match_threshold, selector)
    run = HarnessRun(scenario, db_path, NONE, _last_call_id(app))

    log(f"round 0: ingesting {scenario.path}/first_pass.md as case {case}")
    ingested = app.pipeline.ingest(case, scenario.first_pass, InputKind.document,
                                   source_path=f"{scenario.path}/first_pass.md")
    run.first_input_id = ingested.input_id
    run.rounds.append(RoundSnapshot(0, measure_recovery(app, scenario, harness_embedder, cfg, ingested.input_id),
                                    _gap_counts(app, case), _last_call_id(app)))

    for n in range(1, (rounds or cfg.rounds) + 1):
        result = app.pipeline.new_round(case)
        tp = result.turning_points
        snap = RoundSnapshot(n, [], {}, 0, list(tp.created), len(tp.rejected))
        questions = result.questions.round.questions if result.questions.round else []
        if result.questions.skipped != NONE or result.questions.failed:
            snap.skipped = result.questions.skipped if result.questions.skipped != NONE else "question writer failed"
        log(f"round {n}: {len(tp.created)} turning point(s) proposed, {len(questions)} question(s)")
        for q in questions:
            gap = app.store.get_gap(q.gap_id)
            ans = expert.answer(q.text)
            res = app.pipeline.answer(case, q.question_id, ans.text, source_path=f"harness:{ans.passage_id}")
            run.qa.append(QA(n, q.rank, q.question_id, gap.gap_id, gap.rule.value, q.text, ans, res.input_id,
                             res.created, res.confirmations))
            log(f"  {q.question_id} [{gap.rule.value}] -> {ans.passage_id} ({ans.score:.2f}): "
                f"{len(res.created)} record(s)")
        snap.recovery = measure_recovery(app, scenario, harness_embedder, cfg, run.first_input_id)
        snap.gaps = _gap_counts(app, case)
        snap.last_call_id = _last_call_id(app)
        run.rounds.append(snap)
        log(f"  recovered so far: {sum(i.recovered for i in snap.recovery)}/{len(snap.recovery)}")
    return run


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def _cell(rec: ItemRecovery) -> str:
    if rec.best is None:
        return "–"
    return f"**{rec.best.score:.2f}** ✅" if rec.recovered else f"{rec.best.score:.2f}"


def _relative(path: str) -> str:
    try:
        return Path(path).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path


def _num(global_id: str) -> int:
    """R12 -> 12 (record, input and question IDs are a prefix plus an increasing number)."""
    return int(global_id[1:])


def _money(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.4f}"


def write_report(app: CaptureApp, run: HarnessRun, cfg: HarnessConfig) -> str:
    sc, case, store = run.scenario, run.scenario.case_id, app.store
    final = run.rounds[-1]
    items = {h.id: h for h in sc.key.hidden}
    models = {a: app.models.resolve(a).model for a in ("capture.extractor", "capture.summarizer",
                                                       "capture.turning_point_detector", "capture.question_writer")}
    L = [f"# C6 harness report: {sc.story.scenario} ({datetime.now(timezone.utc).date().isoformat()})", ""]
    L += ["**Setup**",
          f"- Scenario `{sc.path}`, case `{case}`, database `{_relative(run.db_path)}`.",
          f"- Models: " + ", ".join(f"{a.split('.')[-1]} `{m}`" for a, m in models.items())
          + f"; embeddings `{app.embedder.model_name}`.",
          f"- {len(run.rounds) - 1} rounds of at most {app.config.questions.max_questions_per_round} questions.",
          f"- Thresholds (`capture.yaml` → `harness`): expert match {cfg.expert_match_threshold}, "
          f"recovery {cfg.recovery_threshold}, near-miss floor {cfg.near_miss_floor}.",
          (f"- Matcher `embedding`: the synthetic expert answers with the closest scripted passage, verbatim, "
           f"or \"{DONT_RECALL}\" below the match threshold." if cfg.matcher == "embedding" else
           f"- Matcher `llm`: `{PASSAGE_SELECTOR}` (`{app.models.resolve(PASSAGE_SELECTOR).model}`) picks the "
           f"passage, given verbatim, or none (\"{DONT_RECALL}\"). Scores are embedding similarities, for "
           "reference."), ""]

    # Recovery table
    L += ["## Recovery per round", "",
          "Score = best similarity of a fitting record added by the question loop to the item's key text. "
          "✅ = at or above the recovery threshold. R0 is after the first pass, where nothing can count "
          "(only records from the question loop do).", ""]
    revealed = {p.id: p.reveals for p in sc.story.passages}
    told = {h.id: [qa.question_id for qa in run.qa if h.id in revealed.get(qa.answer.passage_id, [])]
            for h in sc.key.hidden}
    L += ["\"Told in\" = questions whose answer passage reveals the item: an item told but not recovered "
          "was lost in extraction, not in questioning.", ""]
    head = "| Item | Kind | Expected gap rule | Told in | " + " | ".join(f"R{s.round}" for s in run.rounds) + " |"
    L += [head, "|" + " --- |" * (4 + len(run.rounds))]
    for h in sc.key.hidden:
        cells = [_cell(next(r for r in s.recovery if r.item_id == h.id)) for s in run.rounds]
        L.append(f"| {h.id} | {h.kind} | {h.found_by.value} | {', '.join(told[h.id]) or '–'} | "
                 + " | ".join(cells) + " |")
    totals = [sum(r.recovered for r in s.recovery) for s in run.rounds]
    L.append("| **Recovered** | | | | " + " | ".join(f"**{t}/{len(sc.key.hidden)}**" for t in totals) + " |")
    L.append("")

    # Manual check
    L += ["## Matches for a manual check", "",
          "The best fitting record per item after the last round. Recovered items, and near misses at or "
          f"above {cfg.near_miss_floor}, need a human yes/no. The best first-pass record shows the item was "
          "really missing at the start.", "",
          "| Item | Key | Best record (state at the end) | Score | Recovered | Best first-pass record |",
          "| --- | --- | --- | --- | --- | --- |"]
    for rec in final.recovery:
        h = items[rec.item_id]
        best = (f"{rec.best.record_id} · {rec.best.item_type} · {rec.best.source} · {rec.best.status}: "
                f"{rec.best.content}") if rec.best else "–"
        fp = f"{rec.best_first_pass.record_id}: {rec.best_first_pass.content} ({rec.best_first_pass.score:.2f})" \
            if rec.best_first_pass else "–"
        flag = "yes" if rec.recovered else ("near miss" if rec.best and rec.best.score >= cfg.near_miss_floor
                                            else "no")
        L.append(f"| {h.id} | {h.key} | {best} | {rec.best.score:.2f} | {flag} | {fp} |" if rec.best else
                 f"| {h.id} | {h.key} | – | – | no | {fp} |")
    L.append("")

    # Questions
    L += ["## Questions asked", "",
          "Matched passage: what the synthetic expert answered with, and the items that passage reveals "
          "(K = already in the first pass). Check that each passage is a fair answer to its question.", "",
          "| Round | Q | Gap rule | Question | Answer passage (score) | "
          + ("Runner-up" if cfg.matcher == "embedding" else "Selector's reason") + " | Reveals | Records |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for qa in run.qa:
        a = qa.answer
        reveals = ", ".join(revealed.get(a.passage_id, [])) or "–"
        passage = f"{a.passage_id} ({a.score:.2f})" if a.passage_id != NONE else f"*don't recall* ({a.score:.2f})"
        note = f"{a.runner_up[0]} ({a.runner_up[1]:.2f})" if cfg.matcher == "embedding" else a.reason
        L.append(f"| {qa.round} | {qa.question_id} | {qa.rule} | {qa.question} | {passage} | "
                 f"{note} | {reveals} | {', '.join(qa.created) or '–'} |")
    L.append("")

    # Turning points and confirmations
    L += ["## Turning points", ""]
    for s in run.rounds[1:]:
        L.append(f"- Round {s.round}: detector proposed {len(s.proposed_turning_points)} "
                 f"({', '.join(s.proposed_turning_points) or 'none'}), rejected {s.rejected_turning_points}.")
    for r in store.get_case_records(case):
        if r.item_type == ItemType.turning_point:
            history = "; ".join(f"{h['status']} ({h['reason']})" for h in store.get_status_history(r.record_id))
            L.append(f"- {r.record_id} · {r.source.value} · {r.status.value}: {r.content} — trigger {r.trigger}. "
                     f"History: {history}")
    confirmations = [(qa.question_id, c) for qa in run.qa for c in qa.confirmations]
    for qid, c in confirmations:
        L.append(f"- Verdict in answer to {qid}: {c['record_id']} {c['verdict']} → "
                 f"{c.get('applied') or 'dropped: ' + c.get('dropped', '')}")
    L.append("")

    # Q18 and Q16
    known = {k.id for k in sc.key.known}
    restating = [qa for qa in run.qa if revealed.get(qa.answer.passage_id) and
                 set(revealed[qa.answer.passage_id]) <= known]
    dont = [qa for qa in run.qa if qa.answer.passage_id == NONE]
    kinds = {i.input_id: i.kind for i in store.get_inputs(case)}
    gaps = {g.gap_id: g for g in store.list_gaps(case)}
    records = {r.record_id: r for r in store.get_case_records(case)}
    on_answers = [qa for qa in run.qa if any(kinds.get(records[rid].input_id) == InputKind.answer
                                            for rid in gaps[qa.gap_id].record_ids if rid in records)]
    L += ["## Q18: questions the case already answers", "",
          f"- {len(restating)} of {len(run.qa)} questions were answered with a passage that only restates the "
          f"first pass" + (": " + ", ".join(qa.question_id for qa in restating) if restating else "") + ".",
          f"- {len(dont)} got \"{DONT_RECALL}\"" + (": " + ", ".join(qa.question_id for qa in dont) if dont else "")
          + ".",
          f"- {len(on_answers)} of {len(run.qa)} questions were about gaps on records that answers added"
          + (": " + ", ".join(qa.question_id for qa in on_answers) if on_answers else "")
          + ". When such a record restates an earlier one (Q16), the question re-asks what the case holds.", ""]

    L += ["## Q16: answer records and the closest earlier record", "",
          "Every record an answer added, with the most similar record from an earlier input (any item type), "
          f"what Merge did (disputed as a near-duplicate at ≥ {app.config.merge.duplicate_threshold} or as a "
          "restatement by the pair checker, a `revises` link, or a pair-checker `contradicts` link), and the "
          "questions later asked on gaps that point at it. Whether a record restates the earlier one is a manual "
          "call: no single similarity threshold separates restatements (C2 report).", "",
          "| Record | Type | Content | Closest earlier record (similarity) | Merge | Later questions on it |",
          "| --- | --- | --- | --- | --- | --- |"]
    ids, matrix = store.get_embeddings(case)
    vectors = dict(zip(ids, matrix))
    asked_on: dict[str, list[str]] = {}
    for qa in run.qa:
        for rid in gaps[qa.gap_id].record_ids:
            asked_on.setdefault(rid, []).append(qa.question_id)
    in_order = sorted(records.values(), key=lambda r: _num(r.record_id))  # IDs are global and increasing
    for r in in_order:
        if kinds.get(r.input_id) != InputKind.answer:
            continue
        earlier = [e for e in in_order if _num(e.input_id) < _num(r.input_id)]
        if earlier:
            sims = cosine(vectors[r.record_id], np.vstack([vectors[e.record_id] for e in earlier]))
            i = int(np.argmax(sims))
            closest = f"{earlier[i].record_id} {earlier[i].item_type.value}: {earlier[i].content} ({sims[i]:.2f})"
        else:
            closest = "–"
        revises = [x.target_id for x in r.relations if x.type.value == "revises"]
        if r.status.value == "disputed":
            handled = "disputed: " + store.get_status_history(r.record_id)[-1]["reason"]
        else:
            handled = f"revises {', '.join(revises)}" if revises else "–"
        contradicted = [x.target_id for x in r.relations if x.type.value == "contradicts" and
                        x.note.startswith("pair checker")]
        if contradicted:
            handled += f"; contradicts {', '.join(contradicted)}"
        L.append(f"| {r.record_id} | {r.item_type.value} | {r.content} | {closest} | {handled} | "
                 f"{', '.join(asked_on.get(r.record_id, [])) or '–'} |")
    L.append("")

    # Gaps
    L += ["## Gaps after each round", "", "| Round | Open | Asked | Answered |", "| --- | --- | --- | --- |"]
    for s in run.rounds:
        L.append(f"| R{s.round} | {sum(s.gaps['open'].values())} | {sum(s.gaps['asked'].values())} | "
                 f"{sum(s.gaps['answered'].values())} |")
    L += ["", "Open after the last round, by rule: " + (", ".join(f"{k} {v}" for k, v in
                                                                    sorted(final.gaps['open'].items())) or "none"), ""]

    # Cost
    L += ["## Tokens and cost", "", "Prices are third-party figures, unverified (see `models.yaml`).", "",
          "| Round | Agent | Calls | Input tokens | Output tokens | USD |", "| --- | --- | --- | --- | --- | --- |"]
    prev = run.start_call_id
    grand = 0.0
    for s in run.rounds:
        rep = cost_report(store.conn, app.models, after_call_id=prev, up_to_call_id=s.last_call_id)
        for row in rep["rows"]:
            L.append(f"| R{s.round} | {row['agent']} | {row['calls']} | {row['input_tokens']} | "
                     f"{row['output_tokens']} | {_money(row['cost_usd'])} |")
        L.append(f"| R{s.round} | **round total** | | | | **{rep['total_cost_usd']:.4f}** |")
        grand += rep["total_cost_usd"]
        prev = s.last_call_id
    L += ["", f"**Total: ${grand:.4f}** for {len(run.qa)} questions. R0 is the first-pass ingest. "
              "`harness.*` rows are the measuring instrument (passage matching, answer key), not the system.", ""]
    return "\n".join(L)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the C6 capture harness on a scenario.")
    parser.add_argument("scenario", help="Scenario directory, e.g. data/cases/pump_low_flow")
    parser.add_argument("--rounds", type=int, default=None)
    parser.add_argument("--db", default=None, help="New database file (default: data/db/harness/<scenario>_<time>.db)")
    parser.add_argument("--report", default=None, help="Report path (default: reports/c6_<date>.md)")
    parser.add_argument("--matcher", choices=["embedding", "llm"], default=None,
                        help="Override harness.matcher in capture.yaml for this run")
    args = parser.parse_args(argv)

    scenario = load_scenario(args.scenario)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    db = Path(args.db or REPO_ROOT / "data/db/harness" / f"{scenario.story.scenario}_{stamp}.db")
    if db.exists():
        print(f"{db} already exists; the harness needs a fresh database.", file=sys.stderr)
        return 1
    db.parent.mkdir(parents=True, exist_ok=True)
    app = build_capture(db)
    cfg = app.config.harness if args.matcher is None else app.config.harness.model_copy(update={"matcher": args.matcher})
    harness_embedder = OpenAIEmbedder(app.models, app.call_log, agent="harness.embeddings")
    run = run_harness(app, scenario, cfg, harness_embedder, args.rounds, str(db))
    report = Path(args.report or REPO_ROOT / "reports" / f"c6_{datetime.now(timezone.utc).date().isoformat()}.md")
    report.write_text(write_report(app, run, cfg), encoding="utf-8")
    print(f"report: {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
