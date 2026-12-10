"""Summarizer (LLM): rewrites one case's summary after each merge.

Covers the current interpretation, competing hypotheses still open, turning
points so far and open questions, in about `max_words` words, citing record
IDs inline ([R12]) so the extractor can link new records to existing ones.
Code checks that every cited ID exists in the case and that the length is
roughly right. If the model fails twice, the previous summary stays current.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict

from capture.store import CaptureStore
from core.llm import LLMClient
from core.render import render_records

AGENT = "capture.summarizer"
_RECORD_ID = re.compile(r"\bR\d+\b")
WORD_SLACK = 1.2  # "about 250 words": reject only clearly longer summaries


class SummaryOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    cited_record_ids: list[str]


class Summarizer:
    def __init__(self, llm: LLMClient, store: CaptureStore, max_words: int):
        self.llm = llm
        self.store = store
        self.max_words = max_words

    def update(self, case_id: str, input_id: str) -> int | None:
        """Write a new summary version for the case; returns its version, or None if unchanged."""
        previous = self.store.get_summary(case_id)
        records = self.store.get_case_records(case_id)
        valid_ids = {r.record_id for r in records}
        new_ids = [r.record_id for r in records if r.input_id == input_id]

        def check(out: SummaryOutput) -> list[str]:
            problems = []
            cited = set(_RECORD_ID.findall(out.summary)) | set(out.cited_record_ids)
            unknown = sorted(cited - valid_ids)
            if unknown:
                problems.append(f"cites record IDs that are not in this case: {unknown}")
            words = len(out.summary.split())
            if not words:
                problems.append("the summary is empty")
            elif words > self.max_words * WORD_SLACK:
                problems.append(f"the summary has {words} words; keep it under about {self.max_words}")
            return problems

        result = self.llm.call(
            AGENT,
            SummaryOutput,
            {"max_words": self.max_words,
             "previous_version": previous.version if previous else 0,
             "previous_summary": previous.text if previous else "None yet: this is a new case.",
             "records": render_records(records, new_ids, self.store.confirmed_record_ids(case_id))},
            context={"case_id": case_id, "input_id": input_id},
            check=check,
        )
        if result.value is None:
            return None
        out = result.value
        cited = sorted(set(_RECORD_ID.findall(out.summary)) | set(out.cited_record_ids),
                       key=lambda rid: int(rid[1:]))
        return self.store.add_summary(case_id, out.summary.strip(), cited, input_id, result.call_ids[-1])
