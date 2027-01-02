#!/usr/bin/env python3
"""Cloud GitHub PR & Branch Alert scanner for @yashh-stack.

Audits open pull requests and repository branches across owned GitHub
repositories using the GitHub REST API, enforces strict project isolation
between traceops-ai, traceops-sre-engine, and AeroBaori OS, outputs a
structured JSON alert payload + Markdown summary, and optionally POSTs to
ZAPIER_PR_WEBHOOK_URL.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0.0"
GITHUB_API_BASE = "https://api.github.com"
DEFAULT_OWNER = "yashh-stack"
DEFAULT_STALE_PR_DAYS = 7
DEFAULT_STALE_BRANCH_DAYS = 14
DEFAULT_DIVERGE_FORCE_PUSH_THRESHOLD = 20
DEFAULT_MAX_WORKERS = 8
DEFAULT_TIMEOUT_SECONDS = 15
RATE_LIMIT_RESERVE = 20

BOT_AUTHORS: frozenset[str] = frozenset(
    {
        "dependabot[bot]",
        "renovate[bot]",
        "github-actions[bot]",
        "pre-commit-ci[bot]",
    }
)

FAILING_CONCLUSIONS: frozenset[str] = frozenset(
    {
        "failure",
        "timed_out",
        "action_required",
        "startup_failure",
        "cancelled",
    }
)

PENDING_STATUSES: frozenset[str] = frozenset(
    {
        "queued",
        "in_progress",
        "waiting",
        "pending",
        "requested",
    }
)

_TOKEN_SCRUB_RE = re.compile(
    r"(gh[pousr]_[A-Za-z0-9_]{16,}|github_pat_[A-Za-z0-9_]{16,}|Bearer\s+[A-Za-z0-9\-._~+/]+=*)"
)


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class CIStatus(StrEnum):
    FAILING = "failing"
    PENDING = "pending"
    PASSING = "passing"
    NONE = "none"


class IsolationGroup(StrEnum):
    TRACEOPS_AI = "traceops-ai"
    TRACEOPS_SRE_ENGINE = "traceops-sre-engine"
    AEROBAORI_OS = "aerobaori-os"
    Y_STACK = "y-stack"
    GENERAL = "general"


class RateLimitError(RuntimeError):
    """Raised when GitHub API rate limit reserve is exhausted."""


class GitHubAPIError(RuntimeError):
    """Raised on non-recoverable GitHub REST API errors."""

    def __init__(self, status_code: int, message: str, path: str) -> None:
        super().__init__(f"GitHub API {status_code} on {path}: {message}")
        self.status_code = status_code
        self.path = path


@dataclass(frozen=True, slots=True)
class AuditConfig:
    owner: str = DEFAULT_OWNER
    repos: tuple[str, ...] = ()
    stale_pr_days: int = DEFAULT_STALE_PR_DAYS
    stale_branch_days: int = DEFAULT_STALE_BRANCH_DAYS
    diverge_force_push_threshold: int = DEFAULT_DIVERGE_FORCE_PUSH_THRESHOLD
    max_workers: int = DEFAULT_MAX_WORKERS
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    fetch_failing_logs: bool = True
    include_forks: bool = False


@dataclass(frozen=True, slots=True)
class FailingJob:
    name: str
    conclusion: str
    html_url: str
    summary: str = ""
    log_tail: str = ""


@dataclass(frozen=True, slots=True)
class PRAlert:
    repo: str
    isolation_group: str
    number: int
    title: str
    url: str
    author: str
    head_ref: str
    base_ref: str
    is_draft: bool
    is_bot: bool
    ci_status: str
    failing_jobs: tuple[FailingJob, ...]
    mergeable: bool | None
    merge_state_status: str
    has_conflicts: bool
    age_days: int
    stale_days: int
    is_stale: bool
    requested_reviewers: tuple[str, ...]
    additions: int
    deletions: int
    changed_files: int
    size_bucket: str
    labels: tuple[str, ...]
    severity: str


@dataclass(frozen=True, slots=True)
class BranchAlert:
    repo: str
    isolation_group: str
    name: str
    is_default: bool
    sha: str
    protected: bool
    protection_missing: bool
    required_checks: tuple[str, ...]
    age_days: int
    is_stale: bool
    ahead_by: int
    behind_by: int
    compare_status: str
    has_open_pr: bool
    orphan_risk: bool
    force_push_risk: bool
    labels: tuple[str, ...]
    severity: str


@dataclass(frozen=True, slots=True)
class AlertSummary:
    repos_scanned: int
    open_prs_total: int
    actionable_prs: int
    failing_ci_prs: int
    conflict_prs: int
    stale_prs: int
    draft_prs: int
    branches_total: int
    stale_branches: int
    behind_branches: int
    ahead_branches: int
    diverged_branches: int
    orphan_branches: int
    force_push_risk_branches: int
    unprotected_default_branches: int


@dataclass(frozen=True, slots=True)
class AlertPayload:
    schema_version: str
    generated_at: str
    owner: str
    subject: str
    verdict: str
    summary: AlertSummary
    isolation_groups: dict[str, dict[str, Any]]
    prs: tuple[PRAlert, ...]
    branches: tuple[BranchAlert, ...]
    markdown_summary: str
    errors: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "generated_at": self.generated_at,
            "owner": self.owner,
            "subject": self.subject,
            "verdict": self.verdict,
            "summary": asdict(self.summary),
            "isolation_groups": self.isolation_groups,
            "prs": [asdict(pr) for pr in self.prs],
            "branches": [asdict(br) for br in self.branches],
            "markdown_summary": self.markdown_summary,
            "errors": list(self.errors),
        }


def classify_isolation_group(repo_name: str) -> str:
    """Classify repository into strict isolation boundaries.

    Never mixes traceops-ai, traceops-sre-engine, and AeroBaori OS.
    """
    normalized = repo_name.strip().lower().split("/")[-1]
    if "traceops-sre-engine" in normalized or "sre-engine" in normalized:
        return IsolationGroup.TRACEOPS_SRE_ENGINE.value
    if "traceops" in normalized:
        return IsolationGroup.TRACEOPS_AI.value
    if "aerobaori" in normalized or "baori" in normalized:
        return IsolationGroup.AEROBAORI_OS.value
    if normalized == "y-stack":
        return IsolationGroup.Y_STACK.value
    return IsolationGroup.GENERAL.value


def parse_iso_datetime(value: str | None) -> datetime | None:
    """Parse GitHub ISO-8601 UTC timestamps safely."""
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = f"{cleaned[:-1]}+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def compute_days_since(iso_timestamp: str | None, now: datetime) -> int:
    """Return non-negative integer days elapsed since iso_timestamp."""
    dt = parse_iso_datetime(iso_timestamp)
    if dt is None:
        return 0
    delta = now - dt
    return max(0, int(delta.total_seconds() // 86400))


def compute_pr_size_bucket(additions: int, deletions: int) -> str:
    total = max(0, additions) + max(0, deletions)
    if total <= 10:
        return "XS"
    if total <= 50:
        return "S"
    if total <= 250:
        return "M"
    if total <= 1000:
        return "L"
    return "XL"


def scrub_sensitive_text(text: str, max_chars: int = 800) -> str:
    """Scrub potential tokens and truncate log snippets."""
    scrubbed = _TOKEN_SCRUB_RE.sub("[REDACTED]", text)
    if len(scrubbed) > max_chars:
        return f"...{scrubbed[-max_chars:]}"
    return scrubbed


def _validate_url_scheme(url: str, allowed_schemes: tuple[str, ...]) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() not in allowed_schemes or not parsed.netloc:
        raise ValueError(f"Unsupported or invalid URL: {url}")


class GitHubClient:
    """Thread-safe, rate-limit-aware GitHub REST API client using stdlib urllib."""

    def __init__(
        self,
        token: str | None = None,
        base_url: str = GITHUB_API_BASE,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        rate_limit_reserve: int = RATE_LIMIT_RESERVE,
    ) -> None:
        _validate_url_scheme(base_url, ("https",))
        self.base_url = base_url.rstrip("/")
        self.token = (token or "").strip()
        self.timeout_seconds = timeout_seconds
        self.rate_limit_reserve = rate_limit_reserve
        self._lock = threading.Lock()
        self._rate_remaining: int | None = None
        self._rate_reset_epoch: int | None = None

    def _headers(self, accept: str = "application/vnd.github+json") -> dict[str, str]:
        headers = {
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "y-stack-pr-branch-alert/1.0",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _check_rate_budget(self) -> None:
        with self._lock:
            if self._rate_remaining is not None and self._rate_remaining <= self.rate_limit_reserve:
                reset_str = str(self._rate_reset_epoch or "unknown")
                raise RateLimitError(
                    f"GitHub rate limit reserve reached (remaining={self._rate_remaining}, reset={reset_str})"
                )

    def _update_rate_headers(self, headers: Any) -> None:
        remaining_raw = headers.get("X-RateLimit-Remaining")
        reset_raw = headers.get("X-RateLimit-Reset")
        with self._lock:
            if remaining_raw is not None and remaining_raw.isdigit():
                self._rate_remaining = int(remaining_raw)
            if reset_raw is not None and reset_raw.isdigit():
                self._rate_reset_epoch = int(reset_raw)

    def request_raw(
        self,
        path: str,
        accept: str = "application/vnd.github+json",
        max_retries: int = 2,
    ) -> tuple[int, str]:
        self._check_rate_budget()
        url = path if path.startswith("https://") else f"{self.base_url}/{path.lstrip('/')}"
        _validate_url_scheme(url, ("https",))

        attempt = 0
        while True:
            req = urllib.request.Request(url, headers=self._headers(accept=accept), method="GET")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:  # nosec B310
                    self._update_rate_headers(resp.headers)
                    body = resp.read().decode("utf-8", errors="replace")
                    return int(resp.status), body
            except urllib.error.HTTPError as exc:
                self._update_rate_headers(exc.headers)
                status = int(exc.code)
                err_body = exc.read().decode("utf-8", errors="replace")
                if status in (429, 500, 502, 503, 504) and attempt < max_retries:
                    attempt += 1
                    time.sleep(min(2.0 * attempt, 4.0))
                    continue
                if status == 403 and "rate limit" in err_body.lower():
                    raise RateLimitError(f"GitHub API rate limit exceeded on {path}") from exc
                raise GitHubAPIError(status, err_body[:200], path) from exc
            except urllib.error.URLError as exc:
                if attempt < max_retries:
                    attempt += 1
                    time.sleep(min(1.5 * attempt, 3.0))
                    continue
                raise GitHubAPIError(0, str(exc.reason), path) from exc

    def get_json(self, path: str) -> Any:
        _, body = self.request_raw(path)
        return json.loads(body) if body else {}

    def get_paginated(self, path: str, per_page: int = 100, max_pages: int = 5) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        sep = "&" if "?" in path else "?"
        for page in range(1, max_pages + 1):
            paged_path = f"{path}{sep}per_page={per_page}&page={page}"
            data = self.get_json(paged_path)
            if not isinstance(data, list):
                break
            results.extend(item for item in data if isinstance(item, dict))
            if len(data) < per_page:
                break
        return results


def aggregate_ci_status(
    check_runs: list[dict[str, Any]],
    commit_statuses: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Aggregate GitHub Check Runs and legacy Commit Statuses."""
    failing_runs: list[dict[str, Any]] = []
    has_pending = False
    has_any = False

    for run in check_runs:
        has_any = True
        status = str(run.get("status") or "").lower()
        conclusion = str(run.get("conclusion") or "").lower()
        if conclusion in FAILING_CONCLUSIONS:
            failing_runs.append(run)
        elif status in PENDING_STATUSES or (status != "completed" and not conclusion):
            has_pending = True

    for st in commit_statuses:
        has_any = True
        state = str(st.get("state") or "").lower()
        if state in ("failure", "error"):
            failing_runs.append(
                {
                    "id": None,
                    "name": st.get("context") or "status-check",
                    "conclusion": state,
                    "html_url": st.get("target_url") or "",
                    "output": {"summary": st.get("description") or ""},
                }
            )
        elif state == "pending":
            has_pending = True

    if failing_runs:
        return CIStatus.FAILING.value, failing_runs
    if has_pending:
        return CIStatus.PENDING.value, []
    if has_any:
        return CIStatus.PASSING.value, []
    return CIStatus.NONE.value, []


