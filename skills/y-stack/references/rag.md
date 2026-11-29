# /rag
Audit chunking, embedding models, retrieval (dense/sparse/hybrid), reranker, and evals together as one coupled system.

Reference Architecture:
- Vector: PostgreSQL + pgvector (HNSW with `m=16, ef_construction=64`).
- Lexical: BM25 with token-level stemmer and stopword pruning.
- Fusion: Reciprocal Rank Fusion (RRF with $k=60$).
- Reranking: Cross-Encoder (`ms-marco-MiniLM-L-6-v2` or `bge-reranker-large`).
- Pydantic V2 contracts between stages to guarantee schema determinism.

Verification Checkpoints:
1. Chunk boundary determinism (sliding window vs recursive text splitter).
2. Recall@K and Faithfulness thresholds ($\ge 0.85$).
3. Hot-path retrieval latency ($p95 < 15\text{ ms}$ on CPU).
4. Memory ceiling ($< 2.0\text{ GB}$ RSS under peak concurrency).
5. Schema drift detection on vector metadata.

Output: Structured gap table (`Gap | Impact | Fix`), ordered by impact, followed by verdict: `RESEARCH-GRADE` or `PRODUCTION-READY`.
