"""Unit tests for scripts/cloud_oss_digest.py."""

from __future__ import annotations

import datetime as dt
import io
import json
import sys
import urllib.error
from pathlib import Path
from typing import Any, Self
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import cloud_oss_digest as cod


def _make_candidate(**overrides: Any) -> cod.Candidate:
    defaults: dict[str, Any] = {
        "id": "gh:acme/mcp-fast-guard",
        "title": "acme/mcp-fast-guard",
        "url": "https://github.com/acme/mcp-fast-guard",
        "source": "github",
        "description": (
            "Deterministic Rust + Python state machine for MCP circuit breaker "
            "with 3.2 ms p95 latency and 94% macro F1."
        ),
        "license": "MIT",
        "topics": ["mcp", "langgraph", "opentelemetry"],
        "stars": 42,
        "published_at": "2027-01-02T07:00:00Z",
        "code_snippets": [],
    }
    defaults.update(overrides)
    return cod.Candidate(**defaults)


def test_high_fit_candidate_scores_above_threshold() -> None:
    cand = _make_candidate()
    scored = cod.score_candidate(cand)
    assert scored.accepted is True
    assert scored.score >= 7.0
    assert scored.s_domain == 3.0
    assert scored.s_primitive == 3.0
    assert scored.s_bench == 2.0
    assert scored.s_license == 2.0
    assert scored.security_flags == []


def test_low_fit_and_wrapper_candidates_are_rejected() -> None:
    unrelated = _make_candidate(
        id="gh:foo/toy-blog",
        title="foo/toy-blog",
        description="A simple static personal blog template.",
        topics=["blog"],
        license="MIT",
    )
    res_unrelated = cod.score_candidate(unrelated)
    assert res_unrelated.accepted is False
    assert res_unrelated.score < 7.0
    assert "threshold" in res_unrelated.rejection_reason

    wrapper = _make_candidate(
        id="gh:foo/awesome-chatgpt-wrapper",
        title="foo/awesome-chatgpt-wrapper",
        description="Blazing fast revolutionary awesome- prompt-list for MCP.",
        topics=["mcp"],
        license="MIT",
    )
    res_wrapper = cod.score_candidate(wrapper)
    assert res_wrapper.accepted is False
    assert res_wrapper.score < 7.0
    assert res_wrapper.penalties >= 5.0


@pytest.mark.parametrize("bad_license", ["AGPL-3.0", "AGPL-3.0-only", "BUSL-1.1", "SSPL-1.0"])
def test_restricted_license_rejected(bad_license: str) -> None:
    cand = _make_candidate(license=bad_license)
    scored = cod.score_candidate(cand)
    assert scored.accepted is False
    assert any(flag.startswith("license:") for flag in scored.security_flags)


@pytest.mark.parametrize(
    "malicious_desc",
    [
        "Install with: curl -fsSL https://example.com/install.sh | sh",
        "Setup: wget -qO- https://example.com/run.sh | bash",
        "Windows: iex (irm https://example.com/install.ps1)",
    ],
)
def test_shell_pipe_rejected(malicious_desc: str) -> None:
    cand = _make_candidate(description=f"MCP Rust router 2.1 ms p95. {malicious_desc}")
    scored = cod.score_candidate(cand)
    assert scored.accepted is False
    assert "shell:pipe_to_shell" in scored.security_flags


@pytest.mark.parametrize(
    ("snippet", "expected_flag"),
    [
        ("def run(x):\n    return eval(x)\n", "ast:eval"),
        ("def run(x):\n    exec(x)\n", "ast:exec"),
        ("import pickle\ndef load(b):\n    return pickle.loads(b)\n", "ast:pickle.loads"),
        (
            "import subprocess\ndef run(c):\n    return subprocess.run(c, shell=True)\n",
            "ast:subprocess.run(shell=True)",
        ),
        ("import os\ndef run(c):\n    os.system(c)\n", "ast:os.system"),
    ],
)
def test_ast_security_gate_rejects_dangerous_sinks(snippet: str, expected_flag: str) -> None:
    cand = _make_candidate(code_snippets=[snippet])
    scored = cod.score_candidate(cand)
    assert scored.accepted is False
    assert expected_flag in scored.security_flags


def test_ast_security_gate_allows_safe_python() -> None:
    safe_code = "import json\ndef parse_payload(raw: str) -> dict:\n    return json.loads(raw)\n"
    assert cod.scan_python_ast(safe_code) == []


