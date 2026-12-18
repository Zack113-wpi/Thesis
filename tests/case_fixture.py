"""The C6 harness case as a capture database (test fixture, C7).

The C6 harness case (run 3) is committed as `data/cases/pump_low_flow/captured_run3.json`.
Replaying it through the LLM agents again would give a different case, so tests restore the
stored rows instead with `capture.restore` (Q63 a: `capture restore-export`), re-embedded with
the embedder given.
"""

from __future__ import annotations

from pathlib import Path

from capture.restore import restore_export
from capture.store import CaptureStore
from core.embeddings import Embedder, HashingEmbedder

PUMP_RUN3 = Path(__file__).resolve().parent.parent / "data" / "cases" / "pump_low_flow" / "captured_run3.json"


def load_export(store: CaptureStore, data: dict | Path, embedder: Embedder) -> None:
    """Restore a `capture export` into an empty store (see capture/restore.py)."""
    restore_export(store, data, embedder)


def c6_database(path: Path) -> Path:
    """A capture.db at `path` holding the C6 case (pump-p101) restored from its export."""
    store = CaptureStore.open(path)
    load_export(store, PUMP_RUN3, HashingEmbedder())
    store.conn.close()
    return path