def classify_pr(
    *,
    repo: str,
    pr_data: dict[str, Any],
    ci_status: str,
    failing_jobs: tuple[FailingJob, ...],
    now: datetime,
    stale_pr_days: int,
) -> PRAlert:
    """Classify a single open PR across all audit dimensions."""
    number = int(pr_data.get("number") or 0)
    title = str(pr_data.get("title") or "")
    url = str(pr_data.get("html_url") or "")
    author = str((pr_data.get("user") or {}).get("login") or "unknown")
    is_draft = bool(pr_data.get("draft", False))
    is_bot = author in BOT_AUTHORS or author.endswith("[bot]")

    head_ref = str((pr_data.get("head") or {}).get("ref") or "")
    base_ref = str((pr_data.get("base") or {}).get("ref") or "main")

    mergeable_raw = pr_data.get("mergeable")
    mergeable: bool | None = mergeable_raw if isinstance(mergeable_raw, bool) else None
    merge_state = str(pr_data.get("mergeable_state") or "unknown").lower()
    has_conflicts = mergeable is False or merge_state == "dirty"

    age_days = compute_days_since(pr_data.get("created_at"), now)
    stale_days = compute_days_since(pr_data.get("updated_at"), now)
    is_stale = stale_days >= stale_pr_days

    rev_users = [
        str(u.get("login"))
        for u in (pr_data.get("requested_reviewers") or [])
        if isinstance(u, dict) and u.get("login")
    ]
    rev_teams = [
        f"team:{t.get('slug')}"
        for t in (pr_data.get("requested_teams") or [])
        if isinstance(t, dict) and t.get("slug")
    ]
    requested_reviewers = tuple(rev_users + rev_teams)

    additions = int(pr_data.get("additions") or 0)
    deletions = int(pr_data.get("deletions") or 0)
    changed_files = int(pr_data.get("changed_files") or 0)
    size_bucket = compute_pr_size_bucket(additions, deletions)

    labels: list[str] = []
    if ci_status == CIStatus.FAILING.value:
        labels.append("failing_ci")
    if has_conflicts:
        labels.append("merge_conflict")
    if merge_state == "behind":
        labels.append("behind_base")
    if merge_state == "blocked":
        labels.append("blocked")
    if is_stale:
        labels.append("stale")
    if is_draft:
        labels.append("draft")
    if is_bot:
        labels.append("bot_pr")
    if not is_draft and requested_reviewers:
        labels.append("needs_review")
    if changed_files >= 20 or (additions + deletions) >= 1000:
        labels.append("large_pr")
    if (
        not is_draft
        and ci_status == CIStatus.PASSING.value
        and mergeable is True
        and merge_state == "clean"
    ):
        labels.append("ready_to_merge")

    if not is_draft and (ci_status == CIStatus.FAILING.value or has_conflicts):
        severity = Severity.CRITICAL.value
    elif (not is_draft and (merge_state in ("blocked", "behind") or bool(requested_reviewers))) or (
        is_draft and ci_status == CIStatus.FAILING.value
    ):
        severity = Severity.HIGH.value
    elif is_stale or "large_pr" in labels:
        severity = Severity.MEDIUM.value
    else:
        severity = Severity.LOW.value

    return PRAlert(
        repo=repo,
        isolation_group=classify_isolation_group(repo),
        number=number,
        title=title,
        url=url,
        author=author,
        head_ref=head_ref,
        base_ref=base_ref,
        is_draft=is_draft,
        is_bot=is_bot,
        ci_status=ci_status,
        failing_jobs=failing_jobs,
        mergeable=mergeable,
        merge_state_status=merge_state,
        has_conflicts=has_conflicts,
        age_days=age_days,
        stale_days=stale_days,
        is_stale=is_stale,
        requested_reviewers=requested_reviewers,
        additions=additions,
        deletions=deletions,
        changed_files=changed_files,
        size_bucket=size_bucket,
        labels=tuple(labels),
        severity=severity,
    )


