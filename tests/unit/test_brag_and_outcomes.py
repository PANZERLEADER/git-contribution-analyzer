from __future__ import annotations

import json
import subprocess
from datetime import date, datetime
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from typer.testing import CliRunner

from git_contribution_analyzer.adapters.reporting.brag_markdown import render_brag_markdown
from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.application.use_cases.map_identity import map_identity
from git_contribution_analyzer.application.use_cases.sync_portfolio import sync_portfolio
from git_contribution_analyzer.cli.app import app
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)
from git_contribution_analyzer.domain.services.brag_rules import resolve_brag_period
from tests.helpers.git_repo_builder import GitRepoBuilder
from tests.helpers.portfolio_fixture import build_golden_portfolio

ROOT = Path(__file__).parents[2]
runner = CliRunner()


def _load_brag_schema() -> dict[str, Any]:
    return json.loads((ROOT / "schemas/brag/v1.json").read_text(encoding="utf-8"))


def test_resolve_brag_period_variants_and_errors() -> None:
    ref = datetime(2026, 8, 15, 10, 0).astimezone()
    p_year = resolve_brag_period(year=2026, reference_now=ref)
    assert p_year.label == "2026"
    assert p_year.since.month == 1 and p_year.until.month == 12

    p_q1 = resolve_brag_period(quarter="2026-Q1", reference_now=ref)
    assert p_q1.label == "2026-Q1"
    assert p_q1.since.month == 1 and p_q1.until.month == 3

    p_q4 = resolve_brag_period(quarter="2026-Q4", reference_now=ref)
    assert p_q4.label == "2026-Q4"
    assert p_q4.since.month == 10 and p_q4.until.month == 12

    p_custom = resolve_brag_period(
        since=datetime(2026, 2, 1, 0, 0).astimezone(),
        until=datetime(2026, 3, 1, 23, 59).astimezone(),
        reference_now=ref,
    )
    assert p_custom.label == "2026-02-01..2026-03-01"

    with pytest.raises(ConfigurationError):
        resolve_brag_period(year=2026, quarter="2026-Q1", reference_now=ref)
    with pytest.raises(ConfigurationError):
        resolve_brag_period(quarter="2026-Q9", reference_now=ref)
    with pytest.raises(ConfigurationError):
        resolve_brag_period(since=datetime(2026, 3, 1).astimezone(), reference_now=ref)
    with pytest.raises(ConfigurationError):
        resolve_brag_period(
            since=datetime(2026, 5, 1).astimezone(),
            until=datetime(2026, 4, 1).astimezone(),
            reference_now=ref,
        )
    with pytest.raises(ConfigurationError):
        resolve_brag_period(year=1900, reference_now=ref)


