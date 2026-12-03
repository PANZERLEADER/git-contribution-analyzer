from __future__ import annotations

import json
from pathlib import Path

import jsonschema
from typer.testing import CliRunner

from git_contribution_analyzer.adapters.mcp.protocol import McpProtocolHandler
from git_contribution_analyzer.adapters.mcp.tools import WorkspaceSandbox, build_readonly_tools
from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.reporting.insights_markdown import render_insights_markdown
from git_contribution_analyzer.application.use_cases.generate_insights import generate_insights
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.cli.app import app
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.domain.models.insights import InsightsCommitInput
from git_contribution_analyzer.domain.services.insights_rules import (
    classify_ai_coauthor,
    compute_bus_factor,
    compute_repository_insights,
    parse_commit_trailers,
)
from tests.helpers.git_repo_builder import GitRepoBuilder

ROOT = Path(__file__).parents[2]
runner = CliRunner()


def test_parse_trailers_and_ai_classification() -> None:
    body = (
        "Refactor payment retry logic.\n\n"
        "Co-authored-by: Claude Opus <noreply@anthropic.com>\n"
        "Co-authored-by: Bob <bob@example.com>\n"
        "Reviewed-by: Carol <carol@example.com>\n"
        "Signed-off-by: Alice <alice@example.com>\n"
        "Assisted-by: Gemini Code Assist <gemini-code-assist@example.com>\n"
    )
    trailers = parse_commit_trailers(body)
    assert len(trailers["co-authored-by"]) == 2
    assert len(trailers["reviewed-by"]) == 1
    assert len(trailers["signed-off-by"]) == 1
    assert len(trailers["assisted-by"]) == 1

    assert classify_ai_coauthor("Claude Opus", "noreply@anthropic.com") == "Claude"
    assert classify_ai_coauthor("GitHub Copilot", "copilot@github.com") == "GitHub Copilot"
    assert classify_ai_coauthor("Codex", "codex@openai.com") == "OpenAI Codex"
    assert classify_ai_coauthor("Gemini", "gemini-code-assist@example.com") == "Gemini"
    assert classify_ai_coauthor("Bob", "bob@example.com") is None


