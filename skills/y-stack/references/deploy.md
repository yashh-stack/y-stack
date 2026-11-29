# /deploy
Default targets: GCP Cloud Run (backend) + Vercel (frontend).

Output complete, runnable artifacts without pseudocode:
1. **Multi-Stage Dockerfile**:
   - Pinned base: `python:3.12-slim-bookworm` or `node:20-alpine`.
   - Security: Non-root user (`USER nonroot:nonroot` or `appuser`), minimal attack surface.
   - Deterministic dependencies: Virtual environment copied from builder stage, wheels cached.
   - Built-in healthcheck: `HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD curl -f http://localhost:8080/health || exit 1`.
2. **GCP Cloud Run Deploy Command**:
   - `gcloud run deploy traceops --image gcr.io/$PROJECT_ID/traceops:latest --platform managed --region asia-south1 --memory 1Gi --cpu 1 --min-instances 0 --max-instances 10 --port 8080 --allow-unauthenticated`.
3. **GitHub Actions CI/CD Pipeline (`.github/workflows/deploy.yml`)**:
   - Stage 1: `ruff check` + `ruff format --check` + `mypy --strict`.
   - Stage 2: `pytest --cov --cov-fail-under=90`.
   - Stage 3: Automated eval check (assert latency p95 < 15ms).
   - Stage 4: Docker build and push to GCP Artifact Registry / Cloud Run.
4. **Environment Configuration**: Itemized table specifying Secret Manager vs env vars.
