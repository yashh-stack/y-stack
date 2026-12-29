# TraceOps AI Architectural Invariants (2026-12-29 Verified Baseline)

1. **State Machine Primacy**: *"LLMs advise; the deterministic state machine decides."*
2. **Synchronous CPU Hot-Path (`<15 ms` SLO)**:
   - Tier 1 (`DeterministicGuard`): `0.0267 ms` exact state-hash loop interception, USD/token caps, Pydantic v2, PII redaction.
   - Tier 2 (`SemanticDriftScorer`, cached `pgvector`): `2.77 ms` p50 / `4.73 ms` p95 (`32.14x` faster than `152 ms` GPU SLM).
3. **Async Cold-Path (`0 ms` Hot-Path Overhead)**: Non-blocking OTLP span export -> Cloud Trace + Gemini Flash/Pro evals.
4. **State Transitions**: Explicit `SHADOW → ENFORCE` (`403` fail-closed on write/exec; fail-open on read).
5. **Scope Boundary**: `y-stack` is a design-time controller; TraceOps AI enforces `<15 ms` runtime guardrails.