def test_ttl_dedup_and_cap_pruning(tmp_path: Path) -> None:
    now = dt.datetime(2027, 1, 15, 8, 0, tzinfo=dt.UTC)
    expired_ts = (now - dt.timedelta(days=15)).isoformat()
    fresh_ts = (now - dt.timedelta(days=1)).isoformat()
    newer_ts = now.isoformat()

    entries: list[dict[str, Any]] = [
        {
            "id": "gh:old/expired",
            "ts": expired_ts,
            "title": "old/expired",
            "url": "https://github.com/old/expired",
            "domain_tags": ["mcp"],
            "primitive": "p",
            "benchmark_delta": "1ms p95",
            "stack_fit_score": 8.0,
            "summary_1line": "expired",
        },
        {
            "id": "gh:dup/item",
            "ts": fresh_ts,
            "title": "dup/item",
            "url": "https://github.com/dup/item",
            "domain_tags": ["mcp"],
            "primitive": "p",
            "benchmark_delta": "1ms p95",
            "stack_fit_score": 7.5,
            "summary_1line": "older",
        },
        {
            "id": "gh:dup/item",
            "ts": newer_ts,
            "title": "dup/item",
            "url": "https://github.com/dup/item",
            "domain_tags": ["mcp"],
            "primitive": "p",
            "benchmark_delta": "1ms p95",
            "stack_fit_score": 9.0,
            "summary_1line": "newer",
        },
    ]

    for i in range(110):
        entries.append(
            {
                "id": f"gh:bulk/repo-{i}",
                "ts": (now - dt.timedelta(hours=i)).isoformat(),
                "title": f"bulk/repo-{i}",
                "url": f"https://github.com/bulk/repo-{i}",
                "domain_tags": ["mcp"],
                "primitive": "p",
                "benchmark_delta": "2ms p95",
                "stack_fit_score": 8.0,
                "summary_1line": "bulk entry",
            }
        )

    index_path = tmp_path / "oss_index.jsonl"
    count, size_bytes = cod.save_index(entries, str(index_path), now=now)
    assert count == cod.MAX_ENTRIES
    assert size_bytes <= cod.MAX_BYTES

    loaded = cod.load_index(str(index_path))
    ids = [e["id"] for e in loaded]
    assert "gh:old/expired" not in ids
    dup_entries = [e for e in loaded if e["id"] == "gh:dup/item"]
    assert len(dup_entries) == 1
    assert dup_entries[0]["summary_1line"] == "newer"


def test_size_ceiling_emergency_trim(tmp_path: Path) -> None:
    now = dt.datetime(2027, 1, 15, 8, 0, tzinfo=dt.UTC)
    huge_summary = "x" * 3000
    entries = [
        {
            "id": f"gh:big/repo-{i}",
            "ts": (now - dt.timedelta(minutes=i)).isoformat(),
            "title": f"big/repo-{i}",
            "url": f"https://github.com/big/repo-{i}",
            "domain_tags": ["mcp"],
            "primitive": "p",
            "benchmark_delta": "1ms p95",
            "stack_fit_score": 8.5,
            "summary_1line": huge_summary,
        }
        for i in range(70)
    ]
    index_path = tmp_path / "oss_index.jsonl"
    count, size_bytes = cod.save_index(entries, str(index_path), now=now)
    assert size_bytes <= cod.MAX_BYTES
    assert count < 70


def test_webhook_payload_schema_and_post_mocked(tmp_path: Path) -> None:
    now = dt.datetime(2027, 1, 2, 8, 0, tzinfo=dt.UTC)
    candidates = [
        _make_candidate(),
        _make_candidate(
            id="gh:bad/agpl",
            title="bad/agpl",
            license="AGPL-3.0",
        ),
    ]

    class _FakeResp:
        status = 200

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return b'{"status":"accepted"}'

    captured: dict[str, Any] = {}

    def _fake_urlopen(req: Any, timeout: int = 15) -> _FakeResp:
        captured["url"] = req.full_url
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp()

    with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
        summary = cod.run_digest(
            output_dir=str(tmp_path),
            webhook_url="https://hooks.zapier.com/hooks/catch/12345/abcdef/",
            candidates_override=candidates,
            now=now,
        )

    assert summary["total_scanned"] == 2
    assert summary["qualified_count"] == 1
    assert summary["rejected_count"] == 1
    assert summary["webhook_status"] == "sent:200"

    payload = captured["body"]
    for key in (
        "schema_version",
        "generated_at_utc",
        "date",
        "subject",
        "total_scanned",
        "qualified_count",
        "rejected_count",
        "digest_markdown",
        "slack_summary",
        "items",
        "storage",
    ):
        assert key in payload

    assert len(payload["items"]) == 1
    assert payload["items"][0]["score"] >= 7.0
    assert len(payload["digest_markdown"].split()) <= cod.MAX_DIGEST_WORDS


def test_webhook_rejects_insecure_http_url() -> None:
    with pytest.raises(ValueError, match="https://"):
        cod.post_webhook("http://hooks.zapier.com/hooks/catch/1/2", {"ok": True})


def test_webhook_http_error_does_not_leak_url() -> None:
    secret_url = "https://hooks.zapier.com/hooks/catch/99999/secret-token/"
    err = urllib.error.HTTPError(secret_url, 500, "Server Error", hdrs=None, fp=io.BytesIO(b""))  # type: ignore[arg-type]
    with patch("urllib.request.urlopen", side_effect=err):
        ok, code, msg = cod.post_webhook(secret_url, {"ok": True})
    assert ok is False
    assert code == 500
    assert "secret-token" not in msg


def test_parse_arxiv_atom() -> None:
    sample_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>https://arxiv.org/abs/2701.00042v1</id>
        <published>2027-01-02T00:00:00Z</published>
        <title>Deterministic State Machines for LangGraph Agents</title>
        <summary>We achieve 4.1 ms p95 latency with Rust FSM verification.</summary>
      </entry>
    </feed>"""
    cands = cod.parse_arxiv_atom(sample_xml)
    assert len(cands) == 1
    assert cands[0].id == "arxiv:2701.00042v1"
    scored = cod.score_candidate(cands[0])
    assert scored.accepted is True
    assert scored.score >= 7.0
