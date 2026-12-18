"""Text views of a stored tutor session, for `tutor state` and `tutor trace` (T4).

Both read tutor.db only. `state` is where the session stands now: the learner state, the memory view
the responder gets, and the ledger. `trace` is how it got there, turn by turn: the novice's message,
the classifier's output, what learner merge wrote and logged, the handler's replies, the rule that
fired and its state changes, the summary, the gate context's size, the leak checks and the reply.
"""

from __future__ import annotations

import json
from collections import defaultdict

from tutor import memory
from tutor.schema import LearnerState
from tutor.store import TutorStore


def _yn(flag: bool) -> str:
    return "yes" if flag else "no"


def _ids(values) -> str:
    return ", ".join(values) if values else "(none)"


def _short(text: str, n: int = 160) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 3] + "..."


def _indent(text: str, prefix: str = "    ") -> str:
    return "\n".join(prefix + line for line in text.splitlines())


def session_header(store: TutorStore, session_id: str) -> str:
    row = store.session(session_id)
    note = " · UNREVIEWED lesson" if row["lesson_reviewed"] == 0 else ""
    return (f"Session {session_id} · learner {row['learner_id']} · lesson {row['lesson_id']} "
            f"v{row['lesson_version']}{note} · case {row['case_id']} · mode {row['mode']} · "
            f"started {row['created_time']}")


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------


def _support_flags(s: LearnerState) -> str:
    """Fading's flags (T7, Q40), if any."""
    flags = [name for name, on in (("data hints", s.support.data_hints), ("open probes", s.support.open_probes),
                                   ("explain reasoning", s.support.explain_reasoning)) if on]
    return f" ({', '.join(flags)})" if flags else ""


def state_view(store: TutorStore, session_id: str, raw_turns_in_memory: int) -> str:
    s: LearnerState = store.load_state(session_id)
    hints = " ".join(f"{k}={v}" for k, v in s.hint_level.items())
    outcomes = " ".join(f"{k}={v.value}" for k, v in s.tp_outcomes.items()) or "(none)"
    checks = "; ".join(f"{k}: {_ids(v)}" for k, v in s.stage_checks.items())
    lines = [
        session_header(store, session_id),
        "",
        f"Learner state (turn {s.turn}{', ENDED' if s.ended else ''}):",
        f"  stage {s.stage_id} (index {s.stage_index}) · phase {s.phase.value} · committed {_yn(s.committed)}",
        (f"  hint level {hints} · support: tier {s.support.tier.value}, start level {s.support.start_hint_level}, "
         f"probes before hint {s.support.probes_before_hint}" + _support_flags(s)),
        (f"  stages {s.start_stage + 1} to {'the end' if s.end_stage is None else s.end_stage + 1}"
         + (" · opened with the cross-case question" if s.cross_case else "")),
        (f"  unproductive {s.unproductive_count} · investigate turns {s.investigate_turns} · "
         f"trigger seen {_yn(s.trigger_seen)} · survival answered {_yn(s.survival_answered)}, "
         f"committed {_yn(s.survival_committed)}"),
        f"  released: {_ids(s.released_ids)}",
        f"  cited: {_ids(s.cited_ids)}",
        f"  checks released: {checks}",
        f"  held requests: {_ids(s.held_request_ids)} · revealed stages: {_ids(s.revealed_stages)}",
        f"  reframe turn: {json.dumps(s.reframe_turn)} · TP outcomes: {outcomes}",
    ]

    records = store.records(session_id)
    ledger = store.ledger_items(session_id)
    summary = store.latest_summary(session_id)
    summary_line = (f"(version {summary['version']}, turn {summary['turn']}) {summary['text']}"
                    if summary else memory.NO_SUMMARY)
    lines += ["", "Memory view (what the responder gets):",
              f"  Summary {summary_line}",
              "  Current frame:", _indent(memory.current_frame(records)),
              "  Open items:", _indent(memory.open_items(ledger)),
              f"  Last {raw_turns_in_memory} turns:", _indent(memory.raw_turns(store.turns(session_id),
                                                                               raw_turns_in_memory))]

    open_n = sum(not i.closed for i in ledger)
    lines += ["", f"Ledger ({len(ledger)} items, {open_n} open):"]
    for i in ledger:
        status = (f"closed turn {i.closed_turn} ({i.close_reason})" if i.closed else "OPEN")
        lines.append(f"  {i.item_id} · {i.kind.value} · {i.record_id} · stage {i.stage_id} · opened turn "
                     f"{i.opened_turn} · {status}: {_short(i.description, 100)}")
    if not ledger:
        lines.append("  (empty)")

    lines += ["", f"Novice records ({len(records)}):"]
    for r in records:
        rel = "; ".join(f"{x.type.value} {x.target_id}" for x in r.relations)
        lines.append(f"  {r.record_id} · turn {r.turn} · {r.stage_id} · {r.record_type.value} · {r.status.value}"
                     f"{' · ' + rel if rel else ''}: {_short(r.content, 100)}")
    tps = store.tp_outcomes(session_id)
    if tps:
        lines += ["", "Turning-point outcomes:"]
        lines += [f"  {t['stage_id']} ({t['turning_point_id']}): {t['outcome']} · reframe turn {t['reframe_turn']} "
                  f"at hint level {t['hint_level_at_reframe']} · scored turn {t['reveal_turn']} at hint level "
                  f"{t['hint_level_at_reveal']}" for t in tps]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# trace
# ---------------------------------------------------------------------------


