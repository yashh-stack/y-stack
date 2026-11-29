# /jd [JD]
1. Parse: must-haves, exact ATS strings, seniority signals, domain.
2. Lead project by domain:
   - Retrieval/RAG/search → Trace RAG (pgvector + BM25 + Cross-Encoder Rerank)
   - Ranking/latency/offline compute → Redrob Ranker (71.8s vs 300s SLA, 1.85 GB RSS, 100k JSONL)
   - NLP/classification → intent engine (7-class, 93%+ macro F1, <15 ms p95)
   - GenAI/agents/cloud → TraceOps AI (<15 ms hot-path SLO, <0.35 ms Tier 1 loop vs 152 ms SLM baseline, Cloud Run)
   - MLOps → CI/CD regression gates + Docker multi-stage + mypy/ruff/pytest
   - Evals/LLM quality → Handshake AI Evaluation Fellow
3. Output, in order:
   a) Cover letter: 3 paragraphs, <300 words, first line = hook specific to the company.
   b) 5 resume bullets: action verb + metric + impact.
   c) Keyword gaps: JD terms with no backing project. Never fake them.
Banned: passionate, team player, detail-oriented, "writing to express my interest".
Ops background framed as asset: ~3 years (35 months: Urban Company, Concentrix, TaskUs). Never write "4 years". Never claim missing experience. Metrics from memory only, else [verify].
