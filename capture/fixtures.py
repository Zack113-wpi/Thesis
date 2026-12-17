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

A case set (T7, Q34 (a)) lists case files in load order, then cross-case links between their
turning points, named by case and temp_id. Each link is written as a similar_to / differs_from
relation with its reason, under one input per source case, with the case linker's checks (source
and target are turning points in different cases, the reason is not blank, no duplicate) and a
`relation_added` merge-log entry. A link that fails a check is an error in the file.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from capture.merge import Merge
from capture.schema import (
    CROSS_CASE_RELATIONS,
    NA,
    NONE,
    TURNING_POINT_FIELDS,
    UNKNOWN,
    InputKind,
    ItemType,
    RelationType,
    TargetKind,
)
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


@dataclass
class LoadedSet:
    cases: list[LoadedCase] = field(default_factory=list)
    relation_ids: list[str] = field(default_factory=list)

    def record_id(self, case_id: str, temp_id: str) -> str:
        for loaded in self.cases:
            if loaded.case_id == case_id:
                if temp_id not in loaded.temp_ids:
                    raise CaseFileError(f"case {case_id!r} has no temp_id {temp_id!r}")
                return loaded.temp_ids[temp_id]
        raise CaseFileError(f"case {case_id!r} is not in this set")


def read_case_set(path: str | Path) -> dict:
    p = Path(path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) - {"cases", "links"} or not data.get("cases"):
        raise CaseFileError(f"{p}: expected the keys cases and (optionally) links")
    for n, link in enumerate(data.get("links") or [], start=1):
        if set(link) != {"source", "type", "target", "reason"} \
                or any(set(link[end]) != {"case", "temp_id"} for end in ("source", "target")):
            raise CaseFileError(f"{p}: link {n} needs source and target ({{case, temp_id}}), type and reason")
        if link["type"] not in {t.value for t in CROSS_CASE_RELATIONS}:
            raise CaseFileError(f"{p}: link {n} has type {link['type']!r}, not similar_to or differs_from")
    return data


def load_case_set(store: CaptureStore, merge: Merge, path: str | Path) -> LoadedSet:
    """Load every case file of a set through Merge, in order, then its cross-case links."""
    data = read_case_set(path)
    loaded = LoadedSet()
    for case_file in data["cases"]:
        loaded.cases.append(load_case_file(store, merge, REPO_ROOT / case_file))
    links = data.get("links") or []
    by_source: dict[str, list[dict]] = {}
    for link in links:
        by_source.setdefault(link["source"]["case"], []).append(link)
    for case_id, case_links in by_source.items():
        text = yaml.safe_dump({"links": case_links}, sort_keys=False, allow_unicode=True)
        input_id = store.add_input(case_id, InputKind.document, text, source_path=_repo_relative(path))
        for link in case_links:
            loaded.relation_ids.append(_add_link(store, loaded, link, input_id))
    return loaded


def _add_link(store: CaptureStore, loaded: LoadedSet, link: dict, input_id: str) -> str:
    source = loaded.record_id(link["source"]["case"], link["source"]["temp_id"])
    target = loaded.record_id(link["target"]["case"], link["target"]["temp_id"])
    rel_type, reason = RelationType(link["type"]), " ".join(str(link["reason"]).split())
    src, tgt = store.record_brief(source), store.record_brief(target)
    where = f"link {source} {rel_type.value} {target}"
    if not reason:
        raise CaseFileError(f"{where}: blank reason")
    if src["item_type"] != ItemType.turning_point or tgt["item_type"] != ItemType.turning_point:
        raise CaseFileError(f"{where}: both ends must be turning points")
    if src["case_id"] == tgt["case_id"]:
        raise CaseFileError(f"{where}: {rel_type.value} must point to another case")
    if any(r.type == rel_type and r.target_id == target for r in store.get_relations([source])):
        raise CaseFileError(f"{where}: the link is listed twice")
    with store.transaction():
        relation_id = store.insert_relation(source, rel_type, target, TargetKind.record, reason, input_id)
        store.log_merge(input_id, source, "relation_added",
                        {"type": rel_type.value, "target": target, "reason": "case set", "relation_id": relation_id})
    return relation_id


def _repo_relative(path: str | Path) -> str:
    p = Path(path).resolve()
    return p.relative_to(REPO_ROOT).as_posix() if p.is_relative_to(REPO_ROOT) else Path(path).name