def classify_branch(
    *,
    repo: str,
    name: str,
    is_default: bool,
    sha: str,
    protected: bool,
    required_checks: tuple[str, ...],
    last_commit_iso: str | None,
    ahead_by: int,
    behind_by: int,
    compare_status: str,
    has_open_pr: bool,
    now: datetime,
    stale_branch_days: int,
    diverge_force_push_threshold: int,
) -> BranchAlert:
    """Classify a repository branch across staleness, divergence, protection, and orphan/force-push risks."""
    age_days = compute_days_since(last_commit_iso, now)
    is_stale = (not is_default) and (age_days > stale_branch_days)
    protection_missing = is_default and not protected

    is_diverged = ahead_by > 0 and behind_by > 0
    orphan_risk = (not is_default) and (not has_open_pr) and (ahead_by > 0 or is_stale)
    force_push_risk = (not is_default) and (
        (is_diverged and not protected)
        or (ahead_by > 0 and behind_by >= diverge_force_push_threshold)
    )

    labels: list[str] = []
    if is_stale:
        labels.append("stale")
    if behind_by > 0:
        labels.append("behind")
    if ahead_by > 0:
        labels.append("ahead")
    if is_diverged:
        labels.append("diverged")
    if orphan_risk:
        labels.append("orphan")
    if force_push_risk:
        labels.append("force_push_risk")
    if protection_missing:
        labels.append("unprotected_default")

    if protection_missing or (force_push_risk and ahead_by > 0):
        severity = Severity.HIGH.value
    elif orphan_risk or is_diverged or is_stale:
        severity = Severity.MEDIUM.value
    else:
        severity = Severity.LOW.value

    return BranchAlert(
        repo=repo,
        isolation_group=classify_isolation_group(repo),
        name=name,
        is_default=is_default,
        sha=sha,
        protected=protected,
        protection_missing=protection_missing,
        required_checks=required_checks,
        age_days=age_days,
        is_stale=is_stale,
        ahead_by=ahead_by,
        behind_by=behind_by,
        compare_status=compare_status,
        has_open_pr=has_open_pr,
        orphan_risk=orphan_risk,
        force_push_risk=force_push_risk,
        labels=tuple(labels),
        severity=severity,
    )


