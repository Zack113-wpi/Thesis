"""Restore a `capture export` JSON into an empty capture database (Q63 a).

`capture export` writes a case as plain JSON: its records (with relations and status history),
inputs, gaps (with history), questions, summaries, vague flags, proposals and merge log. This
puts those rows back exactly as they were, with the same IDs, so a lesson compiled from the case
still points at the right records and the capture agent can carry on with it.

This is the one exception to "only Merge writes the capture database" (Q63): it writes back rows
that Merge and the specialists already wrote, and adds nothing of its own. Records are re-embedded
(the export has no embeddings) from the same text Merge embeds, with the embedder given; the
capture agent later refuses to mix embedding models in one case.

What it does not restore: the llm_calls table is not in the export, so the LLM call IDs in
summaries, proposals and vague flags point to the original database. A relation whose target
(record, question or gap) is not in the export is skipped and reported.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from capture.merge import embedding_text
from capture.store import CaptureStore
from core.embeddings import Embedder

REQUIRED_KEYS = ("case_id", "inputs", "records", "gaps", "questions", "summaries")
BOOKKEEPING_KEYS = ("vague_flags", "proposals", "merge_log")
CASE_TABLES = ("inputs", "records", "relations", "status_events", "gaps", "gap_events", "questions", "summaries",
               "vague_flags", "proposals", "merge_log")
ID_PREFIXES = {"I": "inputs", "R": "records", "L": "relations", "G": "gaps", "Q": "questions"}


class RestoreError(ValueError):
    """The export can't be restored: a bad file, or a database that isn't empty."""


@dataclass
class RestoreResult:
    case_id: str
    counts: dict[str, int]  # rows written, by table
    embedding_model: str  # what the records are embedded with now
    exported_models: list[str]  # what the export says they were embedded with
    skipped_relations: list[str] = field(default_factory=list)  # "L12 (R4 -> R99)"


def read_export(path: Path) -> dict:
    """Load and check a `capture export` file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RestoreError(f"Can't read {path} as JSON: {exc}") from exc
    check_export(data, str(path))
    return data


def check_export(data: object, name: str = "the export") -> None:
    if not isinstance(data, dict):
        raise RestoreError(f"{name} is not a capture export (expected a JSON object).")
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        raise RestoreError(f"{name} is not a capture export: no {', '.join(missing)}.")
    if not data["records"]:
        raise RestoreError(f"{name} has no records.")
    others = sorted({r.get("case_id") for r in data["records"] + data["inputs"]} - {data["case_id"]})
    if others:
        raise RestoreError(f"{name} mixes cases: {data['case_id']!r} and {', '.join(map(repr, others))}.")


def stored_rows(store: CaptureStore) -> dict[str, int]:
    """Rows already in the case tables (all cases)."""
    counts = {t: store.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in CASE_TABLES}
    return {t: n for t, n in counts.items() if n}


def restore_export(store: CaptureStore, data: dict | Path, embedder: Embedder) -> RestoreResult:
    """Write the export's rows into `store`, which must hold no case yet (IDs are global)."""
    if isinstance(data, Path):
        data = read_export(data)
    else:
        check_export(data)
    if held := stored_rows(store):
        raise RestoreError("The database is not empty (" + ", ".join(f"{n} {t}" for t, n in held.items())
                           + "). Restore into a new database: IDs would clash.")
    case_id = data["case_id"]
    try:
        return _write(store, data, embedder, case_id)
    except (KeyError, TypeError) as exc:
        raise RestoreError(f"The export is missing a field or has a wrong one: {exc!r}") from exc
    except sqlite3.IntegrityError as exc:
        raise RestoreError(f"The export's rows don't fit together (nothing was written): {exc}") from exc


