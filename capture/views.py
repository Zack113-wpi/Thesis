"""Read-only views of a case for the CLI and the workbench (U2): show, gaps, what an ingest, round or
answer did, trace and export.

Nothing here writes. `trace` follows one record back to the input it came
from, the LLM call that proposed it (every attempt) and every Merge decision
about it.
"""

from __future__ import annotations

import json
from collections import Counter

from capture.schema import NONE, InputKind, ProposalKind, Record
from capture.store import CaptureStore
from core.calllog import CallLogger
from core.db import now_iso
from core.render import render_record, render_records


def _indent(text: str, prefix: str = "    ") -> str:
    return "\n".join(prefix + line for line in text.splitlines())


def _snip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _compact(details: dict) -> str:
    return json.dumps(details, ensure_ascii=False)


# ---------------------------------------------------------------------------
# show / gaps
# ---------------------------------------------------------------------------


def show_text(store: CaptureStore, case_id: str) -> str:
    records = store.get_case_records(case_id)
    inputs = store.get_inputs(case_id)
    if not records and not inputs:
        return f"No case {case_id!r} in this database."
    states = Counter(g.state.value for g in store.list_gaps(case_id))
    summary = store.get_summary(case_id)
    lines = [
        f"Case {case_id}: {len(records)} records from {len(inputs)} inputs; gaps: {states['open']} open, "
        f"{states['asked']} asked, {states['answered']} answered; "
        f"{len(store.pending_questions(case_id))} question(s) waiting for an answer.",
        "",
        f"Summary (version {summary.version if summary else 0}):",
        summary.text if summary else "(none yet)",
        "",
        "Timeline:",
        render_records(records, confirmed_ids=store.confirmed_record_ids(case_id)),
    ]
    return "\n".join(lines)


def gaps_text(store: CaptureStore, case_id: str, states: set[str] | None = None) -> str:
    gaps = [g for g in store.list_gaps(case_id) if states is None or g.state.value in states]
    if not gaps:
        return "(no gaps)"
    lines = []
    for g in gaps:
        records = ",".join(g.record_ids) or "case"
        lines.append(f"{g.gap_id:5} {g.state.value:8} {g.rule.value:20} [{records}] {g.description}")
        for q in store.questions_for_gap(g.gap_id):
            answers = [i.input_id for i in store.answer_inputs(q.question_id)]
            status = f"answered in {', '.join(answers)}" if answers else "no answer yet"
            lines.append(f"      {q.question_id} (round {q.round}, rank {q.rank}, {status}): {q.text}")
    counts = Counter(g.state.value for g in gaps)
    lines.append(f"\n{len(gaps)} gaps: " + ", ".join(f"{n} {s}" for s, n in counts.items()))
    return "\n".join(lines)


def questions_text(store: CaptureStore, questions) -> str:
    lines = []
    for q in questions:
        gap = store.get_gap(q.gap_id)
        lines.append(f"{q.question_id} (round {q.round}, rank {q.rank}; gap {gap.gap_id} {gap.rule.value}):")
        lines.append(f"    {q.text}")
    return "\n".join(lines) if lines else "(no questions)"


# ---------------------------------------------------------------------------
# What one ingest, round or answer did (U2: shared by the CLI and the workbench)
# ---------------------------------------------------------------------------


def gap_update_line(update) -> str:
    return (f"Gaps: {len(update.opened)} opened, {len(update.resolved)} closed by this input, "
            f"{len(update.still_firing)} already known.")


def ingest_report(store: CaptureStore, case_id: str, result) -> str:
    """After `CapturePipeline.ingest`: counts, gaps, the case summary and the timeline (new records marked)."""
    summary = store.get_summary(case_id)
    return "\n".join([
        (f"Input {result.input_id}: {result.chunks} chunk(s), {len(result.created)} records created, "
         f"{len(result.rejected)} rejected, {len(result.disputed)} marked disputed, "
         f"{result.failed_chunks} chunk(s) failed extraction."),
        gap_update_line(result.gaps),
        "",
        f"Case summary (version {summary.version if summary else 0}):",
        summary.text if summary else "(none)",
        "",
        "Timeline:",
        render_records(store.get_case_records(case_id), result.created, store.confirmed_record_ids(case_id)),
    ])


