from __future__ import annotations

import json
import subprocess
import threading
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import jsonschema
import pytest
from typer.testing import CliRunner

from git_contribution_analyzer.adapters.llm.gemini import GeminiProvider
from git_contribution_analyzer.adapters.llm.gemini_cli import GeminiCliProvider
from git_contribution_analyzer.adapters.llm.registry import (
    build_provider,
    provider_descriptors,
)
from git_contribution_analyzer.adapters.mcp.http_server import (
    create_http_mcp_server,
    validate_loopback_host,
)
from git_contribution_analyzer.adapters.mcp.protocol import McpProtocolHandler
from git_contribution_analyzer.adapters.mcp.tools import WorkspaceSandbox, build_readonly_tools
from git_contribution_analyzer.adapters.workspace.config import LlmConfig
from git_contribution_analyzer.application.ports.llm import LlmTask
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.application.use_cases.map_identity import map_identity
from git_contribution_analyzer.cli.app import app
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.insights import InsightsCommitInput
from git_contribution_analyzer.domain.services.claim_audit_rules import (
    build_safe_revision_suggestions,
)
from git_contribution_analyzer.domain.services.insights_rules import compute_repository_insights
from tests.helpers.git_repo_builder import GitRepoBuilder

ROOT = Path(__file__).parents[2]
runner = CliRunner()


def test_churn_signals_v1_detects_short_term_rework_without_touching_difficulty() -> None:
    base = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    commits = (
        InsightsCommitInput(
            commit_hash="c1",
            author_key="alice",
            body="",
            is_merge=False,
            delivery_status="LANDED",
            paths=("src/core/engine.py", "src/core/stable.py"),
            authored_at=base,
        ),
        InsightsCommitInput(
            commit_hash="c2",
            author_key="alice",
            body="",
            is_merge=False,
            delivery_status="LANDED",
            paths=("src/core/engine.py",),
            authored_at=base + timedelta(days=3),  # 14 天内短期返工
        ),
        InsightsCommitInput(
            commit_hash="c3",
            author_key="bob",
            body="",
            is_merge=False,
            delivery_status="RELEASED",
            paths=("src/core/engine.py",),
            authored_at=base + timedelta(days=30),  # 超过 14 天不计入短期返工
        ),
    )
    report = compute_repository_insights(
        commits,
        repository_name="churn-repo",
        language="en-US",
        churn_window_days=14,
    ).to_schema_dict()

    schema = json.loads((ROOT / "schemas/insights/v2.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance=report, schema=schema)

    churn = report["churn"]
    assert churn["evaluatedFileTouches"] == 4
    assert churn["shortTermChurnTouches"] == 1
    assert churn["churnRatio"] == 0.25
    assert churn["stableDeliveryRatio"] == 0.75
    assert churn["hotChurnPaths"][0]["path"] == "src/core/engine.py"
    assert churn["hotChurnPaths"][0]["shortTermChurnTouches"] == 1


def test_gemini_http_and_cli_providers_and_registry() -> None:
    ids = [item.provider_id for item in provider_descriptors()]
    assert "gemini" in ids
    assert "gemini-cli" in ids

    captured_headers: dict[str, str] = {}
    captured_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        captured_headers.update(dict(request.headers))
        if request.method == "GET":
            return httpx.Response(200, json={"models": []})
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": '{"summary": "Verified deterministic output"}'}]
                        }
                    }
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    provider = GeminiProvider(
        model="gemini-2.5-flash",
        base_url="https://generativelanguage.googleapis.com",
        api_key="test-gemini-secret",
        transport=transport,
    )
    task = LlmTask(
        task_id="summary",
        prompt_version="v1",
        schema_version="1.0",
        system_prompt="Return strict JSON.",
        user_prompt="Summarize.",
        output_schema={"type": "object", "required": ["summary"]},
        allowed_evidence_ids=("EV-001",),
    )
    response = provider.complete(task)
    assert response.content == {"summary": "Verified deterministic output"}
    # 密钥严禁出现在 URL 中, 仅通过请求头传递
    assert all("test-gemini-secret" not in u for u in captured_urls)
    assert captured_headers.get("x-goog-api-key") == "test-gemini-secret"
    assert provider.health_check() is True

    # Registry 校验
    built_http = build_provider(
        LlmConfig(enabled=True, provider="gemini", model="gemini-2.5-flash"),
        environ={"GCA_LLM_API_KEY": "env-key-only"},
    )
    assert isinstance(built_http, GeminiProvider)

    built_cli = build_provider(
        LlmConfig(enabled=True, provider="gemini-cli", model="gemini-2.5-pro"),
        environ={},
    )
    assert isinstance(built_cli, GeminiCliProvider)
    cmd = built_cli._build_command(task, Path("."))
    assert "--output-format" in cmd and "json" in cmd
    extracted = built_cli._extract_output(
        subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=json.dumps({"response": {"ok": True}}),
            stderr="",
        ),
        Path("."),
    )
    assert json.loads(extracted) == {"ok": True}


