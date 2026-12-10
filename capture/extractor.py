"""Extractor (LLM, stateless): one input -> candidate records for Merge.

Context: the input text, its kind, and the case summary (or "New case, no
summary yet."). For an answer it also gets the question and the gap it targets.
Merge validates every candidate; the extractor never writes anything.

For an answer to a needs_confirmation question, it also returns the expert's
verdict on each inferred record (Q3): confirmed, rejected or corrected. Merge
checks and applies those too (`Merge.confirm`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from capture.schema import CandidateRecord, InputKind
from core.llm import LLMClient

AGENT = "capture.extractor"
NEW_CASE = "New case, no summary yet."
NOT_AN_ANSWER = "This input is not an answer to a follow-up question."


class Confirmation(BaseModel):
    """The expert's verdict on a record the system inferred (Q3)."""

    model_config = ConfigDict(extra="forbid")

    record_id: str
    verdict: Literal["confirmed", "rejected", "corrected"]
    note: str


class ExtractorOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    records: list[CandidateRecord]
    # Sent to the API as required (strict schema); the default only lets older scripted outputs parse.
    confirmations: list[Confirmation] = Field(default_factory=list)


@dataclass
class Extraction:
    records: list[CandidateRecord]
    confirmations: list[Confirmation]
    call_ids: list[int] = field(default_factory=list)  # every attempt, last one is the accepted output


def split_into_chunks(text: str, max_chars: int) -> list[str]:
    """Split at paragraph boundaries into chunks of at most max_chars.
    A single paragraph longer than that is split at sentence ends, then hard-cut."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    pieces: list[str] = []
    for para in paragraphs:
        if len(para) <= max_chars:
            pieces.append(para)
            continue
        sentence_chunk = ""
        for sentence in re.split(r"(?<=[.!?])\s+", para):
            while len(sentence) > max_chars:
                pieces.append(sentence[:max_chars])
                sentence = sentence[max_chars:]
            if sentence_chunk and len(sentence_chunk) + 1 + len(sentence) > max_chars:
                pieces.append(sentence_chunk)
                sentence_chunk = sentence
            else:
                sentence_chunk = f"{sentence_chunk} {sentence}".strip()
        if sentence_chunk:
            pieces.append(sentence_chunk)

    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + 2 + len(piece) > max_chars:
            chunks.append(current)
            current = piece
        else:
            current = f"{current}\n\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks


class Extractor:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    def extract(
        self,
        kind: InputKind,
        text: str,
        case_summary: str,
        answer_context: str = NOT_AN_ANSWER,
        context: dict | None = None,
    ) -> Extraction | None:
        """Candidate records (and confirmations), or None if the model failed twice (logged in llm_calls)."""
        result = self.llm.call(
            AGENT,
            ExtractorOutput,
            {"input_kind": InputKind(kind).value, "input_text": text, "case_summary": case_summary,
             "answer_context": answer_context},
            context=context,
        )
        if result.value is None:
            return None
        return Extraction(result.value.records, result.value.confirmations, result.call_ids)
