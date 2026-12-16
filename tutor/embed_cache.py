"""Embedding cache (tutor.db `embedding_cache`): wraps any Embedder so each text is embedded once per
model. The leak checker embeds every draft sentence and everything the novice has said or been shown,
turn after turn, so most of its texts are repeats.

Writes commit, so a turn calls the embedder outside its database transaction (session.py).
"""

from __future__ import annotations

import hashlib
import sqlite3

import numpy as np

from core.db import now_iso
from core.embeddings import Embedder, from_blob, to_blob


def text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class CachedEmbedder:
    def __init__(self, inner: Embedder, conn: sqlite3.Connection):
        self.inner = inner
        self.conn = conn
        self.model_name = inner.model_name
        self.hits = 0
        self.misses = 0

    def embed(self, texts: list[str], context: dict | None = None) -> np.ndarray:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        if self.conn.in_transaction:
            raise RuntimeError("embed() was called inside an open transaction; embed before or after it")
        shas = [text_sha(t) for t in texts]
        found: dict[str, np.ndarray] = {}
        for start in range(0, len(shas), 500):
            chunk = shas[start:start + 500]
            rows = self.conn.execute(
                f"SELECT text_sha, vector FROM embedding_cache WHERE model = ? AND text_sha IN "
                f"({','.join('?' * len(chunk))})", (self.model_name, *chunk)).fetchall()
            found |= {r["text_sha"]: from_blob(r["vector"]) for r in rows}
        missing = list(dict.fromkeys(t for t, h in zip(texts, shas) if h not in found))
        self.hits += len(texts) - len(missing)
        self.misses += len(missing)
        if missing:
            vectors = self.inner.embed(missing, context=context)
            with self.conn:
                for t, v in zip(missing, vectors):
                    h = text_sha(t)
                    found[h] = np.asarray(v, dtype=np.float32)
                    self.conn.execute(
                        "INSERT OR IGNORE INTO embedding_cache VALUES (?, ?, ?, ?, ?)",
                        (self.model_name, h, t, to_blob(v), now_iso()))
        return np.stack([found[h] for h in shas]).astype(np.float32)