def test_mcp_loopback_http_server_security_and_roundtrip(tmp_path: Path) -> None:
    assert validate_loopback_host("127.0.0.1") == "127.0.0.1"
    assert validate_loopback_host("localhost") == "localhost"
    with pytest.raises(ConfigurationError, match="loopback hosts"):
        validate_loopback_host("0.0.0.0")

    bad_cli = runner.invoke(
        app,
        [
            "serve",
            "--mcp",
            "--transport",
            "http",
            "--host",
            "0.0.0.0",
            "--workspace",
            str(tmp_path),
        ],
    )
    assert bad_cli.exit_code == ExitCode.WORKSPACE_ERROR

    repo_path = tmp_path / "http-mcp-repo"
    builder = GitRepoBuilder.create(repo_path)
    builder.commit_text(
        "src/app.py",
        "x = 1\n",
        "feat: init",
        name="Alice",
        email="alice@example.com",
    )
    init_project(repo_path)
    index_repository(repo_path, full_rebuild=True)

    server = create_http_mcp_server((repo_path,), host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as resp:
            assert resp.status == 200
            health = json.loads(resp.read().decode("utf-8"))
            assert health["status"] == "ok"
            assert health["readOnly"] is True

        rpc_body = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        ).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/mcp",
            data=rpc_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 200
            payload = json.loads(resp.read().decode("utf-8"))
            assert len(payload["result"]["tools"]) == 13
            assert payload["result"]["tools"][0]["annotations"]["readOnlyHint"] is True

        with pytest.raises(urllib.error.HTTPError) as exc_404:
            urllib.request.urlopen(
                urllib.request.Request(
                    f"http://127.0.0.1:{port}/unknown",
                    data=b"{}",
                    method="POST",
                ),
                timeout=5,
            )
        assert exc_404.value.code == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_outcome_init_batch_import_forge_snapshot_and_audit_suggestions(tmp_path: Path) -> None:
    repo_path = tmp_path / "outcomes-audit-repo"
    builder = GitRepoBuilder.create(repo_path)
    builder.commit_text(
        "src/checkout.py",
        "def pay() -> bool:\n    return True\n",
        "feat(checkout): add idempotent guard",
        name="Alice",
        email="alice@example.com",
    )
    init_project(repo_path)
    index_repository(repo_path, full_rebuild=True)
    map_identity(
        repo_path,
        name="Alice",
        email="alice@example.com",
        person_name="Alice",
        person_email="alice@example.com",
    )
    analysis = analyze_contributions(
        repo_path,
        person_selector="alice@example.com",
        llm_provider=None,
    )
    ev_id = str(analysis["evidence"][0]["id"])

    # 1. outcome init 模板与防覆盖保护
    custom_outcomes = tmp_path / "outcomes.yml"
    init_res = runner.invoke(
        app,
        ["outcome", "init", str(repo_path), "--outcomes", str(custom_outcomes), "--json"],
    )
    assert init_res.exit_code == ExitCode.SUCCESS, init_res.output
    assert custom_outcomes.is_file()
    dup_init = runner.invoke(
        app,
        ["outcome", "init", str(repo_path), "--outcomes", str(custom_outcomes)],
    )
    assert dup_init.exit_code == ExitCode.WORKSPACE_ERROR

    # 2. Markdown 批量导入 + 幂等去重
    md_import = tmp_path / "notes.md"
    md_import.write_text(
        f"- Cut checkout P95 latency from 400ms to 150ms [{ev_id}] #performance #reliability\n"
        f"- Eliminated duplicate webhook retries [{ev_id}] #payments\n",
        encoding="utf-8",
    )
    imp_1 = runner.invoke(
        app,
        [
            "outcome",
            "import",
            str(repo_path),
            "--file",
            str(md_import),
            "--verified-by",
            "tech-lead",
            "--outcomes",
            str(custom_outcomes),
            "--json",
        ],
    )
    assert imp_1.exit_code == ExitCode.SUCCESS, imp_1.output
    assert json.loads(imp_1.output)["data"]["importedCount"] == 2

    imp_2 = runner.invoke(
        app,
        [
            "outcome",
            "import",
            str(repo_path),
            "--file",
            str(md_import),
            "--verified-by",
            "tech-lead",
            "--outcomes",
            str(custom_outcomes),
            "--json",
        ],
    )
    assert imp_2.exit_code == ExitCode.SUCCESS
    assert json.loads(imp_2.output)["data"]["importedCount"] == 0
    assert json.loads(imp_2.output)["data"]["skippedDuplicates"] == 2

    # 3. 离线 Forge 快照导入 (GitHub PR Review + Release JSON)
    forge_json = tmp_path / "github-snapshot.json"
    forge_json.write_text(
        json.dumps(
            [
                {
                    "number": 42,
                    "title": "Harden checkout retry state machine",
                    "reviewDecision": "APPROVED",
                    "updatedAt": "2026-06-05T12:00:00Z",
                },
                {
                    "tag_name": "v2.1.0",
                    "name": "Payment Reliability Milestone",
                    "published_at": "2026-06-10T08:00:00Z",
                },
            ]
        ),
        encoding="utf-8",
    )
    forge_res = runner.invoke(
        app,
        [
            "outcome",
            "import-forge",
            str(repo_path),
            "--file",
            str(forge_json),
            "--outcomes",
            str(custom_outcomes),
            "--json",
        ],
    )
    assert forge_res.exit_code == ExitCode.SUCCESS, forge_res.output
    forge_data = json.loads(forge_res.output)["data"]
    assert forge_data["importedCount"] == 2
    kinds = {item["kind"] for item in forge_data["imported"]}
    assert kinds == {"REVIEW", "RELEASE"}

    # 4. Claim Audit --suggest 与 MCP includeSuggestions (严守 schemas/audit/v1.json)
    draft = f"- Led end-to-end checkout redesign reducing latency by 45% [{ev_id}]\n"
    audit_res = runner.invoke(
        app,
        [
            "audit",
            str(repo_path),
            "--text",
            draft,
            "--suggest",
            "--language",
            "en-US",
            "--json",
        ],
    )
    assert audit_res.exit_code == ExitCode.SUCCESS, audit_res.output
    audit_payload = json.loads(audit_res.output)["data"]
    audit_schema = json.loads((ROOT / "schemas/audit/v1.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance=audit_payload["report"], schema=audit_schema)
    assert len(audit_payload["revisions"]) == 1
    suggested_text = audit_payload["revisions"][0]["suggested"]
    assert "implemented" in suggested_text.lower()
    assert "45%" not in suggested_text

    # MCP gca_audit_claims(includeSuggestions=True)
    handler = McpProtocolHandler(build_readonly_tools(WorkspaceSandbox((repo_path,))))
    mcp_resp = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "gca_audit_claims",
                "arguments": {
                    "markdownText": "- 主导整体支付架构重构, 延迟降低 45%",
                    "language": "zh-CN",
                    "includeSuggestions": True,
                },
            },
        }
    )
    assert mcp_resp is not None
    assert mcp_resp["result"]["isError"] is False
    sc = mcp_resp["result"]["structuredContent"]
    assert len(sc["revisions"]) == 1
    assert "参与并实现" in sc["revisions"][0]["suggested"]
    assert "合规修订建议草稿" in sc["markdown"]
    assert build_safe_revision_suggestions(sc["report"], language="zh-CN") == sc["revisions"]

    # 5. YAML 批量导入 + PR 普通交付快照 + 未合入/回滚修订建议边界覆盖
    yaml_import = tmp_path / "batch.yml"
    yaml_import.write_text(
        "outcomes:\n"
        '  - text: "Reduced deploy rollback rate via canary gate"\n'
        '    source: "release-retro.md"\n'
        '    verifiedBy: "sre-lead"\n'
        '    verifiedAt: "2026-06-15"\n'
        '    kind: "OUTCOME"\n'
        f'    evidenceIds: ["{ev_id}"]\n'
        '    tags: ["reliability"]\n',
        encoding="utf-8",
    )
    yaml_res = runner.invoke(
        app,
        [
            "outcome",
            "import",
            str(repo_path),
            "--file",
            str(yaml_import),
            "--outcomes",
            str(custom_outcomes),
            "--json",
        ],
    )
    assert yaml_res.exit_code == ExitCode.SUCCESS, yaml_res.output
    assert json.loads(yaml_res.output)["data"]["importedCount"] == 1

    pr_only_json = tmp_path / "gitlab-mrs.json"
    pr_only_json.write_text(
        json.dumps(
            {
                "items": [
                    {
                        "iid": 88,
                        "title": "Add circuit breaker metrics",
                        "state": "merged",
                        "merged_at": "2026-06-12T10:00:00Z",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    mr_res = runner.invoke(
        app,
        [
            "outcome",
            "import-forge",
            str(repo_path),
            "--file",
            str(pr_only_json),
            "--outcomes",
            str(custom_outcomes),
            "--json",
        ],
    )
    assert mr_res.exit_code == ExitCode.SUCCESS
    assert json.loads(mr_res.output)["data"]["imported"][0]["kind"] == "OUTCOME"

    synthetic_report = {
        "claims": [
            {
                "lineNumber": 1,
                "status": "BLOCKED",
                "text": "Shipped experimental feature [EV-002]",
                "findings": [{"code": "UNMERGED_EVIDENCE"}],
            },
            {
                "lineNumber": 2,
                "status": "WARNING",
                "text": "Improved internal tooling [EV-999]",
                "findings": [{"code": "UNKNOWN_EVIDENCE_ID"}],
            },
        ]
    }
    syn_revs = build_safe_revision_suggestions(synthetic_report, language="en-US")
    assert len(syn_revs) == 2
    assert "UNMERGED/REVERTED" in syn_revs[0]["suggested"]
