# TraceOps AI Architectural Invariants

1. **State Machine Primacy**: "LLMs advise; the deterministic state machine decides."
2. **Synchronous Hot-Path**: Maintain `<15 ms` p95 CPU latency across synchronous middleware.
3. **State Transitions**: Enforce explicit `SHADOW → ENFORCE` transitions with circuit-breaker trip states.
4. **Decoupled Telemetry**: Offload OpenTelemetry spans, audit logs, and tier-3 evaluators to asynchronous background workers.
5. **Strict Typing**: Use Pydantic V2 or TypeScript strict models for all ingress/egress payloads with zero dynamic unvalidated dictionary lookups.
