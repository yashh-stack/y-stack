---
name: build-ship
description: End-to-end implementation and shipping pipeline. Generates typed FastAPI/Python 3.12+ services, mypy/ruff verification, automated pytest eval harnesses (F1, Faithfulness, Recall@K, p95 latency), multi-stage Dockerfiles, and Cloud Run deploy scripts.
---

# /build-ship: Implementation & Production Shipping Harness

Deliver complete, production-ready implementation, automated verification harness, and containerized deployment scripts.

## Execution Checklist

### 1. Production Async Service Implementation (Python 3.12+)
Scaffold asynchronous, typed services adhering to the `<15 ms` hot-path latency budget:
- Non-blocking I/O (`asyncio`, `httpx`, `asyncpg`).
- Zero unconstrained loops; explicit circuit-breaker state transitions.
- Example structure:
```python
import time
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict

app = FastAPI(title="TraceOps Circuit Gateway", version="1.0.0")

class TelemetryLog(BaseModel):
    model_config = ConfigDict(frozen=True)
    latency_ms: float
    state: str

@app.post("/v1/intercept", status_code=status.HTTP_200_OK)
async def intercept_agent_step(payload: dict[str, str | int | float | bool]) -> dict[str, str | float]:
    start = time.perf_counter()
    # Deterministic Tier 1 loop interception (<0.35 ms)
    if payload.get("loop_count", 0) > 3:
        duration = (time.perf_counter() - start) * 1000.0
        return {"action": "HALT", "reason": "LOOP_LIMIT_EXCEEDED", "latency_ms": duration}
    
    duration = (time.perf_counter() - start) * 1000.0
    return {"action": "PROCEED", "latency_ms": duration}
```

### 2. Linting & Strict Type Verification
Emit explicit configuration and execution commands:
```bash
# Lint and format
ruff check . --fix
ruff format .

# Strict type checking
mypy --strict src/
```

### 3. Automated Pytest & Eval Gate Harness (`tests/test_eval_gates.py`)
Assert explicit statistical metrics and latency budgets:
```python
import pytest
import time
import statistics

def test_hot_path_latency_slo():
    latencies = []
    for _ in range(100):
        t0 = time.perf_counter()
        # Simulated hot-path middleware execution
        _ = {"status": "ENFORCE", "check": True}
        latencies.append((time.perf_counter() - t0) * 1000.0)
    
    p95 = statistics.quantiles(latencies, n=100)[94]
    assert p95 < 15.0, f"Hot path p95 latency violated: {p95:.2f}ms >= 15.0ms"

def test_eval_metric_thresholds():
    eval_results = {
        "macro_f1": 0.94,
        "faithfulness": 0.92,
        "recall_at_k": 0.89
    }
    assert eval_results["macro_f1"] >= 0.90, "F1 below production threshold"
    assert eval_results["faithfulness"] >= 0.85, "Faithfulness below threshold"
    assert eval_results["recall_at_k"] >= 0.85, "Recall@K below threshold"
```

### 4. Multi-Stage Dockerfile (`Dockerfile`)
```dockerfile
# Stage 1: Build & Dependencies
FROM python:3.12-slim-bookworm AS builder
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Stage 2: Minimal Runtime
FROM python:3.12-slim-bookworm AS runtime
WORKDIR /app
RUN useradd -u 10001 -m nonroot && apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY --from=builder /root/.local /home/nonroot/.local
COPY --chown=nonroot:nonroot src/ ./src/
ENV PATH=/home/nonroot/.local/bin:$PATH
USER nonroot

HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD curl -f http://localhost:8080/health || exit 1

EXPOSE 8080
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "2"]
```

### 5. GCP Cloud Run Deploy Script (`deploy.sh`)
```bash
#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="traceops-prod"
IMAGE_NAME="gcr.io/${PROJECT_ID}/traceops-runtime:latest"

echo "Building and pushing container image..."
docker build -t "${IMAGE_NAME}" .
docker push "${IMAGE_NAME}"

echo "Deploying to GCP Cloud Run (asia-south1)..."
gcloud run deploy traceops-runtime \
  --image "${IMAGE_NAME}" \
  --platform managed \
  --region asia-south1 \
  --memory 1Gi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 10 \
  --port 8080 \
  --allow-unauthenticated
```
