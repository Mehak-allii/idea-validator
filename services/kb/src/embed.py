# Same embedder as jobs/ingestion/ingestion/embed.py: queries and passages must use one model.
"""Embedders. Production: fastembed (BAAI/bge-small-en-v1.5, 384 dims, ONNX on CPU).
Tests/offline: a deterministic hashing embedder with the same dimension."""
from __future__ import annotations

import hashlib
import os
import re
from typing import Protocol

import numpy as np

DIM = 384
TOKEN_RE = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    name: str

    def embed_passages(self, texts: list[str]) -> list[np.ndarray]: ...

    def embed_query(self, text: str) -> np.ndarray: ...


class HashEmbedder:
    """Feature hashing of words and word pairs. No model download; used in unit tests."""
    name = "hash-384@v1"

    def _one(self, text: str) -> np.ndarray:
        words = TOKEN_RE.findall(text.lower())
        words = [w[:-1] if w.endswith("s") and len(w) > 3 else w for w in words]
        feats = words + [f"{a}_{b}" for a, b in zip(words, words[1:])]
        v = np.zeros(DIM, dtype=np.float32)
        for f in feats:
            h = int(hashlib.sha1(f.encode()).hexdigest(), 16)
            v[h % DIM] += 1.0 if (h >> 9) & 1 else -1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed_passages(self, texts: list[str]) -> list[np.ndarray]:
        return [self._one(t) for t in texts]

    def embed_query(self, text: str) -> np.ndarray:
        return self._one(text)


class FastEmbedder:
    def __init__(self) -> None:
        from fastembed import TextEmbedding
        self.model_name = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
        self.name = f"{self.model_name}@fastembed"
        self._m = TextEmbedding(self.model_name, cache_dir=os.getenv("FASTEMBED_CACHE_PATH"))

    def embed_passages(self, texts: list[str]) -> list[np.ndarray]:
        return [np.asarray(v, dtype=np.float32) for v in self._m.passage_embed(texts, batch_size=64)]

    def embed_query(self, text: str) -> np.ndarray:
        return np.asarray(next(iter(self._m.query_embed(text))), dtype=np.float32)


def get_embedder() -> Embedder:
    return HashEmbedder() if os.getenv("EMBEDDER", "fastembed") == "hash" else FastEmbedder()
