"""Split card text into chunks that always keep their card id (evidence id = card_id#cN)."""
from __future__ import annotations


def chunk_text(card_id: str, text: str, max_words: int = 120, overlap: int = 20) -> list[tuple[str, int, str]]:
    words = text.split()
    if not words:
        return []
    step = max(1, max_words - overlap)
    chunks = []
    for idx, start in enumerate(range(0, len(words), step)):
        piece = " ".join(words[start:start + max_words])
        chunks.append((f"{card_id}#c{idx}", idx, piece))
        if start + max_words >= len(words):
            break
    return chunks
