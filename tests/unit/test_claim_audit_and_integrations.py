from __future__ import annotations

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import jsonschema
from typer.testing import CliRunner

from git_contribution_analyzer.adapters.mcp.protocol import McpProtocolHandler
from git_contribution_analyzer.adapters.mcp.tools import WorkspaceSandbox, build_readonly_tools
from git_contribution_analyzer.adapters.reporting.audit_markdown import render_audit_markdown
from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.cli.app import app
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.domain.models.claim_audit import ClaimAuditEvidenceRecord
from git_contribution_analyzer.domain.services.claim_audit_rules import (
    audit_markdown_claims,
    extract_draft_claims,
)

ROOT = Path(__file__).parents[2]
AUDIT_SCHEMA = json.loads((ROOT / "schemas/audit/v1.json").read_text(encoding="utf-8"))
runner = CliRunner()


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> None:
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    subprocess.run(["git", *args], cwd=repo, env=run_env, check=True, capture_output=True)


def _commit(repo: Path, rel_path: str, content: str, msg: str, when: str) -> None:
    target = repo / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    _git(repo, "add", rel_path)
    _git(
        repo,
        "commit",
        "-m",
        msg,
        env={
            "GIT_AUTHOR_NAME": "Alice",
            "GIT_AUTHOR_EMAIL": "alice@example.com",
            "GIT_COMMITTER_NAME": "Alice",
            "GIT_COMMITTER_EMAIL": "alice@example.com",
            "GIT_AUTHOR_DATE": when,
            "GIT_COMMITTER_DATE": when,
        },
    )


def test_claim_audit_rules_all_guardrails_and_renderers() -> None:
    draft = (
        "# Resume Draft\n\n"
        "```bash\n"
        "- ignored inside code block 99% [EV-999]\n"
        "```\n\n"
        "- Implemented idempotency lock preventing duplicate charges [checkout:EV-001] [OUT-001]\n"
        "- Reduced checkout P95 latency by 45% across peak load [checkout:EV-001]\n"
        "- Led end-to-end payment architecture redesign [checkout:EV-001]\n"
        "- Shipped experimental circuit breaker [checkout:EV-002]\n"
        "- Refactored billing core [EV-001]\n"
        "- Built quantum router [unknown-repo:EV-001] [OUT-999]\n"
        "- Improved logging formatting across checkout workers\n"
    )
    extracted = extract_draft_claims(draft)
    assert len(extracted) == 7

    records = (
        ClaimAuditEvidenceRecord(
            evidence_id="EV-001",
            repo_key="checkout",
            delivery_statuses=("LANDED",),
            summary="Idempotency lock",
        ),
        ClaimAuditEvidenceRecord(
            evidence_id="EV-002",
            repo_key="checkout",
            delivery_statuses=("AUTHORED_ONLY",),
            summary="Unmerged branch experiment",
        ),
    )
    report = audit_markdown_claims(
        markdown_text=draft,
        scope_mode="PORTFOLIO",
        scope_name="acme-portfolio",
        evidence_records=records,
        known_repos=("checkout",),
        verified_outcome_ids=("OUT-001",),
        outcome_evidence_map={"OUT-001": ("checkout:EV-001",)},
        generated_at=datetime(2026, 12, 2, tzinfo=UTC),
    ).to_schema_dict()

    jsonschema.validate(report, AUDIT_SCHEMA)
    assert report["ok"] is False
    assert report["summary"]["totalClaims"] == 7
    assert report["summary"]["verifiedClaims"] == 1
    assert report["summary"]["warningClaims"] == 1
    assert report["summary"]["blockedClaims"] == 5

    codes = set(report["summary"]["issuesByCode"].keys())
    assert "UNMERGED_OR_REVERTED_EVIDENCE" in codes
    assert "BARE_EVIDENCE_ID" in codes
    assert "UNKNOWN_REPOSITORY" in codes
    assert "UNKNOWN_OUTCOME_ID" in codes
    assert "MISSING_EVIDENCE_CITATION" in codes

    # 无 outcome 绑定时必须拦截 UNVERIFIED_METRIC 与 OVERCLAIMED_LEADERSHIP
    strict_draft = (
        "- Reduced latency by 45% [checkout:EV-001]\n"
        "- 主导了核心支付架构重构 [checkout:EV-001]\n"
    )
    strict_report = audit_markdown_claims(
        markdown_text=strict_draft,
        scope_mode="PORTFOLIO",
        scope_name="acme-portfolio",
        evidence_records=records,
        known_repos=("checkout",),
        verified_outcome_ids=(),
    ).to_schema_dict()
    jsonschema.validate(strict_report, AUDIT_SCHEMA)
    strict_codes = set(strict_report["summary"]["issuesByCode"].keys())
    assert "UNVERIFIED_METRIC" in strict_codes
    assert "OVERCLAIMED_LEADERSHIP" in strict_codes

    for lang in ("zh-CN", "en-US"):
        md = render_audit_markdown(report, language=lang)
        assert "BLOCKED" in md
        html_doc = render_html_report(report, language=lang)
        assert "<!DOCTYPE html>" in html_doc
        assert "claim-audit-rules-v1" in html_doc


