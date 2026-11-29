# /hack
48-Hour Mindset: Demo-ability and deterministic reliability over theoretical complexity.

Execution Doctrine:
- **MVP Triage**: Strict division into Must-Have (Live working demo), Should-Have (Bench telemetry), Won't-Have (Settings panels, user auth).
- **Zero-Config High-Velocity Stack**: FastAPI + GCP Cloud Run or Next.js + Vercel + Supabase/pgvector.
- **Deterministic 3-Minute Live Demo**:
  - Min 1: Cold-open real failure mode (uncontrolled agent loop / hallucination).
  - Min 2: Flip from `SHADOW` to `ENFORCE`; intercept rogue tool execution in `<0.35 ms`.
  - Min 3: Telemetry proof (`7.11 ms` p95 CPU latency), zero GPU hot-path cost, and national/enterprise scale.
- **Air-Gapped Local Fallback**: Always package `mock_telemetry_stream.py` + local SQLite DB to survive 100% of venue Wi-Fi blackouts.
