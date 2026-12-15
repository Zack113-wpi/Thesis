"""Shared setup for the tutor tests: the T1 fixture case in a fresh capture.db, the mock lesson,
builders for scripted classifier outputs, and a stub embedder for the request handler."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from capture.config import load_capture_config
from capture.fixtures import load_case_file
from capture.merge import Merge
from capture.store import CaptureStore
from core.config import REPO_ROOT
from core.embeddings import HashingEmbedder
from tutor.lesson import Lesson
from tutor.schema import ClassifierOutput

CASE_FILE = REPO_ROOT / "data/cases/pump_low_flow/reference_case.yaml"
LESSON_FILE = REPO_ROOT / "data/lessons/pump_low_flow_mock.json"


def build_capture_db(path: Path) -> Path:
    """Load the reference case through Merge into a fresh capture.db (IDs R1-R35)."""
    store = CaptureStore.open(path)
    load_case_file(store, Merge(store, HashingEmbedder(), load_capture_config().merge), CASE_FILE)
    store.conn.close()
    return path


def ch(change_type: str, content: str, target: str = "none", cited: tuple[str, ...] = (), query: str = "none",
       stance: str = "n/a", confidence: str = "unstated") -> dict:
    """One classifier change."""
    return {"change_type": change_type, "content": content, "confidence": confidence, "target_record_id": target,
            "released_item_ids": list(cited), "check_query": query, "stance": stance}


def out(move: str, *changes: dict, accounts: str = "not_applicable", match: str = "not_applicable",
        survival: str = "not_applicable", reflection: str = "not_applicable") -> ClassifierOutput:
    """A scripted classifier output."""
    return ClassifierOutput.model_validate({
        "move_type": move, "changes": list(changes),
        "tp_comparison": {"accounts_for_trigger": accounts, "frame_match": match, "survival_response": survival},
        "reflection_quality": reflection})


def request(query: str, target: str = "none") -> dict:
    return ch("check_request", f"Can I see the {query}?", target=target, query=query)


def commit(content: str = "That is my view.", target: str = "none") -> dict:
    return ch("commitment", content, target=target)


class StubEmbedder:
    """Each check's name and aliases embed to that check's own axis; a scripted query embeds to the
    similarities it is given (the rest goes to an "other" axis). Anything else embeds to "other"."""

    def __init__(self, lesson: Lesson, queries: dict[str, dict[str, float]]):
        self.model_name = "stub"
        self.ids = [c.check_id for s in lesson.stages for c in s.requestable_checks]
        self.dim = len(self.ids) + 1
        self.owner = {t: c.check_id for s in lesson.stages for c in s.requestable_checks
                      for t in (c.name, *c.aliases)}
        self.queries = queries
        self.calls = 0

    def embed(self, texts: list[str], context: dict | None = None) -> np.ndarray:
        self.calls += 1
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            if t in self.queries:
                for cid, w in self.queries[t].items():
                    out[i, self.ids.index(cid)] = w
                rest = 1.0 - float(np.sum(out[i] ** 2))
                out[i, -1] = np.sqrt(max(rest, 0.0))
            elif t in self.owner:
                out[i, self.ids.index(self.owner[t])] = 1.0
            else:
                out[i, -1] = 1.0
        return out
