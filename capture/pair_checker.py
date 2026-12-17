"""Q16 pair checker: is a new record a restatement of, or in conflict with, an earlier one?

After an input's records are merged, each new record is paired with the most
similar records from earlier inputs of the case (any item type, cosine at or
above `pair_check.min_similarity`, at most `top_k`). An LLM (capture.pair_checker)
proposes a verdict per pair; Merge applies them (`Merge.apply_pair_checks`):
- same:        the new record is marked disputed, "restates Rx"
- contradicts: a `contradicts` link from the new record to the earlier one
- different:   nothing
Every verdict is logged to merge_log, so trace shows it.

Pairs are not checked when the new record is already disputed (Merge's
near-duplicate check), when the earlier record is disputed, or when a
`revises` or `contradicts` link already joins them. A record's pairs are
checked most similar first, and checking stops at its first "same".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

from capture.config import PairCheckConfig
from capture.schema import NA, NONE, UNKNOWN, Record, RelationType, Status
from capture.store import CaptureStore
from core.embeddings import cosine
from core.llm import LLMClient

PAIR_CHECKER = "capture.pair_checker"
_JOINING = (RelationType.revises, RelationType.contradicts)


class PairVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdict: Literal["same", "contradicts", "different"]
    note: str


@dataclass
class PairCheck:
    new_id: str
    earlier_id: str
    similarity: float
    verdict: str  # same / contradicts / different, or "failed" (the model failed twice; see llm_calls)
    note: str
    llm_call_id: int | None


def render_for_pair(record: Record | dict) -> str:
    """One line per record: ID, type, content, and the raw value and event time if there are any.

    Q46: the time is shown so that a record restating a time the earlier record already holds
    (in its event_time) is not taken as adding a detail."""
    r = record if isinstance(record, dict) else {
        "id": record.record_id, "type": record.item_type.value, "content": record.content,
        "raw_value": record.raw_value, "event_time": record.event_time}
    raw, time = r.get("raw_value"), r.get("event_time")
    raw = f" (raw: {raw})" if raw and raw not in (NONE, NA) else ""
    time = f" (time: {time})" if time and time not in (UNKNOWN, NONE, NA) else ""
    return f"{r['id']} [{r['type']}] {r['content']}{raw}{time}"


def _num(global_id: str) -> int:
    return int(global_id[1:])


class PairChecker:
    def __init__(self, llm: LLMClient, store: CaptureStore, config: PairCheckConfig):
        self.llm = llm
        self.store = store
        self.config = config

    def candidates(self, case_id: str, input_id: str, new_ids: list[str]) -> list[tuple[Record, list[tuple[Record, float]]]]:
        """For each new record that can be checked: earlier records to compare it with, most similar first."""
        records = {r.record_id: r for r in self.store.get_case_records(case_id)}
        joined = {(r.source_record_id, r.target_id) for r in self.store.get_relations(source_ids=list(records))
                  if r.type in _JOINING}
        earlier = [r for r in records.values() if _num(r.input_id) < _num(input_id) and r.status != Status.disputed]
        if not earlier:
            return []
        ids, matrix = self.store.get_embeddings(case_id)
        vectors = dict(zip(ids, matrix))
        earlier_matrix = np.vstack([vectors[r.record_id] for r in earlier])
        out = []
        for rid in new_ids:
            new = records.get(rid)
            if new is None or new.status == Status.disputed:
                continue
            sims = cosine(vectors[rid], earlier_matrix)
            ranked = sorted(zip(earlier, (float(s) for s in sims)), key=lambda t: -t[1])
            pairs = [(e, s) for e, s in ranked if s >= self.config.min_similarity
                     and (rid, e.record_id) not in joined and (e.record_id, rid) not in joined][: self.config.top_k]
            if pairs:
                out.append((new, pairs))
        return out

    def run(self, case_id: str, input_id: str, new_ids: list[str]) -> list[PairCheck]:
        if not self.config.enabled or not new_ids:
            return []
        checks: list[PairCheck] = []
        for new, pairs in self.candidates(case_id, input_id, new_ids):
            for earlier, similarity in pairs:
                result = self.llm.call(
                    PAIR_CHECKER, PairVerdict, {"earlier": render_for_pair(earlier), "new": render_for_pair(new)},
                    context={"case_id": case_id, "input_id": input_id, "purpose": "pair check"},
                    check=lambda v: [] if v.note.strip() else ["note must not be empty"])
                call_id = result.call_ids[-1] if result.call_ids else None
                if result.value is None:
                    checks.append(PairCheck(new.record_id, earlier.record_id, similarity, "failed",
                                            "; ".join(result.problems), call_id))
                    continue
                checks.append(PairCheck(new.record_id, earlier.record_id, similarity, result.value.verdict,
                                        result.value.note.strip(), call_id))
                if result.value.verdict == "same":
                    break
        return checks