def _fetch_failing_jobs(
    client: GitHubClient,
    repo_full_name: str,
    failing_runs: list[dict[str, Any]],
    fetch_logs: bool,
) -> tuple[FailingJob, ...]:
    jobs: list[FailingJob] = []
    for run in failing_runs[:5]:
        name = str(run.get("name") or "check")
        conclusion = str(run.get("conclusion") or "failure")
        html_url = str(run.get("html_url") or "")
        output = run.get("output") or {}
        summary = str(output.get("summary") or output.get("title") or "")[:300]
        log_tail = ""
        job_id = run.get("id")
        if fetch_logs and isinstance(job_id, int):
            try:
                _, raw_log = client.request_raw(
                    f"/repos/{repo_full_name}/actions/jobs/{job_id}/logs",
                    accept="application/vnd.github+json",
                )
                lines = [ln for ln in raw_log.splitlines() if ln.strip()]
                log_tail = scrub_sensitive_text("\n".join(lines[-15:]))
            except (GitHubAPIError, RateLimitError):
                log_tail = ""
        jobs.append(
            FailingJob(
                name=name,
                conclusion=conclusion,
                html_url=html_url,
                summary=summary,
                log_tail=log_tail,
            )
        )
    return tuple(jobs)


def _audit_single_repo(
    client: GitHubClient,
    repo_meta: dict[str, Any],
    config: AuditConfig,
    now: datetime,
) -> tuple[list[PRAlert], list[BranchAlert], list[str]]:
    repo_full = str(repo_meta.get("full_name") or "")
    default_branch = str(repo_meta.get("default_branch") or "main")
    prs: list[PRAlert] = []
    branches: list[BranchAlert] = []
    errors: list[str] = []

    try:
        open_pulls = client.get_paginated(f"/repos/{repo_full}/pulls?state=open")
    except (GitHubAPIError, RateLimitError) as exc:
        return prs, branches, [f"{repo_full}: pulls fetch failed: {exc}"]

    open_pr_heads: set[str] = set()
    for pr_stub in open_pulls:
        num = int(pr_stub.get("number") or 0)
        if not num:
            continue
        try:
            pr_detail = client.get_json(f"/repos/{repo_full}/pulls/{num}")
            head_obj = pr_detail.get("head") or {}
            head_sha = str(head_obj.get("sha") or "")
            head_ref = str(head_obj.get("ref") or "")
            if head_ref:
                open_pr_heads.add(head_ref)

            check_runs: list[dict[str, Any]] = []
            commit_statuses: list[dict[str, Any]] = []
            if head_sha:
                cr_resp = client.get_json(f"/repos/{repo_full}/commits/{head_sha}/check-runs?per_page=100")
                if isinstance(cr_resp, dict):
                    check_runs = [r for r in (cr_resp.get("check_runs") or []) if isinstance(r, dict)]
                st_resp = client.get_json(f"/repos/{repo_full}/commits/{head_sha}/status")
                if isinstance(st_resp, dict):
                    commit_statuses = [s for s in (st_resp.get("statuses") or []) if isinstance(s, dict)]

            ci_status, failing_runs = aggregate_ci_status(check_runs, commit_statuses)
            failing_jobs = _fetch_failing_jobs(
                client, repo_full, failing_runs, fetch_logs=config.fetch_failing_logs
            )
            prs.append(
                classify_pr(
                    repo=repo_full,
                    pr_data=pr_detail,
                    ci_status=ci_status,
                    failing_jobs=failing_jobs,
                    now=now,
                    stale_pr_days=config.stale_pr_days,
                )
            )
        except (GitHubAPIError, RateLimitError) as exc:
            errors.append(f"{repo_full}#{num}: {exc}")

    try:
        raw_branches = client.get_paginated(f"/repos/{repo_full}/branches")
    except (GitHubAPIError, RateLimitError) as exc:
        errors.append(f"{repo_full}: branches fetch failed: {exc}")
        return prs, branches, errors

    for br in raw_branches:
        b_name = str(br.get("name") or "")
        if not b_name:
            continue
        is_default = b_name == default_branch
        sha = str((br.get("commit") or {}).get("sha") or "")
        protected = bool(br.get("protected", False))
        required_checks: tuple[str, ...] = ()

        if protected and is_default:
            try:
                prot = client.get_json(
                    f"/repos/{repo_full}/branches/{urllib.parse.quote(b_name, safe='')}/protection"
                )
                rsc = (prot.get("required_status_checks") or {}) if isinstance(prot, dict) else {}
                contexts = rsc.get("contexts") or []
                required_checks = tuple(str(c) for c in contexts)
            except (GitHubAPIError, RateLimitError):
                required_checks = ()

        last_commit_iso: str | None = None
        ahead_by = 0
        behind_by = 0
        compare_status = "identical"

        if not is_default:
            if sha:
                try:
                    c_data = client.get_json(f"/repos/{repo_full}/commits/{sha}")
                    commit_inner = (c_data.get("commit") or {}) if isinstance(c_data, dict) else {}
                    last_commit_iso = (
                        (commit_inner.get("committer") or {}).get("date")
                        or (commit_inner.get("author") or {}).get("date")
                    )
                except (GitHubAPIError, RateLimitError) as exc:
                    errors.append(f"{repo_full}:{b_name} commit: {exc}")

            try:
                base_q = urllib.parse.quote(default_branch, safe="")
                head_q = urllib.parse.quote(b_name, safe="")
                cmp_data = client.get_json(f"/repos/{repo_full}/compare/{base_q}...{head_q}")
                if isinstance(cmp_data, dict):
                    ahead_by = int(cmp_data.get("ahead_by") or 0)
                    behind_by = int(cmp_data.get("behind_by") or 0)
                    compare_status = str(cmp_data.get("status") or "identical")
            except (GitHubAPIError, RateLimitError) as exc:
                errors.append(f"{repo_full}:{b_name} compare: {exc}")

        branches.append(
            classify_branch(
                repo=repo_full,
                name=b_name,
                is_default=is_default,
                sha=sha,
                protected=protected,
                required_checks=required_checks,
                last_commit_iso=last_commit_iso,
                ahead_by=ahead_by,
                behind_by=behind_by,
                compare_status=compare_status,
                has_open_pr=b_name in open_pr_heads,
                now=now,
                stale_branch_days=config.stale_branch_days,
                diverge_force_push_threshold=config.diverge_force_push_threshold,
            )
        )

    return prs, branches, errors


