"""Session summarizer (LLM, cheap tier): a short running summary of the novice's reasoning, for the
responder's memory view (spec: "Session summarizer").

Runs every `summarize_every_n_turns` novice turns and on a stage change. Input: the previous summary
plus the novice records added since and the status changes since (a drop changes a status but adds no
record). It never receives expert records: novice records hold only the novice's words and the check
results they were shown.

Output `{summary, cited_record_ids}`. Code checks that every cited ID, in the list or inline as [N12],
is one of this session's novice records, and that the summary isn't clearly over `summary_max_words`.
One retry; if that fails too, the previous summary stays current and no version is written, so the
records it missed go to the next run.
"""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, ConfigDict

from core.llm import LLMClient
from tutor.memory import NO_SUMMARY
from tutor.schema import NoviceRecord
from tutor.store import TutorStore

AGENT = "tutor.session_summarizer"
_NOVICE_ID = re.compile(r"\bN\d+\b")
WORD_SLACK = 1.2  # "150 to 250 words": reject only clearly longer summaries


class SessionSummaryOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    cited_record_ids: list[str]


def render_record(r: NoviceRecord) -> str:
    rel = "; ".join(f"{x.type.value} {x.target_id}" for x in r.relations)
    used = f" [relied on: {', '.join(r.released_item_ids)}]" if r.released_item_ids else ""
    tail = f" {{{rel}}}" if rel else ""
    return (f"- {r.record_id} · turn {r.turn} · stage {r.stage_id} · {r.record_type.value} · {r.status.value} · "
            f"confidence: {r.confidence}: {r.content}{tail}{used}")


def cited_ids(summary: str, listed: list[str]) -> list[str]:
    ids = set(_NOVICE_ID.findall(summary)) | set(listed)
    return sorted(ids, key=lambda rid: (len(rid), rid))


class SessionSummarizer:
    def __init__(self, llm: LLMClient, store: TutorStore, max_words: int, every_n_turns: int):
        self.llm = llm
        self.store = store
        self.max_words = max_words
        self.every_n_turns = every_n_turns

    def reason(self, turn: int, stage_changed: bool) -> str | None:
        """Why a summary is due this turn, or None."""
        if stage_changed:
            return "stage_change"
        if turn > 0 and turn % self.every_n_turns == 0:
            return "every_n_turns"
        return None

    def current(self, session_id: str) -> str:
        row = self.store.latest_summary(session_id)
        return row["text"] if row else NO_SUMMARY

    def update(self, session_id: str, turn: int, stage_id: str, reason: str) -> int | None:
        """Write a new summary version; returns it, or None if there was nothing new or the call failed."""
        versions = self.store.summaries(session_id)
        seen = {rid for v in versions for rid in json.loads(v["new_record_ids"])}
        records = self.store.records(session_id)
        valid = {r.record_id for r in records}
        new = [r for r in records if r.record_id not in seen]
        since_turn = versions[-1]["turn"] if versions else 0
        changes = self.store.status_changes_since(session_id, since_turn)
        if not new and not changes:
            return None
        previous = versions[-1] if versions else None

        def check(out: SessionSummaryOutput) -> list[str]:
            problems = []
            unknown = sorted(set(cited_ids(out.summary, out.cited_record_ids)) - valid)
            if unknown:
                problems.append(f"cites record IDs that are not this novice's records: {unknown}")
            words = len(out.summary.split())
            if not words:
                problems.append("the summary is empty")
            elif words > self.max_words * WORD_SLACK:
                problems.append(f"the summary has {words} words; keep it under about {self.max_words}")
            return problems

        status_lines = [f"- {c['record_id']} → {c['status']} at turn {c['turn']} ({c['reason']})" for c in changes]
        result = self.llm.call(
            AGENT, SessionSummaryOutput,
            {"max_words": self.max_words,
             "previous_version": previous["version"] if previous else 0,
             "previous_summary": previous["text"] if previous else "None yet: this is the first summary.",
             "stage_id": stage_id, "turn": turn,
             "records": "\n".join(render_record(r) for r in new) or "- (none)",
             "status_changes": "\n".join(status_lines) or "- (none)"},
            context={"session_id": session_id, "turn": turn, "stage_id": stage_id, "reason": reason},
            check=check)
        if result.value is None:
            return None
        out = result.value
        with self.store.transaction():
            return self.store.add_summary(session_id, turn, stage_id, reason, out.summary.strip(),
                                          cited_ids(out.summary, out.cited_record_ids),
                                          [r.record_id for r in new], result.call_ids[-1])
