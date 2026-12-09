"""Embeddings: storage format, cosine search, and an offline embedder.

The real (API) embedder is added in C2. Everything that needs embeddings takes
an `Embedder`, so tests and dry runs can use `HashingEmbedder` at zero cost.
"""

from __future__ import annotations

import hashlib
import re
from typing import Protocol

import numpy as np


class Embedder(Protocol):
    model_name: str

    def embed(self, texts: list[str]) -> np.ndarray:
        """Return a (len(texts), dim) float32 array of embeddings."""
        ...


class HashingEmbedder:
    """Deterministic bag-of-words embedder for tests and offline runs.

    Words are hashed into a fixed number of signed buckets and the vector is
    L2-normalised. Texts sharing most words get high cosine similarity; it has
    no notion of meaning, so it only stands in for a real model in tests.
    """

    def __init__(self, dim: int = 256):
        self.dim = dim
        self.model_name = f"hashing-{dim}"

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, text in enumerate(texts):
            for token in re.findall(r"[a-z0-9]+", text.lower()):
                h = int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "little")
                out[i, h % self.dim] += -1.0 if (h >> 63) & 1 else 1.0
        return normalize(out)


def normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0
    return (matrix / norms).astype(np.float32)


def cosine(query: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """Cosine similarity of one vector against each row of `matrix`."""
    if matrix.size == 0:
        return np.zeros(0, dtype=np.float32)
    return normalize(matrix) @ normalize(query.reshape(1, -1))[0]


def top_k(query: np.ndarray, matrix: np.ndarray, k: int) -> list[tuple[int, float]]:
    """Indices and scores of the k rows most similar to `query`, best first."""
    scores = cosine(query, matrix)
    order = np.argsort(-scores)[:k]
    return [(int(i), float(scores[i])) for i in order]


def to_blob(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def from_blob(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)