def _build_isolation_groups(
    repos: list[str],
    prs: list[PRAlert],
    branches: list[BranchAlert],
) -> dict[str, dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for repo in sorted(set(repos)):
        grp = classify_isolation_group(repo)
        entry = groups.setdefault(
            grp,
            {
                "repos": [],
                "prs": [],
                "branches": [],
                "counts": {"open_prs": 0, "critical_prs": 0, "flagged_branches": 0},
            },
        )
        entry["repos"].append(repo)

    for pr in prs:
        entry = groups.setdefault(
            pr.isolation_group,
            {
                "repos": [pr.repo],
                "prs": [],
                "branches": [],
                "counts": {"open_prs": 0, "critical_prs": 0, "flagged_branches": 0},
            },
        )
        entry["prs"].append(asdict(pr))
        entry["counts"]["open_prs"] += 1
        if pr.severity == Severity.CRITICAL.value:
            entry["counts"]["critical_prs"] += 1

    for br in branches:
        if not br.labels:
            continue
        entry = groups.setdefault(
            br.isolation_group,
            {
                "repos": [br.repo],
                "prs": [],
                "branches": [],
                "counts": {"open_prs": 0, "critical_prs": 0, "flagged_branches": 0},
            },
        )
        entry["branches"].append(asdict(br))
        entry["counts"]["flagged_branches"] += 1

    return groups


def render_markdown_summary(
    *,
    owner: str,
    generated_at: str,
    summary: AlertSummary,
    prs: list[PRAlert],
    branches: list[BranchAlert],
    errors: list[str],
) -> str:
    """Render concise high-signal caveman markdown grouped by PRs, Branches, and Isolation Group."""
    lines: list[str] = [
        f"# GitHub PR & Branch Alert — @{owner}",
        f"- **Generated:** `{generated_at}`",
        (
            f"- **Verdict:** {summary.repos_scanned} repos | "
            f"{summary.open_prs_total} open PRs ({summary.actionable_prs} actionable, "
            f"{summary.failing_ci_prs} failing CI, {summary.conflict_prs} conflicts, "
            f"{summary.stale_prs} stale, {summary.draft_prs} draft) | "
            f"{summary.branches_total} branches ({summary.stale_branches} stale, "
            f"{summary.diverged_branches} diverged, {summary.orphan_branches} orphan, "
            f"{summary.unprotected_default_branches} unprotected default)"
        ),
        "",
    ]

    actionable = [p for p in prs if not p.is_draft and p.severity in (Severity.CRITICAL.value, Severity.HIGH.value)]
    lines.append(f"## Actionable Open PRs ({len(actionable)})")
    if not actionable:
        lines.append("- None.")
    else:
        for pr in actionable:
            tags = ",".join(pr.labels) or "open"
            lines.append(
                f"- **[{pr.severity.upper()}]** `{pr.repo}#{pr.number}` [{pr.isolation_group}] "
                f"{pr.title} (`{pr.size_bucket}`, {pr.changed_files}f) — `{tags}` — {pr.url}"
            )
            for job in pr.failing_jobs:
                lines.append(f"  - Failing job `{job.name}` ({job.conclusion}): {job.html_url}")
    lines.append("")

    flagged_branches = [b for b in branches if b.labels]
    lines.append(f"## Flagged Branches ({len(flagged_branches)})")
    if not flagged_branches:
        lines.append("- None.")
    else:
        for br in flagged_branches:
            tags = ",".join(br.labels)
            lines.append(
                f"- **[{br.severity.upper()}]** `{br.repo}:{br.name}` [{br.isolation_group}] "
                f"(+{br.ahead_by}/-{br.behind_by}, {br.age_days}d) — `{tags}`"
            )
    lines.append("")

    if errors:
        lines.append(f"## Non-Fatal Errors ({len(errors)})")
        for err in errors[:10]:
            lines.append(f"- `{err}`")
        lines.append("")

    return "\n".join(lines)


def run_audit(client: GitHubClient, config: AuditConfig, now: datetime | None = None) -> AlertPayload:
    """Execute full PR and branch audit across owner repositories."""
    current_time = now or datetime.now(UTC)
    errors: list[str] = []

    raw_repos: list[dict[str, Any]] = []
    if config.repos:
        for r_name in config.repos:
            full = r_name if "/" in r_name else f"{config.owner}/{r_name}"
            try:
                repo_obj = client.get_json(f"/repos/{full}")
                if isinstance(repo_obj, dict) and repo_obj.get("full_name"):
                    raw_repos.append(repo_obj)
            except (GitHubAPIError, RateLimitError) as exc:
                errors.append(f"{full}: repo lookup failed: {exc}")
    else:
        endpoint = "/user/repos?affiliation=owner&sort=pushed" if client.token else f"/users/{config.owner}/repos?sort=pushed"
        try:
            raw_repos = client.get_paginated(endpoint)
        except (GitHubAPIError, RateLimitError) as exc:
            errors.append(f"owner repos fetch failed: {exc}")

    target_repos = [
        r
        for r in raw_repos
        if not r.get("archived", False) and (config.include_forks or not r.get("fork", False))
    ]

    all_prs: list[PRAlert] = []
    all_branches: list[BranchAlert] = []

    workers = max(1, min(config.max_workers, len(target_repos) or 1))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_audit_single_repo, client, repo_meta, config, current_time): str(
                repo_meta.get("full_name") or ""
            )
            for repo_meta in target_repos
        }
        for fut in as_completed(futures):
            repo_name = futures[fut]
            try:
                prs, branches, repo_errors = fut.result()
                all_prs.extend(prs)
                all_branches.extend(branches)
                errors.extend(repo_errors)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{repo_name}: worker failed: {exc}")

    severity_rank = {
        Severity.CRITICAL.value: 0,
        Severity.HIGH.value: 1,
        Severity.MEDIUM.value: 2,
        Severity.LOW.value: 3,
    }
    all_prs.sort(key=lambda p: (severity_rank.get(p.severity, 9), p.repo, p.number))
    all_branches.sort(key=lambda b: (severity_rank.get(b.severity, 9), b.repo, b.name))

    summary = AlertSummary(
        repos_scanned=len(target_repos),
        open_prs_total=len(all_prs),
        actionable_prs=sum(
            1
            for p in all_prs
            if not p.is_draft and p.severity in (Severity.CRITICAL.value, Severity.HIGH.value)
        ),
        failing_ci_prs=sum(1 for p in all_prs if p.ci_status == CIStatus.FAILING.value),
        conflict_prs=sum(1 for p in all_prs if p.has_conflicts),
        stale_prs=sum(1 for p in all_prs if p.is_stale),
        draft_prs=sum(1 for p in all_prs if p.is_draft),
        branches_total=len(all_branches),
        stale_branches=sum(1 for b in all_branches if b.is_stale),
        behind_branches=sum(1 for b in all_branches if b.behind_by > 0),
        ahead_branches=sum(1 for b in all_branches if b.ahead_by > 0),
        diverged_branches=sum(1 for b in all_branches if b.ahead_by > 0 and b.behind_by > 0),
        orphan_branches=sum(1 for b in all_branches if b.orphan_risk),
        force_push_risk_branches=sum(1 for b in all_branches if b.force_push_risk),
        unprotected_default_branches=sum(1 for b in all_branches if b.protection_missing),
    )

    generated_at = current_time.strftime("%Y-%m-%dT%H:%M:%SZ")
    subject = (
        f"[PR/Branch Alert] @{config.owner}: "
        f"{summary.actionable_prs} actionable PRs ({summary.failing_ci_prs} failing, {summary.conflict_prs} conflicts), "
        f"{summary.stale_branches} stale / {summary.orphan_branches} orphan branches"
    )
    verdict = (
        f"{summary.repos_scanned} repos | {summary.open_prs_total} open PRs "
        f"({summary.actionable_prs} actionable) | {summary.branches_total} branches "
        f"({summary.stale_branches} stale, {summary.diverged_branches} diverged)"
    )

    isolation_groups = _build_isolation_groups(
        [str(r.get("full_name") or "") for r in target_repos],
        all_prs,
        all_branches,
    )
    markdown_summary = render_markdown_summary(
        owner=config.owner,
        generated_at=generated_at,
        summary=summary,
        prs=all_prs,
        branches=all_branches,
        errors=errors,
    )

    return AlertPayload(
        schema_version=SCHEMA_VERSION,
        generated_at=generated_at,
        owner=config.owner,
        subject=subject,
        verdict=verdict,
        summary=summary,
        isolation_groups=isolation_groups,
        prs=tuple(all_prs),
        branches=tuple(all_branches),
        markdown_summary=markdown_summary,
        errors=tuple(errors),
    )


