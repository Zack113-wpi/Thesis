"""Numbered, readable text for records, as LLM agents (and people) see them.

    7. [R12 · hypothesis · expert_testimony · confidence: high · active] Shaft misalignment at coupling.

Works on any object with the record attributes, so the tutor gate can reuse it.
"""

from __future__ import annotations

from typing import Iterable


def render_record(n: int, r, new: bool = False, confirmed: bool = False) -> str:
    """`confirmed`: an agent-inferred record the expert confirmed keeps its source and is shown
    as "agent_inferred · confirmed by expert" (Q3)."""
    source = f"{r.source} · confirmed by expert" if confirmed else f"{r.source}"
    head = f"{n}. [{r.record_id} · {r.item_type} · {source} · confidence: {r.confidence} · {r.status}]"
    text = r.content
    if r.raw_value not in ("none", "n/a"):
        text += f" (raw: {r.raw_value})"
    if r.event_time != "unknown":
        text += f" (time: {r.event_time})"
    rels = [f"{rel.type} {rel.target_id}" for rel in getattr(r, "relations", [])]
    if rels:
        text += " {" + "; ".join(rels) + "}"
    if new:
        text += " (new)"
    line = f"{head} {text}"
    if r.item_type == "turning_point":
        line += (f"\n   frame before: {r.frame_before} | trigger: {r.trigger} | "
                 f"frame after: {r.frame_after} | behavior change: {r.behavior_change}")
    return line


def render_records(records: Iterable, new_ids: Iterable[str] = (), confirmed_ids: Iterable[str] = ()) -> str:
    new, confirmed = set(new_ids), set(confirmed_ids)
    lines = [render_record(i, r, r.record_id in new, r.record_id in confirmed) for i, r in enumerate(records, start=1)]
    return "\n".join(lines) if lines else "(no records yet)"
