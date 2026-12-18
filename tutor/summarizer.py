"""Session summarizer (LLM, cheap tier): a short running summary of the novice's reasoning, for the
responder's memory view (spec: "Session summarizer").

Runs every `summarize_every_n_turns` novice turns and on a stage change. Input: the previous summary
plus the novice records added since and the status changes since (a drop changes a status but adds no
record). It never receives expert records: novice records hold only the novice's words and the check
results they were shown.

U1 (2026-12-18): it also runs when the novice states, revises or drops a hypothesis
(`summarize_on_frame_change`), and a check result given again is marked as the same result, so a
repeated reading isn't summarized as a second one.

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
from tutor.schema import NoviceRecord, NoviceRecordType
from tutor.store import TutorStore

AGENT = "tutor.session_summarizer"
_NOVICE_ID = re.compile(r"\bN\d+\b")
WORD_SLACK = 1.2  # "150 to 250 words": reject only clearly longer summaries


class SessionSummaryOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    cited_record_ids: list[str]


def render_record(r: NoviceRecord, again_of: str | None = None) -> str:
    rel = "; ".join(f"{x.type.value} {x.target_id}" for x in r.relations)
    used = f" [relied on: {', '.join(r.released_item_ids)}]" if r.released_item_ids else ""
    tail = f" {{{rel}}}" if rel else ""
    again = f" (the same result as {again_of}, given again: not a new reading)" if again_of else ""
    return (f"- {r.record_id} · turn {r.turn} · stage {r.stage_id} · {r.record_type.value} · {r.status.value} · "
            f"confidence: {r.confidence}: {r.content}{again}{tail}{used}")


def repeats(records: list[NoviceRecord]) -> dict[str, str]:
    """U1: check-result record ID → the earlier record that gave the same check. A check asked for again
    (for example how it changed over time) gives the same single result; the summary must not read it as
    a second reading."""
    first: dict[tuple[str, ...], str] = {}
    out = {}
    for r in records:
        if r.record_type != NoviceRecordType.check_result or not r.released_item_ids:
            continue
        key = tuple(r.released_item_ids)
        if key in first:
            out[r.record_id] = first[key]
        else:
            first[key] = r.record_id
    return out


def cited_ids(summary: str, listed: list[str]) -> list[str]:
    ids = set(_NOVICE_ID.findall(summary)) | set(listed)
    return sorted(ids, key=lambda rid: (len(rid), rid))


class SessionSummarizer:
    def __init__(self, llm: LLMClient, store: TutorStore, max_words: int, every_n_turns: int,
                 on_frame_change: bool = False):
        self.llm = llm
        self.store = store
        self.max_words = max_words
        self.every_n_turns = every_n_turns
        self.on_frame_change = on_frame_change

    def reason(self, turn: int, stage_changed: bool, frame_changed: bool = False) -> str | None:
        """Why a summary is due this turn, or None. U1: also when the novice stated, revised or dropped
        a hypothesis this turn (`summarize_on_frame_change`), so the reply doesn't read an old frame."""
        if stage_changed:
            return "stage_change"
        if frame_changed and self.on_frame_change:
            return "frame_change"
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

        again = repeats(records)
        status_lines = [f"- {c['record_id']} → {c['status']} at turn {c['turn']} ({c['reason']})" for c in changes]
        result = self.llm.call(
            AGENT, SessionSummaryOutput,
            {"max_words": self.max_words,
             "previous_version": previous["version"] if previous else 0,
             "previous_summary": previous["text"] if previous else "None yet: this is the first summary.",
             "stage_id": stage_id, "turn": turn,
             "records": "\n".join(render_record(r, again.get(r.record_id)) for r in new) or "- (none)",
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