def test_single_repo_outcome_ledger_and_brag_lifecycle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_path = tmp_path / "checkout-service"
    repo = GitRepoBuilder.create(repo_path)
    subprocess.run(["git", "-C", str(repo_path), "config", "user.name", "Alice"], check=True)
    subprocess.run(
        ["git", "-C", str(repo_path), "config", "user.email", "alice@example.com"],
        check=True,
    )

    repo.commit_text(
        "src/checkout.py",
        "def process_payment(order_id: str) -> bool:\n    return bool(order_id)\n",
        "feat(checkout): add idempotent payment retry guard",
        name="Alice",
        email="alice@example.com",
        authored_at=datetime(2026, 5, 10, 10, 0).astimezone(),
    )

    init_project(repo_path)
    index_repository(repo_path, full_rebuild=False)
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

    # 1. Empty list initially
    res_empty = runner.invoke(app, ["outcome", "list", str(repo_path), "--json"])
    assert res_empty.exit_code == ExitCode.SUCCESS
    assert json.loads(res_empty.output)["data"]["count"] == 0

    # 2. Reject invalid evidence ID when verify-evidence is enabled
    res_bad = runner.invoke(
        app,
        [
            "outcome",
            "add",
            str(repo_path),
            "--text",
            "Cut checkout P95 latency from 420ms to 180ms",
            "--source",
            "bench-2026-05.md",
            "--verified-by",
            "tech-lead",
            "--evidence",
            "EV-DOES-NOT-EXIST",
        ],
    )
    assert res_bad.exit_code == ExitCode.WORKSPACE_ERROR

    # 3. Add valid outcome linked to real EV-xxx
    res_add = runner.invoke(
        app,
        [
            "outcome",
            "add",
            str(repo_path),
            "--text",
            "Cut checkout P95 latency from 420ms to 180ms",
            "--source",
            "bench-2026-05.md",
            "--verified-by",
            "tech-lead",
            "--verified-at",
            "2026-05-20",
            "--evidence",
            ev_id,
            "--tag",
            "performance",
            "--json",
        ],
    )
    assert res_add.exit_code == ExitCode.SUCCESS, res_add.output
    added = json.loads(res_add.output)["data"]["outcome"]
    assert added["id"] == "OUT-001"
    assert added["evidenceIds"] == [ev_id]
    assert added["tags"] == ["performance"]

    # 4. Generate single-repo Brag Document (JSON + schema + HTML + --open)
    opened: list[str] = []
    monkeypatch.setattr(
        "git_contribution_analyzer.cli.app.webbrowser.open",
        lambda uri: opened.append(uri) or True,
    )
    res_brag = runner.invoke(
        app,
        ["brag", str(repo_path), "--year", "2026", "--open", "--json"],
    )
    assert res_brag.exit_code == ExitCode.SUCCESS, res_brag.output
    report = json.loads(res_brag.output)["data"]["report"]

    validator = jsonschema.Draft202012Validator(_load_brag_schema())
    validator.validate(report)
    assert report["reportType"] == "BRAG_DOCUMENT"
    assert report["summary"]["verifiedOutcomes"] == 1
    assert report["summary"]["linkedOutcomes"] == 1
    assert "email" not in report["person"]
    assert len(opened) == 1

    html_path = repo_path / ".gca" / "reports" / "brag-2026.html"
    assert html_path.is_file()
    html_text = html_path.read_text(encoding="utf-8")
    assert "OUT-001" in html_text
    assert "alice@example.com" not in html_text
    assert "https://" not in html_text

    # 5. Bilingual Markdown render
    md_zh = render_brag_markdown(report, language="zh-CN")
    md_en = render_brag_markdown(report, language="en-US")
    assert "个人工程成果簿" in md_zh and "OUT-001" in md_zh
    assert "Engineering Brag Document" in md_en and "OUT-001" in md_en

    # 6. Auto-load default outcomes in gca resume
    res_resume = runner.invoke(
        app,
        ["resume", str(repo_path), "--person", "alice@example.com", "--no-llm", "--json"],
    )
    assert res_resume.exit_code == ExitCode.SUCCESS, res_resume.output

    # 7. Remove outcome
    res_rm = runner.invoke(app, ["outcome", "remove", "OUT-001", str(repo_path), "--json"])
    assert res_rm.exit_code == ExitCode.SUCCESS
    assert json.loads(res_rm.output)["data"]["remainingOutcomes"] == 0


def test_portfolio_brag_cli_and_xss_safe_html(tmp_path: Path) -> None:
    fixture = build_golden_portfolio(tmp_path)
    portfolio_dir = fixture.portfolio_dir
    store = FilePortfolioStore(portfolio_dir)
    store.save_manifest(
        PortfolioManifest(
            name="brag-portfolio",
            repositories=(
                PortfolioRepoSpec(
                    "platform-api", "core-platform", "../repos/platform-api", "main"
                ),
                PortfolioRepoSpec(
                    "billing-service", "commerce", "../repos/billing-service", "main"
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

    # Add an outcome with XSS-like text (without verify-evidence since no prior portfolio run)
    add_res = runner.invoke(
        app,
        [
            "outcome",
            "add",
            str(portfolio_dir),
            "--text",
            "Reduced retry failures <script>alert(1)</script> by 60%",
            "--source",
            "postmortem-2026.md",
            "--verified-by",
            "sre-lead",
            "--verified-at",
            date(2026, 3, 15).isoformat(),
            "--no-verify-evidence",
        ],
    )
    assert add_res.exit_code == ExitCode.SUCCESS, add_res.output

    html_out = tmp_path / "portfolio-brag-2026.html"
    brag_res = runner.invoke(
        app,
        [
            "portfolio",
            "brag",
            str(portfolio_dir),
            "--year",
            "2026",
            "--format",
            "html",
            "--output",
            str(html_out),
            "--json",
        ],
    )
    assert brag_res.exit_code == ExitCode.SUCCESS, brag_res.output
    data = json.loads(brag_res.output)["data"]
    report = data["report"]
    jsonschema.Draft202012Validator(_load_brag_schema()).validate(report)
    assert report["reportType"] == "PORTFOLIO_BRAG_DOCUMENT"
    assert report["summary"]["verifiedOutcomes"] == 1

    rendered_html = render_html_report(report, language="en-US")
    assert "<script>alert(1)</script>" not in rendered_html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered_html
    assert "alice@example.com" not in rendered_html
    assert html_out.is_file()