def test_compute_bus_factor_and_silo_rules() -> None:
    from collections import Counter

    assert compute_bus_factor(Counter()) == 0
    assert compute_bus_factor(Counter({"alice": 8, "bob": 2})) == 1
    assert compute_bus_factor(Counter({"alice": 4, "bob": 4, "carol": 4})) == 2

    commits = (
        InsightsCommitInput(
            commit_hash="c1",
            author_key="p-alice",
            body="Co-authored-by: Claude <noreply@anthropic.com>",
            is_merge=False,
            delivery_status="LANDED",
            paths=("src/payments/core.py",),
        ),
        InsightsCommitInput(
            commit_hash="c2",
            author_key="p-alice",
            body="Reviewed-by: Carol <carol@example.com>",
            is_merge=False,
            delivery_status="RELEASED",
            paths=("src/payments/retry.py",),
        ),
        InsightsCommitInput(
            commit_hash="c3",
            author_key="p-alice",
            body="Co-authored-by: Bob <bob@example.com>",
            is_merge=False,
            delivery_status="LANDED",
            paths=("src/payments/ledger.py", "src/shared/util.py"),
        ),
        InsightsCommitInput(
            commit_hash="c4",
            author_key="p-bob",
            body="",
            is_merge=False,
            delivery_status="LANDED",
            paths=("src/shared/util.py",),
        ),
        # 未落地或 merge 提交不应进入统计
        InsightsCommitInput(
            commit_hash="c5",
            author_key="p-carol",
            body="Co-authored-by: Copilot <copilot@github.com>",
            is_merge=False,
            delivery_status="AUTHORED_ONLY",
            paths=("src/payments/draft.py",),
        ),
        InsightsCommitInput(
            commit_hash="c6",
            author_key="p-carol",
            body="",
            is_merge=True,
            delivery_status="LANDED",
            paths=("src/payments/merge.py",),
        ),
    )

    report = compute_repository_insights(
        commits,
        repository_name="demo-repo",
        language="zh-CN",
    ).to_schema_dict()

    schema = json.loads((ROOT / "schemas/insights/v2.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance=report, schema=schema)
    assert (ROOT / "schemas/insights/v1.json").is_file()
    assert report["schemaVersion"] == "2.0"
    assert report["ruleVersions"]["churn"] == "churn-signals-v1"
    assert report["churn"]["churnWindowDays"] == 14

    assert report["observationOnly"] is True
    assert report["automaticDifficultyPromotion"] is False
    collab = report["collaboration"]
    assert collab["evaluatedLandedCommits"] == 4
    assert collab["coauthoredCommits"] == 2
    assert collab["aiAssistedCommits"] == 1
    assert collab["humanCoauthoredCommits"] == 1
    assert collab["reviewedByCommits"] == 1
    assert collab["aiTools"] == {"Claude": 1}

    ownership = report["ownership"]
    assert ownership["repositoryBusFactor"] == 1
    assert ownership["knowledgeSiloModules"] == 1
    payments = next(m for m in ownership["modules"] if m["module"] == "src/payments")
    assert payments["busFactor"] == 1
    assert payments["isKnowledgeSilo"] is True
    assert payments["riskLevel"] == "HIGH"
    shared = next(m for m in ownership["modules"] if m["module"] == "src/shared")
    assert shared["busFactor"] == 1 or shared["distinctContributors"] == 2
    assert shared["isKnowledgeSilo"] is False

    # 严禁外泄原始邮箱
    serialized = json.dumps(report, ensure_ascii=False)
    assert "bob@example.com" not in serialized
    assert "carol@example.com" not in serialized


def test_insights_use_case_cli_html_and_mcp_tool(tmp_path: Path) -> None:
    repo_path = tmp_path / "insights-repo"
    builder = GitRepoBuilder.create(repo_path)
    builder.commit_text(
        "src/billing/engine.py",
        "v = 1\n",
        "feat(billing): initial engine\n\nCo-authored-by: Claude <noreply@anthropic.com>",
        name="Alice",
        email="alice@example.com",
    )
    builder.commit_text(
        "src/billing/retry.py",
        "v = 2\n",
        "feat(billing): add retry\n\nReviewed-by: Bob <bob@example.com>",
        name="Alice",
        email="alice@example.com",
    )
    builder.commit_text(
        "src/billing/tax.py",
        "v = 3\n",
        "feat(billing): add tax calculation\n\nSigned-off-by: Alice <alice@example.com>",
        name="Alice",
        email="alice@example.com",
    )
    builder.commit_text(
        "src/api/routes.py",
        "r = 1\n",
        "feat(api): add route",
        name="Bob",
        email="bob@example.com",
    )

    init_project(repo_path)
    index_repository(repo_path, full_rebuild=True)

    report = generate_insights(repo_path, language="zh-CN")
    schema = json.loads((ROOT / "schemas/insights/v2.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance=report, schema=schema)
    assert (ROOT / "schemas/insights/v1.json").is_file()
    assert report["schemaVersion"] == "2.0"
    assert report["ruleVersions"]["churn"] == "churn-signals-v1"
    assert report["churn"]["churnWindowDays"] == 14
    assert report["collaboration"]["aiAssistedCommits"] == 1
    assert report["ownership"]["knowledgeSiloModules"] == 1

    md_zh = render_insights_markdown(report, language="zh-CN")
    md_en = render_insights_markdown(report, language="en-US")
    assert "src/billing" in md_zh
    assert "Claude" in md_en

    html_doc = render_html_report(report, language="zh-CN")
    assert "OBSERVATION ONLY" in html_doc
    assert "src/billing" in html_doc

    # CLI JSON & HTML 输出
    html_out = tmp_path / "insights.html"
    cli_res = runner.invoke(
        app,
        ["insights", str(repo_path), "--format", "html", "--output", str(html_out), "--json"],
    )
    assert cli_res.exit_code == ExitCode.SUCCESS, cli_res.output
    assert html_out.is_file()
    envelope = json.loads(cli_res.output)
    assert envelope["command"] == "insights"
    assert envelope["data"]["reportType"] == "REPOSITORY_INSIGHTS"

    # MCP gca_get_insights 只读工具
    handler = McpProtocolHandler(build_readonly_tools(WorkspaceSandbox((repo_path,))))
    resp = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {"name": "gca_get_insights", "arguments": {"language": "en-US"}},
        }
    )
    assert resp is not None
    assert resp["result"]["isError"] is False
    structured = resp["result"]["structuredContent"]
    assert structured["report"]["collaboration"]["aiAssistedCommits"] == 1
    assert "alice@example.com" not in resp["result"]["content"][0]["text"]