def test_cli_audit_and_mcp_gca_audit_claims_end_to_end(tmp_path: Path) -> None:
    repo = tmp_path / "payments-api"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Alice")
    _git(repo, "config", "user.email", "alice@example.com")
    _commit(
        repo,
        "src/payments/lock.py",
        "def lock() -> bool:\n    return True\n",
        "feat(payments): add idempotency lock",
        "2026-06-01T10:00:00+00:00",
    )

    draft_path = tmp_path / "resume.md"
    draft_path.write_text(
        "- Implemented idempotency lock [EV-001]\n"
        "- Reduced P95 latency by 45% [EV-001]\n"
        "- Led entire platform rewrite [EV-999]\n",
        encoding="utf-8",
    )

    html_out = tmp_path / "audit.html"
    res = runner.invoke(
        app,
        [
            "audit",
            str(repo),
            "--file",
            str(draft_path),
            "--format",
            "html",
            "--output",
            str(html_out),
            "--strict",
            "--json",
        ],
    )
    assert res.exit_code == ExitCode.REPORT_ERROR
    envelope = json.loads(res.output)
    assert envelope["command"] == "audit"
    report = envelope["data"]["report"]
    jsonschema.validate(report, AUDIT_SCHEMA)
    assert report["ok"] is False
    assert report["summary"]["verifiedClaims"] == 1
    assert report["summary"]["blockedClaims"] == 2
    assert html_out.is_file()

    # 测试 MCP 工具 gca_audit_claims
    sandbox = WorkspaceSandbox((repo,))
    handler = McpProtocolHandler(build_readonly_tools(sandbox))
    resp = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {
                "name": "gca_audit_claims",
                "arguments": {
                    "markdownText": "- Implemented idempotency lock [EV-001]\n",
                    "language": "en-US",
                },
            },
        }
    )
    assert resp is not None
    assert resp["result"]["isError"] is False
    structured = resp["result"]["structuredContent"]
    assert structured["ok"] is True
    jsonschema.validate(structured["report"], AUDIT_SCHEMA)


def test_ecosystem_plugin_and_registry_manifests_are_valid() -> None:
    server_json = json.loads((ROOT / "packaging/mcp/server.json").read_text(encoding="utf-8"))
    assert server_json["name"] == "io.github.panzerleader/git-contribution-analyzer"
    assert server_json["version"] == "0.9.1"
    assert server_json["packages"][0]["identifier"] == "git-contribution-analyzer"
    assert server_json["packages"][0]["runtimeHint"] == "uvx"

    claude_plugin = json.loads(
        (ROOT / "integrations/claude-plugin/.claude-plugin/plugin.json").read_text(
            encoding="utf-8"
        )
    )
    assert claude_plugin["name"] == "gca-memory"
    assert claude_plugin["version"] == "0.9.1"

    claude_mcp = json.loads(
        (ROOT / "integrations/claude-plugin/.mcp.json").read_text(encoding="utf-8")
    )
    assert claude_mcp["mcpServers"]["gca"]["command"] == "uvx"

    cursor_mcp = json.loads(
        (ROOT / "integrations/cursor/.cursor/mcp.json").read_text(encoding="utf-8")
    )
    assert cursor_mcp["mcpServers"]["gca"]["command"] == "uvx"

    assert (ROOT / "integrations/cursor/.cursor/rules/gca-anti-hallucination.mdc").is_file()
    assert (ROOT / "integrations/claude-plugin/skills/gca-memory/SKILL.md").is_file()
    assert (ROOT / "integrations/agent-skill/SKILL.md").is_file()
    assert (ROOT / "packaging/homebrew/git-contribution-analyzer.rb").is_file()
