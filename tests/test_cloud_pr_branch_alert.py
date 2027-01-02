"""Unit and integration tests for scripts/cloud_pr_branch_alert.py."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import cloud_pr_branch_alert as alert

NOW = datetime(2027, 1, 2, 12, 0, 0, tzinfo=UTC)


def _pr_payload(
    *,
    number: int = 1,
    title: str = "feat: add feature",
    author: str = "yashh-stack",
    draft: bool = False,
    mergeable: bool | None = True,
    mergeable_state: str = "clean",
    created_at: str = "2027-01-01T10:00:00Z",
    updated_at: str = "2027-01-02T10:00:00Z",
    requested_reviewers: list[dict[str, Any]] | None = None,
    additions: int = 20,
    deletions: int = 5,
    changed_files: int = 2,
    head_ref: str = "feat/test",
    base_ref: str = "main",
) -> dict[str, Any]:
    return {
        "number": number,
        "title": title,
        "html_url": f"https://github.com/yashh-stack/y-stack/pull/{number}",
        "user": {"login": author},
        "draft": draft,
        "mergeable": mergeable,
        "mergeable_state": mergeable_state,
        "created_at": created_at,
        "updated_at": updated_at,
        "requested_reviewers": requested_reviewers or [],
        "requested_teams": [],
        "additions": additions,
        "deletions": deletions,
        "changed_files": changed_files,
        "head": {"ref": head_ref, "sha": "abc123"},
        "base": {"ref": base_ref},
    }


def test_pr_classification_failing_ci_and_conflicts() -> None:
    failing_job = alert.FailingJob(
        name="pytest",
        conclusion="failure",
        html_url="https://github.com/yashh-stack/y-stack/actions/runs/1",
        summary="1 failed",
        log_tail="AssertionError: expected 200",
    )
    pr = alert.classify_pr(
        repo="yashh-stack/traceops-ai",
        pr_data=_pr_payload(
            number=42,
            mergeable=False,
            mergeable_state="dirty",
            additions=900,
            deletions=200,
            changed_files=25,
        ),
        ci_status=alert.CIStatus.FAILING.value,
        failing_jobs=(failing_job,),
        now=NOW,
        stale_pr_days=7,
    )
    assert pr.severity == alert.Severity.CRITICAL.value
    assert pr.has_conflicts is True
    assert pr.ci_status == "failing"
    assert pr.size_bucket == "XL"
    assert pr.isolation_group == "traceops-ai"
    assert {"failing_ci", "merge_conflict", "large_pr"}.issubset(set(pr.labels))


def test_pr_classification_stale_draft_and_bot() -> None:
    stale_pr = alert.classify_pr(
        repo="yashh-stack/y-stack",
        pr_data=_pr_payload(
            number=7,
            author="dependabot[bot]",
            draft=False,
            updated_at="2026-12-20T00:00:00Z",
        ),
        ci_status=alert.CIStatus.PASSING.value,
        failing_jobs=(),
        now=NOW,
        stale_pr_days=7,
    )
    assert stale_pr.is_bot is True
    assert stale_pr.is_stale is True
    assert stale_pr.stale_days == 13
    assert stale_pr.severity == alert.Severity.MEDIUM.value
    assert "stale" in stale_pr.labels
    assert "bot_pr" in stale_pr.labels
    assert "ready_to_merge" in stale_pr.labels

    draft_pr = alert.classify_pr(
        repo="yashh-stack/y-stack",
        pr_data=_pr_payload(number=8, draft=True),
        ci_status=alert.CIStatus.PENDING.value,
        failing_jobs=(),
        now=NOW,
        stale_pr_days=7,
    )
    assert draft_pr.is_draft is True
    assert draft_pr.severity == alert.Severity.LOW.value
    assert "draft" in draft_pr.labels


def test_branch_classification_stale_behind_ahead_diverged_orphan() -> None:
    stale_orphan = alert.classify_branch(
        repo="yashh-stack/aerobaori-os",
        name="exp/old-sensor",
        is_default=False,
        sha="deadbeef",
        protected=False,
        required_checks=(),
        last_commit_iso="2026-12-01T00:00:00Z",
        ahead_by=3,
        behind_by=25,
        compare_status="diverged",
        has_open_pr=False,
        now=NOW,
        stale_branch_days=14,
        diverge_force_push_threshold=20,
    )
    assert stale_orphan.isolation_group == "aerobaori-os"
    assert stale_orphan.is_stale is True
    assert stale_orphan.orphan_risk is True
    assert stale_orphan.force_push_risk is True
    assert stale_orphan.severity == alert.Severity.HIGH.value
    assert {"stale", "behind", "ahead", "diverged", "orphan", "force_push_risk"}.issubset(
        set(stale_orphan.labels)
    )

    unprotected_main = alert.classify_branch(
        repo="yashh-stack/traceops-sre-engine",
        name="main",
        is_default=True,
        sha="cafebabe",
        protected=False,
        required_checks=(),
        last_commit_iso=None,
        ahead_by=0,
        behind_by=0,
        compare_status="identical",
        has_open_pr=False,
        now=NOW,
        stale_branch_days=14,
        diverge_force_push_threshold=20,
    )
    assert unprotected_main.isolation_group == "traceops-sre-engine"
    assert unprotected_main.protection_missing is True
    assert unprotected_main.severity == alert.Severity.HIGH.value
    assert "unprotected_default" in unprotected_main.labels


def test_repo_isolation_groups_never_mix() -> None:
    assert alert.classify_isolation_group("yashh-stack/traceops-ai") == "traceops-ai"
    assert alert.classify_isolation_group("yashh-stack/traceops-sre-engine") == "traceops-sre-engine"
    assert alert.classify_isolation_group("yashh-stack/AeroBaori-OS") == "aerobaori-os"
    assert alert.classify_isolation_group("yashh-stack/y-stack") == "y-stack"


def test_rate_limit_budget_guard() -> None:
    client = alert.GitHubClient(token="dummy", rate_limit_reserve=20)
    client._rate_remaining = 10
    client._rate_reset_epoch = 1799999999
    with pytest.raises(alert.RateLimitError):
        client.get_json("/users/yashh-stack/repos")


def test_webhook_payload_validation_and_post() -> None:
    summary = alert.AlertSummary(
        repos_scanned=1,
        open_prs_total=1,
        actionable_prs=1,
        failing_ci_prs=1,
        conflict_prs=0,
        stale_prs=0,
        draft_prs=0,
        branches_total=2,
        stale_branches=1,
        behind_branches=1,
        ahead_branches=1,
        diverged_branches=1,
        orphan_branches=1,
        force_push_risk_branches=0,
        unprotected_default_branches=1,
    )
    payload = alert.AlertPayload(
        schema_version=alert.SCHEMA_VERSION,
        generated_at="2027-01-02T12:00:00Z",
        owner="yashh-stack",
        subject="[PR/Branch Alert] @yashh-stack: 1 actionable PRs",
        verdict="1 repos | 1 open PRs (1 actionable)",
        summary=summary,
        isolation_groups={},
        prs=(),
        branches=(),
        markdown_summary="# GitHub PR & Branch Alert — @yashh-stack",
    )
    as_dict = payload.to_dict()
    assert as_dict["schema_version"] == "1.0.0"
    assert as_dict["summary"]["failing_ci_prs"] == 1
    assert "markdown_summary" in as_dict

    with pytest.raises(ValueError):
        alert.post_webhook("file:///etc/passwd", payload)

    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.__enter__.return_value = mock_resp
    mock_resp.__exit__.return_value = False

    with patch("urllib.request.urlopen", return_value=mock_resp) as mock_open:
        ok, status, msg = alert.post_webhook("https://hooks.zapier.com/hooks/catch/123/abc/", payload)
        assert ok is True
        assert status == 200
        assert msg == "delivered"
        req_sent = mock_open.call_args[0][0]
        assert req_sent.get_header("Content-type") == "application/json"
        decoded = json.loads(req_sent.data.decode("utf-8"))
        assert decoded["owner"] == "yashh-stack"


def test_end_to_end_run_audit_mocked() -> None:
    fake_client = MagicMock(spec=alert.GitHubClient)
    fake_client.token = "ghp_test"

    def fake_get_paginated(path: str, per_page: int = 100, max_pages: int = 5) -> list[dict[str, Any]]:
        if "repos?" in path:
            return [
                {"full_name": "yashh-stack/traceops-ai", "default_branch": "main", "archived": False, "fork": False},
                {"full_name": "yashh-stack/AeroBaori-OS", "default_branch": "main", "archived": False, "fork": False},
            ]
        if path.endswith("/pulls?state=open"):
            if "traceops-ai" in path:
                return [{"number": 10}]
            return []
        if path.endswith("/branches"):
            if "traceops-ai" in path:
                return [
                    {"name": "main", "commit": {"sha": "111"}, "protected": True},
                    {"name": "feat/fix", "commit": {"sha": "222"}, "protected": False},
                ]
            return [{"name": "main", "commit": {"sha": "333"}, "protected": False}]
        return []

    def fake_get_json(path: str) -> Any:
        if path == "/repos/yashh-stack/traceops-ai/pulls/10":
            return _pr_payload(number=10, head_ref="feat/fix", mergeable=True, mergeable_state="clean")
        if "/check-runs" in path:
            return {"check_runs": [{"id": 99, "name": "ci", "status": "completed", "conclusion": "failure", "html_url": "https://example.com/job/99", "output": {"summary": "boom"}}]}
        if path.endswith("/status"):
            return {"statuses": []}
        if path.endswith("/protection"):
            return {"required_status_checks": {"contexts": ["ci"]}}
        if "/commits/222" in path:
            return {"commit": {"committer": {"date": "2026-12-10T00:00:00Z"}}}
        if "/compare/" in path:
            return {"ahead_by": 2, "behind_by": 1, "status": "diverged"}
        return {}

    fake_client.get_paginated.side_effect = fake_get_paginated
    fake_client.get_json.side_effect = fake_get_json
    fake_client.request_raw.return_value = (200, "line1\nFAILED test_x")

    payload = alert.run_audit(fake_client, alert.AuditConfig(owner="yashh-stack"), now=NOW)
    assert payload.summary.repos_scanned == 2
    assert payload.summary.open_prs_total == 1
    assert payload.summary.failing_ci_prs == 1
    assert payload.summary.unprotected_default_branches == 1
    assert "traceops-ai" in payload.isolation_groups
    assert "aerobaori-os" in payload.isolation_groups
    assert payload.prs[0].failing_jobs[0].log_tail == "line1\nFAILED test_x"
    assert "Actionable Open PRs (1)" in payload.markdown_summary
