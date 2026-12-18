"""Frame-classifier replay (P3, Q52): the same logged inputs on another tier, and how the labels compare.

    python scripts/classifier_replay.py run <tutor.db> <replay.db> [--tier cheap] [--run N] [--limit N]
    python scripts/classifier_replay.py compare <tutor.db> <replay.db> <out_folder> [--run N]

`run` sends every frame-classifier call logged in <tutor.db> again, with the same messages, to the
model of `--tier`, and logs the replay's calls to <replay.db> (never to the run's DB, which is opened
read-only). It stops if the classifier prompt has changed since the run. Turns already replayed in
the same `--run` are skipped, so it can be started again after an interruption.

`compare` writes `summary.md`, `turns.csv` and `sessions.csv` to <out_folder>. See
tutor/classifier_replay.py for what the comparison can and can't say.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.calllog import CallLogger
from core.config import load_env
from core.costs import cost_report
from core.db import connect
from core.llm import LLMClient, OpenAIBackend
from core.model_config import load_models_config
from core.prompts import load_prompt
from tutor.classifier import AGENT
from tutor.classifier_replay import (
    LABELS,
    agreement,
    change_counts,
    compare,
    fact_agreement,
    logged_outcomes,
    logged_turns,
    prompt_shas,
    replay_turns,
    replayed,
    session_outcomes,
)
from tutor.config import load_tutor_config
from tutor.schema import Phase


def cmd_run(args) -> int:
    turns = logged_turns(args.tutor_db)
    current = load_prompt(AGENT).sha
    if prompt_shas(args.tutor_db) != {current}:
        print(f"The {AGENT} prompt has changed since this run; a replay would not use the run's prompt.",
              file=sys.stderr)
        return 1
    load_env()
    models = load_models_config()
    if args.tier not in models.tiers:
        print(f"No tier {args.tier!r} in config/models.yaml.", file=sys.stderr)
        return 2
    models = models.model_copy(update={"agents": {**models.agents, AGENT: args.tier}})
    log = CallLogger(connect(args.replay_db))
    llm = LLMClient(models, log, OpenAIBackend(models.request), retries=load_tutor_config().validation_retries)
    started = time.monotonic()

    def progress(n, t):
        if n % 10 == 0:
            print(f"  {n} sent (last: {t.session_id} turn {t.turn}), {time.monotonic() - started:.0f} s", flush=True)

    print(f"Replaying {len(turns)} logged turns on {models.resolve(AGENT).model} (run {args.run}).", flush=True)
    sent = replay_turns(turns, llm, run=args.run, limit=args.limit, progress=progress)
    report = cost_report(log.conn, models)
    print(f"Sent {sent}; replay DB total ${report['total_cost_usd']:.4f} (estimated, prices unverified).")
    return 0


def _pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "0/0"


def _kappa(k) -> str:
    return "n/a" if k is None else f"{k:.2f}"


def cmd_compare(args) -> int:
    turns = logged_turns(args.tutor_db)
    results = replayed(args.replay_db, run=args.run)
    rows = compare(turns, results)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    models = load_models_config()
    a_model = turns[0].model if turns else "?"
    b_models = sorted({r.model for r in results.values()})
    missing = [r for r in rows if r.b is None]
    failed = [r for r in rows if r.b is not None and r.b_out is None]
    labelled = [r for r in rows if r.b_out is not None]

    with (out / "turns.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["call_id", "lesson_version", "session_id", "stage_id", "turn", "phase", "hint_level"]
                   + [f"{side}_{k}" for k in LABELS for side in ("a", "b")] + ["b_attempts"])
        for r in rows:
            a, b = r.labels("a"), r.labels("b")
            w.writerow([r.turn.call_id, r.turn.lesson_version, r.turn.session_id, r.turn.stage_id, r.turn.turn,
                        r.turn.phase.value, r.turn.hint_level]
                       + [v for k in LABELS for v in (a[k], b[k])] + [r.b.attempts if r.b else 0])

    sessions = session_outcomes(rows)
    stored = logged_outcomes(args.tutor_db)
    with (out / "sessions.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["lesson_version", "session_id", "stage_id", "turns", "stored_outcome", "a_reframe_turn",
                    "a_hint_level", "a_outcome", "b_reframe_turn", "b_hint_level", "b_outcome", "b_failed_turns"])
        for s in sessions:
            a, b = s.a_reframe or (-1, -1), s.b_reframe or (-1, -1)
            w.writerow([s.lesson_version, s.session_id, s.stage_id, s.turns,
                        stored.get((s.session_id, s.stage_id), ("none",))[0], a[0], a[1], s.a_outcome.value,
                        b[0], b[1], s.b_outcome.value, s.b_failed_turns])

    n_replayed = len(rows) - len(missing)
    first_ok = _pct(sum(r.b.first_attempt_ok for r in rows if r.b), n_replayed)
    reproduced = sum((s.a_outcome.value, *(s.a_reframe or (-1, -1))) == tuple(stored.get((s.session_id, s.stage_id), ()))
                     for s in sessions)
    title = f"# Classifier replay: {a_model} (a, the run) against {', '.join(b_models) or '?'} (b, replay run {args.run})"
    counts = (f"- Turns logged: {len(rows)}; replayed: {n_replayed}; no valid output after the retry: {len(failed)}; "
              f"valid at the first attempt: {first_ok}.")
    lines = [title, "", counts,
             f"- Stored outcomes reproduced from the run's own labels: {_pct(reproduced, len(sessions))}.",
             "", "## Agreement per label", "",
             "| Label | All turns | Kappa | Before the reveal | Kappa |", "| --- | --- | --- | --- | --- |"]
    pre = {Phase.frame, Phase.investigate, Phase.survival}
    for label in LABELS:
        all_ = agreement(labelled, label)
        before = agreement(labelled, label, only=lambda r: r.turn.phase in pre)
        lines.append(f"| {label} | {_pct(all_.same, all_.n)} | {_kappa(all_.kappa)} | "
                     f"{_pct(before.same, before.n)} | {_kappa(before.kappa)} |")
    for version in sorted({r.turn.lesson_version for r in labelled}):
        lines += ["", f"Lesson v{version} only:", ""]
        for label in ("move_type", "frame_match", "accounts_for_trigger", "reframe"):
            ag = agreement(labelled, label, only=lambda r, v=version: r.turn.lesson_version == v)
            lines.append(f"- {label}: {_pct(ag.same, ag.n)}, kappa {_kappa(ag.kappa)}")

    note = ("The facts the merge and the policy take from the labels (tutor/classifier_replay.py, `policy_facts`), "
            "on the turns where the session uses each one.")
    lines += ["", "## What the session would do differently", "", note, "",
              "| Fact | Turns | Same | Disagreements (a → b) |", "| --- | --- | --- | --- |"]
    for fact, (n, same_n, diffs) in fact_agreement(labelled).items():
        listed = "; ".join(f"{x} → {y}: {k}" for (x, y), k in diffs.most_common(4)) or "none"
        lines.append(f"| {fact} | {n} | {_pct(same_n, n)} | {listed} |")

    for label in ("frame_match", "accounts_for_trigger", "move_type", "reframe"):
        ag = agreement(labelled, label)
        diffs = sorted(((n, a, b) for (a, b), n in ag.pairs.items() if a != b), reverse=True)
        lines += ["", f"## Disagreements: {label} (a → b)", ""]
        lines += [f"- {a} → {b}: {n}" for n, a, b in diffs] or ["- none"]

    lines += ["", "## Change types", "", "| Change type | a | b | On the same turn in both |",
              "| --- | --- | --- | --- |"]
    for k, (a, b, both) in change_counts(labelled).items():
        lines.append(f"| {k} | {a} | {b} | {both} |")

    header = ("| Lesson | Session | Turns | a: reframe turn (hint level) | a: outcome | b: reframe turn (hint level) "
              "| b: outcome | b: turns without a label |")
    lines += ["", "## Turning-point outcome per session", "", header,
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s in sessions:
        fa = f"{s.a_reframe[0]} ({s.a_reframe[1]})" if s.a_reframe else "none"
        fb = f"{s.b_reframe[0]} ({s.b_reframe[1]})" if s.b_reframe else "none"
        lines.append(f"| v{s.lesson_version} | {s.session_id} | {s.turns} | {fa} | {s.a_outcome.value} | {fb} | "
                     f"{s.b_outcome.value} | {s.b_failed_turns} |")
    same_outcome = sum(s.a_outcome == s.b_outcome for s in sessions)
    same_turn = sum(s.a_reframe is not None and s.b_reframe is not None and s.a_reframe[0] == s.b_reframe[0]
                    for s in sessions)
    same = f"- Same outcome: {_pct(same_outcome, len(sessions))}; same reframe turn: {_pct(same_turn, len(sessions))}."
    lines += ["", same]

    conn = connect(args.replay_db, read_only=True)
    cost = cost_report(conn, models)
    conn.close()
    a_lat = sorted(r.turn.latency_ms for r in rows)
    b_lat = sorted(r.b.latency_ms for r in rows if r.b)
    lines += ["", "## Cost and latency", ""]
    for c in cost["rows"]:
        usd = "n/a" if c["cost_usd"] is None else f"${c['cost_usd']:.4f}"
        lines.append(f"- Replay {c['model']}: {c['calls']} calls, {c['input_tokens']} input tokens "
                     f"({c['cached_tokens']} cached), {c['output_tokens']} output, {usd} (prices unverified).")
    if a_lat and b_lat:
        lines.append(f"- Latency per turn, median: a {a_lat[len(a_lat) // 2] / 1000:.1f} s, "
                     f"b {b_lat[len(b_lat) // 2] / 1000:.1f} s.")
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="classifier_replay.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("tutor_db")
    r.add_argument("replay_db")
    r.add_argument("--tier", default="cheap")
    r.add_argument("--run", type=int, default=1)
    r.add_argument("--limit", type=int)
    c = sub.add_parser("compare")
    c.add_argument("tutor_db")
    c.add_argument("replay_db")
    c.add_argument("out")
    c.add_argument("--run", type=int, default=1)
    args = p.parse_args(argv)
    for db in (args.tutor_db,) + ((args.replay_db,) if args.cmd == "compare" else ()):
        if not Path(db).exists():
            print(f"No database at {db}", file=sys.stderr)
            return 1
    return cmd_run(args) if args.cmd == "run" else cmd_compare(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
