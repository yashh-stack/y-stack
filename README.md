# ⚡ y-stack: Deterministic AI Systems & Hackathon Operating System
### Operator: Yash Sharma (@yashh-stack) · TraceOps AI Runtime Standard

`y-stack` is an autonomous engineering controller, zero-touch skill router, and hackathon shipping pipeline built for **Google Antigravity**, **Claude Code**, and modern agentic development environments.

```
[ROUTED | Skills: y-stack, architect | Workflows/MCP/Files: .agent/workflows/architect.md, arch.md | Mode: caveman]
```

---

## ⚡ Core Invariants

1. **Deterministic State Machine Primacy**: *"LLMs advise; the deterministic state machine decides."*
2. **Sub-15ms Hot-Path Latency Budget**: Strict `<15 ms` p95 CPU hot-path SLO (`7.11 ms` verified baseline; `<0.35 ms` Tier-1 loop interception).
3. **State Machine Integrity**: Seamless `SHADOW → ENFORCE` transitions with immediate circuit degradation.
4. **Decoupled Cold-Path Telemetry**: Asynchronous background workers emit OpenTelemetry spans to Tier-3 LLM judges (Gemini 1.5 Flash) and Langfuse.
5. **Caveman Default Output**: Maximum technical density, complete types, zero conversational filler.

---

## 🧭 Slash-Command Matrix

| Command | Category | Purpose | Core Standard / Artifact |
| :--- | :--- | :--- | :--- |
| **`/architect`** | Architecture | Spec-to-system blueprint | Mermaid flowcharts, Pydantic V2 models, `<15 ms` latency budgets |
| **`/build-ship`** | Implementation | Production delivery & verification | Async FastAPI, strict mypy/ruff, pytest eval gates, Cloud Run deploy |
| **`/buildathon-pack`** | Hackathon | Live demo & distribution | 3-min `SHADOW → ENFORCE` live demo, jury defense matrix, 4:5 visual spec |
| **`/caveman`** | Output Mode | High-density communication | Zero filler, sentence-1 deliverables, telemetry header |
| **`/rag`** | Retrieval | Hybrid RAG auditing | pgvector HNSW + BM25 + RRF + Cross-Encoder rerank |
| **`/eval`** | Benchmarks | Evaluation harnesses | Faithfulness, Recall@K, per-class F1, p95 latency gates |
| **`/deploy`** | DevOps | Multi-stage containers | Non-root Dockerfiles, GCP Cloud Run configs, CI/CD regression gates |
| **`/linkedin`** | Distribution | Engineering thought leadership | 08:30 IST flywheel, calm terminal voice, no buzzwords, $500–$5K audit CTA |
| **`/review`** | SRE Ops | Root-cause analysis | `🔴bug` > `🟡risk` > `🔵nit` severity hierarchy |
| **`/jd`** | Career Ops | Targeted capability mapping | Grounded to verified metrics (71.8s Redrob Ranker, 35-mo ops) |

---

## 📦 Directory Structure

```text
y-stack/
├── skills/
│   ├── y-stack/               # Executive router & default caveman controller
│   ├── architect/             # /architect blueprint generator
│   ├── build-ship/            # /build-ship scaffolding & eval gates
│   ├── buildathon-pack/       # /buildathon-pack 3-min demo & jury defense
│   └── hackathon-pipeline/    # 7-stage competition engineering pipeline
├── workflows/
│   ├── architect.md           # Slash pipeline workflow
│   ├── build-ship.md          # Implementation pipeline workflow
│   └── buildathon-pack.md     # Presentation & jury workflow
├── rules/
│   ├── GEMINI.md              # Global 31-line positive custom instructions
│   └── traceops-invariants.md # Deterministic runtime invariants
├── install.sh                 # Linux/macOS one-command installation
└── install.ps1                # Windows one-command installation
```

---

## 🚀 One-Command Installation

### Linux / macOS / Git Bash:
```bash
curl -fsSL https://raw.githubusercontent.com/yashh-stack/y-stack/main/install.sh | bash
```

### Windows (PowerShell):
```powershell
irm https://raw.githubusercontent.com/yashh-stack/y-stack/main/install.ps1 | iex
```

Or clone and link locally:
```bash
git clone https://github.com/yashh-stack/y-stack.git
cd y-stack
./install.sh
```

---

## 🛡️ License

MIT © [Yash Sharma](https://github.com/yashh-stack)
