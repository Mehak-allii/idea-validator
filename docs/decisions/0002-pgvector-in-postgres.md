Title:     Use pgvector inside Postgres as the vector store
Status:    Accepted (revisit if retrieval quality is poor)
Context:   We need hybrid search (vector + keyword) over 1,500+ cards and must run everything on a laptop cluster.
Options:   (1) separate Qdrant StatefulSet, (2) pgvector + Postgres full-text in one database, (3) FAISS files
Decision:  (2) pgvector + Postgres full-text search, reranked with a small cross-encoder.
Why:       One less stateful service to run; SQL filters for date/source/niche; hybrid in one query. (Add recall@5 numbers in Phase 2.)
Cost:      Postgres carries both loads; vector search at our scale (<10k chunks) is fast enough.
AI use:    Options suggested by AI; decision and measurements are ours.
