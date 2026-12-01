from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import jsonschema
from typer.testing import CliRunner

from git_contribution_analyzer.adapters.outcomes.yaml_loader import load_verified_outcomes
from git_contribution_analyzer.adapters.reporting.recap_markdown import render_recap_markdown
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.use_cases.generate_portfolio_recap import (
    generate_portfolio_recap,
)
from git_contribution_analyzer.application.use_cases.generate_recap import generate_recap
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.application.use_cases.map_identity import map_identity
from git_contribution_analyzer.cli.app import app
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)
from tests.helpers.git_repo_builder import GitRepoBuilder
from tests.helpers.portfolio_fixture import build_golden_portfolio

ROOT = Path(__file__).parents[2]
runner = CliRunner()


def _load_recap_schema() -> dict[str, Any]:
    return json.loads((ROOT / "schemas/recap/v1.json").read_text(encoding="utf-8"))


def _extract_yaml_block(markdown_text: str) -> str:
    match = re.search(r"```yaml\n(.*?)\n```", markdown_text, flags=re.DOTALL)
    assert match is not None, "Expected YAML outcomes template block in recap markdown"
    return match.group(1) + "\n"


def test_single_repo_daily_and_custom_recap_cli(tmp_path: Path) -> None:
    repo_path = tmp_path / "daily-service"
    repo = GitRepoBuilder.create(repo_path)

    now = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
    yesterday = now - timedelta(days=1)

    # Yesterday: 1 delivered commit
    repo.commit_text(
        "src/order.py",
        "def create_order() -> str:\n    return 'v1'\n",
        "feat(order): initialize order service",
        name="Alice",
        email="alice@example.com",
        authored_at=yesterday,
    )
    # Today: 2 delivered commits + 1 pending branch commit
    repo.commit_text(
        "src/order.py",
        "def create_order() -> str:\n    return 'v2'\n",
        "feat(order): add idempotency token check",
        name="Alice",
        email="alice@example.com",
        authored_at=now - timedelta(hours=2),
    )
    repo.commit_text(
        "tests/test_order.py",
        "def test_idempotency() -> None:\n    assert True\n",
        "test(order): verify idempotency guard",
        name="Alice",
        email="alice@example.com",
        authored_at=now - timedelta(hours=1),
    )
    repo.checkout("feat/order-metrics", create=True)
    repo.commit_text(
        "src/metrics.py",
        "METRICS_ENABLED = True\n",
        "feat(metrics): draft order latency histogram",
        name="Alice",
        email="alice@example.com",
        authored_at=now,
    )
    repo.checkout("main")

    init_project(repo_path)
    index_repository(repo_path, full_rebuild=False)
    map_identity(
        repo_path,
        name="Alice",
        email="alice@example.com",
        person_name="Alice",
        person_email="alice@example.com",
    )

    # 1. Daily recap via CLI (--window today --json)
    res_json = runner.invoke(
        app,
        [
            "recap",
            str(repo_path),
            "--person",
            "alice@example.com",
            "--window",
            "today",
            "--json",
        ],
    )
    assert res_json.exit_code == ExitCode.SUCCESS, res_json.output
    envelope = json.loads(res_json.output)
    assert envelope["command"] == "recap"
    report = envelope["data"]["report"]

    validator = jsonschema.Draft202012Validator(_load_recap_schema())
    validator.validate(report)
    assert "email" not in report["person"]
    assert report["window"]["granularity"] == "daily"
    assert report["window"]["label"] == "today"
    assert report["totals"]["commits"] == 3
    assert report["totals"]["deliveredCommits"] == 2
    assert report["totals"]["authoredOnlyCommits"] == 1
    assert report["previousTotals"]["commits"] == 1
    assert report["delta"]["commits"] == 2
    assert len(report["deliveredHighlights"]) >= 1
    assert len(report["pendingFollowUps"]) >= 1
    assert len(report["outcomeTemplates"]) >= 1

    # 2. Chinese daily markdown output to stdout & verify outcomes.yml compatibility
    res_md = runner.invoke(
        app,
        [
            "recap",
            str(repo_path),
            "--person",
            "alice@example.com",
            "--window",
            "today",
            "--language",
            "zh-CN",
        ],
    )
    assert res_md.exit_code == ExitCode.SUCCESS, res_md.output
    assert "# 日报 - Alice (daily-service)" in res_md.output
    assert "## 已交付亮点" in res_md.output
    assert "## 待跟进未合并项" in res_md.output
    assert "alice@example.com" not in res_md.output

    tpl_yaml = _extract_yaml_block(res_md.output)
    tpl_path = tmp_path / "copied-outcomes.yml"
    tpl_path.write_text(tpl_yaml, encoding="utf-8")
    loaded_outcomes = load_verified_outcomes(tpl_path)
    assert len(loaded_outcomes) >= 1
    assert loaded_outcomes[0].id.startswith("OUT-")

    # 3. Yesterday recap & English file export
    en_out = tmp_path / "yesterday.md"
    res_yest = runner.invoke(
        app,
        [
            "recap",
            str(repo_path),
            "--person",
            "alice@example.com",
            "--window",
            "yesterday",
            "--language",
            "en-US",
            "--output",
            str(en_out),
        ],
    )
    assert res_yest.exit_code == ExitCode.SUCCESS, res_yest.output
    en_text = en_out.read_text(encoding="utf-8")
    assert "# Daily Recap - Alice (daily-service)" in en_text
    assert "## Delivered Highlights" in en_text

    # 4. JSON file export with custom --since / --until
    json_out = tmp_path / "custom.json"
    res_custom = runner.invoke(
        app,
        [
            "recap",
            str(repo_path),
            "--person",
            "alice@example.com",
            "--since",
            yesterday.date().isoformat(),
            "--until",
            now.date().isoformat(),
            "--format",
            "json",
            "--output",
            str(json_out),
        ],
    )
    assert res_custom.exit_code == ExitCode.SUCCESS, res_custom.output
    exported = json.loads(json_out.read_text(encoding="utf-8"))
    validator.validate(exported)
    assert exported["window"]["granularity"] == "custom"
    assert exported["totals"]["commits"] == 4

    # 5. Error handling: conflicting flags, invalid format, invalid --open combo
    assert (
        runner.invoke(
            app,
            ["recap", str(repo_path), "--person", "alice@example.com", "--me"],
        ).exit_code
        == ExitCode.WORKSPACE_ERROR
    )
    assert (
        runner.invoke(
            app,
            [
                "recap",
                str(repo_path),
                "--person",
                "alice@example.com",
                "--format",
                "json",
                "--open",
            ],
        ).exit_code
        == ExitCode.WORKSPACE_ERROR
    )
    bad_combo = runner.invoke(
        app,
        [
            "recap",
            str(repo_path),
            "--person",
            "alice@example.com",
            "--window",
            "7d",
            "--since",
            yesterday.date().isoformat(),
            "--until",
            now.date().isoformat(),
        ],
    )
    assert bad_combo.exit_code != ExitCode.SUCCESS
    bad_fmt = runner.invoke(
        app,
        [
            "recap",
            str(repo_path),
            "--person",
            "alice@example.com",
            "--format",
            "xml",
        ],
    )
    assert bad_fmt.exit_code == ExitCode.WORKSPACE_ERROR


