"""Capture pipeline: input -> Extractor -> Merge -> (Summarizer, via Merge's hook).

Later milestones add the question loop (C5) and the specialists (C4) here.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from capture.config import CaptureConfig
from capture.extractor import NEW_CASE, NOT_AN_ANSWER, Extractor, split_into_chunks
from capture.merge import Merge
from capture.schema import NONE, InputKind
from capture.store import CaptureStore


@dataclass
class IngestResult:
    input_id: str
    case_id: str
    chunks: int = 0
    failed_chunks: int = 0  # extractor failed twice on these (see llm_calls)
    created: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    disputed: list[str] = field(default_factory=list)


class CapturePipeline:
    def __init__(self, store: CaptureStore, merge: Merge, extractor: Extractor, config: CaptureConfig):
        self.store = store
        self.merge = merge
        self.extractor = extractor
        self.config = config

    def ingest(self, case_id: str, text: str, kind: InputKind, source_path: str = NONE) -> IngestResult:
        """Store a document or transcript as an input, extract records from it chunk by chunk,
        and merge each chunk (the summary is refreshed after every merge)."""
        kind = InputKind(kind)
        if kind not in (InputKind.document, InputKind.transcript):
            raise ValueError("ingest takes documents and transcripts; answers go through the question loop")
        input_id = self.store.add_input(case_id, kind, text, source_path=source_path)
        result = IngestResult(input_id=input_id, case_id=case_id)
        for i, chunk in enumerate(split_into_chunks(text, self.config.extractor.max_input_chars), start=1):
            result.chunks += 1
            summary = self.store.get_summary(case_id)
            candidates = self.extractor.extract(
                kind, chunk, summary.text if summary else NEW_CASE, NOT_AN_ANSWER,
                context={"case_id": case_id, "input_id": input_id, "chunk": i})
            if candidates is None:
                result.failed_chunks += 1
                continue
            merged = self.merge.merge(input_id, candidates)
            result.created += merged.created
            result.rejected += merged.rejected
            result.disputed += merged.disputed
        return result
