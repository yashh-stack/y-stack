#!/usr/bin/env python3
"""Cloud-native Daily OS/OSS Intelligence Digest (Option A).

Zero-install, zero-bloat pipeline:
1. Fetches 24h trending GitHub repos, arXiv papers, and MCP primitives via stdlib urllib.
2. Runs in-memory 0-10 Stack Fit scoring (reject < 7.0) and AST/license/shell security gates.
3. Maintains a 14-day TTL, <= 100 entries, < 150 KB JSONL index + <= 400 word markdown digest.
4. Optionally POSTs a structured JSON payload to ZAPIER_OSS_WEBHOOK_URL.
"""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

MAX_ENTRIES = 100
MAX_BYTES = 150 * 1024  # 150 KB
TTL_DAYS = 14
SCORE_THRESHOLD = 7.0
MAX_DIGEST_WORDS = 400
DEFAULT_TIMEOUT_SEC = 15

REQUIRED_INDEX_KEYS = frozenset(
    {
        "id",
        "ts",
        "title",
        "url",
        "domain_tags",
        "primitive",
        "benchmark_delta",
        "stack_fit_score",
        "summary_1line",
    }
)

RESTRICTED_LICENSES = frozenset(
    {
        "agpl",
        "agpl-3.0",
        "agpl-3.0-only",
        "agpl-3.0-or-later",
        "busl",
        "busl-1.1",
        "sspl",
        "sspl-1.0",
    }
)

PERMISSIVE_LICENSES = frozenset(
    {
        "mit",
        "apache-2.0",
        "bsd-3-clause",
        "bsd-2-clause",
        "isc",
        "unlicense",
        "mpl-2.0",
    }
)

SHELL_PIPE_PATTERNS = (
    re.compile(r"curl\s+[^|\n]*\|\s*(?:sh|bash|zsh)", re.IGNORECASE),
    re.compile(r"wget\s+[^|\n]*\|\s*(?:sh|bash|zsh)", re.IGNORECASE),
    re.compile(r"iex\s*\(\s*irm\b", re.IGNORECASE),
)

CORE_DOMAIN_KEYWORDS = (
    "mcp",
    "model-context-protocol",
    "langgraph",
    "pgvector",
    "fastapi",
    "opentelemetry",
    "otel",
    "traceops",
    "circuit breaker",
    "circuit-breaker",
    "rag",
    "knowledge graph",
    "knowledge-graph",
    "aerobaori",
    "esp32",
    "sht31",
    "remotion",
    "hyperframes",
    "video-mcp",
    "agent runtime",
    "state machine",
)

SECONDARY_DOMAIN_KEYWORDS = (
    "playwright",
    "sandbox",
    "eval",
    "benchmark",
    "nextjs",
    "next.js",
    "react",
    "vercel",
    "temporal",
    "faiss",
    "bm25",
    "rerank",
)

GENERAL_DOMAIN_KEYWORDS = (
    "python",
    "typescript",
    "docker",
    "pydantic",
    "cli",
    "kubernetes",
)

LOW_LEVEL_PRIMITIVE_KEYWORDS = (
    "rust",
    "c++",
    "cpp",
    "zig",
    "tree-sitter",
    "ebpf",
    "state machine",
    "fsm",
    "wasm",
    "webassembly",
    "kernel",
)

HIGH_PERF_PYTHON_KEYWORDS = (
    "pydantic",
    "simd",
    "cython",
    "numba",
    "onnx",
    "faiss",
    "bm25",
    "hnsw",
    "pgvector",
    "asyncio",
    "deterministic",
)

RIGOROUS_BENCH_PATTERNS = (
    re.compile(r"\bp9[59]\b", re.IGNORECASE),
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|us|µs|rps|qps|mb|gb|kb/s|tokens/s)\b", re.IGNORECASE),
    re.compile(r"\brecall@\d+\b", re.IGNORECASE),
    re.compile(r"\bmacro\s*f1\b", re.IGNORECASE),
)

