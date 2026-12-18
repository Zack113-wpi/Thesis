"""SQLite storage for the capture agent (capture.db).

The record store is append-only: records, relations, status events, inputs,
gaps, gap events, questions and the merge log can only be inserted. SQLite
triggers enforce this, so even a bug elsewhere cannot overwrite history.
A record's current status is the latest row in `status_events`; a gap's
current state is the latest row in `gap_events`.

Record, relation and status writes are made only by Merge: `capture.merge.Merge`
for records, and `capture.proposals.ProposalMerge` for specialist proposals
(questions, vague-record flags, cross-case links).
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import numpy as np

from capture.schema import (
    NONE,
    CaseSummary,
    Gap,
    GapRule,
    GapState,
    Input,
    InputKind,
    MergeLogEntry,
    Proposal,
    ProposalKind,
    ProposalOutcome,
    Question,
    Record,
    Relation,
    RelationType,
    Status,
    TargetKind,
    VagueFlag,
)
from core.db import append_only_triggers, connect, now_iso
from core.embeddings import from_blob, to_blob

_NOT_BLANK = "trim({col}) <> ''"


def _checks(*cols: str) -> str:
    return " AND ".join(_NOT_BLANK.format(col=c) for c in cols)


SCHEMA = f"""
CREATE TABLE IF NOT EXISTS id_counters (
    prefix TEXT PRIMARY KEY,
    next   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS inputs (
    input_id     TEXT PRIMARY KEY,
    case_id      TEXT NOT NULL,
    kind         TEXT NOT NULL,
    text         TEXT NOT NULL,
    source_path  TEXT NOT NULL,
    question_id  TEXT NOT NULL,
    created_time TEXT NOT NULL,
    CHECK ({_checks('case_id', 'kind', 'text', 'source_path', 'question_id')})
);

CREATE TABLE IF NOT EXISTS records (
    record_id       TEXT PRIMARY KEY,
    case_id         TEXT NOT NULL,
    input_id        TEXT NOT NULL REFERENCES inputs(input_id),
    item_type       TEXT NOT NULL,
    content         TEXT NOT NULL,
    raw_value       TEXT NOT NULL,
    event_time      TEXT NOT NULL,
    recorded_time   TEXT NOT NULL,
    sequence        REAL NOT NULL,
    source          TEXT NOT NULL,
    confidence      TEXT NOT NULL,
    context_tags    TEXT NOT NULL,
    frame_before    TEXT NOT NULL,
    "trigger"       TEXT NOT NULL,
    frame_after     TEXT NOT NULL,
    behavior_change TEXT NOT NULL,
    embedding       BLOB NOT NULL,
    embedding_model TEXT NOT NULL,
    CHECK ({_checks('case_id', 'item_type', 'content', 'raw_value', 'event_time', 'source',
                    'confidence', 'frame_before', '"trigger"', 'frame_after', 'behavior_change')})
);
CREATE INDEX IF NOT EXISTS records_case_sequence ON records(case_id, sequence);

CREATE TABLE IF NOT EXISTS relations (
    relation_id      TEXT PRIMARY KEY,
    source_record_id TEXT NOT NULL REFERENCES records(record_id),
    type             TEXT NOT NULL,
    target_id        TEXT NOT NULL,
    target_kind      TEXT NOT NULL,
    note             TEXT NOT NULL,
    input_id         TEXT NOT NULL REFERENCES inputs(input_id),
    created_time     TEXT NOT NULL,
    CHECK ({_checks('type', 'target_id', 'target_kind', 'note')})
);
CREATE INDEX IF NOT EXISTS relations_source ON relations(source_record_id);
CREATE INDEX IF NOT EXISTS relations_target ON relations(target_id);

CREATE TABLE IF NOT EXISTS status_events (
    event_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id    TEXT NOT NULL REFERENCES records(record_id),
    status       TEXT NOT NULL,
    reason       TEXT NOT NULL,
    input_id     TEXT NOT NULL,
    created_time TEXT NOT NULL,
    CHECK ({_checks('status', 'reason', 'input_id')})
);
CREATE INDEX IF NOT EXISTS status_events_record ON status_events(record_id);

CREATE TABLE IF NOT EXISTS merge_log (
    log_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    input_id     TEXT NOT NULL,
    record_id    TEXT NOT NULL,
    decision     TEXT NOT NULL,
    details      TEXT NOT NULL,
    created_time TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS merge_log_input ON merge_log(input_id);
CREATE INDEX IF NOT EXISTS merge_log_record ON merge_log(record_id);

CREATE TABLE IF NOT EXISTS gaps (
    gap_id           TEXT PRIMARY KEY,
    case_id          TEXT NOT NULL,
    rule             TEXT NOT NULL,
    record_ids       TEXT NOT NULL,
    target_record_id TEXT NOT NULL,
    description      TEXT NOT NULL,
    fingerprint      TEXT NOT NULL,
    created_time     TEXT NOT NULL,
    UNIQUE (case_id, fingerprint),
    CHECK ({_checks('rule', 'target_record_id', 'description', 'fingerprint')})
);

CREATE TABLE IF NOT EXISTS gap_events (
    event_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    gap_id       TEXT NOT NULL REFERENCES gaps(gap_id),
    state        TEXT NOT NULL,
    reason       TEXT NOT NULL,
    input_id     TEXT NOT NULL,
    created_time TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS summaries (
    case_id          TEXT NOT NULL,
    version          INTEGER NOT NULL,
    text             TEXT NOT NULL,
    cited_record_ids TEXT NOT NULL,
    input_id         TEXT NOT NULL,
    llm_call_id      INTEGER NOT NULL,
    created_time     TEXT NOT NULL,
    PRIMARY KEY (case_id, version),
    CHECK ({_checks('text')})
);

CREATE TABLE IF NOT EXISTS questions (
    question_id  TEXT PRIMARY KEY,
    case_id      TEXT NOT NULL,
    gap_id       TEXT NOT NULL REFERENCES gaps(gap_id),
    round        INTEGER NOT NULL,
    rank         INTEGER NOT NULL,
    text         TEXT NOT NULL,
    created_time TEXT NOT NULL,
    CHECK ({_checks('text')})
);

CREATE TABLE IF NOT EXISTS vague_flags (
    flag_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id      TEXT NOT NULL,
    record_id    TEXT NOT NULL REFERENCES records(record_id),
    reason       TEXT NOT NULL,
    round        INTEGER NOT NULL,
    llm_call_id  INTEGER NOT NULL,
    created_time TEXT NOT NULL,
    CHECK ({_checks('reason')})
);

CREATE TABLE IF NOT EXISTS proposals (
    proposal_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id      TEXT NOT NULL,
    agent        TEXT NOT NULL,
    kind         TEXT NOT NULL,
    payload      TEXT NOT NULL,
    llm_call_id  INTEGER NOT NULL,
    input_id     TEXT NOT NULL,
    outcome      TEXT NOT NULL,
    result_id    TEXT NOT NULL,
    reason       TEXT NOT NULL,
    created_time TEXT NOT NULL,
    CHECK ({_checks('case_id', 'agent', 'kind', 'payload', 'input_id', 'outcome', 'result_id', 'reason')})
);
CREATE INDEX IF NOT EXISTS proposals_case ON proposals(case_id);
""" + "".join(
    append_only_triggers(t)
    for t in ("inputs", "records", "relations", "status_events", "merge_log", "gaps", "gap_events",
              "questions", "summaries", "vague_flags", "proposals")
)

_CURRENT_STATUS = """
    (SELECT se.status FROM status_events se
     WHERE se.record_id = r.record_id ORDER BY se.event_id DESC LIMIT 1)
"""


class CaptureStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.conn.executescript(SCHEMA)

    @classmethod
    def open(cls, path: str | Path) -> "CaptureStore":
        return cls(connect(path))

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Commit everything inside the block together, or nothing."""
        with self.conn:
            yield

    # -- ids -----------------------------------------------------------------

    def next_id(self, prefix: str) -> str:
        """Next ID for a prefix (R records, I inputs, G gaps, Q questions, L relations).
        Must run inside the caller's transaction so a rollback also rolls back the counter."""
        row = self.conn.execute("SELECT next FROM id_counters WHERE prefix = ?", (prefix,)).fetchone()
        n = row["next"] if row else 1
        if row:
            self.conn.execute("UPDATE id_counters SET next = ? WHERE prefix = ?", (n + 1, prefix))
        else:
            self.conn.execute("INSERT INTO id_counters (prefix, next) VALUES (?, ?)", (prefix, n + 1))
        return f"{prefix}{n}"

    # -- inputs --------------------------------------------------------------

    def add_input(
        self,
        case_id: str,
        kind: InputKind,
        text: str,
        source_path: str = NONE,
        question_id: str = NONE,
    ) -> str:
        kind = InputKind(kind)
        if kind == InputKind.answer and self.get_question(question_id) is None:
            raise ValueError(f"an answer must point to an existing question, got {question_id!r}")
        with self.transaction():
            input_id = self.next_id("I")
            self.conn.execute(
                "INSERT INTO inputs VALUES (?, ?, ?, ?, ?, ?, ?)",
                (input_id, case_id, kind.value, text, source_path, question_id, now_iso()),
            )
        return input_id

    def get_input(self, input_id: str) -> Input | None:
        row = self.conn.execute("SELECT * FROM inputs WHERE input_id = ?", (input_id,)).fetchone()
        return Input(**dict(row)) if row else None

    # -- record writes (Merge only) ------------------------------------------

    def insert_record(self, row: dict, embedding: np.ndarray, embedding_model: str) -> None:
        self.conn.execute(
            """INSERT INTO records (record_id, case_id, input_id, item_type, content, raw_value,
                   event_time, recorded_time, sequence, source, confidence, context_tags,
                   frame_before, "trigger", frame_after, behavior_change, embedding, embedding_model)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                row["record_id"], row["case_id"], row["input_id"], row["item_type"], row["content"],
                row["raw_value"], row["event_time"], row["recorded_time"], row["sequence"],
                row["source"], row["confidence"], json.dumps(row["context_tags"]),
                row["frame_before"], row["trigger"], row["frame_after"], row["behavior_change"],
                to_blob(embedding), embedding_model,
            ),
        )

    def insert_relation(
        self,
        source_record_id: str,
        type: RelationType,
        target_id: str,
        target_kind: TargetKind,
        note: str,
        input_id: str,
    ) -> str:
        relation_id = self.next_id("L")
        self.conn.execute(
            "INSERT INTO relations VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (relation_id, source_record_id, RelationType(type).value, target_id,
             TargetKind(target_kind).value, note, input_id, now_iso()),
        )
        return relation_id

    def add_status_event(self, record_id: str, status: Status, reason: str, input_id: str) -> None:
        self.conn.execute(
            "INSERT INTO status_events (record_id, status, reason, input_id, created_time) VALUES (?, ?, ?, ?, ?)",
            (record_id, Status(status).value, reason, input_id, now_iso()),
        )

    def log_merge(self, input_id: str, record_id: str, decision: str, details: dict) -> None:
        self.conn.execute(
            "INSERT INTO merge_log (input_id, record_id, decision, details, created_time) VALUES (?, ?, ?, ?, ?)",
            (input_id, record_id, decision, json.dumps(details, sort_keys=True), now_iso()),
        )

    # -- record reads --------------------------------------------------------

    def _records(self, where: str, params: tuple) -> list[Record]:
        rows = self.conn.execute(
            f"""SELECT r.*, {_CURRENT_STATUS} AS status FROM records r
                WHERE {where} ORDER BY r.sequence""",
            params,
        ).fetchall()
        if not rows:
            return []
        ids = [row["record_id"] for row in rows]
        rels = self.get_relations(source_ids=ids)
        by_source: dict[str, list[Relation]] = {}
        for rel in rels:
            by_source.setdefault(rel.source_record_id, []).append(rel)
        out = []
        for row in rows:
            d = dict(row)
            d.pop("embedding")
            d["context_tags"] = json.loads(d["context_tags"])
            d["relations"] = by_source.get(d["record_id"], [])
            out.append(Record(**d))
        return out

    def get_record(self, record_id: str) -> Record | None:
        found = self._records("r.record_id = ?", (record_id,))
        return found[0] if found else None

    def get_case_records(self, case_id: str) -> list[Record]:
        """All records of a case, in timeline (sequence) order. A case is this query."""
        return self._records("r.case_id = ?", (case_id,))

    def record_brief(self, record_id: str) -> dict | None:
        """case_id and item_type of a record, without loading the rest."""
        row = self.conn.execute(
            "SELECT case_id, item_type FROM records WHERE record_id = ?", (record_id,)
        ).fetchone()
        return dict(row) if row else None

    def timeline(self, case_id: str) -> list[dict]:
        """Lightweight timeline used for sequence placement."""
        rows = self.conn.execute(
            """SELECT record_id, sequence, event_time, item_type, input_id
               FROM records WHERE case_id = ? ORDER BY sequence""",
            (case_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_relations(self, source_ids: list[str] | None = None, target_id: str | None = None) -> list[Relation]:
        if source_ids is not None:
            marks = ",".join("?" * len(source_ids))
            rows = self.conn.execute(
                f"SELECT * FROM relations WHERE source_record_id IN ({marks}) ORDER BY relation_id",
                tuple(source_ids),
            ).fetchall()
        elif target_id is not None:
            rows = self.conn.execute(
                "SELECT * FROM relations WHERE target_id = ? ORDER BY relation_id", (target_id,)
            ).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM relations ORDER BY relation_id").fetchall()
        return [Relation(**dict(r)) for r in rows]

    def get_status_history(self, record_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT status, reason, input_id, created_time FROM status_events WHERE record_id = ? ORDER BY event_id",
            (record_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def embedding_models(self, case_id: str) -> set[str]:
        """The embedding models this case's records were embedded with (U2)."""
        rows = self.conn.execute("SELECT DISTINCT embedding_model FROM records WHERE case_id = ?", (case_id,))
        return {r["embedding_model"] for r in rows}

    def get_embeddings(self, case_id: str, item_type: str | None = None) -> tuple[list[str], np.ndarray]:
        """Record IDs and their embeddings for a case (optionally one item type)."""
        sql = "SELECT record_id, embedding FROM records WHERE case_id = ?"
        params: tuple = (case_id,)
        if item_type is not None:
            sql += " AND item_type = ?"
            params += (item_type,)
        rows = self.conn.execute(sql + " ORDER BY sequence", params).fetchall()
        if not rows:
            return [], np.zeros((0, 0), dtype=np.float32)
        return [r["record_id"] for r in rows], np.vstack([from_blob(r["embedding"]) for r in rows])

    def get_merge_log(self, input_id: str | None = None, record_id: str | None = None) -> list[MergeLogEntry]:
        sql, params = "SELECT * FROM merge_log WHERE 1=1", ()
        if input_id is not None:
            sql, params = sql + " AND input_id = ?", params + (input_id,)
        if record_id is not None:
            sql, params = sql + " AND record_id = ?", params + (record_id,)
        rows = self.conn.execute(sql + " ORDER BY log_id", params).fetchall()
        return [MergeLogEntry(**{**dict(r), "details": json.loads(r["details"])}) for r in rows]

    # -- gaps and questions --------------------------------------------------

    def add_gap(
        self,
        case_id: str,
        rule: GapRule,
        record_ids: list[str],
        target_record_id: str,
        description: str,
        fingerprint: str,
    ) -> str:
        """Create a gap (state "open"). Returns the existing gap's ID if the fingerprint is known."""
        existing = self.conn.execute(
            "SELECT gap_id FROM gaps WHERE case_id = ? AND fingerprint = ?", (case_id, fingerprint)
        ).fetchone()
        if existing:
            return existing["gap_id"]
        with self.transaction():
            gap_id = self.next_id("G")
            self.conn.execute(
                "INSERT INTO gaps VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (gap_id, case_id, GapRule(rule).value, json.dumps(record_ids), target_record_id,
                 description, fingerprint, now_iso()),
            )
            self._gap_event(gap_id, GapState.open, "rule fired", NONE)
        return gap_id

    def _gap_event(self, gap_id: str, state: GapState, reason: str, input_id: str) -> None:
        self.conn.execute(
            "INSERT INTO gap_events (gap_id, state, reason, input_id, created_time) VALUES (?, ?, ?, ?, ?)",
            (gap_id, GapState(state).value, reason, input_id, now_iso()),
        )

    def set_gap_state(self, gap_id: str, state: GapState, reason: str, input_id: str = NONE) -> None:
        with self.transaction():
            self._gap_event(gap_id, state, reason, input_id)

    _GAP_STATE = "SELECT ge.state FROM gap_events ge WHERE ge.gap_id = {gap} ORDER BY ge.event_id DESC LIMIT 1"
    _GAP_SELECT = f"SELECT g.*, ({_GAP_STATE.format(gap='g.gap_id')}) AS state FROM gaps g"

    @staticmethod
    def _gap(row) -> Gap:
        return Gap(**{**dict(row), "record_ids": json.loads(row["record_ids"])})

    def get_gap(self, gap_id: str) -> Gap | None:
        row = self.conn.execute(f"{self._GAP_SELECT} WHERE g.gap_id = ?", (gap_id,)).fetchone()
        return self._gap(row) if row else None

    def find_gap(self, case_id: str, fingerprint: str) -> Gap | None:
        row = self.conn.execute(f"{self._GAP_SELECT} WHERE g.case_id = ? AND g.fingerprint = ?",
                                (case_id, fingerprint)).fetchone()
        return self._gap(row) if row else None

    def list_gaps(self, case_id: str, states: set[GapState] | None = None) -> list[Gap]:
        """All gaps of a case (optionally only some states), in creation order."""
        rows = self.conn.execute(f"{self._GAP_SELECT} WHERE g.case_id = ? ORDER BY g.rowid", (case_id,)).fetchall()
        gaps = [self._gap(r) for r in rows]
        return [g for g in gaps if states is None or g.state in states]

    def gap_history(self, gap_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT state, reason, input_id, created_time FROM gap_events WHERE gap_id = ? ORDER BY event_id",
            (gap_id,)).fetchall()
        return [dict(r) for r in rows]

    def list_cases(self) -> list[str]:
        rows = self.conn.execute("SELECT DISTINCT case_id FROM records ORDER BY case_id").fetchall()
        return [r["case_id"] for r in rows]

    def latest_input_id(self, case_id: str) -> str:
        row = self.conn.execute("SELECT input_id FROM inputs WHERE case_id = ? ORDER BY rowid DESC LIMIT 1",
                                (case_id,)).fetchone()
        return row["input_id"] if row else NONE

    def questions_for_gap(self, gap_id: str) -> list[Question]:
        rows = self.conn.execute("SELECT * FROM questions WHERE gap_id = ? ORDER BY rowid", (gap_id,)).fetchall()
        return [Question(**dict(r)) for r in rows]

    def add_question(self, case_id: str, gap_id: str, round: int, rank: int, text: str) -> str:
        with self.transaction():
            question_id = self.next_id("Q")
            self.conn.execute(
                "INSERT INTO questions VALUES (?, ?, ?, ?, ?, ?, ?)",
                (question_id, case_id, gap_id, round, rank, text, now_iso()),
            )
        return question_id

    def get_question(self, question_id: str) -> Question | None:
        row = self.conn.execute("SELECT * FROM questions WHERE question_id = ?", (question_id,)).fetchone()
        return Question(**dict(row)) if row else None

    def list_questions(self, case_id: str, round: int | None = None) -> list[Question]:
        """A case's questions in round and rank order (optionally one round)."""
        sql, params = "SELECT * FROM questions WHERE case_id = ?", [case_id]
        if round is not None:
            sql, params = sql + " AND round = ?", params + [round]
        rows = self.conn.execute(sql + " ORDER BY round, rank", params).fetchall()
        return [Question(**dict(r)) for r in rows]

    def answer_inputs(self, question_id: str) -> list[Input]:
        rows = self.conn.execute("SELECT * FROM inputs WHERE kind = 'answer' AND question_id = ? ORDER BY rowid",
                                 (question_id,)).fetchall()
        return [Input(**dict(r)) for r in rows]

    def pending_questions(self, case_id: str) -> list[Question]:
        """Questions with no answer yet whose gap is still asked (a gap closed by other input
        makes its question moot)."""
        rows = self.conn.execute(
            f"""SELECT q.* FROM questions q
                WHERE q.case_id = ?
                  AND NOT EXISTS (SELECT 1 FROM inputs i WHERE i.kind = 'answer' AND i.question_id = q.question_id)
                  AND ({self._GAP_STATE.format(gap="q.gap_id")}) = 'asked'
                ORDER BY q.round, q.rank""", (case_id,)).fetchall()
        return [Question(**dict(r)) for r in rows]

    def confirmed_record_ids(self, case_id: str) -> set[str]:
        """Records an expert confirmed (Q3): shown as "agent_inferred · confirmed by expert"."""
        rows = self.conn.execute(
            """SELECT DISTINCT se.record_id FROM status_events se JOIN records r ON r.record_id = se.record_id
               WHERE r.case_id = ? AND se.reason LIKE 'confirmed by expert%'""", (case_id,)).fetchall()
        return {r["record_id"] for r in rows}

    def get_inputs(self, case_id: str) -> list[Input]:
        rows = self.conn.execute("SELECT * FROM inputs WHERE case_id = ? ORDER BY rowid", (case_id,)).fetchall()
        return [Input(**dict(r)) for r in rows]

    def next_question_round(self, case_id: str) -> int:
        """1 + the highest round used by a question or a vague-record flag in the case."""
        row = self.conn.execute(
            """SELECT MAX(r) AS r FROM (SELECT MAX(round) AS r FROM questions WHERE case_id = ?
                                        UNION ALL SELECT MAX(round) FROM vague_flags WHERE case_id = ?)""",
            (case_id, case_id)).fetchone()
        return (row["r"] or 0) + 1

    # -- specialist bookkeeping ---------------------------------------------

    def add_vague_flag(self, case_id: str, record_id: str, reason: str, round: int, llm_call_id: int) -> int:
        with self.transaction():
            cur = self.conn.execute(
                "INSERT INTO vague_flags (case_id, record_id, reason, round, llm_call_id, created_time) "
                "VALUES (?, ?, ?, ?, ?, ?)", (case_id, record_id, reason, round, llm_call_id, now_iso()))
        return cur.lastrowid

    def get_vague_flags(self, case_id: str, round: int | None = None) -> list[VagueFlag]:
        sql, params = "SELECT * FROM vague_flags WHERE case_id = ?", [case_id]
        if round is not None:
            sql, params = sql + " AND round = ?", params + [round]
        return [VagueFlag(**dict(r)) for r in self.conn.execute(sql + " ORDER BY flag_id", params).fetchall()]

    def add_proposal(self, case_id: str, agent: str, kind: ProposalKind, payload: dict, llm_call_id: int,
                     outcome: ProposalOutcome, result_id: str = NONE, reason: str = NONE,
                     input_id: str = NONE) -> int:
        with self.transaction():
            cur = self.conn.execute(
                "INSERT INTO proposals (case_id, agent, kind, payload, llm_call_id, input_id, outcome, result_id, "
                "reason, created_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (case_id, agent, ProposalKind(kind).value, json.dumps(payload), llm_call_id, input_id,
                 ProposalOutcome(outcome).value, result_id, reason, now_iso()))
        return cur.lastrowid

    def get_proposals(self, case_id: str, kind: ProposalKind | None = None) -> list[Proposal]:
        sql, params = "SELECT * FROM proposals WHERE case_id = ?", [case_id]
        if kind is not None:
            sql, params = sql + " AND kind = ?", params + [ProposalKind(kind).value]
        rows = self.conn.execute(sql + " ORDER BY proposal_id", params).fetchall()
        return [Proposal(**{**dict(r), "payload": json.loads(r["payload"])}) for r in rows]

    # -- summaries -----------------------------------------------------------

    def add_summary(self, case_id: str, text: str, cited_record_ids: list[str], input_id: str,
                    llm_call_id: int) -> int:
        """Store a new summary version for a case; returns the version number (1, 2, ...)."""
        with self.transaction():
            row = self.conn.execute("SELECT MAX(version) AS v FROM summaries WHERE case_id = ?",
                                    (case_id,)).fetchone()
            version = (row["v"] or 0) + 1
            self.conn.execute(
                "INSERT INTO summaries VALUES (?, ?, ?, ?, ?, ?, ?)",
                (case_id, version, text, json.dumps(cited_record_ids), input_id, llm_call_id, now_iso()),
            )
        return version

    def get_summary(self, case_id: str, version: int | None = None) -> CaseSummary | None:
        """The latest summary of a case (or a given version)."""
        if version is None:
            row = self.conn.execute("SELECT * FROM summaries WHERE case_id = ? ORDER BY version DESC LIMIT 1",
                                    (case_id,)).fetchone()
        else:
            row = self.conn.execute("SELECT * FROM summaries WHERE case_id = ? AND version = ?",
                                    (case_id, version)).fetchone()
        if not row:
            return None
        return CaseSummary(**{**dict(row), "cited_record_ids": json.loads(row["cited_record_ids"])})
