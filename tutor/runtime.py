"""Wires the tutor's components together from config (used by the CLI from T4, the live tests and the
simulations). Tests pass a fake backend and an offline embedder."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from capture.retrieval import CaptureReader
from core.calllog import CallLogger
from core.config import load_env, resolve_path
from core.embeddings import Embedder, OpenAIEmbedder
from core.llm import Backend, LLMClient, OpenAIBackend
from core.model_config import ModelsConfig, load_models_config
from tutor.config import TutorConfig, load_tutor_config
from tutor.embed_cache import CachedEmbedder
from tutor.lesson import Lesson
from tutor.schema import Mode, Support
from tutor.session import TurnResult, TutorSession
from tutor.store import TutorStore


@dataclass
class TutorApp:
    config: TutorConfig
    models: ModelsConfig
    store: TutorStore
    reader: CaptureReader
    call_log: CallLogger
    llm: LLMClient
    embedder: Embedder

    def start(self, lesson: Lesson, learner_id: str, mode: Mode = Mode.coach, support: Support | None = None,
              start_stage: int = 0, end_stage: int | None = None,
              cross_case: bool = False) -> tuple[TutorSession, TurnResult]:
        return TutorSession.start(self.store, lesson, self.reader, self.config, learner_id, mode,
                                  embedder=self.embedder, support=support, llm=self.llm, start_stage=start_stage,
                                  end_stage=end_stage, cross_case=cross_case)


def build_tutor(
    tutor_db: str | Path | None = None,
    capture_db: str | Path | None = None,
    backend: Backend | None = None,
    embedder: Embedder | None = None,
    config: TutorConfig | None = None,
    models: ModelsConfig | None = None,
) -> TutorApp:
    """Embeddings go through tutor.db's embedding cache; LLM and embedding calls log to its llm_calls."""
    load_env()
    config = config or load_tutor_config()
    models = models or load_models_config()
    path = tutor_db if tutor_db == ":memory:" else resolve_path(tutor_db or config.tutor_db)
    store = TutorStore.open(path)
    reader = CaptureReader(resolve_path(capture_db or config.capture_db))
    call_log = CallLogger(store.conn)
    llm = LLMClient(models, call_log, backend or OpenAIBackend(models.request), retries=config.validation_retries)
    inner = embedder or OpenAIEmbedder(models, call_log, agent="tutor.embeddings")
    return TutorApp(config, models, store, reader, call_log, llm, CachedEmbedder(inner, store.conn))