def _write(store: CaptureStore, data: dict, embedder: Embedder, case_id: str) -> RestoreResult:
    records = data["records"]
    events = sorted(({"record_id": r["record_id"], **e} for r in records for e in r["status_history"]),
                    key=lambda e: e["created_time"])
    targets = {"record": {r["record_id"] for r in records}, "question": {q["question_id"] for q in data["questions"]},
               "gap": {g["gap_id"] for g in data["gaps"]}}
    relations, skipped = [], []
    for rel in sorted((rel for r in records for rel in r["relations"]), key=lambda rel: _number(rel["relation_id"])):
        if rel["target_id"] in targets.get(rel["target_kind"], set()):
            relations.append(rel)
        else:
            skipped.append(f"{rel['relation_id']} ({rel['source_record_id']} -> {rel['target_id']})")
    vectors = embedder.embed([embedding_text(r) for r in records],
                             context={"case_id": case_id, "purpose": "restore-export"})
    sql = store.conn.execute
    with store.transaction():
        for i in data["inputs"]:
            sql("INSERT INTO inputs VALUES (?, ?, ?, ?, ?, ?, ?)",
                (i["input_id"], i["case_id"], i["kind"], i["text"], i["source_path"], i["question_id"],
                 i["created_time"]))
        for r, vector in zip(records, vectors, strict=True):
            store.insert_record(r, vector, embedder.model_name)
        for rel in relations:
            sql("INSERT INTO relations VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (rel["relation_id"], rel["source_record_id"], rel["type"], rel["target_id"], rel["target_kind"],
                 rel["note"], rel["input_id"], rel["created_time"]))
        for e in events:
            sql("INSERT INTO status_events (record_id, status, reason, input_id, created_time) VALUES (?, ?, ?, ?, ?)",
                (e["record_id"], e["status"], e["reason"], e["input_id"], e["created_time"]))
        gap_events = 0
        for g in data["gaps"]:
            sql("INSERT INTO gaps VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (g["gap_id"], g["case_id"], g["rule"], json.dumps(g["record_ids"]), g["target_record_id"],
                 g["description"], g["fingerprint"], g["created_time"]))
            for h in g["history"]:
                sql("INSERT INTO gap_events (gap_id, state, reason, input_id, created_time) VALUES (?, ?, ?, ?, ?)",
                    (g["gap_id"], h["state"], h["reason"], h["input_id"], h["created_time"]))
                gap_events += 1
        for q in data["questions"]:
            sql("INSERT INTO questions VALUES (?, ?, ?, ?, ?, ?, ?)",
                (q["question_id"], q["case_id"], q["gap_id"], q["round"], q["rank"], q["text"], q["created_time"]))
        for s in data["summaries"]:
            sql("INSERT INTO summaries VALUES (?, ?, ?, ?, ?, ?, ?)",
                (s["case_id"], s["version"], s["text"], json.dumps(s["cited_record_ids"]), s["input_id"],
                 s["llm_call_id"], s["created_time"]))
        for f in data.get("vague_flags", []):
            sql("INSERT INTO vague_flags VALUES (?, ?, ?, ?, ?, ?, ?)",
                (f["flag_id"], f["case_id"], f["record_id"], f["reason"], f["round"], f["llm_call_id"],
                 f["created_time"]))
        for p in data.get("proposals", []):
            sql("INSERT INTO proposals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (p["proposal_id"], p["case_id"], p["agent"], p["kind"], json.dumps(p["payload"]), p["llm_call_id"],
                 p["input_id"], p["outcome"], p["result_id"], p["reason"], p["created_time"]))
        for m in data.get("merge_log", []):
            sql("INSERT INTO merge_log VALUES (?, ?, ?, ?, ?, ?)",
                (m["log_id"], m["input_id"], m["record_id"], m["decision"], json.dumps(m["details"]),
                 m["created_time"]))
        used = {"I": [i["input_id"] for i in data["inputs"]], "R": [r["record_id"] for r in records],
                "L": [rel["relation_id"] for r in records for rel in r["relations"]],
                "G": [g["gap_id"] for g in data["gaps"]], "Q": [q["question_id"] for q in data["questions"]]}
        for prefix, ids in used.items():
            nxt = max((_number(i) for i in ids), default=0) + 1
            row = sql("SELECT next FROM id_counters WHERE prefix = ?", (prefix,)).fetchone()
            if row is None:
                sql("INSERT INTO id_counters (prefix, next) VALUES (?, ?)", (prefix, nxt))
            elif row["next"] < nxt:
                sql("UPDATE id_counters SET next = ? WHERE prefix = ?", (nxt, prefix))
    counts = {"inputs": len(data["inputs"]), "records": len(records), "relations": len(relations),
              "status_events": len(events), "gaps": len(data["gaps"]), "gap_events": gap_events,
              "questions": len(data["questions"]), "summaries": len(data["summaries"]),
              **{k: len(data.get(k, [])) for k in BOOKKEEPING_KEYS}}
    exported = sorted({r.get("embedding_model") or "unknown" for r in records})
    return RestoreResult(case_id, counts, embedder.model_name, exported, skipped)


def _number(identifier: str) -> int:
    return int(identifier[1:])


def restore_report(result: RestoreResult, path: Path | str) -> str:
    """What `capture restore-export` prints."""
    c = result.counts
    lines = [f"Restored case {result.case_id} into {path}:",
             (f"  {c['records']} records, {c['relations']} relations, {c['inputs']} inputs, {c['gaps']} gaps, "
              f"{c['questions']} questions, {c['summaries']} summary versions"),
             (f"  bookkeeping: {c['vague_flags']} vague flags, {c['proposals']} proposals, "
              f"{c['merge_log']} merge-log rows"),
             f"  records embedded with {result.embedding_model}"
             + ("" if result.exported_models == [result.embedding_model]
                else f" (the export's were embedded with {', '.join(result.exported_models)})")]
    if result.skipped_relations:
        lines.append(f"  skipped {len(result.skipped_relations)} relation(s) whose target is not in the export: "
                     + ", ".join(result.skipped_relations))
    lines.append("  LLM call IDs in summaries, proposals and flags refer to the original database "
                 "(the export has no llm_calls).")
    return "\n".join(lines)
