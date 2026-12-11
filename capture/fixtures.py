"""Load a hand-built case through Merge (T1's fixture case; T7's linked mock cases).

A case file (YAML) lists inputs, each with its text (`text`, or `text_file` relative to the repo
root) and the records a careful extractor would have produced, as Merge candidates. Omitted
fields take the explicit defaults, so files stay short. Relation targets and turning-point
triggers may name a temp_id from an earlier input of the same file.

Everything goes through `Merge.merge`, so record IDs, sequence placement, relations, `triggered`
links, statuses and the merge log are made exactly as for extracted input. A case file states
what it means, so anything Merge would change is an error in the file: a rejected or coerced
record, a dropped relation, an unresolved trigger, or a record disputed as a near-duplicate.
Merge writes input by input, so load into a fresh database; after an error, delete it and fix
the file.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from capture.merge import Merge
from capture.schema import NA, NONE, TURNING_POINT_FIELDS, UNKNOWN, InputKind, ItemType
from capture.store import CaptureStore
from core.config import REPO_ROOT

_DEFAULTS = {"event_time": UNKNOWN, "confidence": "unstated", "status": "active", "context_tags": [],
             "relations": []}
_INPUT_KEYS = {"kind", "text", "text_file", "records"}
# Merge decisions that mean a record or link did not go in as the file says.
_CHANGED = {"rejected", "coerced", "relation_dropped", "trigger_unresolved", "disputed"}


class CaseFileError(ValueError):
    """The case file is malformed, or Merge did not take a record or link as written."""


@dataclass
class LoadedCase:
    case_id: str
    input_ids: list[str] = field(default_factory=list)
    temp_ids: dict[str, str] = field(default_factory=dict)  # temp_id -> record_id, across inputs


def candidate(record: dict) -> dict:
    """A Merge candidate from a case-file record, with explicit defaults for omitted fields."""
    if "temp_id" not in record or "item_type" not in record or "content" not in record:
        raise CaseFileError(f"a record needs temp_id, item_type and content: {record}")
    try:
        item_type = ItemType(record["item_type"])
    except ValueError:
        raise CaseFileError(f"{record['temp_id']}: unknown item_type {record['item_type']!r}") from None
    out = {**_DEFAULTS, **record}
    out.setdefault("raw_value", NONE if item_type == ItemType.observation else NA)
    for name in TURNING_POINT_FIELDS:
        out.setdefault(name, UNKNOWN if item_type == ItemType.turning_point and name == "trigger" else NA)
    out["relations"] = [dict(rel) for rel in out["relations"]]
    return out


def read_case_file(path: str | Path) -> dict:
    p = Path(path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) - {"case_id", "inputs"} or not data.get("case_id") \
            or not data.get("inputs"):
        raise CaseFileError(f"{p}: expected the keys case_id and inputs")
    for n, inp in enumerate(data["inputs"], start=1):
        unknown = set(inp) - _INPUT_KEYS
        if unknown or ("text" in inp) == ("text_file" in inp) or not inp.get("records"):
            raise CaseFileError(f"{p}: input {n} needs kind, records and one of text / text_file"
                                + (f" (unknown keys: {', '.join(sorted(unknown))})" if unknown else ""))
    return data


def load_case_file(store: CaptureStore, merge: Merge, path: str | Path) -> LoadedCase:
    """Load every input of a case file through Merge. Raises CaseFileError if the case already
    exists or if Merge changed anything the file states."""
    data = read_case_file(path)
    case_id = data["case_id"]
    if store.get_inputs(case_id) or store.get_case_records(case_id):
        raise CaseFileError(f"case {case_id!r} is already in this database")
    loaded = LoadedCase(case_id)
    for inp in data["inputs"]:
        if "text_file" in inp:
            text_path = REPO_ROOT / inp["text_file"]
            text, source_path = text_path.read_text(encoding="utf-8"), inp["text_file"]
        else:
            text, source_path = inp["text"], NONE
        candidates = [_map_earlier(candidate(r), loaded.temp_ids) for r in inp["records"]]
        input_id = store.add_input(case_id, InputKind(inp["kind"]), text, source_path=source_path)
        result = merge.merge(input_id, candidates)
        loaded.input_ids.append(input_id)
        changed = [f"{e.record_id}: {e.decision} {e.details}"
                   for e in store.get_merge_log(input_id=input_id) if e.decision in _CHANGED]
        if result.rejected or result.disputed or changed:
            raise CaseFileError(f"Merge did not take input {input_id} as written: " + "; ".join(changed))
        for c in candidates:
            record = store.get_record(result.temp_ids[c["temp_id"]])
            if record.status.value != c["status"]:
                raise CaseFileError(f"{record.record_id} ({c['temp_id']}) is {record.status.value}, "
                                    f"not {c['status']}")
        overlap = set(result.temp_ids) & set(loaded.temp_ids)
        if overlap:
            raise CaseFileError(f"temp_ids used in two inputs: {', '.join(sorted(overlap))}")
        loaded.temp_ids.update(result.temp_ids)
    return loaded


def _map_earlier(cand: dict, earlier: dict[str, str]) -> dict:
    """Replace temp_ids of records from earlier inputs with their record IDs."""
    for rel in cand["relations"]:
        rel["target"] = earlier.get(rel["target"], rel["target"])
    if cand.get("trigger") in earlier:
        cand["trigger"] = earlier[cand["trigger"]]
    return cand
