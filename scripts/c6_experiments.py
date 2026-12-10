"""C6 decision-support experiments (not wired into either agent).

    python scripts/c6_experiments.py pairs     # Q16 option (b): an LLM pair checker on hand-labelled pairs
    python scripts/c6_experiments.py selector  # Q19: synthetic-expert matching, embedding vs LLM choice
                                               # (harness.passage_selector, prompts/harness/passage_selector.md)

Inputs are committed under data/cases/pump_low_flow/experiments/ (labelled before any checker ran), so
the experiments rerun without the C6 run-1 database. Calls are logged to data/db/harness/experiments_*.db.
Prints a markdown summary.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from capture.config import load_capture_config  # noqa: E402
from capture.harness import PassageSelector, SyntheticExpert, load_scenario  # noqa: E402
from core.calllog import CallLogger  # noqa: E402
from core.config import REPO_ROOT, load_env  # noqa: E402
from core.costs import cost_report  # noqa: E402
from core.db import connect  # noqa: E402
from core.embeddings import OpenAIEmbedder  # noqa: E402
from core.llm import LLMClient, OpenAIBackend  # noqa: E402
from core.model_config import load_models_config  # noqa: E402

SCENARIO = REPO_ROOT / "data/cases/pump_low_flow"
EXPERIMENTS = SCENARIO / "experiments"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PairVerdict(_Strict):
    verdict: Literal["same", "contradicts", "different"]
    note: str


def _render(r: dict) -> str:
    raw = f" (raw: {r['raw_value']})" if r.get("raw_value") else ""
    return f"{r['id']} [{r['type']}] {r['content']}{raw}"


def pairs(llm: LLMClient) -> list[str]:
    data = yaml.safe_load((EXPERIMENTS / "run1_pairs.yaml").read_text(encoding="utf-8"))["pairs"]
    rows, confusion = [], Counter()
    for p in data:
        res = llm.call("experiment.pair_checker", PairVerdict,
                       {"earlier": _render(p["earlier"]), "new": _render(p["new"])},
                       context={"purpose": "Q16 pair checker experiment"})
        got = res.value.verdict if res.value else "failed"
        confusion[(p["label"], got)] += 1
        rows.append((p, got, res.value.note if res.value else "; ".join(res.problems)))
    same_found = confusion[("same", "same")]
    same_total = sum(v for (lab, _), v in confusion.items() if lab == "same")
    called_same = sum(v for (_, got), v in confusion.items() if got == "same")
    out = ["### Q16 (b): pair checker on run-1 pairs", "",
           f"{len(data)} pairs (each answer record against its 3 most similar earlier records at cosine ≥ 0.5). "
           f"Hand labels: {same_total} same, {len(data) - same_total} different.", "",
           "| Hand label \\ checker | same | contradicts | different | failed |", "| --- | --- | --- | --- | --- |"]
    for lab in ("same", "different"):
        out.append(f"| {lab} | " + " | ".join(str(confusion[(lab, g)]) for g in
                                             ("same", "contradicts", "different", "failed")) + " |")
    out += ["", f"Recall on restatements: {same_found}/{same_total}. Precision of \"same\": "
                f"{same_found}/{called_same}.", "", "Disagreements:", ""]
    for p, got, note in rows:
        if got != p["label"]:
            out.append(f"- {p['new']['id']} → {p['earlier']['id']} ({p['similarity']:.2f}), hand {p['label']}, "
                       f"checker {got}: \"{p['new']['content']}\" vs \"{p['earlier']['content']}\". {note}")
    return out


def selector(llm: LLMClient, embedder) -> list[str]:
    scenario = load_scenario(SCENARIO)
    cfg = load_capture_config().harness
    expert = SyntheticExpert(scenario.story.passages, embedder, cfg.expert_match_threshold)
    selector = PassageSelector(llm, scenario.story.passages)
    qs = yaml.safe_load((EXPERIMENTS / "matching_questions.yaml").read_text(encoding="utf-8"))["questions"]
    score = {m: Counter() for m in ("embedding", "llm")}
    total, misses = Counter(), []
    for q in qs:
        emb = expert.answer(q["question"]).passage_id
        sel, _ = selector.choose(q["question"])
        total[q["set"]] += 1
        score["embedding"][q["set"]] += emb in q["acceptable"]
        score["llm"][q["set"]] += sel in q["acceptable"]
        if emb not in q["acceptable"] or sel not in q["acceptable"]:
            misses.append(f"| {q['id']} | {q['question']} | {'/'.join(q['acceptable'])} | "
                          f"{emb}{'' if emb in q['acceptable'] else ' ✗'} | {sel}{'' if sel in q['acceptable'] else ' ✗'} |")
    sets = ["run1", "calibration", "off_topic"]
    out = ["### Q19: synthetic-expert matching, embedding vs LLM choice", "",
           "Fair answers judged by hand (`experiments/matching_questions.yaml`). run1 = the question writer's "
           "questions in run 1; calibration and off-topic questions were written before run 1.", "",
           "| Matcher | " + " | ".join(sets) + " |", "| --- | --- | --- | --- |"]
    for m, label in (("embedding", f"Embedding (threshold {cfg.expert_match_threshold})"),
                     ("llm", "LLM choice (cheap tier)")):
        out.append(f"| {label} | " + " | ".join(f"{score[m][s]}/{total[s]}" for s in sets) + " |")
    out += ["", "Questions where either matcher is wrong:", "",
            "| Q | Question | Fair answers | Embedding | LLM |", "| --- | --- | --- | --- | --- |", *misses]
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("experiment", choices=["pairs", "selector"])
    args = parser.parse_args()
    load_env()
    models = load_models_config()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    conn = connect(REPO_ROOT / "data/db/harness" / f"experiments_{stamp}.db")
    log = CallLogger(conn)
    llm = LLMClient(models, log, OpenAIBackend(models.request), retries=load_capture_config().llm.validation_retries)
    if args.experiment == "pairs":
        lines = pairs(llm)
    else:
        lines = selector(llm, OpenAIEmbedder(models, log, agent="harness.embeddings"))
    cost = cost_report(conn, models)
    lines += ["", f"Cost: ${cost['total_cost_usd']:.4f} ({sum(r['calls'] for r in cost['rows'])} calls)."]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
