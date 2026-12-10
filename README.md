# ⚡ y-stack (WiseStack): Unified Single-Entry AI Systems & Execution OS
### Operator: Yash Sharma (@yashh-stack) · CS-ops-to-AI-engineer · TraceOps AI Runtime Standard

`y-stack` is a single-entry autonomous engineering controller, 4-tier skill router, security gate, and hackathon shipping pipeline built for **Google Antigravity**, **Claude Code**, and agentic development environments.

```text
[ROUTED | Skills: y-stack, architect, vercel-react-best-practices | Intel/Resources: .agent/workflows/architect.md, arch.md | Mode: caveman]
```

---

## 🧭 Unified Single-Entry Router (4-Tier Discovery)

Invoking `/y-stack` (or `WiseStack`) automatically inspects and combines four tiers without manual skill or path selection:

```text
User Prompt
   │
   ▼
[1. Tier A: Local User & Workspace Skills]
   ├─ ~/.gemini/config/skills/*/SKILL.md
   ├─ ~/.agents/skills/*/SKILL.md  (incl. vercel-react-best-practices, web-design-guidelines, frontend-design)
   └─ .agent/skills/*/SKILL.md
   │
   ▼
[2. Tier B: Prebuilt Antigravity Skills, Native Tools & MCPs]
   ├─ search_marketplace, search_web, browser & research subagents
   └─ supabase_mcp, vercel-plugin_vercel, railway_mcp, notion_notion, gmail, gdrive, gslides
   │
   ▼  (on domain gap)
[3. Tier C: External SKILL.md Registries + Zero-Bloat OSS Index]
   ├─ skills.sh, agentskills.io, GitHub (vercel-labs/agent-skills, anthropics/skills)
   └─ ~/.gemini/intelligence/oss_index.jsonl (14-day TTL, <=100 entries, <150 KB)
   │
   ▼
[4. Tier D: Startup & Brand Execution Tracks]
   ├─ TraceOps AI: <15 ms p95 hot-path, SHADOW -> ENFORCE, async cold-path telemetry
   ├─ AeroBaori OS / Baori Labs: -16.0°C modeled Tmrt, ESP32 + SHT31 Stull wet-bulb gating
   └─ LinkedIn & B2B AI/ML/Eval: 08:30 IST flywheel, calm terminal voice, $500-$5K audit CTA
```

---

## 🛡️ Security & HITL Enforcement Gate

Every external `SKILL.md`, script, hook, or remote resource must pass a zero-trust scan **before** use or installation:

1. **Shell Injection / RCE Scan**: Rejects `curl | sh`, `wget | bash`, `irm ... | iex`, unquoted shell expansion, and `eval`/`exec` on untrusted inputs.
2. **Credential & PII Scan**: Rejects scripts touching `.env`, SSH keys, browser cookies, or exfiltrating tokens.
3. **License Hygiene**: Flags restrictive licenses (`AGPL`, `GPL`, non-commercial) on proprietary B2B/startup tracks.
4. **HITL Approval Halt (`APPROVE: <ids>`)**: Halts and surfaces candidate IDs, source URLs, scan verdict, and license before installing new external skills/plugins or mutating external state.

---

## ⚡ Core Invariants (Failure-Cases-First)

1. **Deterministic State Machine Primacy**: *"LLMs advise; the deterministic state machine decides."*
2. **Sub-15ms Hot-Path Latency Budget**: Strict `<15 ms` p95 CPU hot-path SLO (`7.11 ms` verified baseline; `<0.35 ms` Tier-1 loop interception).
3. **State Machine Integrity**: Explicit `SHADOW → ENFORCE` transitions with circuit-breaker trip states.
4. **Decoupled Cold-Path Telemetry**: OpenTelemetry spans, async DB writes, and LLM-as-a-judge evals run off the hot path.
5. **Caveman Default Output**: Sentence-1 technical delivery, strict Pydantic V2 / Zod types, `[VERIFY]` on unmeasured metrics, zero filler.

---

## 🗂️ Execution Tracks & Slash-Command Matrix

| Command / Track | Category | Purpose | Core Standard / Artifact |
| :--- | :--- | :--- | :--- |
| **`/y-stack`** | Master Router | Single-entry 4-tier routing + security gate | Unified telemetry header, zero-prompting execution |
| **`/architect`** | Architecture | Spec-to-system blueprint | Mermaid flowcharts, Pydantic V2 models, `<15 ms` budgets |
| **`/build-ship`** | Implementation | Production delivery & verification | Async FastAPI, strict `mypy`/`ruff`, `pytest` eval gates |
| **`/buildathon-pack`** | Hackathon | Live demo & distribution | 3-min `SHADOW → ENFORCE` demo, jury defense, 4:5 visual spec |
| **`/rag`** | Retrieval | Hybrid RAG auditing | pgvector HNSW + BM25 + RRF + Cross-Encoder rerank |
| **`/eval` / `/ml`** | Benchmarks | Evaluation harnesses | Faithfulness, Recall@K, macro F1, p95 latency gates |
| **`/deploy`** | DevOps | Multi-stage containers | Non-root Dockerfiles, GCP Cloud Run, CI/CD regression gates |
| **`/linkedin`** | Distribution | B2B AI/ML authority | 08:30 IST flywheel, calm terminal voice, `$500–$5K` audit CTA |
| **`/review`** | SRE Ops | Root-cause analysis | `🔴bug` > `🟡risk` > `🔵nit` severity hierarchy |
| **`/jd`** | Career Ops | Targeted capability mapping | Grounded to verified metrics (`71.8s` Redrob Ranker, `93%+` F1) |

---

## 📦 Directory Structure

```text
y-stack/
├── skills/
│   ├── y-stack/               # Unified single-entry router, security gate & caveman controller
│   ├── architect/             # /architect blueprint generator
│   ├── build-ship/            # /build-ship scaffolding & eval gates
│   ├── buildathon-pack/       # /buildathon-pack 3-min demo & jury defense
│   └── hackathon-pipeline/    # 7-stage competition engineering pipeline
├── workflows/
│   ├── architect.md           # Slash pipeline workflow
│   ├── build-ship.md          # Implementation pipeline workflow
│   └── buildathon-pack.md     # Presentation & jury workflow
├── rules/
│   ├── GEMINI.md              # Global positive custom instructions
│   └── traceops-invariants.md # Deterministic runtime invariants
├── install.sh                 # Linux/macOS local installer
└── install.ps1                # Windows PowerShell local installer
```

---

## 🚀 Auditable Installation (Clone & Inspect First)

Inspect `install.sh` / `install.ps1` before running:

```bash
git clone https://github.com/yashh-stack/y-stack.git
cd y-stack
# Audit install scripts before execution
cat install.sh
./install.sh
```

Windows (PowerShell):
```powershell
git clone https://github.com/yashh-stack/y-stack.git
cd y-stack
Get-Content .\install.ps1
.\install.ps1
```

---

## 🛡️ License

MIT © [Yash Sharma](https://github.com/yashh-stack)