def round_report(store: CaptureStore, result, answer_hint: str = "") -> str:
    """After `new_round` or `follow_up_round`: the turning-point detector, gaps and the questions written.
    `answer_hint` is added when there are questions (the CLI's "Answer with: ..." line)."""
    lines = []
    tp = result.turning_points
    if tp is None:
        lines.append("Follow-up round from the novices' requests (no turning-point detector).")
    elif tp.skipped != "none":
        lines.append(f"Turning-point detector: skipped ({tp.skipped}).")
    elif tp.failed:
        lines.append("Turning-point detector: failed twice (see llm_calls).")
    else:
        lines.append(f"Turning-point detector: {len(tp.created)} proposed and stored as needs_confirmation"
                     f"{' (' + ', '.join(tp.created) + ')' if tp.created else ''}, {len(tp.rejected)} rejected.")
        lines += [f"    rejected ({rej.reason}): {rej.proposal['content']}" for rej in tp.rejected]
    lines.append(gap_update_line(result.gaps))

    run = result.questions
    if run.skipped != "none":
        lines.append(f"\nNo questions: {run.skipped}.")
    elif run.failed:
        lines.append("\nQuestion writer failed twice (see llm_calls); no questions this round.")
    else:
        rnd = run.round
        lines.append(f"\nRound {rnd.round}: {len(rnd.questions)} question(s).\n")
        lines.append(questions_text(store, rnd.questions))
        if rnd.flags:
            lines.append("\nRecords flagged as too vague:")
            lines += [f"    {f.record_id}: {f.reason}" for f in rnd.flags]
        if rnd.rejected:
            lines.append("\nProposals dropped by the checks:")
            lines += [f"    {rej.reason}: {rej.proposal}" for rej in rnd.rejected]
        if rnd.questions and answer_hint:
            lines.append(f"\n{answer_hint}")
    return "\n".join(lines)


def answer_report(store: CaptureStore, question, result) -> str:
    """After `CapturePipeline.answer`: counts, the gap's new state, expert verdicts and the new records."""
    gap = store.get_gap(question.gap_id)
    lines = [
        (f"Input {result.input_id} answers {question.question_id}: {len(result.created)} records created, "
         f"{len(result.rejected)} rejected, {len(result.disputed)} marked disputed, "
         f"{result.failed_chunks} chunk(s) failed extraction."),
        f"Gap {gap.gap_id} ({gap.rule.value}) is now {gap.state.value}.",
    ]
    for c in result.confirmations:
        outcome = c.get("applied") or f"dropped: {c['dropped']}"
        lines.append(f"Expert verdict on {c['record_id']}: {c['verdict']} ({outcome}).")
    lines.append(gap_update_line(result.gaps))
    records = store.get_case_records(question.case_id)
    new = [r for r in records if r.record_id in set(result.created)]
    if new:
        lines.append("\nNew records (numbered by timeline position):")
        position = {r.record_id: i for i, r in enumerate(records, start=1)}
        confirmed = store.confirmed_record_ids(question.case_id)
        lines += [render_record(position[r.record_id], r, confirmed=r.record_id in confirmed) for r in new]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# trace
# ---------------------------------------------------------------------------


def _proposed_as(call: dict, temp_id: str, record: Record) -> dict | None:
    """The candidate with this temp_id in a call's parsed output (extractor or detector)."""
    try:
        parsed = json.loads(call["parsed_output"])
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, dict):
        return None
    if "records" in parsed:
        for cand in parsed["records"]:
            if cand.get("temp_id") == temp_id:
                return cand
    if "turning_points" in parsed and temp_id.startswith("tp") and temp_id[2:].isdigit():
        i = int(temp_id[2:]) - 1
        if 0 <= i < len(parsed["turning_points"]):
            return parsed["turning_points"][i]
    return None


def _source_calls(store: CaptureStore, calls: CallLogger, record: Record, created: dict) -> list[dict]:
    """The calls behind a record: from the "created" log entry, or (records merged before the
    IDs were logged) the ok extractor calls for its input whose output has its temp_id and content."""
    ids = created.get("llm_call_ids")
    if ids:
        return [c for c in (calls.get(i) for i in ids) if c]
    found = []
    for c in calls.rows("capture.extractor"):
        ctx = json.loads(c["context"] or "{}")
        if ctx.get("input_id") != record.input_id or c["status"] != "ok":
            continue
        cand = _proposed_as(c, created.get("temp_id", ""), record)
        if cand and cand.get("content", "").strip() == record.content:
            found.append(c)
    return found


