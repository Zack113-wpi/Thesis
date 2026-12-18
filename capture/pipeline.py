"""Capture pipeline: the order things run in.

- ingest:  document/transcript -> Extractor -> Merge (-> Summarizer) -> gap rules
- round:   turning-point detector -> gap rules -> question writer -> questions for the expert
- answer:  answer -> Extractor (with the question's context) -> Merge, placed next to the gap's
           record -> expert verdicts on inferred records (Q3) -> gap answered -> gap rules
- requests (P4, Q51 a): a tutor's novice-requests file -> stored as an input, no records -> gap rules
           (novice_request opens one gap per request group)
- follow-up round: gap rules -> question writer on the novice_request gaps only

ingest, answer and round first check that the case's records were embedded with the model Merge
embeds new records with (U2); a case restored with another embedder is refused before anything is
written.

Every step that writes goes through Merge or ProposalMerge; this module only
decides the order.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from capture.config import CaptureConfig
from capture.extractor import NEW_CASE, NOT_AN_ANSWER, Extractor, split_into_chunks
from capture.merge import Merge
from capture.pair_checker import PairCheck, PairChecker
from capture.schema import NONE, GapRule, InputKind, Question
from capture.specialists import (
    QuestionRun,
    QuestionWriter,
    TurningPointDetector,
    TurningPointRun,
)
from capture.store import CaptureStore
from capture.supervisor import GapUpdate, Supervisor
from core.handoff import dump_requests, parse_requests
from core.render import render_records


class EmbedderMismatch(ValueError):
    """U2: the case's records were embedded with another model than the one Merge embeds new records
    with, so Merge could not compare them (their vectors may not even be the same length)."""


@dataclass
class IngestResult:
    input_id: str
    case_id: str
    chunks: int = 0
    failed_chunks: int = 0  # extractor failed twice on these (see llm_calls)
    created: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    disputed: list[str] = field(default_factory=list)  # near-duplicates and pair-checker restatements
    contradictions: list[str] = field(default_factory=list)  # relation IDs added by the pair checker (Q16)
    pair_checks: list[PairCheck] = field(default_factory=list)
    confirmations: list[dict] = field(default_factory=list)  # answers only (Q3)
    gaps: GapUpdate | None = None


@dataclass
class RequestsResult:
    input_id: str
    case_id: str
    groups: int
    requests: int
    gaps: GapUpdate


@dataclass
class RoundResult:
    case_id: str
    turning_points: TurningPointRun | None = None
    gaps: GapUpdate | None = None
    questions: QuestionRun | None = None


class CapturePipeline:
    def __init__(self, store: CaptureStore, merge: Merge, extractor: Extractor, config: CaptureConfig,
                 supervisor: Supervisor, turning_points: TurningPointDetector, question_writer: QuestionWriter,
                 pair_checker: PairChecker | None = None):
        self.store = store
        self.merge = merge
        self.extractor = extractor
        self.config = config
        self.supervisor = supervisor
        self.turning_points = turning_points
        self.question_writer = question_writer
        self.pair_checker = pair_checker

    # -- inputs --------------------------------------------------------------

    def ingest(self, case_id: str, text: str, kind: InputKind, source_path: str = NONE) -> IngestResult:
        """Store a document or transcript, extract records chunk by chunk, merge each chunk
        (the summary is refreshed after every merge), then re-run the gap rules."""
        kind = InputKind(kind)
        if kind not in (InputKind.document, InputKind.transcript):
            raise ValueError("ingest takes documents and transcripts; answers go through the question loop (`answer`)")
        self.check_embedder(case_id)
        input_id = self.store.add_input(case_id, kind, text, source_path=source_path)
        result = self._extract_and_merge(case_id, input_id, kind, text, NOT_AN_ANSWER)
        result.gaps = self.supervisor.update_gaps(case_id, input_id)
        return result

    def add_requests(self, case_id: str, text: str, source_path: str = NONE) -> RequestsResult:
        """Store a tutor's novice-requests file (core.handoff) as an input of the case, then run the gap
        rules: novice_request opens a gap for each request group not seen in an earlier file. No records
        are written; the requests reach the expert only as questions."""
        data = parse_requests(text)  # raises ValidationError on a bad file, before anything is written
        if data.case_id != case_id:
            raise ValueError(f"the requests file is for case {data.case_id!r}, not {case_id!r}")
        if not self.store.get_case_records(case_id):
            raise ValueError(f"case {case_id!r} has no records in this database")
        input_id = self.store.add_input(case_id, InputKind.novice_requests, dump_requests(data),
                                        source_path=source_path)
        return RequestsResult(input_id, case_id, len(data.groups), sum(g.times for g in data.groups),
                              self.supervisor.update_gaps(case_id, input_id))

    def answer(self, case_id: str, question_id: str, text: str, source_path: str = NONE) -> IngestResult:
        """Store the expert's answer to a question and merge what it adds. The question's gap is
        marked answered (never asked again), even when the answer adds nothing."""
        question = self.store.get_question(question_id)
        if question is None or question.case_id != case_id:
            raise ValueError(f"{question_id!r} is not a question in case {case_id!r}")
        self.check_embedder(case_id)
        gap = self.store.get_gap(question.gap_id)
        input_id = self.store.add_input(case_id, InputKind.answer, text, source_path=source_path,
                                        question_id=question_id)
        result = self._extract_and_merge(case_id, input_id, InputKind.answer, text, self.answer_context(question))
        self.supervisor.mark_answered(gap.gap_id, input_id)
        result.gaps = self.supervisor.update_gaps(case_id, input_id)
        return result

    def check_embedder(self, case_id: str) -> None:
        """Refuse, before anything is written, to merge into a case whose records were embedded with
        another model (U2: e.g. a case restored with the offline test embedder)."""
        stored, model = self.store.embedding_models(case_id), self.merge.embedder.model_name
        if stored and stored != {model}:
            raise EmbedderMismatch(
                f"Case {case_id!r} holds records embedded with {', '.join(sorted(stored))}, and new records would "
                f"be embedded with {model}, so Merge could not compare them. Add the new material as a new case, "
                f"or use a capture database whose records were embedded with {model}.")

    def answer_context(self, question: Question) -> str:
        """What the extractor is told about the question an answer responds to."""
        gap = self.store.get_gap(question.gap_id)
        timeline = self.store.get_case_records(question.case_id)
        records = [r for r in timeline if r.record_id in gap.record_ids]
        lines = [f"This input answers question {question.question_id}: {question.text}",
                 f"The question was asked because: {gap.description}"]
        if records:
            lines += ["Records the question is about:", render_records(records)]
        if gap.rule == GapRule.needs_confirmation:
            lines.append("The question asks the expert to confirm records the system inferred: "
                         f"{', '.join(gap.record_ids)}. Give the expert's verdict on each in confirmations.")
        return "\n".join(lines)

    def _extract_and_merge(self, case_id: str, input_id: str, kind: InputKind, text: str,
                           answer_context: str) -> IngestResult:
        result = IngestResult(input_id=input_id, case_id=case_id)
        confirmations = []
        for i, chunk in enumerate(split_into_chunks(text, self.config.extractor.max_input_chars), start=1):
            result.chunks += 1
            summary = self.store.get_summary(case_id)
            extraction = self.extractor.extract(
                kind, chunk, summary.text if summary else NEW_CASE, answer_context,
                context={"case_id": case_id, "input_id": input_id, "chunk": i})
            if extraction is None:
                result.failed_chunks += 1
                continue
            merged = self.merge.merge(input_id, extraction.records, source_call_ids=extraction.call_ids)
            result.created += merged.created
            result.rejected += merged.rejected
            result.disputed += merged.disputed
            if self.pair_checker is not None:  # Q16: restatements and conflicts with earlier inputs
                checks = self.pair_checker.run(case_id, input_id, merged.created)
                applied = self.merge.apply_pair_checks(input_id, checks)
                result.pair_checks += checks
                result.disputed += applied["disputed"]
                result.contradictions += applied["contradicts"]
            confirmations += extraction.confirmations
        if confirmations:
            result.confirmations = self.merge.confirm(input_id, confirmations)
        return result

    # -- question rounds -----------------------------------------------------

    def pending_questions(self, case_id: str) -> list[Question]:
        return self.store.pending_questions(case_id)

    def new_round(self, case_id: str) -> RoundResult:
        """Propose turning points (they become needs_confirmation gaps), re-run the gap rules,
        then write the next round of questions."""
        self.check_embedder(case_id)  # the detector's proposals go through Merge
        result = RoundResult(case_id)
        result.turning_points = self.turning_points.run(case_id)
        result.gaps = self.supervisor.update_gaps(case_id)
        result.questions = self.question_writer.run(case_id)
        return result

    def follow_up_round(self, case_id: str) -> RoundResult:
        """P4: a round of questions from the novices' requests only. The gap rules run, then the question
        writer sees only the open novice_request gaps (the round's usual limits apply). No turning-point
        detector: the round asks what novices missed, nothing else."""
        result = RoundResult(case_id)
        result.gaps = self.supervisor.update_gaps(case_id)
        result.questions = self.question_writer.run(case_id, rules={GapRule.novice_request})
        return result
