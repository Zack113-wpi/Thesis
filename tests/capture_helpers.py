"""Builders for hand-made capture cases used across tests."""

from __future__ import annotations

from capture.merge import Merge, MergeResult
from capture.schema import NA, NONE, UNKNOWN, GapRule, InputKind
from capture.store import CaptureStore
from capture.supervisor import GapFinding


def cand(temp_id: str, item_type: str, content: str, **overrides) -> dict:
    """A valid candidate record with explicit defaults; override any field."""
    base = {
        "temp_id": temp_id,
        "item_type": item_type,
        "content": content,
        "raw_value": NONE if item_type == "observation" else NA,
        "event_time": UNKNOWN,
        "source": "expert_testimony",
        "confidence": "unstated",
        "status": "active",
        "context_tags": [],
        "relations": [],
        "frame_before": NA,
        "trigger": NA,
        "frame_after": NA,
        "behavior_change": NA,
    }
    if item_type == "turning_point":
        base.update(frame_before="mechanical fault", trigger=UNKNOWN,
                    frame_after="hydraulic problem", behavior_change="stopped realigning; tested flow")
    base.update(overrides)
    return base


def rel(type: str, target: str, note: str = "test relation") -> dict:
    return {"type": type, "target": target, "note": note}


def ingest(store: CaptureStore, merge: Merge, case_id: str, candidates: list[dict],
           kind: str = "document", question_id: str = NONE) -> MergeResult:
    input_id = store.add_input(case_id, InputKind(kind), f"{kind} text for {case_id}", question_id=question_id)
    return merge.merge(input_id, candidates)


def ask(store: CaptureStore, case_id: str, rule: GapRule, target: str, record_ids: list[str] | None = None,
        key: str = "") -> str:
    """Create a gap pointing at `target` and a question for it; returns the question ID.

    The fingerprint is the supervisor's, so a gap made here is the same gap the rules would open.
    """
    record_ids = record_ids if record_ids is not None else ([] if target == NONE else [target])
    finding = GapFinding(rule, tuple(record_ids), target, f"test gap on {target}", key)
    gap_id = store.add_gap(case_id, rule, record_ids, target, finding.description, finding.fingerprint)
    return store.add_question(case_id, gap_id, round=1, rank=1, text=f"question about {target}")


def order(store: CaptureStore, case_id: str) -> list[str]:
    return [r.record_id for r in store.get_case_records(case_id)]


PUMP_CASE = [
    cand("c1", "observation", "Vibration alarm on pump P-101", raw_value="0.8 -> 2.4 mm/s over 3 h"),
    cand("c2", "hypothesis", "Shaft misalignment at the coupling"),
    cand("c3", "action", "Laser alignment check on the coupling"),
    cand("c4", "observation", "Alignment within spec", raw_value="0.02 mm offset"),
    cand("c5", "hypothesis", "Low-flow recirculation inside the pump"),
    cand("c6", "decision", "Raise the minimum-flow setpoint"),
]
"""The example timeline from the design discussion: R1..R6 when ingested first."""
