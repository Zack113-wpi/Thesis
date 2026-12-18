"""SQLite storage for the tutor (tutor.db).

Everything is append-only (SQLite triggers refuse UPDATE and DELETE) except two tables:
`learner_state`, which holds the current snapshot of each session's learner state, and
`id_counters`. Every change to the snapshot is also a row in `learner_state_log`, so the
snapshot can be rebuilt from the log.

A novice record's current status is its latest row in `novice_status_events`; a ledger item is
open until it has a `closed` row in `ledger_events`.

Writers: `tutor.learner_merge.LearnerMerge` is the only writer of novice records, relations,
status events and learner state. `tutor.ledger.Ledger` writes ledger items and events.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from core import calllog
from core.db import append_only_triggers, connect, now_iso
from tutor.schema import (
    LearnerState,
    LedgerItem,
    LedgerKind,
    NoviceRecord,
    NoviceRecordType,
    NoviceRelation,
    NoviceRelationType,
    NoviceStatus,
)

_NOT_BLANK = "trim({col}) <> ''"


def _checks(*cols: str) -> str:
    return " AND ".join(_NOT_BLANK.format(col=c) for c in cols)


APPEND_ONLY = (
    "sessions", "turns", "classifier_outputs", "novice_records", "novice_relations",
    "novice_status_events", "learner_state_log", "merge_log", "policy_decisions", "ledger_items",
    "ledger_events", "handler_replies", "unmatched_requests", "early_requests", "tp_outcomes",
    "gate_contexts", "summaries", "leak_checks", "embedding_cache", "sim_runs", "sequencer_picks",
)

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS id_counters (
    prefix TEXT PRIMARY KEY,
    next   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id     TEXT PRIMARY KEY,
    learner_id     TEXT NOT NULL,
    lesson_id      TEXT NOT NULL,
    lesson_version INTEGER NOT NULL,
    case_id        TEXT NOT NULL,
    mode           TEXT NOT NULL,
    created_time   TEXT NOT NULL,
    lesson_reviewed INTEGER CHECK (lesson_reviewed IN (0, 1)),  -- U2 (Q62); NULL for sessions from before
    CHECK ({_checks('learner_id', 'lesson_id', 'case_id', 'mode')})
);

-- Raw messages: every novice message and (from T3) every tutor reply.
CREATE TABLE IF NOT EXISTS turns (
    message_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    turn         INTEGER NOT NULL,
    role         TEXT NOT NULL CHECK (role IN ('novice', 'tutor')),
    text         TEXT NOT NULL,
    created_time TEXT NOT NULL,
    CHECK ({_checks('text')})
);
CREATE INDEX IF NOT EXISTS turns_session ON turns(session_id, turn);

-- The classifier's output for each novice turn (scripted in T2 tests, LLM from T3).
CREATE TABLE IF NOT EXISTS classifier_outputs (
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    turn         INTEGER NOT NULL,
    output_json  TEXT NOT NULL,
    source       TEXT NOT NULL,
    created_time TEXT NOT NULL,
    PRIMARY KEY (session_id, turn)
);

CREATE TABLE IF NOT EXISTS novice_records (
    record_id         TEXT PRIMARY KEY,
    session_id        TEXT NOT NULL REFERENCES sessions(session_id),
    learner_id        TEXT NOT NULL,
    lesson_id         TEXT NOT NULL,
    turn              INTEGER NOT NULL,
    stage_id          TEXT NOT NULL,
    record_type       TEXT NOT NULL,
    content           TEXT NOT NULL,
    confidence        TEXT NOT NULL,
    raw_message_id    INTEGER NOT NULL REFERENCES turns(message_id),
    released_item_ids TEXT NOT NULL,
    created_time      TEXT NOT NULL,
    CHECK ({_checks('learner_id', 'lesson_id', 'stage_id', 'record_type', 'content', 'confidence')})
);
CREATE INDEX IF NOT EXISTS novice_records_session ON novice_records(session_id);

CREATE TABLE IF NOT EXISTS novice_relations (
    relation_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    source_record_id TEXT NOT NULL REFERENCES novice_records(record_id),
    type             TEXT NOT NULL,
    target_id        TEXT NOT NULL REFERENCES novice_records(record_id),
    turn             INTEGER NOT NULL,
    created_time     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS novice_relations_source ON novice_relations(source_record_id);

CREATE TABLE IF NOT EXISTS novice_status_events (
    event_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id    TEXT NOT NULL REFERENCES novice_records(record_id),
    status       TEXT NOT NULL,
    reason       TEXT NOT NULL,
    turn         INTEGER NOT NULL,
    created_time TEXT NOT NULL,
    CHECK ({_checks('status', 'reason')})
);
CREATE INDEX IF NOT EXISTS novice_status_record ON novice_status_events(record_id);

-- Current snapshot (updated in place); every change is also in learner_state_log.
CREATE TABLE IF NOT EXISTS learner_state (
    session_id   TEXT PRIMARY KEY REFERENCES sessions(session_id),
    state_json   TEXT NOT NULL,
    turn         INTEGER NOT NULL,
    updated_time TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS learner_state_log (
    log_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    turn         INTEGER NOT NULL,
    field        TEXT NOT NULL,
    old_value    TEXT NOT NULL,
    new_value    TEXT NOT NULL,
    cause        TEXT NOT NULL,
    created_time TEXT NOT NULL,
    CHECK ({_checks('field', 'cause')})
);
CREATE INDEX IF NOT EXISTS learner_state_log_session ON learner_state_log(session_id, log_id);

-- What learner merge accepted, rejected or flagged, per turn.
CREATE TABLE IF NOT EXISTS merge_log (
    log_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   TEXT NOT NULL,
    turn         INTEGER NOT NULL,
    decision     TEXT NOT NULL,
    record_id    TEXT NOT NULL,
    details      TEXT NOT NULL,
    created_time TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS merge_log_session ON merge_log(session_id, turn);

CREATE TABLE IF NOT EXISTS policy_decisions (
    decision_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    turn         INTEGER NOT NULL,
    stage_id     TEXT NOT NULL,
    phase        TEXT NOT NULL,
    rule_id      TEXT NOT NULL,
    moves_json   TEXT NOT NULL,
    inputs_json  TEXT NOT NULL,
    created_time TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS policy_decisions_session ON policy_decisions(session_id, turn);

CREATE TABLE IF NOT EXISTS ledger_items (
    item_id      TEXT PRIMARY KEY,
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    kind         TEXT NOT NULL,
    record_id    TEXT NOT NULL,
    related_ids  TEXT NOT NULL,
    description  TEXT NOT NULL,
    stage_id     TEXT NOT NULL,
    opened_turn  INTEGER NOT NULL,
    created_time TEXT NOT NULL,
    CHECK ({_checks('kind', 'record_id', 'description', 'stage_id')})
);
CREATE INDEX IF NOT EXISTS ledger_items_session ON ledger_items(session_id);

CREATE TABLE IF NOT EXISTS ledger_events (
    event_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id      TEXT NOT NULL REFERENCES ledger_items(item_id),
    event        TEXT NOT NULL CHECK (event IN ('opened', 'closed')),
    turn         INTEGER NOT NULL,
    reason       TEXT NOT NULL,
    created_time TEXT NOT NULL,
    CHECK ({_checks('reason')})
);
CREATE INDEX IF NOT EXISTS ledger_events_item ON ledger_events(item_id);

-- Every request-handler call: the query, what matched, and how.
CREATE TABLE IF NOT EXISTS handler_replies (
    reply_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id        TEXT NOT NULL REFERENCES sessions(session_id),
    turn              INTEGER NOT NULL,
    stage_id          TEXT NOT NULL,
    request_record_id TEXT NOT NULL REFERENCES novice_records(record_id),
    check_query       TEXT NOT NULL,
    kind              TEXT NOT NULL,
    check_ids         TEXT NOT NULL,
    scores            TEXT NOT NULL,
    matched_by        TEXT NOT NULL,
    created_time      TEXT NOT NULL
);

-- Spec: queries no check matches. They become follow-up questions for the capture side later.
CREATE TABLE IF NOT EXISTS unmatched_requests (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id        TEXT NOT NULL REFERENCES sessions(session_id),
    lesson_id         TEXT NOT NULL,
    case_id           TEXT NOT NULL,
    turn              INTEGER NOT NULL,
    stage_id          TEXT NOT NULL,
    request_record_id TEXT NOT NULL,
    check_query       TEXT NOT NULL,
    best_check_id     TEXT NOT NULL,
    best_score        REAL NOT NULL,
    created_time      TEXT NOT NULL
);

-- Q12: a later stage's check asked for early. Kept apart from unmatched_requests, so it does not
-- become a false capture follow-up. Q43: also a closing outcome asked for before the close; then
-- check_id is the outcome's record ID and available_in_stage is 'close'.
CREATE TABLE IF NOT EXISTS early_requests (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id         TEXT NOT NULL REFERENCES sessions(session_id),
    turn               INTEGER NOT NULL,
    stage_id           TEXT NOT NULL,
    request_record_id  TEXT NOT NULL,
    check_query        TEXT NOT NULL,
    check_id           TEXT NOT NULL,
    available_in_stage TEXT NOT NULL,
    created_time       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tp_outcomes (
    session_id            TEXT NOT NULL REFERENCES sessions(session_id),
    stage_id              TEXT NOT NULL,
    turning_point_id      TEXT NOT NULL,
    outcome               TEXT NOT NULL,
    reframe_turn          INTEGER NOT NULL,
    hint_level_at_reframe INTEGER NOT NULL,
    hint_level_at_reveal  INTEGER NOT NULL,
    reveal_turn           INTEGER NOT NULL,
    created_time          TEXT NOT NULL,
    PRIMARY KEY (session_id, stage_id)
);

-- What the disclosure gate put in front of the responder, per turn.
CREATE TABLE IF NOT EXISTS gate_contexts (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id         TEXT NOT NULL REFERENCES sessions(session_id),
    turn               INTEGER NOT NULL,
    moves              TEXT NOT NULL,
    chars              INTEGER NOT NULL,
    record_ids         TEXT NOT NULL,
    text               TEXT NOT NULL,
    created_time       TEXT NOT NULL
);

-- Session summaries (T3), one row per version. new_record_ids are the novice records the
-- summarizer was given for the first time; a failed run writes no row, so its records go to the
-- next run.
CREATE TABLE IF NOT EXISTS summaries (
    session_id       TEXT NOT NULL REFERENCES sessions(session_id),
    version          INTEGER NOT NULL,
    turn             INTEGER NOT NULL,
    stage_id         TEXT NOT NULL,
    reason           TEXT NOT NULL CHECK (reason IN ('every_n_turns', 'stage_change', 'frame_change')),
    text             TEXT NOT NULL,
    cited_record_ids TEXT NOT NULL,
    new_record_ids   TEXT NOT NULL,
    llm_call_id      INTEGER NOT NULL,
    created_time     TEXT NOT NULL,
    PRIMARY KEY (session_id, version),
    CHECK ({_checks('text')})
);

-- Leak checks (T3): one row per checked text.
--   checked: responder (a draft reply) | classifier (a content or check_query field)
--   draft_kind: llm | regenerated | template (responder); content | check_query (classifier)
--   outcome: sent | blocked (responder); kept | replaced (classifier)
-- hits are the matches that count; exempt are matches already in what the novice said or was shown.
CREATE TABLE IF NOT EXISTS leak_checks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    turn         INTEGER NOT NULL,
    stage_id     TEXT NOT NULL,
    checked      TEXT NOT NULL CHECK (checked IN ('responder', 'classifier')),
    draft_kind   TEXT NOT NULL,
    text         TEXT NOT NULL,
    hits         TEXT NOT NULL,
    exempt       TEXT NOT NULL,
    judge        TEXT NOT NULL,
    outcome      TEXT NOT NULL CHECK (outcome IN ('sent', 'blocked', 'kept', 'replaced')),
    reason       TEXT NOT NULL,
    llm_call_id  INTEGER NOT NULL,
    created_time TEXT NOT NULL
);

-- Embedding vectors by text, so the leak checker embeds each sentence once per model.
CREATE TABLE IF NOT EXISTS embedding_cache (
    model        TEXT NOT NULL,
    text_sha     TEXT NOT NULL,
    text         TEXT NOT NULL,
    vector       BLOB NOT NULL,
    created_time TEXT NOT NULL,
    PRIMARY KEY (model, text_sha)
);

-- Simulated-novice runs (T5): one row per simulated session, written when the run stops.
--   stop_reason: ended (the session ended) | max_turns (cut off, session left open)
--                | sim_failed (the simulated novice failed twice) | classifier_failed (twice on one message)
-- first_call_id / last_call_id bound the run's llm_calls rows (the runs of one database are sequential).
CREATE TABLE IF NOT EXISTS sim_runs (
    run_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id          TEXT NOT NULL REFERENCES sessions(session_id),
    persona             TEXT NOT NULL,
    run_index           INTEGER NOT NULL,
    mode                TEXT NOT NULL,
    max_turns           INTEGER NOT NULL,
    stop_reason         TEXT NOT NULL CHECK (stop_reason IN ('ended', 'max_turns', 'sim_failed',
                                                             'classifier_failed')),
    novice_turns        INTEGER NOT NULL,
    classifier_failures INTEGER NOT NULL,
    first_call_id       INTEGER NOT NULL,
    last_call_id        INTEGER NOT NULL,
    created_time        TEXT NOT NULL
);

-- T7: what the case sequencer picked for a learner, and why (Q35, Q36, Q38); one row per session it
-- started. end_stage -1 = to the lesson's end; for_record_id = the missed turning point a remedial
-- pick is for ('none' otherwise).
CREATE TABLE IF NOT EXISTS sequencer_picks (
    pick_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    learner_id     TEXT NOT NULL,
    session_id     TEXT NOT NULL REFERENCES sessions(session_id),
    course_id      TEXT NOT NULL,
    lesson_id      TEXT NOT NULL,
    case_id        TEXT NOT NULL,
    step           TEXT NOT NULL CHECK (step IN ('anchor', 'differs_from', 'similar_to', 'return', 'remedial')),
    start_stage    INTEGER NOT NULL,
    end_stage      INTEGER NOT NULL,
    cross_case     INTEGER NOT NULL,
    for_record_id  TEXT NOT NULL,
    reason         TEXT NOT NULL,
    support_json   TEXT NOT NULL,
    created_time   TEXT NOT NULL
);
""" + "".join(append_only_triggers(t) for t in APPEND_ONLY) + calllog.SCHEMA


class TutorStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._migrate_summary_reasons()
        self.conn.executescript(SCHEMA)
        self._migrate_session_reviewed()

    def _migrate_session_reviewed(self) -> None:
        """U2 (Q62): a database made before 2026-12-18 has no `sessions.lesson_reviewed`. The column is
        added at the end (where a new database has it too); the sessions already there keep NULL, which
        reads as 'not recorded'."""
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(sessions)")}
        if "lesson_reviewed" not in cols:
            with self.conn:
                self.conn.execute("ALTER TABLE sessions ADD COLUMN lesson_reviewed INTEGER "
                                  "CHECK (lesson_reviewed IN (0, 1))")

    def _migrate_summary_reasons(self) -> None:
        """U1: a database made before 2026-12-18 refuses the summary reason 'frame_change'. Its
        summaries table is rebuilt with the new check, rows kept as they are (the append-only
        triggers are dropped with the old table and made again by the schema)."""
        row = self.conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'summaries'").fetchone()
        if row is None or "frame_change" in row[0]:
            return
        with self.conn:
            self.conn.execute("DROP TRIGGER IF EXISTS summaries_no_update")
            self.conn.execute("DROP TRIGGER IF EXISTS summaries_no_delete")
            self.conn.execute("ALTER TABLE summaries RENAME TO summaries_before_u1")
        self.conn.executescript(SCHEMA)
        with self.conn:
            self.conn.execute("INSERT INTO summaries SELECT * FROM summaries_before_u1")
            self.conn.execute("DROP TABLE summaries_before_u1")

    @classmethod
    def open(cls, path: str | Path) -> TutorStore:
        return cls(connect(path))

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.conn:
            yield

    def next_id(self, prefix: str) -> str:
        """Next ID for a prefix (S sessions, N novice records, O ledger items)."""
        row = self.conn.execute("SELECT next FROM id_counters WHERE prefix = ?", (prefix,)).fetchone()
        n = row["next"] if row else 1
        if row:
            self.conn.execute("UPDATE id_counters SET next = ? WHERE prefix = ?", (n + 1, prefix))
        else:
            self.conn.execute("INSERT INTO id_counters (prefix, next) VALUES (?, ?)", (prefix, n + 1))
        return f"{prefix}{n}"

    # -- sessions and raw turns ------------------------------------------------

    def add_session(self, learner_id: str, lesson_id: str, lesson_version: int, case_id: str,
                    mode: str, lesson_reviewed: bool | None = None) -> str:
        """`lesson_reviewed` (U2, Q62) records whether the lesson had been approved when the session
        started, so a session run on an unreviewed lesson ('try before approving') can be told apart."""
        session_id = self.next_id("S")
        reviewed = None if lesson_reviewed is None else int(lesson_reviewed)
        self.conn.execute(
            "INSERT INTO sessions (session_id, learner_id, lesson_id, lesson_version, case_id, mode, created_time, "
            "lesson_reviewed) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, learner_id, lesson_id, lesson_version, case_id, mode, now_iso(), reviewed))
        return session_id

    def session(self, session_id: str) -> sqlite3.Row:
        row = self.conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
        if row is None:
            raise LookupError(f"no session {session_id}")
        return row

    def add_turn(self, session_id: str, turn: int, role: str, text: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO turns (session_id, turn, role, text, created_time) VALUES (?, ?, ?, ?, ?)",
            (session_id, turn, role, text, now_iso()))
        return int(cur.lastrowid)

    def turns(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM turns WHERE session_id = ? ORDER BY message_id", (session_id,)).fetchall()

    def add_classifier_output(self, session_id: str, turn: int, output_json: str, source: str) -> None:
        self.conn.execute("INSERT INTO classifier_outputs VALUES (?, ?, ?, ?, ?)",
                          (session_id, turn, output_json, source, now_iso()))

    def add_sim_run(self, *, session_id: str, persona: str, run_index: int, mode: str, max_turns: int,
                    stop_reason: str, novice_turns: int, classifier_failures: int, first_call_id: int,
                    last_call_id: int) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO sim_runs (session_id, persona, run_index, mode, max_turns, stop_reason, novice_turns, "
                "classifier_failures, first_call_id, last_call_id, created_time) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (session_id, persona, run_index, mode, max_turns, stop_reason, novice_turns, classifier_failures,
                 first_call_id, last_call_id, now_iso()))
        return int(cur.lastrowid)

    def learner_sessions(self, learner_id: str) -> list[sqlite3.Row]:
        """A learner's sessions, oldest first."""
        rows = self.conn.execute("SELECT * FROM sessions WHERE learner_id = ?", (learner_id,)).fetchall()
        return sorted(rows, key=lambda r: (r["created_time"], int(r["session_id"][1:])))

    def add_pick(self, *, learner_id: str, session_id: str, course_id: str, lesson_id: str, case_id: str, step: str,
                 start_stage: int, end_stage: int | None, cross_case: bool, for_record_id: str, reason: str,
                 support_json: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO sequencer_picks (learner_id, session_id, course_id, lesson_id, case_id, step, start_stage, "
            "end_stage, cross_case, for_record_id, reason, support_json, created_time) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (learner_id, session_id, course_id, lesson_id, case_id, step, start_stage,
             -1 if end_stage is None else end_stage, int(cross_case), for_record_id, reason, support_json, now_iso()))
        return int(cur.lastrowid)

    def picks(self, learner_id: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM sequencer_picks WHERE learner_id = ? ORDER BY pick_id",
                                 (learner_id,)).fetchall()

    def pick_for_session(self, session_id: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM sequencer_picks WHERE session_id = ?", (session_id,)).fetchone()

    def sim_runs(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM sim_runs ORDER BY run_id").fetchall()

    def last_call_id(self) -> int:
        return self.conn.execute("SELECT COALESCE(MAX(call_id), 0) FROM llm_calls").fetchone()[0]

    def classifier_outputs(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM classifier_outputs WHERE session_id = ? ORDER BY turn", (session_id,)).fetchall()

    # -- novice records --------------------------------------------------------

    def add_record(self, *, session_id: str, learner_id: str, lesson_id: str, turn: int, stage_id: str,
                   record_type: NoviceRecordType, content: str, confidence: str, raw_message_id: int,
                   released_item_ids: list[str]) -> str:
        record_id = self.next_id("N")
        self.conn.execute(
            "INSERT INTO novice_records VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (record_id, session_id, learner_id, lesson_id, turn, stage_id, record_type.value, content,
             confidence, raw_message_id, json.dumps(released_item_ids), now_iso()))
        self.add_status_event(record_id, NoviceStatus.active, "created", turn)
        return record_id

    def add_relation(self, source_record_id: str, type_: NoviceRelationType, target_id: str, turn: int) -> None:
        self.conn.execute(
            "INSERT INTO novice_relations (source_record_id, type, target_id, turn, created_time) "
            "VALUES (?, ?, ?, ?, ?)", (source_record_id, type_.value, target_id, turn, now_iso()))

    def add_status_event(self, record_id: str, status: NoviceStatus, reason: str, turn: int) -> None:
        self.conn.execute(
            "INSERT INTO novice_status_events (record_id, status, reason, turn, created_time) "
            "VALUES (?, ?, ?, ?, ?)", (record_id, status.value, reason, turn, now_iso()))

    def records(self, session_id: str) -> list[NoviceRecord]:
        rows = self.conn.execute(
            "SELECT * FROM novice_records WHERE session_id = ? ORDER BY rowid", (session_id,)).fetchall()
        return [self._record(r) for r in rows]

    def record(self, record_id: str) -> NoviceRecord | None:
        row = self.conn.execute("SELECT * FROM novice_records WHERE record_id = ?", (record_id,)).fetchone()
        return self._record(row) if row else None

    def _record(self, row: sqlite3.Row) -> NoviceRecord:
        status = self.conn.execute(
            "SELECT status FROM novice_status_events WHERE record_id = ? ORDER BY event_id DESC LIMIT 1",
            (row["record_id"],)).fetchone()["status"]
        rels = self.conn.execute(
            "SELECT type, target_id FROM novice_relations WHERE source_record_id = ? ORDER BY relation_id",
            (row["record_id"],)).fetchall()
        return NoviceRecord(
            record_id=row["record_id"], session_id=row["session_id"], learner_id=row["learner_id"],
            lesson_id=row["lesson_id"], turn=row["turn"], stage_id=row["stage_id"],
            record_type=row["record_type"], content=row["content"], confidence=row["confidence"],
            status=status, raw_message_id=row["raw_message_id"],
            released_item_ids=json.loads(row["released_item_ids"]),
            relations=[NoviceRelation(type=r["type"], target_id=r["target_id"]) for r in rels],
            created_time=row["created_time"])

    def status_events(self, record_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM novice_status_events WHERE record_id = ? ORDER BY event_id", (record_id,)).fetchall()

    # -- learner state ---------------------------------------------------------

    def save_state(self, state: LearnerState) -> None:
        self.conn.execute(
            "INSERT INTO learner_state VALUES (?, ?, ?, ?) ON CONFLICT(session_id) DO UPDATE SET "
            "state_json = excluded.state_json, turn = excluded.turn, updated_time = excluded.updated_time",
            (state.session_id, state.model_dump_json(), state.turn, now_iso()))

    def load_state(self, session_id: str) -> LearnerState:
        row = self.conn.execute("SELECT state_json FROM learner_state WHERE session_id = ?",
                                (session_id,)).fetchone()
        if row is None:
            raise LookupError(f"no learner state for session {session_id}")
        return LearnerState.model_validate_json(row["state_json"])

    def log_state_change(self, session_id: str, turn: int, field: str, old: Any, new: Any, cause: str) -> None:
        self.conn.execute(
            "INSERT INTO learner_state_log (session_id, turn, field, old_value, new_value, cause, created_time) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session_id, turn, field, json.dumps(old), json.dumps(new), cause, now_iso()))

    def state_log(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM learner_state_log WHERE session_id = ? ORDER BY log_id", (session_id,)).fetchall()

    # -- logs --------------------------------------------------------------------

    def log_merge(self, session_id: str, turn: int, decision: str, record_id: str, details: str) -> None:
        self.conn.execute(
            "INSERT INTO merge_log (session_id, turn, decision, record_id, details, created_time) "
            "VALUES (?, ?, ?, ?, ?, ?)", (session_id, turn, decision, record_id, details, now_iso()))

    def merge_log(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM merge_log WHERE session_id = ? ORDER BY log_id", (session_id,)).fetchall()

    def add_decision(self, session_id: str, turn: int, stage_id: str, phase: str, rule_id: str,
                     moves: list[dict], inputs: dict) -> None:
        self.conn.execute(
            "INSERT INTO policy_decisions (session_id, turn, stage_id, phase, rule_id, moves_json, "
            "inputs_json, created_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, turn, stage_id, phase, rule_id, json.dumps(moves), json.dumps(inputs), now_iso()))

    def decisions(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM policy_decisions WHERE session_id = ? ORDER BY decision_id", (session_id,)).fetchall()

    def add_handler_reply(self, session_id: str, turn: int, stage_id: str, request_record_id: str,
                          check_query: str, kind: str, check_ids: list[str], scores: list[float],
                          matched_by: str) -> None:
        self.conn.execute(
            "INSERT INTO handler_replies (session_id, turn, stage_id, request_record_id, check_query, kind, "
            "check_ids, scores, matched_by, created_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, turn, stage_id, request_record_id, check_query, kind, json.dumps(check_ids),
             json.dumps(scores), matched_by, now_iso()))

    def add_unmatched(self, session_id: str, lesson_id: str, case_id: str, turn: int, stage_id: str,
                      request_record_id: str, check_query: str, best_check_id: str, best_score: float) -> None:
        self.conn.execute(
            "INSERT INTO unmatched_requests (session_id, lesson_id, case_id, turn, stage_id, request_record_id, "
            "check_query, best_check_id, best_score, created_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, lesson_id, case_id, turn, stage_id, request_record_id, check_query, best_check_id,
             best_score, now_iso()))

    def unmatched(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM unmatched_requests WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()

    def add_early_request(self, session_id: str, turn: int, stage_id: str, request_record_id: str,
                          check_query: str, check_id: str, available_in_stage: str) -> None:
        self.conn.execute(
            "INSERT INTO early_requests (session_id, turn, stage_id, request_record_id, check_query, check_id, "
            "available_in_stage, created_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, turn, stage_id, request_record_id, check_query, check_id, available_in_stage, now_iso()))

    def handler_replies(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM handler_replies WHERE session_id = ? ORDER BY reply_id", (session_id,)).fetchall()

    def early_requests(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM early_requests WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()

    def add_tp_outcome(self, session_id: str, stage_id: str, turning_point_id: str, outcome: str,
                       reframe_turn: int, hint_level_at_reframe: int, hint_level_at_reveal: int,
                       reveal_turn: int) -> None:
        self.conn.execute(
            "INSERT INTO tp_outcomes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, stage_id, turning_point_id, outcome, reframe_turn, hint_level_at_reframe,
             hint_level_at_reveal, reveal_turn, now_iso()))

    def tp_outcomes(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM tp_outcomes WHERE session_id = ? ORDER BY created_time", (session_id,)).fetchall()

    def add_gate_context(self, session_id: str, turn: int, moves: list[str], record_ids: list[str],
                         text: str) -> None:
        self.conn.execute(
            "INSERT INTO gate_contexts (session_id, turn, moves, chars, record_ids, text, created_time) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session_id, turn, json.dumps(moves), len(text), json.dumps(record_ids), text, now_iso()))

    def gate_contexts(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM gate_contexts WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()

    # -- summaries and leak checks (T3) ----------------------------------------------

    def add_summary(self, session_id: str, turn: int, stage_id: str, reason: str, text: str,
                    cited_record_ids: list[str], new_record_ids: list[str], llm_call_id: int) -> int:
        row = self.conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM summaries WHERE session_id = ?",
                                (session_id,)).fetchone()
        version = row["v"] + 1
        self.conn.execute(
            "INSERT INTO summaries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, version, turn, stage_id, reason, text, json.dumps(cited_record_ids),
             json.dumps(new_record_ids), llm_call_id, now_iso()))
        return version

    def summaries(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM summaries WHERE session_id = ? ORDER BY version", (session_id,)).fetchall()

    def status_changes_since(self, session_id: str, turn: int) -> list[sqlite3.Row]:
        """Status events after `turn` on this session's novice records, other than the "created" ones."""
        return self.conn.execute(
            "SELECT e.* FROM novice_status_events e JOIN novice_records r ON r.record_id = e.record_id "
            "WHERE r.session_id = ? AND e.turn > ? AND e.status <> 'active' ORDER BY e.event_id",
            (session_id, turn)).fetchall()

    def latest_summary(self, session_id: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM summaries WHERE session_id = ? ORDER BY version DESC LIMIT 1", (session_id,)).fetchone()

    def add_leak_check(self, *, session_id: str, turn: int, stage_id: str, checked: str, draft_kind: str,
                       text: str, hits: list[dict], exempt: list[dict], judge: dict | None, outcome: str,
                       reason: str, llm_call_id: int) -> int:
        cur = self.conn.execute(
            "INSERT INTO leak_checks (session_id, turn, stage_id, checked, draft_kind, text, hits, exempt, judge, "
            "outcome, reason, llm_call_id, created_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, turn, stage_id, checked, draft_kind, text, json.dumps(hits), json.dumps(exempt),
             json.dumps(judge or {}), outcome, reason or "none", llm_call_id, now_iso()))
        return int(cur.lastrowid)

    def leak_checks(self, session_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM leak_checks WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()

    # -- ledger ------------------------------------------------------------------

    def add_ledger_item(self, session_id: str, kind: LedgerKind, record_id: str, related_ids: list[str],
                        description: str, stage_id: str, turn: int, reason: str) -> str:
        item_id = self.next_id("O")
        self.conn.execute(
            "INSERT INTO ledger_items VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (item_id, session_id, kind.value, record_id, json.dumps(related_ids), description, stage_id, turn,
             now_iso()))
        self.add_ledger_event(item_id, "opened", turn, reason)
        return item_id

    def add_ledger_event(self, item_id: str, event: str, turn: int, reason: str) -> None:
        self.conn.execute(
            "INSERT INTO ledger_events (item_id, event, turn, reason, created_time) VALUES (?, ?, ?, ?, ?)",
            (item_id, event, turn, reason, now_iso()))

    def ledger_items(self, session_id: str) -> list[LedgerItem]:
        rows = self.conn.execute(
            "SELECT * FROM ledger_items WHERE session_id = ? ORDER BY rowid", (session_id,)).fetchall()
        items = []
        for r in rows:
            closed = self.conn.execute(
                "SELECT turn, reason FROM ledger_events WHERE item_id = ? AND event = 'closed'",
                (r["item_id"],)).fetchone()
            items.append(LedgerItem(
                item_id=r["item_id"], session_id=r["session_id"], kind=r["kind"], record_id=r["record_id"],
                related_ids=json.loads(r["related_ids"]), description=r["description"], stage_id=r["stage_id"],
                opened_turn=r["opened_turn"], closed=closed is not None,
                closed_turn=closed["turn"] if closed else -1, close_reason=closed["reason"] if closed else ""))
        return items