def _by_turn(rows) -> dict[int, list]:
    out: dict[int, list] = defaultdict(list)
    for r in rows:
        out[r["turn"]].append(r)
    return out


def _classifier(row) -> list[str]:
    o = json.loads(row["output_json"])
    tp = o["tp_comparison"]
    labels = {"accounts for trigger": tp["accounts_for_trigger"], "frame match": tp["frame_match"],
              "survival": tp["survival_response"], "reflection": o["reflection_quality"]}
    shown = " · ".join(f"{k} {v}" for k, v in labels.items() if v != "not_applicable")
    lines = [f"classifier ({row['source']}): move {o['move_type']}" + (f" · {shown}" if shown else "")]
    for c in o["changes"]:
        extra = [f"target {c['target_record_id']}"] if c["target_record_id"] != "none" else []
        if c["check_query"] != "none":
            extra.append(f'query "{c["check_query"]}"')
        if c["released_item_ids"]:
            extra.append("cites " + ",".join(c["released_item_ids"]))
        if c["stance"] != "n/a":
            extra.append(c["stance"])
        lines.append(f"  - {c['change_type']} [{c['confidence']}] {_short(c['content'], 100)}"
                     + (f" ({'; '.join(extra)})" if extra else ""))
    return lines


def _state_changes(rows, cause_filter) -> list[str]:
    """Each logged change: lists that grow show what was added, dicts show the keys that changed."""
    out = []
    for r in rows:
        if r["field"] == "turn" or not cause_filter(r["cause"]):
            continue
        old, new, f = json.loads(r["old_value"]), json.loads(r["new_value"]), r["field"]
        if isinstance(old, list) and isinstance(new, list) and new[: len(old)] == old and len(new) > len(old):
            out.append(f"{f} + {', '.join(map(str, new[len(old):]))}")
        elif isinstance(old, dict) and isinstance(new, dict):
            out += [f"{f}[{k}] {json.dumps(old.get(k))} → {json.dumps(new.get(k))}"
                    for k in sorted(set(old) | set(new)) if old.get(k) != new.get(k)]
        else:
            out.append(f"{f} {_short(json.dumps(old), 60)} → {_short(json.dumps(new), 60)}")
    return out


def _leak(row) -> str:
    hits, exempt = json.loads(row["hits"]), json.loads(row["exempt"])
    what = ", ".join(sorted({f"{h['target']}" for h in hits})) if hits else ""
    line = (f"{row['checked']} {row['draft_kind']}: {row['outcome']} · {len(hits)} hit(s)"
            f"{' (' + what + ')' if what else ''} · {len(exempt)} exempt")
    if row["reason"] not in ("none", ""):
        line += f" · {row['reason']}"
    return line


def trace_view(store: TutorStore, session_id: str, turn: int | None = None, show_context: bool = False) -> str:
    sid = session_id
    turns = _by_turn(store.turns(sid))
    classified = {r["turn"]: r for r in store.classifier_outputs(sid)}
    records = defaultdict(list)
    for r in store.records(sid):
        records[r.turn].append(r)
    merges = _by_turn(store.merge_log(sid))
    state_log = _by_turn(store.state_log(sid))
    replies = _by_turn(store.handler_replies(sid))
    decisions = {r["turn"]: r for r in store.decisions(sid)}
    summaries = _by_turn(store.summaries(sid))
    gates = {r["turn"]: r for r in store.gate_contexts(sid)}
    leaks = _by_turn(store.leak_checks(sid))

    lines = [session_header(store, sid)]
    for t in sorted(decisions):
        if turn is not None and t != turn:
            continue
        d = decisions[t]
        moves = json.loads(d["moves_json"])
        lines += ["", f"── turn {t} · stage {d['stage_id']} · phase {d['phase']}"]
        for m in turns.get(t, []):
            if m["role"] == "novice":
                lines.append(f"novice: {_short(m['text'], 300)}")
        if t in classified:
            lines += _classifier(classified[t])
        if records.get(t):
            lines.append("records: " + "; ".join(f"{r.record_id} {r.record_type.value}" for r in records[t]))
        for m in merges.get(t, []):
            lines.append(f"merge log: {m['decision']} {m['record_id']}: {_short(m['details'], 120)}")
        merged = _state_changes(state_log.get(t, []), lambda c: c == "merge")
        if merged:
            lines.append("merge state: " + "; ".join(merged))
        for h in replies.get(t, []):
            scores = ", ".join(f"{s:.2f}" for s in json.loads(h["scores"]))
            lines.append(f'handler: "{h["check_query"]}" → {h["kind"]} {_ids(json.loads(h["check_ids"]))} '
                         f"({h['matched_by']}{', ' + scores if scores else ''})")
        lines.append(f"rule {d['rule_id']} → " + ", ".join(m["move"] for m in moves))
        rule = d["rule_id"]
        decided = _state_changes(state_log.get(t, []), lambda c, r=rule: c == r)
        if decided:
            lines.append("decision state: " + "; ".join(decided))
        for s in summaries.get(t, []):
            lines.append(f"summary v{s['version']} ({s['reason']}): {len(s['text'].split())} words")
        if t in gates:
            g = gates[t]
            lines.append(f"gate context: {g['chars']} chars · records shown {_ids(json.loads(g['record_ids']))}")
            if show_context:
                lines += ["gate context text:", _indent(g["text"])]
        for row in leaks.get(t, []):
            lines.append("leak check: " + _leak(row))
        for m in turns.get(t, []):
            if m["role"] == "tutor":
                lines.append(f"tutor: {_short(m['text'], 300)}")
    return "\n".join(lines)
