"""Wires the capture components together from config (used by the CLI and harness)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from capture.config import CaptureConfig, load_capture_config
from capture.extractor import Extractor
from capture.merge import Merge
from capture.pair_checker import PairChecker
from capture.pipeline import CapturePipeline
from capture.proposals import ProposalMerge
from capture.specialists import CaseLinker, QuestionWriter, TurningPointDetector
from capture.store import CaptureStore
from capture.summarizer import Summarizer
from capture.supervisor import Supervisor
from core.calllog import CallLogger
from core.config import load_env, resolve_path
from core.embeddings import Embedder, OpenAIEmbedder
from core.llm import Backend, LLMClient, OpenAIBackend
from core.model_config import ModelsConfig, load_models_config


@dataclass
class CaptureApp:
    config: CaptureConfig
    models: ModelsConfig
    store: CaptureStore
    call_log: CallLogger
    llm: LLMClient
    embedder: Embedder
    summarizer: Summarizer
    merge: Merge
    pipeline: CapturePipeline
    supervisor: Supervisor
    proposal_merge: ProposalMerge
    turning_points: TurningPointDetector
    question_writer: QuestionWriter
    linker: CaseLinker


def build_capture(
    db_path: str | Path | None = None,
    backend: Backend | None = None,
    embedder: Embedder | None = None,
    config: CaptureConfig | None = None,
    models: ModelsConfig | None = None,
) -> CaptureApp:
    """Build the capture agent. Tests pass a fake backend and embedder; the CLI uses the real ones."""
    load_env()
    config = config or load_capture_config()
    models = models or load_models_config()
    path = db_path if db_path == ":memory:" else resolve_path(db_path or config.db_path)
    store = CaptureStore.open(path)
    call_log = CallLogger(store.conn)
    llm = LLMClient(models, call_log, backend or OpenAIBackend(models.request), retries=config.llm.validation_retries)
    embedder = embedder or OpenAIEmbedder(models, call_log)
    summarizer = Summarizer(llm, store, config.summarizer.max_words)
    merge = Merge(store, embedder, config.merge, on_merged=summarizer.update)
    supervisor = Supervisor(store, config, embedder)
    proposal_merge = ProposalMerge(store, supervisor, config.questions)
    turning_points = TurningPointDetector(llm, store, supervisor, merge)
    question_writer = QuestionWriter(llm, supervisor, proposal_merge, config)
    pair_checker = PairChecker(llm, store, config.pair_check)
    pipeline = CapturePipeline(store, merge, Extractor(llm), config, supervisor, turning_points, question_writer,
                               pair_checker)
    return CaptureApp(
        config, models, store, call_log, llm, embedder, summarizer, merge, pipeline, supervisor, proposal_merge,
        turning_points=turning_points, question_writer=question_writer,
        linker=CaseLinker(llm, store, supervisor, proposal_merge),
    )
