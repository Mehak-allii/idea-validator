import numpy as np
from ingestion.chunk import chunk_text
from ingestion.embed import DIM, HashEmbedder


def test_short_text_is_one_chunk_with_card_id():
    assert chunk_text("card_1", "Export is slow") == [("card_1#c0", 0, "Export is slow")]


def test_long_text_chunks_overlap_and_keep_card_id():
    text = " ".join(f"w{i}" for i in range(250))
    chunks = chunk_text("card_9", text, max_words=100, overlap=20)
    assert [c[0] for c in chunks] == ["card_9#c0", "card_9#c1", "card_9#c2"]
    assert chunks[0][2].split()[-20:] == chunks[1][2].split()[:20]
    assert chunks[-1][2].split()[-1] == "w249"


def test_empty_text_gives_no_chunks():
    assert chunk_text("card_x", "   ") == []


def test_hash_embedder_is_deterministic_normalised_and_semantic_enough():
    e = HashEmbedder()
    a, b = e.embed_passages(["invoice tracking for freelancers", "invoice tracking for freelancers"])
    assert a.shape == (DIM,) and np.allclose(a, b) and abs(np.linalg.norm(a) - 1) < 1e-5
    q = e.embed_query("freelancer invoices")
    unrelated = e.embed_query("telescope for astronomy")
    assert float(q @ a) > float(unrelated @ a)
