"""Cross-encoder reranker (fastembed Xenova/ms-marco-MiniLM-L-6-v2). RERANKER=none disables it."""
from __future__ import annotations

import os
from typing import Optional, Protocol


class Reranker(Protocol):
    name: str

    def scores(self, query: str, texts: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    def __init__(self) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        self.model_name = os.getenv("RERANK_MODEL", "Xenova/ms-marco-MiniLM-L-6-v2")
        self.name = f"{self.model_name}@fastembed"
        self._m = TextCrossEncoder(self.model_name, cache_dir=os.getenv("FASTEMBED_CACHE_PATH"))

    def scores(self, query: str, texts: list[str]) -> list[float]:
        return [float(s) for s in self._m.rerank(query, texts)]


def get_reranker() -> Optional[Reranker]:
    return None if os.getenv("RERANKER", "fastembed") == "none" else CrossEncoderReranker()