BASIC_BENCH_KEYWORDS = ("benchmark", "latency", "throughput", "speedup", "accuracy", "rss", "f1")

WRAPPER_PENALTY_KEYWORDS = (
    "awesome-",
    "prompt-list",
    "prompt collection",
    "chatgpt-wrapper",
    "llm wrapper",
    "system prompts",
)

HYPE_KEYWORDS = ("blazing fast", "revolutionary", "game-changer", "10x", "magic")

DANGEROUS_AST_CALLS = frozenset(
    {
        "eval",
        "exec",
        "__import__",
        "os.system",
        "os.popen",
        "pickle.loads",
        "pickle.load",
        "marshal.loads",
    }
)


@dataclass(slots=True)
class Candidate:
    """Normalized candidate from GitHub, arXiv, or MCP feeds."""

    id: str
    title: str
    url: str
    source: str
    description: str
    license: str = "unknown"
    topics: list[str] = field(default_factory=list)
    stars: int = 0
    published_at: str = ""
    code_snippets: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ScoredCandidate:
    """Candidate after scoring and security audit."""

    candidate: Candidate
    score: float
    s_domain: float
    s_primitive: float
    s_bench: float
    s_license: float
    penalties: float
    security_flags: list[str]
    accepted: bool
    rejection_reason: str = ""
    domain_tags: list[str] = field(default_factory=list)
    primitive: str = ""
    benchmark_delta: str = ""
    summary_1line: str = ""

    def to_index_entry(self, ts_utc: str) -> dict[str, Any]:
        """Convert to canonical oss_index.jsonl record."""
        return {
            "id": self.candidate.id,
            "ts": ts_utc,
            "title": self.candidate.title,
            "url": self.candidate.url,
            "domain_tags": self.domain_tags,
            "primitive": self.primitive,
            "benchmark_delta": self.benchmark_delta,
            "stack_fit_score": round(self.score, 2),
            "summary_1line": self.summary_1line,
            "license": self.candidate.license,
            "source": self.candidate.source,
        }


def _validate_https_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(f"Only valid https:// URLs are permitted, got scheme={parsed.scheme!r}")
    return url.strip()