def post_webhook(
    url: str,
    payload: AlertPayload,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[bool, int, str]:
    """POST structured AlertPayload JSON to Zapier/webhook endpoint."""
    _validate_url_scheme(url, ("https", "http"))
    data = json.dumps(payload.to_dict()).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "y-stack-pr-branch-alert/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:  # nosec B310
            return True, int(resp.status), "delivered"
    except urllib.error.HTTPError as exc:
        return False, int(exc.code), f"HTTP {exc.code}"
    except urllib.error.URLError as exc:
        return False, 0, str(exc.reason)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Cloud GitHub PR & Branch Alert scanner")
    parser.add_argument("--owner", default=DEFAULT_OWNER, help="GitHub owner login")
    parser.add_argument("--repos", default="", help="Optional comma-separated repo filter")
    parser.add_argument("--stale-pr-days", type=int, default=DEFAULT_STALE_PR_DAYS)
    parser.add_argument("--stale-branch-days", type=int, default=DEFAULT_STALE_BRANCH_DAYS)
    parser.add_argument("--max-workers", type=int, default=DEFAULT_MAX_WORKERS)
    parser.add_argument("--output-json", default="", help="Path to write JSON alert payload")
    parser.add_argument("--output-md", default="", help="Path to write Markdown summary")
    parser.add_argument(
        "--webhook-url",
        default=os.environ.get("ZAPIER_PR_WEBHOOK_URL", ""),
        help="Webhook URL (defaults to ZAPIER_PR_WEBHOOK_URL env var)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Skip webhook POST")
    parser.add_argument("--no-logs", action="store_true", help="Skip fetching failing job logs")
    parser.add_argument("--fail-on-critical", action="store_true", help="Exit 2 if critical PRs exist")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    repos = tuple(r.strip() for r in args.repos.split(",") if r.strip())

    config = AuditConfig(
        owner=args.owner,
        repos=repos,
        stale_pr_days=args.stale_pr_days,
        stale_branch_days=args.stale_branch_days,
        max_workers=args.max_workers,
        fetch_failing_logs=not args.no_logs,
    )
    client = GitHubClient(token=token)
    payload = run_audit(client, config)

    if args.output_json:
        Path(args.output_json).write_text(
            json.dumps(payload.to_dict(), indent=2),
            encoding="utf-8",
        )
    if args.output_md:
        Path(args.output_md).write_text(payload.markdown_summary, encoding="utf-8")

    print(payload.markdown_summary)

    webhook_url = (args.webhook_url or "").strip()
    if webhook_url and not args.dry_run:
        ok, status, msg = post_webhook(webhook_url, payload)
        print(f"Webhook delivery: ok={ok} status={status} msg={msg}")
        if not ok:
            return 1

    if args.fail_on_critical and (payload.summary.failing_ci_prs > 0 or payload.summary.conflict_prs > 0):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
