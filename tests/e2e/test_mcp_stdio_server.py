from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.use_cases.sync_portfolio import sync_portfolio
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)
from tests.helpers.portfolio_fixture import build_golden_portfolio


def _rpc_call(
    proc: subprocess.Popen[str],
    payload: dict[str, Any],
) -> dict[str, Any]:
    assert proc.stdin is not None
    assert proc.stdout is not None
    proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
    proc.stdin.flush()
    line = proc.stdout.readline()
    assert line, "MCP stdio server exited unexpectedly without responding"
    parsed: dict[str, Any] = json.loads(line)
    return parsed


def test_mcp_stdio_server_subprocess_all_six_tools(tmp_path: Path) -> None:
    fixture = build_golden_portfolio(tmp_path)
    portfolio_dir = fixture.portfolio_dir
    store = FilePortfolioStore(portfolio_dir)
    store.save_manifest(
        PortfolioManifest(
            name="mcp-portfolio",
            repositories=(
                PortfolioRepoSpec("platform-api", "core-platform", "../repos/platform-api", "main"),
                PortfolioRepoSpec(
                    "billing-service",
                    "commerce",
                    "../repos/billing-service",
                    "main",
                ),
            ),
            identities=(
                PortfolioIdentityRule(
                    canonical_name="Alice",
                    canonical_email="alice@example.com",
                    aliases=(PortfolioIdentityAlias(email="alice-personal@example.org"),),
                ),
            ),
        )
    )
    sync_portfolio(portfolio_dir)

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "git_contribution_analyzer.cli.app",
            "serve",
            "--mcp",
            "--workspace",
            str(tmp_path),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
    )
    try:
        # 1. Handshake & tools/list
        init_res = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26"},
            },
        )
        assert init_res["result"]["protocolVersion"] == "2025-03-26"
        assert proc.stdin is not None
        proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
        )
        proc.stdin.flush()

        tools_res = _rpc_call(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {tool["name"] for tool in tools_res["result"]["tools"]}
        assert len(names) == 13
        assert "gca_get_insights" in names
        assert {
            "gca_workspace_overview",
            "gca_portfolio_status",
            "gca_portfolio_summary",
            "gca_get_evidence",
            "gca_generate_recap",
            "gca_generate_portfolio_resume",
            "gca_verify_citations",
            "gca_audit_claims",
            "gca_list_outcomes",
            "gca_generate_brag",
            "gca_generate_wrapped",
            "gca_generate_spotlight",
        }.issubset(names)

        # Prompts and resources capability check
        prompts_res = _rpc_call(proc, {"jsonrpc": "2.0", "id": 21, "method": "prompts/list"})
        prompt_names = {p["name"] for p in prompts_res["result"]["prompts"]}
        assert {"standup-recap", "weekly-report", "brag-doc", "audit-resume-claims"}.issubset(
            prompt_names
        )
        resources_res = _rpc_call(proc, {"jsonrpc": "2.0", "id": 22, "method": "resources/list"})
        resource_uris = {r["uri"] for r in resources_res["result"]["resources"]}
        assert "gca://workspace/overview" in resource_uris
        assert "gca://workspace/outcomes-template" in resource_uris

        # 2. Tool 1: gca_portfolio_status
        status_res = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "gca_portfolio_status",
                    "arguments": {"portfolioDir": str(portfolio_dir)},
                },
            },
        )
        assert status_res["result"]["isError"] is False
        status_data = status_res["result"]["structuredContent"]
        assert status_data["portfolioName"] == "mcp-portfolio"
        assert status_data["initializedRepositories"] == 2
        assert str(tmp_path) not in status_res["result"]["content"][0]["text"]

        # 3. Tool 2: gca_portfolio_summary (verifies email redaction)
        sum_res = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "gca_portfolio_summary",
                    "arguments": {"portfolioDir": str(portfolio_dir), "person": "Alice"},
                },
            },
        )
        assert sum_res["result"]["isError"] is False
        sum_text = sum_res["result"]["content"][0]["text"]
        assert "alice@example.com" not in sum_text
        assert "alice-personal@example.org" not in sum_text
        sum_report = sum_res["result"]["structuredContent"]["report"]
        assert sum_report["totals"]["commits"] == 4
        assert sum_report["totals"]["deliveredCommits"] == 3
        assert sum_report["totals"]["authoredOnlyCommits"] == 1

        # 4. Tool 3: gca_get_evidence (portfolio & single repo)
        ev_res = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "gca_get_evidence",
                    "arguments": {
                        "targetDir": str(portfolio_dir),
                        "query": "platform-api",
                        "limit": 10,
                    },
                },
            },
        )
        assert ev_res["result"]["isError"] is False
        ev_data = ev_res["result"]["structuredContent"]
        assert ev_data["scope"] == "PORTFOLIO"
        assert ev_data["totalMatched"] >= 1
        first_ev_id = ev_data["evidence"][0]["evidenceId"]
        assert first_ev_id.startswith("platform-api:EV-")

        single_ev_res = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "gca_get_evidence",
                    "arguments": {
                        "targetDir": str(fixture.repos["platform-api"]),
                        "evidenceId": first_ev_id.split(":")[-1],
                    },
                },
            },
        )
        assert single_ev_res["result"]["isError"] is False
        assert single_ev_res["result"]["structuredContent"]["scope"] == "REPOSITORY"
        assert single_ev_res["result"]["structuredContent"]["totalMatched"] >= 1

        # 5. Tool 4: gca_generate_recap (portfolio & single repo)
        recap_res = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "gca_generate_recap",
                    "arguments": {
                        "targetDir": str(portfolio_dir),
                        "person": "Alice",
                        "since": "2026-02-01",
                        "until": "2026-02-28",
                        "language": "zh-CN",
                    },
                },
            },
        )
        assert recap_res["result"]["isError"] is False
        recap_data = recap_res["result"]["structuredContent"]
        assert recap_data["report"]["totals"]["commits"] == 3
        assert "platform-api:EV-" in recap_data["markdown"]

        single_recap_res = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "tools/call",
                "params": {
                    "name": "gca_generate_recap",
                    "arguments": {
                        "targetDir": str(fixture.repos["platform-api"]),
                        "person": "alice@example.com",
                        "since": "2026-02-01",
                        "until": "2026-02-28",
                    },
                },
            },
        )
        assert single_recap_res["result"]["isError"] is False
        assert single_recap_res["result"]["structuredContent"]["report"]["totals"]["commits"] == 3

        # 6. Tool 5: gca_generate_portfolio_resume
        resume_res = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {
                    "name": "gca_generate_portfolio_resume",
                    "arguments": {
                        "portfolioDir": str(portfolio_dir),
                        "person": "Alice",
                        "targetRole": "Senior Backend Engineer",
                        "language": "zh-CN",
                    },
                },
            },
        )
        assert resume_res["result"]["isError"] is False
        resume_data = resume_res["result"]["structuredContent"]
        assert "alice@example.com" not in resume_data["markdown"]

        # 7. Tool 6: gca_verify_citations (valid vs hallucinated bare EV)
        valid_verify = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {
                    "name": "gca_verify_citations",
                    "arguments": {
                        "portfolioDir": str(portfolio_dir),
                        "markdownText": f"- Delivered core router [{first_ev_id}]",
                        "runId": resume_data["runId"],
                    },
                },
            },
        )
        assert valid_verify["result"]["isError"] is False
        assert valid_verify["result"]["structuredContent"]["ok"] is True

        bad_verify = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "gca_verify_citations",
                    "arguments": {
                        "portfolioDir": str(portfolio_dir),
                        "markdownText": "- Claimed work [EV-001] and [platform-api:EV-999]",
                    },
                },
            },
        )
        assert bad_verify["result"]["isError"] is False
        bad_data = bad_verify["result"]["structuredContent"]
        assert bad_data["ok"] is False
        assert len(bad_data["issues"]) >= 2

        # 8. Out-of-workspace path refusal in live subprocess
        denied = _rpc_call(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {
                    "name": "gca_portfolio_status",
                    "arguments": {"portfolioDir": str(tmp_path.parent)},
                },
            },
        )
        assert denied["result"]["isError"] is True
        assert "Access denied" in denied["result"]["content"][0]["text"]
    finally:
        if proc.stdin is not None:
            proc.stdin.close()
        proc.wait(timeout=10)
    assert proc.returncode == 0