def _call_line(c: dict) -> str:
    reasoning = f" ({c['reasoning_tokens']} reasoning)" if c["reasoning_tokens"] else ""
    error = f" · error: {_snip(c['error'], 120)}" if c["status"] != "ok" and c["error"] else ""
    return (f"call {c['call_id']} · {c['agent']} · {c['model']} · {c['status']} · attempt {c['attempt']} · "
            f"{c['input_tokens']} in / {c['output_tokens']} out{reasoning} · {c['latency_ms'] / 1000:.1f} s · "
            f"prompt {c['prompt_file']} @ {c['prompt_sha'][:12]}{error}")


def trace_text(store: CaptureStore, calls: CallLogger, record_id: str) -> str:
    record = store.get_record(record_id)
    if record is None:
        return f"No record {record_id!r} in this database."
    timeline = store.get_case_records(record.case_id)
    position = [r.record_id for r in timeline].index(record_id) + 1
    confirmed = record_id in store.confirmed_record_ids(record.case_id)
    out = [f"Record {record_id} (case {record.case_id}, position {position} of {len(timeline)})",
           _indent(render_record(position, record, confirmed=confirmed), "  ")]

    incoming = store.get_relations(target_id=record_id)
    if incoming:
        out.append("  Pointed to by: " + "; ".join(f"{r.source_record_id} {r.type.value}" for r in incoming))
    out.append("  Status history: " + "; ".join(
        f"{h['status']} ({h['reason']}, {h['input_id']})" for h in store.get_status_history(record_id)))

    # 1. the input
    inp = store.get_input(record.input_id)
    out += ["", f"Input {inp.input_id} · {inp.kind.value} · source {inp.source_path} · {inp.created_time}"]
    if inp.kind == InputKind.answer:
        q = store.get_question(inp.question_id)
        gap = store.get_gap(q.gap_id)
        out.append(f"  Answers {q.question_id} (round {q.round}, rank {q.rank}; gap {gap.gap_id} {gap.rule.value}): "
                   f"{q.text}")
    out.append(_indent(_snip(inp.text, 600)))

    # 2. the LLM call(s) that proposed it
    log = store.get_merge_log(record_id=record_id)
    created = next((e.details for e in log if e.decision == "created"), {})
    source_calls = _source_calls(store, calls, record, created)
    out += ["", "Proposed by:"]
    if not source_calls and created.get("llm_call_ids"):
        out.append(f"  (LLM call(s) {', '.join(map(str, created['llm_call_ids']))} are not in this database: "
                   "the case was restored from an export)")
    elif not source_calls:
        out.append("  (no LLM call found: written directly, e.g. by a test)")
    for c in source_calls:
        out.append("  " + _call_line(c))
    accepted = [c for c in source_calls if c["status"] == "ok"]
    if accepted:
        cand = _proposed_as(accepted[-1], created.get("temp_id", ""), record)
        if cand is not None:
            out += [f"  As proposed ({created.get('temp_id')}):", _indent(json.dumps(cand, indent=2,
                                                                                    ensure_ascii=False))]
    for p in store.get_proposals(record.case_id, ProposalKind.turning_point):
        if p.result_id == record_id:
            out.append(f"  Specialist rationale: {p.payload.get('rationale', NONE)}")

    # 3. what Merge did
    out += ["", f"Merge decisions:"]
    for e in log:
        where = "" if e.input_id == record.input_id else f" (input {e.input_id})"
        out.append(f"  {e.decision:20} {_compact(e.details)}{where}")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# export
# ---------------------------------------------------------------------------


def export_case(store: CaptureStore, case_id: str) -> dict:
    """Everything about one case as plain JSON (no embeddings)."""
    records = store.get_case_records(case_id)
    summaries = []
    version = 1
    while (s := store.get_summary(case_id, version)) is not None:
        summaries.append(s.model_dump())
        version += 1
    return {
        "case_id": case_id,
        "exported_time": now_iso(),
        "summary": summaries[-1] if summaries else None,
        "summaries": summaries,
        "records": [{**r.model_dump(), "status_history": store.get_status_history(r.record_id)} for r in records],
        "inputs": [i.model_dump() for i in store.get_inputs(case_id)],
        "gaps": [{**g.model_dump(), "history": store.gap_history(g.gap_id)} for g in store.list_gaps(case_id)],
        "questions": [{**q.model_dump(), "answer_input_ids": [i.input_id for i in store.answer_inputs(q.question_id)]}
                      for q in store.list_questions(case_id)],
        "vague_flags": [f.model_dump() for f in store.get_vague_flags(case_id)],
        "proposals": [p.model_dump() for p in store.get_proposals(case_id)],
        "merge_log": [e.model_dump() for i in store.get_inputs(case_id) for e in store.get_merge_log(input_id=i.input_id)],
    }
