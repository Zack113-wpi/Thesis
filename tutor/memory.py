"""Memory view (code): what the classifier, policy and responder see of the session so far.

Spec, "Memory view":
| Component | Receives |
| --- | --- |
| Frame classifier | current frame, active hypothesis IDs, open items |
| Tutor policy | full structured state and the ledger |
| Socratic responder (through the gate) | summary, open items, last 2-3 raw turns; the full frame history only on reveal and reflect moves |

The session summary is written by the session summarizer (T3); until then it is "(no summary yet)".
"""

from __future__ import annotations

from collections.abc import Sequence

from tutor.schema import LedgerItem, NoviceRecord, NoviceRecordType, NoviceStatus

NO_SUMMARY = "(no summary yet)"

_KIND_LABEL = {
    "check_request": "check request",
    "prediction": "prediction",
    "untested_hypothesis": "untested hypothesis",
    "deflected_question": "deflected question",
    "contradiction": "contradiction",
}


def current_frame(records: Sequence[NoviceRecord]) -> str:
    """The novice's active hypotheses and latest commitment."""
    active = [r for r in records if r.record_type == NoviceRecordType.hypothesis and r.status == NoviceStatus.active]
    commitments = [r for r in records if r.record_type == NoviceRecordType.commitment]
    lines = [f"- {r.record_id} (turn {r.turn}, confidence: {r.confidence}): {r.content}" for r in active]
    if not lines:
        lines = ["- (no active hypothesis)"]
    if commitments:
        c = commitments[-1]
        lines.append(f"- latest commitment {c.record_id} (turn {c.turn}): {c.content}")
    return "\n".join(lines)


def active_hypothesis_ids(records: Sequence[NoviceRecord]) -> list[str]:
    return [r.record_id for r in records
            if r.record_type == NoviceRecordType.hypothesis and r.status == NoviceStatus.active]


def open_items(items: Sequence[LedgerItem]) -> str:
    lines = [f"- {i.item_id} · {_KIND_LABEL[i.kind.value]} · {i.record_id}: {i.description}"
             for i in items if not i.closed]
    return "\n".join(lines) if lines else "- (none)"


def raw_turns(turns: Sequence, n: int) -> str:
    """The last n raw messages (novice and tutor), oldest first."""
    if n <= 0:
        return "- (none)"
    rows = list(turns)[-n:]
    return "\n".join(f"- turn {t['turn']} · {t['role']}: {t['text']}" for t in rows) if rows else "- (none)"


def frame_history(records: Sequence[NoviceRecord]) -> str:
    """Every hypothesis and commitment the novice made, in order, with what became of it."""
    lines = []
    for r in records:
        if r.record_type in (NoviceRecordType.hypothesis, NoviceRecordType.commitment):
            rel = "; ".join(f"{x.type.value} {x.target_id}" for x in r.relations)
            tail = f" {{{rel}}}" if rel else ""
            lines.append(f"- turn {r.turn} · stage {r.stage_id} · {r.record_id} · {r.record_type.value} · "
                         f"{r.status.value}: {r.content}{tail}")
    return "\n".join(lines) if lines else "- (no hypotheses or commitments)"
