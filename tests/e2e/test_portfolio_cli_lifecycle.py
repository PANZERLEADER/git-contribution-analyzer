from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.cli.app import app
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)
from tests.helpers.portfolio_fixture import build_golden_portfolio

runner = CliRunner()


def test_portfolio_cli_full_e2e_lifecycle(tmp_path: Path) -> None:
    fixture = build_golden_portfolio(tmp_path)
    portfolio_dir = fixture.portfolio_dir

    # 1. gca portfolio init --scan-root
    init_res = runner.invoke(
        app,
        [
            "portfolio",
            "init",
            str(portfolio_dir),
            "--name",
            "cli-portfolio",
            "--scan-root",
            str(tmp_path / "repos"),
            "--group",
            "engineering",
            "--json",
        ],
    )
    assert init_res.exit_code == ExitCode.SUCCESS, init_res.output
    init_envelope = json.loads(init_res.output)
    assert init_envelope["data"]["discoveredRepositories"] == 3

    # 补充双邮箱身份归一规则与业务分组
    store = FilePortfolioStore(portfolio_dir)
    store.save_manifest(
        PortfolioManifest(
            name="cli-portfolio",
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

    # 2. gca portfolio status
    status_res = runner.invoke(app, ["portfolio", "status", str(portfolio_dir), "--json"])
    assert status_res.exit_code == ExitCode.SUCCESS, status_res.output
    assert json.loads(status_res.output)["data"]["totalRepositories"] == 3

    # 3. gca portfolio sync (含并发与 verbose stderr 进度不污染 JSON 输出)
    sync_res = runner.invoke(
        app,
        [
            "portfolio",
            "sync",
            str(portfolio_dir),
            "--concurrency",
            "2",
            "--verbose",
            "--json",
        ],
    )
    assert sync_res.exit_code == ExitCode.SUCCESS, sync_res.output
    json_line = next(
        line for line in sync_res.output.splitlines() if line.strip().startswith("{")
    )
    sync_data = json.loads(json_line)["data"]
    assert sync_data["status"] == "COMPLETED"
    assert sync_data["syncedRepositories"] == 3

    # 4. gca portfolio assess + markdown export
    summary_md = portfolio_dir / "summary.md"
    assess_res = runner.invoke(
        app,
        [
            "portfolio",
            "assess",
            str(portfolio_dir),
            "--person",
            "alice@example.com",
            "--no-llm",
            "--format",
            "markdown",
            "--output",
            str(summary_md),
            "--json",
        ],
    )
    assert assess_res.exit_code == ExitCode.SUCCESS, assess_res.output
    assess_data = json.loads(assess_res.output)["data"]
    assert assess_data["report"]["totals"]["commits"] == 4
    assert assess_data["report"]["totals"]["deliveredCommits"] == 3
    assert summary_md.is_file()
    assert "# Portfolio Contribution Summary: cli-portfolio" in summary_md.read_text(
        encoding="utf-8"
    )

    # 5. gca portfolio resume + markdown export
    resume_md = portfolio_dir / "resume.md"
    resume_res = runner.invoke(
        app,
        [
            "portfolio",
            "resume",
            str(portfolio_dir),
            "--person",
            "Alice",
            "--target-role",
            "Backend Engineer",
            "--language",
            "zh-CN",
            "--style",
            "star",
            "--no-llm",
            "--format",
            "markdown",
            "--output",
            str(resume_md),
            "--json",
        ],
    )
    assert resume_res.exit_code == ExitCode.SUCCESS, resume_res.output
    assert resume_md.is_file()
    resume_text = resume_md.read_text(encoding="utf-8")
    assert "跨项目简历草稿" in resume_text
    assert "alice@example.com" not in resume_text

    # 6. gca portfolio verify (pass on generated resume, fail on bare EV-001)
    verify_ok = runner.invoke(
        app,
        [
            "portfolio",
            "verify",
            str(portfolio_dir),
            "--run",
            assess_data["runId"],
            "--resume-file",
            str(resume_md),
            "--json",
        ],
    )
    assert verify_ok.exit_code == ExitCode.SUCCESS, verify_ok.output
    assert json.loads(verify_ok.output)["data"]["ok"] is True

    bad_md = portfolio_dir / "bad-resume.md"
    bad_md.write_text("- Missing prefix [Evidence: EV-001]\n", encoding="utf-8")
    verify_bad = runner.invoke(
        app,
        [
            "portfolio",
            "verify",
            str(portfolio_dir),
            "--run",
            assess_data["runId"],
            "--resume-file",
            str(bad_md),
            "--json",
        ],
    )
    assert verify_bad.exit_code == ExitCode.REPORT_ERROR
    assert json.loads(verify_bad.output)["data"]["ok"] is False