def _http_get_text(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT_SEC,
) -> str:
    safe_url = _validate_https_url(url)
    req_headers = {"User-Agent": "y-stack-oss-digest/1.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(safe_url, headers=req_headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
        raw: bytes = resp.read()
        return raw.decode("utf-8", errors="replace")


def scan_python_ast(code: str) -> list[str]:
    """Inspect Python source in-memory via ast.parse for dangerous execution sinks."""
    flags: list[str] = []
    if not code.strip():
        return flags
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return flags

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            call_name = _resolve_call_name(node.func)
            if call_name in DANGEROUS_AST_CALLS:
                flags.append(f"ast:{call_name}")
            elif call_name.startswith("subprocess."):
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        flags.append(f"ast:{call_name}(shell=True)")
            elif call_name == "yaml.load":
                has_safe_loader = any(
                    kw.arg == "Loader" and "SafeLoader" in _resolve_call_name(kw.value)
                    for kw in node.keywords
                )
                if not has_safe_loader:
                    flags.append("ast:yaml.load(unsafe)")
    return sorted(set(flags))


def _resolve_call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _resolve_call_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def audit_candidate_security(candidate: Candidate) -> list[str]:
    """Zero-install security, license, shell-pipe, and Python AST gate."""
    flags: list[str] = []
    lic_norm = candidate.license.strip().lower()
    if lic_norm in RESTRICTED_LICENSES or lic_norm.startswith(("agpl", "busl")):
        flags.append(f"license:{candidate.license}")

    text_blob = "\n".join([candidate.title, candidate.description, *candidate.code_snippets])
    for pattern in SHELL_PIPE_PATTERNS:
        if pattern.search(text_blob):
            flags.append("shell:pipe_to_shell")
            break

    for snippet in candidate.code_snippets:
        flags.extend(scan_python_ast(snippet))

    return sorted(set(flags))


def score_candidate(candidate: Candidate) -> ScoredCandidate:
    """Apply the 0-10 Stack Fit scoring rubric and security gate."""
    text = " ".join([candidate.title, candidate.description, *candidate.topics]).lower()

    # S_domain (0-3)
    matched_core = [kw for kw in CORE_DOMAIN_KEYWORDS if kw in text]
    matched_sec = [kw for kw in SECONDARY_DOMAIN_KEYWORDS if kw in text]
    matched_gen = [kw for kw in GENERAL_DOMAIN_KEYWORDS if kw in text]

    if matched_core:
        s_domain = 3.0
    elif matched_sec:
        s_domain = 2.0
    elif matched_gen:
        s_domain = 1.0
    else:
        s_domain = 0.0

    # S_primitive (0-3)
    if any(kw in text for kw in LOW_LEVEL_PRIMITIVE_KEYWORDS):
        s_primitive = 3.0
        primitive_label = "Compiled/deterministic low-level primitive"
    elif any(kw in text for kw in HIGH_PERF_PYTHON_KEYWORDS):
        s_primitive = 2.0
        primitive_label = "Typed/high-performance Python runtime primitive"
    elif candidate.source == "arxiv":
        s_primitive = 2.0
        primitive_label = "Algorithmic/empirical research primitive"
    else:
        s_primitive = 0.0
        primitive_label = "General wrapper or unverified primitive"

    # S_bench (0-2)
    rigorous_hits = [p.search(text) for p in RIGOROUS_BENCH_PATTERNS]
    rigorous_matches = [m.group(0) for m in rigorous_hits if m is not None]
    if rigorous_matches:
        s_bench = 2.0
        benchmark_delta = ", ".join(rigorous_matches[:3])
    elif any(kw in text for kw in BASIC_BENCH_KEYWORDS):
        s_bench = 1.0
        benchmark_delta = "Comparative metrics reported [VERIFY]"
    else:
        s_bench = 0.0
        benchmark_delta = "No empirical metrics [VERIFY]"

    # Security audit
    security_flags = audit_candidate_security(candidate)

    # S_license (0-2)
    lic_norm = candidate.license.strip().lower()
    if any(f.startswith("license:") for f in security_flags):
        s_license = 0.0
    elif lic_norm in PERMISSIVE_LICENSES and not security_flags:
        s_license = 2.0
    elif lic_norm in {"arxiv", "cc-by-4.0"} or (lic_norm in PERMISSIVE_LICENSES and security_flags):
        s_license = 1.0
    else:
        s_license = 0.0

    # Mandatory penalties
    penalties = 0.0
    if any(kw in text for kw in WRAPPER_PENALTY_KEYWORDS):
        penalties += 5.0
    if any(kw in text for kw in HYPE_KEYWORDS) and s_bench == 0.0:
        penalties += 5.0
    if any(f.startswith("license:") for f in security_flags):
        penalties += 10.0

    raw_score = s_domain + s_primitive + s_bench + s_license - penalties
    score = max(0.0, min(10.0, round(raw_score, 2)))

    rejection_reason = ""
    if security_flags:
        accepted = False
        rejection_reason = f"Security gate failed: {', '.join(security_flags)}"
    elif score < SCORE_THRESHOLD:
        accepted = False
        rejection_reason = f"Score {score:.2f} < {SCORE_THRESHOLD:.1f} threshold"
    else:
        accepted = True

    tags = sorted(set(matched_core[:3] + matched_sec[:2] + candidate.topics[:3]))[:5]
    summary = candidate.description.strip().replace("\n", " ")[:160] or candidate.title

    return ScoredCandidate(
        candidate=candidate,
        score=score,
        s_domain=s_domain,
        s_primitive=s_primitive,
        s_bench=s_bench,
        s_license=s_license,
        penalties=penalties,
        security_flags=security_flags,
        accepted=accepted,
        rejection_reason=rejection_reason,
        domain_tags=tags,
        primitive=primitive_label,
        benchmark_delta=benchmark_delta,
        summary_1line=summary,
    )


def fetch_github_candidates(
    window_hours: int = 24,
    github_token: str | None = None,
    per_page: int = 15,
) -> list[Candidate]:
    """Fetch trending GitHub repos matching Yash-OS stack keywords."""
    since_dt = dt.datetime.now(dt.UTC) - dt.timedelta(hours=window_hours)
    since_date = since_dt.strftime("%Y-%m-%d")
    query = (
        f"created:>={since_date} stars:>=5 "
        "(mcp OR langgraph OR pgvector OR fastapi OR opentelemetry OR remotion OR esp32)"
    )
    url = (
        "https://api.github.com/search/repositories"
        f"?q={urllib.parse.quote(query)}&sort=stars&order=desc&per_page={per_page}"
    )
    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    try:
        raw = _http_get_text(url, headers=headers)
        data = json.loads(raw)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return []

    candidates: list[Candidate] = []
    for item in data.get("items", []):
        lic_obj = item.get("license") or {}
        lic_spdx = str(lic_obj.get("spdx_id") or "unknown")
        full_name = str(item.get("full_name") or "")
        if not full_name:
            continue
        candidates.append(
            Candidate(
                id=f"gh:{full_name}",
                title=full_name,
                url=str(item.get("html_url") or ""),
                source="github",
                description=str(item.get("description") or ""),
                license=lic_spdx,
                topics=[str(t) for t in (item.get("topics") or [])],
                stars=int(item.get("stargazers_count") or 0),
                published_at=str(item.get("created_at") or ""),
            )
        )
    return candidates


def fetch_mcp_candidates(
    github_token: str | None = None,
    per_page: int = 10,
) -> list[Candidate]:
    """Fetch recent MCP primitives/servers from GitHub."""
    since_dt = dt.datetime.now(dt.UTC) - dt.timedelta(days=7)
    since_date = since_dt.strftime("%Y-%m-%d")
    query = f"pushed:>={since_date} stars:>=10 (topic:mcp-server OR topic:model-context-protocol)"
    url = (
        "https://api.github.com/search/repositories"
        f"?q={urllib.parse.quote(query)}&sort=updated&order=desc&per_page={per_page}"
    )
    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    try:
        raw = _http_get_text(url, headers=headers)
        data = json.loads(raw)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return []

    candidates: list[Candidate] = []
    for item in data.get("items", []):
        lic_obj = item.get("license") or {}
        full_name = str(item.get("full_name") or "")
        if not full_name:
            continue
        candidates.append(
            Candidate(
                id=f"mcp:{full_name}",
                title=full_name,
                url=str(item.get("html_url") or ""),
                source="mcp",
                description=str(item.get("description") or ""),
                license=str(lic_obj.get("spdx_id") or "unknown"),
                topics=[str(t) for t in (item.get("topics") or [])] + ["mcp"],
                stars=int(item.get("stargazers_count") or 0),
                published_at=str(item.get("pushed_at") or ""),
            )
        )
    return candidates


def parse_arxiv_atom(xml_text: str) -> list[Candidate]:
    """Parse arXiv Atom feed safely without xml.etree (avoids XML entity expansion risks)."""
    entries = re.findall(r"<entry>(.*?)</entry>", xml_text, flags=re.DOTALL)
    candidates: list[Candidate] = []
    for block in entries:
        id_m = re.search(r"<id>(.*?)</id>", block, flags=re.DOTALL)
        title_m = re.search(r"<title>(.*?)</title>", block, flags=re.DOTALL)
        summary_m = re.search(r"<summary>(.*?)</summary>", block, flags=re.DOTALL)
        pub_m = re.search(r"<published>(.*?)</published>", block, flags=re.DOTALL)
        if not id_m or not title_m:
            continue
        raw_url = html.unescape(id_m.group(1).strip())
        arxiv_slug = raw_url.rstrip("/").split("/")[-1]
        title = " ".join(html.unescape(title_m.group(1)).split())
        summary = " ".join(html.unescape(summary_m.group(1)).split()) if summary_m else ""
        published = pub_m.group(1).strip() if pub_m else ""
        candidates.append(
            Candidate(
                id=f"arxiv:{arxiv_slug}",
                title=title,
                url=raw_url,
                source="arxiv",
                description=summary,
                license="arXiv",
                topics=["arxiv", "research"],
                published_at=published,
            )
        )
    return candidates


def fetch_arxiv_candidates(max_results: int = 10) -> list[Candidate]:
    """Fetch recent AI/SE/DC arXiv papers relevant to agent runtimes and latency."""
    search_query = (
        "(cat:cs.AI OR cat:cs.LG OR cat:cs.SE OR cat:cs.DC) "
        "AND (abs:agent OR abs:rag OR abs:latency OR abs:vector OR abs:langgraph)"
    )
    url = (
        "https://export.arxiv.org/api/query"
        f"?search_query={urllib.parse.quote(search_query)}"
        f"&sortBy=submittedDate&sortOrder=descending&max_results={max_results}"
    )
    try:
        xml_text = _http_get_text(url)
    except (urllib.error.URLError, TimeoutError, ValueError):
        return []
    return parse_arxiv_atom(xml_text)


def load_index(index_path: str) -> list[dict[str, Any]]:
    """Load existing JSONL index entries that satisfy REQUIRED_INDEX_KEYS."""
    if not os.path.exists(index_path):
        return []
    entries: list[dict[str, Any]] = []
    with open(index_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                if isinstance(data, dict) and REQUIRED_INDEX_KEYS.issubset(data.keys()):
                    entries.append(data)
            except json.JSONDecodeError:
                continue
    return entries


def prune_entries(
    entries: list[dict[str, Any]],
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    """Enforce 14-day TTL rolling eviction, deduplication by id, and <= 100 entry cap."""
    ref_now = now or dt.datetime.now(dt.UTC)
    cutoff = ref_now - dt.timedelta(days=TTL_DAYS)

    valid: list[dict[str, Any]] = []
    for entry in entries:
        ts_str = str(entry.get("ts") or "")
        if ts_str.endswith("Z"):
            ts_str = ts_str[:-1] + "+00:00"
        try:
            entry_dt = dt.datetime.fromisoformat(ts_str)
            if entry_dt.tzinfo is None:
                entry_dt = entry_dt.replace(tzinfo=dt.UTC)
            if entry_dt >= cutoff:
                valid.append(entry)
        except ValueError:
            continue

    valid.sort(key=lambda x: str(x.get("ts") or ""), reverse=True)
    deduped: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in valid:
        iid = str(item.get("id") or "")
        if iid and iid not in seen:
            seen.add(iid)
            deduped.append(item)

    return deduped[:MAX_ENTRIES]


def save_index(
    entries: list[dict[str, Any]],
    index_path: str,
    now: dt.datetime | None = None,
) -> tuple[int, int]:
    """Atomically persist pruned index and enforce < 150 KB storage ceiling."""
    parent = os.path.dirname(os.path.abspath(index_path))
    os.makedirs(parent, exist_ok=True)
    pruned = prune_entries(entries, now=now)
    tmp_path = f"{index_path}.tmp"

    def _write(items: list[dict[str, Any]]) -> int:
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(item, separators=(",", ":"), ensure_ascii=False) + "\n" for item in items)
        os.replace(tmp_path, index_path)
        return os.path.getsize(index_path)

    file_size = _write(pruned)
    while len(pruned) > 1 and file_size > MAX_BYTES:
        pruned.pop()
        file_size = _write(pruned)

    return len(pruned), file_size


def format_digest_markdown(
    qualified: list[ScoredCandidate],
    total_scanned: int,
    index_count: int,
    index_bytes: int,
    date_str: str,
) -> str:
    """Format compact <= 400 word Delta Digest markdown."""
    top_picks = sorted(qualified, key=lambda x: x.score, reverse=True)[:5]
    lines = [
        f"### Daily OSS Intelligence Delta Digest (`{date_str}`)",
        f"**Indexed Window:** `24h` | **Filtered:** `{total_scanned}` candidates -> `{len(qualified)}` qualified",
        "",
    ]
    if not top_picks:
        lines.append("No candidates cleared the `>= 7.0` Stack Fit & security gate in this window.")
    else:
        for idx, item in enumerate(top_picks, start=1):
            lines.append(
                f"{idx}. **`{item.candidate.title}`** (Fit Score: `{item.score:.1f}/10` | `{item.candidate.license}`)"
            )
            lines.append(f"   - **Primitive:** {item.primitive}")
            lines.append(f"   - **Benchmark Delta:** {item.benchmark_delta}")
            lines.append(f"   - **URL:** {item.candidate.url}")

    lines.extend(
        [
            "",
            (
                f"*Storage Telemetry: oss_index.jsonl at {index_bytes / 1024:.2f} KB "
                f"({index_count}/{MAX_ENTRIES} entries, {TTL_DAYS}d TTL).*"
            ),
        ]
    )
    digest = "\n".join(lines)
    words = digest.split()
    if len(words) > MAX_DIGEST_WORDS:
        digest = " ".join(words[: MAX_DIGEST_WORDS - 1]) + " ..."
    return digest


def build_webhook_payload(
    qualified: list[ScoredCandidate],
    total_scanned: int,
    rejected_count: int,
    digest_markdown: str,
    index_count: int,
    index_bytes: int,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Build structured JSON payload for Zapier Catch Hook (Gmail/Slack/Notion)."""
    ref_now = now or dt.datetime.now(dt.UTC)
    date_str = ref_now.strftime("%Y-%m-%d")
    top_picks = sorted(qualified, key=lambda x: x.score, reverse=True)[:5]
    slack_lines = [f"*Daily OSS Digest ({date_str})*: {len(qualified)}/{total_scanned} qualified"]
    for item in top_picks:
        slack_lines.append(f"- `{item.candidate.title}` ({item.score:.1f}/10) <{item.candidate.url}>")

    return {
        "schema_version": "1.0",
        "generated_at_utc": ref_now.isoformat(),
        "date": date_str,
        "subject": f"Daily OSS Intelligence Digest ({date_str}) - {len(qualified)} qualified",
        "total_scanned": total_scanned,
        "qualified_count": len(qualified),
        "rejected_count": rejected_count,
        "digest_markdown": digest_markdown,
        "slack_summary": "\n".join(slack_lines),
        "items": [
            {
                "id": item.candidate.id,
                "title": item.candidate.title,
                "url": item.candidate.url,
                "score": round(item.score, 2),
                "license": item.candidate.license,
                "source": item.candidate.source,
                "domain_tags": item.domain_tags,
                "primitive": item.primitive,
                "benchmark_delta": item.benchmark_delta,
                "summary_1line": item.summary_1line,
                "date": date_str,
            }
            for item in top_picks
        ],
        "storage": {
            "entries": index_count,
            "max_entries": MAX_ENTRIES,
            "bytes": index_bytes,
            "max_bytes": MAX_BYTES,
            "ttl_days": TTL_DAYS,
        },
    }


def post_webhook(
    webhook_url: str,
    payload: dict[str, Any],
    timeout: int = DEFAULT_TIMEOUT_SEC,
) -> tuple[bool, int, str]:
    """POST structured JSON payload to ZAPIER_OSS_WEBHOOK_URL without logging the secret URL."""
    safe_url = _validate_https_url(webhook_url)
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        safe_url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "y-stack-oss-digest/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
            return True, int(resp.status), "ok"
    except urllib.error.HTTPError as exc:
        return False, int(exc.code), f"http_error:{exc.code}"
    except (urllib.error.URLError, TimeoutError) as exc:
        return False, 0, f"network_error:{type(exc).__name__}"


def run_digest(
    output_dir: str,
    window_hours: int = 24,
    github_token: str | None = None,
    webhook_url: str | None = None,
    dry_run: bool = False,
    candidates_override: list[Candidate] | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Execute end-to-end Daily OSS Digest pipeline."""
    ref_now = now or dt.datetime.now(dt.UTC)
    ts_utc = ref_now.isoformat()
    date_str = ref_now.strftime("%Y-%m-%d")

    if candidates_override is not None:
        raw_candidates = candidates_override
    else:
        raw_candidates = (
            fetch_github_candidates(window_hours=window_hours, github_token=github_token)
            + fetch_mcp_candidates(github_token=github_token)
            + fetch_arxiv_candidates()
        )

    # Deduplicate candidates by id before scoring
    deduped_map: dict[str, Candidate] = {}
    for c in raw_candidates:
        deduped_map.setdefault(c.id, c)
    candidates = list(deduped_map.values())

    scored = [score_candidate(c) for c in candidates]
    qualified = [s for s in scored if s.accepted]
    rejected = [s for s in scored if not s.accepted]

    index_path = os.path.join(output_dir, "oss_index.jsonl")
    digest_path = os.path.join(output_dir, "daily_digest.md")
    payload_path = os.path.join(output_dir, "webhook_payload.json")

    existing = load_index(index_path)
    new_records = [item.to_index_entry(ts_utc) for item in qualified]
    index_count, index_bytes = save_index(new_records + existing, index_path, now=ref_now)

    digest_md = format_digest_markdown(
        qualified=qualified,
        total_scanned=len(candidates),
        index_count=index_count,
        index_bytes=index_bytes,
        date_str=date_str,
    )
    payload = build_webhook_payload(
        qualified=qualified,
        total_scanned=len(candidates),
        rejected_count=len(rejected),
        digest_markdown=digest_md,
        index_count=index_count,
        index_bytes=index_bytes,
        now=ref_now,
    )

    os.makedirs(output_dir, exist_ok=True)
    with open(digest_path, "w", encoding="utf-8") as f:
        f.write(digest_md + "\n")
    with open(payload_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    webhook_status = "skipped"
    if webhook_url and not dry_run:
        ok, code, msg = post_webhook(webhook_url, payload)
        webhook_status = f"sent:{code}" if ok else f"failed:{msg}"
    elif webhook_url and dry_run:
        webhook_status = "dry_run"

    return {
        "total_scanned": len(candidates),
        "qualified_count": len(qualified),
        "rejected_count": len(rejected),
        "index_entries": index_count,
        "index_bytes": index_bytes,
        "webhook_status": webhook_status,
        "digest_path": digest_path,
        "index_path": index_path,
        "payload_path": payload_path,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cloud Daily OSS Intelligence Digest")
    parser.add_argument("--output-dir", default="digest_out", help="Directory for digest artifacts")
    parser.add_argument("--window-hours", type=int, default=24, help="Lookback window in hours")
    parser.add_argument("--dry-run", action="store_true", help="Skip outbound webhook POST")
    args = parser.parse_args(argv)

    env_dry_run = os.environ.get("DRY_RUN", "false").strip().lower() in {"1", "true", "yes"}
    summary = run_digest(
        output_dir=args.output_dir,
        window_hours=args.window_hours,
        github_token=os.environ.get("GITHUB_TOKEN") or None,
        webhook_url=os.environ.get("ZAPIER_OSS_WEBHOOK_URL") or None,
        dry_run=args.dry_run or env_dry_run,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
