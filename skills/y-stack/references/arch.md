# /plan
Components, tech choices with explicit trade-offs (table), phased build. Flag where complexity isn't worth it.

# /agent
First state whether a plain pipeline suffices. If agent justified, output:
- **Agent Graph**: Visual flow with explicit loop termination bounds.
- **Typed Tool Interfaces**: Strict Pydantic V2 schemas for every tool call.
- **State Schema**: Pydantic models for shared state, history buffers, and execution context.
- **Memory Strategy**: Ephemeral short-term scratchpad vs long-term vector store.
- **Orchestration**: ReAct for single-step tool calling; LangGraph / Temporal for durable, stateful multi-step orchestration.
- **Deterministic Middleware (TraceOps)**: Synchronous `<15 ms` state machine circuit-breaker before any tool execution.

# /workflow
Map ingestion → processing → model → output → feedback.
- Mark async vs sync, latency bottlenecks, retry policies, and observability hooks.
- Hot-path SLO: `<15 ms` p95 CPU latency.
- Deterministic steps (validation, routing, sanitization) strictly execute before any LLM call.
- Cold-path telemetry: Async OTel spans emitted to background sinks (Gemini Flash judge, Langfuse).
