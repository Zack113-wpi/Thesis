"""The llm_calls table: one row per LLM or embedding call attempt.

The same table format lives in capture.db and tutor.db. It is append-only and
is the main data source for the thesis analysis (prompts, outputs, tokens,
latency). API keys never reach it; error text is redacted before logging.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from core.db import append_only_triggers, now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_calls (
    call_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    agent            TEXT NOT NULL,
    model            TEXT NOT NULL,
    base_url         TEXT NOT NULL,
    prompt_file      TEXT NOT NULL,
    prompt_sha       TEXT NOT NULL,
    messages         TEXT NOT NULL,
    raw_output       TEXT NOT NULL,
    parsed_output    TEXT NOT NULL,
    status           TEXT NOT NULL,   -- ok | invalid | api_error | refused
    error            TEXT NOT NULL,
    attempt          INTEGER NOT NULL,
    input_tokens     INTEGER NOT NULL,
    cached_tokens    INTEGER NOT NULL,
    output_tokens    INTEGER NOT NULL,
    reasoning_tokens INTEGER NOT NULL,
    latency_ms       INTEGER NOT NULL,
    context          TEXT NOT NULL,   -- JSON: case_id, input_id, session_id, turn ...
    created_time     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS llm_calls_agent ON llm_calls(agent);
""" + append_only_triggers("llm_calls")

_KEY_PATTERN = re.compile(r"(sk-|Bearer\s+)[A-Za-z0-9_\-\*\.]{4,}")


def redact(text: str) -> str:
    """Remove anything that looks like an API key (including masked ones) from text."""
    return _KEY_PATTERN.sub(r"\1[redacted]", text)


class CallLogger:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.conn.executescript(SCHEMA)

    def log(
        self,
        *,
        agent: str,
        model: str,
        base_url: str,
        prompt_file: str,
        prompt_sha: str,
        messages: list[dict] | str,
        raw_output: str,
        parsed_output: Any,
        status: str,
        error: str,
        attempt: int,
        input_tokens: int,
        cached_tokens: int,
        output_tokens: int,
        reasoning_tokens: int,
        latency_ms: int,
        context: dict | None,
    ) -> int:
        parsed = "none" if parsed_output is None else (
            parsed_output if isinstance(parsed_output, str) else json.dumps(parsed_output, sort_keys=True))
        with self.conn:
            cur = self.conn.execute(
                """INSERT INTO llm_calls (agent, model, base_url, prompt_file, prompt_sha, messages,
                       raw_output, parsed_output, status, error, attempt, input_tokens, cached_tokens,
                       output_tokens, reasoning_tokens, latency_ms, context, created_time)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (agent, model, base_url, prompt_file, prompt_sha,
                 messages if isinstance(messages, str) else json.dumps(messages),
                 raw_output, parsed, status, redact(error) if error else "none", attempt,
                 input_tokens, cached_tokens, output_tokens, reasoning_tokens, latency_ms,
                 json.dumps(context or {}, sort_keys=True), now_iso()),
            )
        return int(cur.lastrowid)

    def get(self, call_id: int) -> dict | None:
        row = self.conn.execute("SELECT * FROM llm_calls WHERE call_id = ?", (call_id,)).fetchone()
        return dict(row) if row else None

    def rows(self, agent: str | None = None) -> list[dict]:
        sql, params = "SELECT * FROM llm_calls", ()
        if agent is not None:
            sql, params = sql + " WHERE agent = ?", (agent,)
        return [dict(r) for r in self.conn.execute(sql + " ORDER BY call_id", params).fetchall()]