def test_portfolio_recap_cli_and_error_tolerance(tmp_path: Path) -> None:
    fixture = build_golden_portfolio(tmp_path)
    portfolio_dir = fixture.portfolio_dir
    store = FilePortfolioStore(portfolio_dir)
    store.save_manifest(
        PortfolioManifest(
            name="recap-portfolio",
            repositories=(
                PortfolioRepoSpec(
                    repo_key="platform-api",
                    group="core-platform",
                    path="../repos/platform-api",
                    target_branch="main",
                ),
                PortfolioRepoSpec(
                    repo_key="billing-service",
                    group="commerce",
                    path="../repos/billing-service",
                    target_branch="main",
                ),
                PortfolioRepoSpec(
                    repo_key="ops-tool",
                    group="core-platform",
                    path="../repos/ops-tool",
                    target_branch="main",
                ),
                PortfolioRepoSpec(
                    repo_key="missing-repo",
                    group="legacy",
                    path="../repos/does-not-exist",
                    target_branch="main",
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

    # 1. Run portfolio recap with --refresh over Feb 2026 (covers platform-api delivered + pending)
    md_out = tmp_path / "feb-recap.md"
    res = runner.invoke(
        app,
        [
            "portfolio",
            "recap",
            str(portfolio_dir),
            "--person",
            "Alice",
            "--since",
            "2026-02-01",
            "--until",
            "2026-02-28",
            "--refresh",
            "--language",
            "zh-CN",
            "--output",
            str(md_out),
            "--json",
        ],
    )
    assert res.exit_code == ExitCode.SUCCESS, res.output
    envelope = json.loads(res.output)
    assert envelope["command"] == "portfolio recap"
    data = envelope["data"]
    assert data["status"] == "PARTIAL"
    assert len(data["failed"]) == 1
    assert data["failed"][0]["repoKey"] == "missing-repo"

    report = data["report"]
    validator = jsonschema.Draft202012Validator(_load_recap_schema())
    validator.validate(report)
    assert report["reportType"] == "PORTFOLIO_RECAP"
    assert report["scope"]["mode"] == "PORTFOLIO"
    assert report["scope"]["matchedRepositories"] == 1
    assert report["totals"]["commits"] == 3
    assert report["totals"]["deliveredCommits"] == 2
    assert report["totals"]["authoredOnlyCommits"] == 1
    assert all(
        ev.startswith("platform-api:")
        for item in report["deliveredHighlights"]
        for ev in item["evidenceIds"]
    )
    assert all(
        ev.startswith("platform-api:")
        for item in report["pendingFollowUps"]
        for ev in item["evidenceIds"]
    )

    # Persisted run check
    loaded_run = store.load_run(data["runId"])
    assert loaded_run["reportType"] == "PORTFOLIO_RECAP"

    md_text = md_out.read_text(encoding="utf-8")
    assert "platform-api:EV-" in md_text
    assert "## 警告" in md_text
    assert "alice@example.com" not in md_text

    # 2. Direct stdout markdown rendering (English) for March 2026 (billing-service delivered)
    res_mar = runner.invoke(
        app,
        [
            "portfolio",
            "recap",
            str(portfolio_dir),
            "--person",
            "Alice",
            "--since",
            "2026-03-01",
            "--until",
            "2026-03-31",
            "--language",
            "en-US",
        ],
    )
    assert res_mar.exit_code == ExitCode.SUCCESS, res_mar.output
    assert "# Period Recap - Alice (recap-portfolio)" in res_mar.output
    assert "billing-service:EV-" in res_mar.output

    # 3. Direct use-case test with empty window renders friendly empty sections
    empty_res = generate_portfolio_recap(
        portfolio_dir,
        person_selector="Alice",
        window="7d",
        reference_now=datetime(2026, 12, 1, 12, 0).astimezone(),
    )
    empty_md_zh = render_recap_markdown(empty_res["report"], language="zh-CN")
    empty_md_en = render_recap_markdown(empty_res["report"], language="en-US")
    assert "本期暂无已合入默认分支的工作项" in empty_md_zh
    assert "No delivered work items in this window." in empty_md_en

    # 4. Single-repo use-case with empty window
    single_empty = generate_recap(
        fixture.repos["platform-api"],
        person_selector="alice@example.com",
        window="7d",
        reference_now=datetime(2026, 12, 1, 12, 0).astimezone(),
    )
    validator.validate(single_empty["report"])
    assert single_empty["report"]["totals"]["commits"] == 0
    assert single_empty["report"]["scope"]["matchedRepositories"] == 0

    # 5. Auto-inferred single identity in portfolio recap works without --person
    inferred_res = runner.invoke(
        app,
        ["portfolio", "recap", str(portfolio_dir), "--window", "7d", "--json"],
    )
    assert inferred_res.exit_code == ExitCode.SUCCESS, inferred_res.output
    assert json.loads(inferred_res.output)["data"]["report"]["person"]["name"] == "Alice"

    # 6. Conflicting --person and --me rejected
    conflict_res = runner.invoke(
        app,
        ["portfolio", "recap", str(portfolio_dir), "--person", "Alice", "--me"],
    )
    assert conflict_res.exit_code == ExitCode.WORKSPACE_ERROR
