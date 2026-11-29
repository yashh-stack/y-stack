---
name: architect
description: Spec-to-system architecture blueprint generator for distributed AI systems. Produces high-contrast Mermaid diagrams, Pydantic V2 schemas, hot-path latency budgets (<15 ms), and failure mode matrices.
---

# /architect: Spec-to-System Blueprint

Generate production-grade distributed architecture blueprints adhering to TraceOps AI invariants ("LLMs advise; deterministic state machines decide").

## Execution Checklist

### 1. High-Contrast Mermaid Architecture Diagram
Render a comprehensive data-path and state-transition diagram:
- Distinguish between **Hot-Path** (synchronous, in-memory, deterministic, `<15 ms` SLO) and **Cold-Path** (asynchronous, OTel, telemetry, background evaluators).
- State transitions: `INIT → SHADOW → ENFORCE → CIRCUIT_TRIPPED → FAILSAFE_FALLBACK`.
- Explicit component boundaries: Client $\rightarrow$ API Gateway $\rightarrow$ In-Memory State Machine $\rightarrow$ Tool Dispatcher $\rightarrow$ Async Event Bus.

```mermaid
flowchart TD
    subgraph HotPath["Hot-Path (p95 < 15ms CPU SLO)"]
        A["Incoming Agent Request"] --> B["Deterministic Input Validator (Pydantic V2)"]
        B --> C{"State Machine Mode"}
        C -- "SHADOW" --> D["Pass-Through & Async Telemetry Tap"]
        C -- "ENFORCE" --> E{"Circuit-Breaker Check (<0.35ms)"}
        E -- "Within Envelope" --> F["Execute Model / Tool"]
        E -- "Invariant Violated" --> G["Trip Breaker & Return Fallback"]
    end
    subgraph ColdPath["Cold-Path (Async Telemetry & Evals)"]
        D -.-> H["OTel Trace Buffer"]
        G -.-> H
        H --> I["Async Background Worker"]
        I --> J["Tier 3 LLM Judge / Langfuse / BigQuery"]
    end
```

### 2. Strict Pydantic V2 / JSON Schemas
Output typed schemas with zero loose `dict` or `Any` types:
```python
from enum import Enum
from typing import Annotated, Literal
from pydantic import BaseModel, Field, ConfigDict

class CircuitState(str, Enum):
    SHADOW = "SHADOW"
    ENFORCE = "ENFORCE"
    TRIPPED = "TRIPPED"

class AgentInvocationRequest(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)
    
    session_id: str = Field(..., min_length=8, max_length=64)
    agent_id: str = Field(..., min_length=3, max_length=64)
    intent: str = Field(..., max_length=128)
    parameters: dict[str, str | int | float | bool] = Field(default_factory=dict)
    state_mode: CircuitState = Field(default=CircuitState.SHADOW)

class AgentInvocationResult(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)
    
    session_id: str
    status: Literal["SUCCESS", "INTERCEPTED", "FALLBACK_TRIGGERED"]
    execution_time_ms: float = Field(..., ge=0.0)
    output_payload: dict[str, str | int | float | bool]
```

### 3. Latency Budget Breakdown (Hot-Path Target <15 ms)
Itemize maximum allowable latency per component:
| Stage | Component | Target Latency | P95 Ceiling | Fallback / Timeout |
| :--- | :--- | :--- | :--- | :--- |
| **Ingress** | FastAPI Middleware + Pydantic V2 | `0.45 ms` | `1.20 ms` | 422 Unprocessable Entity |
| **Interception** | TraceOps In-Memory Circuit Evaluator | `0.18 ms` | `0.35 ms` | Trip state to `SHADOW` |
| **State Store** | In-Memory / Redis Pipeline | `1.20 ms` | `2.50 ms` | In-process cache fallback |
| **Model / Action** | Deterministic Tool Dispatch | `2.80 ms` | `6.50 ms` | Hard timeout at `10.0 ms` |
| **Egress** | Response Serialization | `0.30 ms` | `0.80 ms` | Default fallback payload |
| **TOTAL** | **Full Hot-Path Budget** | **`4.93 ms`** | **`<11.35 ms`** | **Guaranteed `<15 ms` SLO** |

### 4. Failure Mode & Mitigation Matrix
| Failure Mode | Trigger Condition | Detection Mechanism | Deterministic Mitigation |
| :--- | :--- | :--- | :--- |
| **Infinite Agent Loop** | Iteration count $> 5$ or cyclic tool args | Counter in state buffer | Terminate loop in `<0.35 ms`, emit synthetic exit |
| **Schema Drift** | Tool output fails Pydantic schema | Schema validator | Route to fallback schema, tag OTel span |
| **SLO Violation** | Execution exceeds `12.0 ms` | Wall-clock timer interrupt | Cancel downstream task, return cached state |
| **Model Hallucination** | Output probability / entropy spikes | Deterministic regex / token check | Enforce fallback response template |
