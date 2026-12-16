"""Restore a `capture export` JSON into a store exactly as it was captured (test fixture, C7).

The C6 harness case (run 3) is committed as `data/cases/pump_low_flow/captured_run3.json`.
Replaying it through the LLM agents again would give a different case, so this restores the
stored rows instead: the same record, relation, gap, question and input IDs, statuses and
status reasons. The export has no embeddings, so records are re-embedded with the embedder
given (the same text Merge embeds). Test code only: it writes rows without Merge.
"""

from __future__ import annotations

import json
from pathlib import Path

from capture.merge import embedding_text
from capture.store import CaptureStore
from core.embeddings import Embedder, HashingEmbedder

PUMP_RUN3 = Path(__file__).resolve().parent.parent / "data" / "cases" / "pump_low_flow" / "captured_run3.json"


def load_export(store: CaptureStore, data: dict | Path, embedder: Embedder) -> None:
    if isinstance(data, Path):
        data = json.loads(data.read_text(encoding="utf-8"))
    records = data["records"]
    vectors = embedder.embed([embedding_text(r) for r in records])
    events = sorted(({"record_id": r["record_id"], **e} for r in records for e in r["status_history"]),
                    key=lambda e: e["created_time"])
    relations = sorted((rel for r in records for rel in r["relations"]), key=lambda rel: _number(rel["relation_id"]))
    sql = store.conn.execute
    with store.transaction():
        for i in data["inputs"]:
            sql("INSERT INTO inputs VALUES (?, ?, ?, ?, ?, ?, ?)",
                (i["input_id"], i["case_id"], i["kind"], i["text"], i["source_path"], i["question_id"],
                 i["created_time"]))
        for r, vector in zip(records, vectors):
            store.insert_record(r, vector, embedder.model_name)
        for rel in relations:
            sql("INSERT INTO relations VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (rel["relation_id"], rel["source_record_id"], rel["type"], rel["target_id"], rel["target_kind"],
                 rel["note"], rel["input_id"], rel["created_time"]))
        for e in events:
            sql("INSERT INTO status_events (record_id, status, reason, input_id, created_time) VALUES (?, ?, ?, ?, ?)",
                (e["record_id"], e["status"], e["reason"], e["input_id"], e["created_time"]))
        for g in data["gaps"]:
            sql("INSERT INTO gaps VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (g["gap_id"], g["case_id"], g["rule"], json.dumps(g["record_ids"]), g["target_record_id"],
                 g["description"], g["fingerprint"], g["created_time"]))
            for h in g["history"]:
                sql("INSERT INTO gap_events (gap_id, state, reason, input_id, created_time) VALUES (?, ?, ?, ?, ?)",
                    (g["gap_id"], h["state"], h["reason"], h["input_id"], h["created_time"]))
        for q in data["questions"]:
            sql("INSERT INTO questions VALUES (?, ?, ?, ?, ?, ?, ?)",
                (q["question_id"], q["case_id"], q["gap_id"], q["round"], q["rank"], q["text"], q["created_time"]))
        for s in data["summaries"]:
            sql("INSERT INTO summaries VALUES (?, ?, ?, ?, ?, ?, ?)",
                (s["case_id"], s["version"], s["text"], json.dumps(s["cited_record_ids"]), s["input_id"],
                 s["llm_call_id"], s["created_time"]))
        used = {"I": [i["input_id"] for i in data["inputs"]], "R": [r["record_id"] for r in records],
                "L": [rel["relation_id"] for rel in relations], "G": [g["gap_id"] for g in data["gaps"]],
                "Q": [q["question_id"] for q in data["questions"]]}
        for prefix, ids in used.items():
            nxt = max((_number(i) for i in ids), default=0) + 1
            row = sql("SELECT next FROM id_counters WHERE prefix = ?", (prefix,)).fetchone()
            if row is None:
                sql("INSERT INTO id_counters (prefix, next) VALUES (?, ?)", (prefix, nxt))
            elif row["next"] < nxt:
                sql("UPDATE id_counters SET next = ? WHERE prefix = ?", (nxt, prefix))


def _number(identifier: str) -> int:
    return int(identifier[1:])


def c6_database(path: Path) -> Path:
    """A capture.db at `path` holding the C6 case (pump-p101) restored from its export."""
    store = CaptureStore.open(path)
    load_export(store, PUMP_RUN3, HashingEmbedder())
    store.conn.close()
    return path
