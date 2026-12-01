from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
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
from git_contribution_analyzer.domain.models.recap import (
    RecapItemEntry,
    RecapPreviousTotals,
    RecapScope,
    RecapTotals,
)
from git_contribution_analyzer.domain.services.recap_rules import (
    build_recap_report,
    resolve_recap_window,
)
from tests.helpers.git_repo_builder import GitRepoBuilder
from tests.helpers.portfolio_fixture import build_golden_portfolio

runner = CliRunner()

_EXTERNAL_REF_RE = re.compile(r"(https?://|//cdn\.|@import\s+url\()", re.IGNORECASE)
_SCRIPT_DATA_RE = re.compile(
    r'<script id="gca-evidence-data" type="application/json">(.*?)</script>',
    re.DOTALL,
)


def _assert_offline_and_safe(html_doc: str) -> dict[str, Any]:
    assert html_doc.startswith("<!DOCTYPE html>\n")
    assert _EXTERNAL_REF_RE.search(html_doc) is None, "HTML must not contain external URLs"
    assert "@media print" in html_doc
    match = _SCRIPT_DATA_RE.search(html_doc)
    assert match is not None, "Expected embedded gca-evidence-data JSON script block"
    parsed: dict[str, Any] = json.loads(match.group(1))
    return parsed


def test_render_html_portfolio_summary_and_xss_defense() -> None:
    xss_title = '</script><script>alert("xss")</script>'
    payload = {
        "schemaVersion": "1.0",
        "reportType": "PORTFOLIO_SUMMARY",
        "portfolioName": f"demo-{xss_title}",
        "gcaVersion": "0.7.0",
        "mode": "deterministic-no-llm",
        "identity": {
            "canonicalName": "Alice",
            "canonicalEmail": "secret-alice@example.com",
            "commitsByEmail": {"secret-alice@example.com": 5},
        },
        "scope": {
            "discoveredRepositories": 2,
            "matchedRepositories": 1,
            "failedRepositories": 0,
            "firstAuthoredAt": "2026-02-01T00:00:00+00:00",
            "lastAuthoredAt": "2026-02-10T00:00:00+00:00",
        },
        "totals": {
            "commits": 5,
            "deliveredCommits": 4,
            "landedCommits": 3,
            "releasedCommits": 1,
            "authoredOnlyCommits": 1,
            "mergeCommits": 1,
            "completedItems": 2,
            "pendingItems": 1,
            "reworkItems": 0,
            "integrationItems": 1,
            "difficulty": {"HIGH_RISK": 1, "COMPLEX": 0, "STANDARD": 1, "ROUTINE": 0},
        },
        "groups": [
            {
                "name": 'core"><img src=x onerror=alert(1)>',
                "repositories": 1,
                "commits": 5,
                "deliveredCommits": 4,
                "completedItems": 2,
            }
        ],
        "repositories": [
            {
                "repoKey": "api-core",
                "group": 'core"><img src=x onerror=alert(1)>',
                "branch": "main",
                "commits": 5,
                "delivered": 4,
                "authoredOnly": 1,
                "completedItems": 2,
                "pendingItems": 1,
            }
        ],
        "structuralObservation": {
            "hotspotSignalRepositories": 1,
            "couplingSignalRepositories": 0,
            "historicalBaselineBuilds": 0,
            "affectsDifficultyRankingOrResume": False,
        },
        "warnings": ["Sample warning"],
        "limitations": ["Git history does not prove production uptime."],
    }

    zh_html = render_html_report(payload, language="zh-CN")
    ev_index = _assert_offline_and_safe(zh_html)
    assert "api-core" in ev_index
    assert "<script>alert(" not in zh_html
    assert "<img src=x onerror=alert(1)>" not in zh_html
    assert "secret-alice@example.com" not in zh_html
    assert "<svg " in zh_html
    assert "结构信号观察" in zh_html

    en_html = render_html_report(payload, language="en-US")
    _assert_offline_and_safe(en_html)
    assert "Portfolio Summary" in en_html


def test_render_html_recap_and_portfolio_resume() -> None:
    window = resolve_recap_window(
        "today",
        reference_now=datetime(2026, 7, 17, 12, 0, tzinfo=UTC),
    )
    recap = build_recap_report(
        report_type="PORTFOLIO_RECAP",
        window=window,
        scope=RecapScope("PORTFOLIO", "acme-suite", repositories=2, matched_repositories=1),
        person_name="Alice",
        totals=RecapTotals(
            commits=4,
            delivered_commits=3,
            authored_only_commits=1,
            completed_items=1,
            pending_items=1,
        ),
        previous_totals=RecapPreviousTotals(
            commits=2,
            delivered_commits=2,
            authored_only_commits=0,
            completed_items=1,
            pending_items=0,
        ),
        items=(
            RecapItemEntry(
                repo_key="pay-api",
                group="payments",
                item_id="ITEM-001",
                title="Harden checkout lock </script>",
                evidence_ids=("EV-001",),
                commits=3,
                pending=False,
                difficulty="HIGH_RISK",
                size="L",
            ),
            RecapItemEntry(
                repo_key="pay-api",
                group="payments",
                item_id="ITEM-002",
                title="Draft retry backoff",
                evidence_ids=("EV-002",),
                commits=1,
                pending=True,
            ),
        ),
    ).to_schema_dict()

    recap_html = render_html_report(recap, language="zh-CN")
    ev_index = _assert_offline_and_safe(recap_html)
    assert "pay-api:EV-001" in ev_index
    assert "pay-api:EV-002" in ev_index
    assert "日报 - Alice" in recap_html
    assert "data-ev-id=\"pay-api:EV-001\"" in recap_html
    assert "</script>\"" not in recap_html

    resume_payload = {
        "reportType": "PORTFOLIO_RESUME",
        "language": "en-US",
        "style": "star",
        "targetRole": "Staff Backend Engineer",
        "person": {"name": "Alice"},
        "professionalSummary": "Delivered reliable payment systems.",
        "projectGroups": [
            {
                "group": "payments",
                "bullets": [
                    {
                        "text": "Hardened checkout idempotency lock.",
                        "claimType": "DELIVERED",
                        "repoKeys": ["pay-api"],
                        "evidenceIds": ["pay-api:EV-001"],
                    }
                ],
            }
        ],
        "skills": ["PYTHON"],
        "pendingSelfInputs": ["Add P99 latency"],
        "warnings": [],
        "limitations": ["No unverifiable metrics."],
    }
    resume_html = render_html_report(resume_payload)
    res_ev = _assert_offline_and_safe(resume_html)
    assert "pay-api:EV-001" in res_ev
    assert "Cross-Project Resume Draft - Alice" in resume_html


def test_render_html_single_repo_variants_sanitize_paths_and_emails() -> None:
    assessment_payload = {
        "reportType": "WORK_ASSESSMENT",
        "schemaVersion": "2.0",
        "scopeType": "PERSON",
        "workloadSummary": {
            "completedItems": 1,
            "pendingItems": 0,
            "reworkItems": 0,
            "integrationItems": 0,
        },
        "difficultyDistribution": {"HIGH_RISK": 1, "COMPLEX": 0, "STANDARD": 0, "ROUTINE": 0},
        "subjects": [
            {
                "person": {"name": "Alice", "email": "alice@example.com"},
                "itemAssessments": [
                    {
                        "contributionItemId": "ITEM-001",
                        "completionBucket": "COMPLETED",
                        "difficulty": {"level": "HIGH_RISK"},
                        "size": {"band": "M"},
                        "evidenceIds": ["EV-001"],
                    }
                ],
            }
        ],
        "evidence": [
            {
                "id": "EV-001",
                "type": "COMMIT_CLUSTER",
                "summary": "Core payment lock",
                "commitHashes": ["abcdef123456"],
                "paths": ["src/lock.py"],
            }
        ],
        "warnings": [],
        "limitations": ["Deterministic rules only."],
    }
    assess_html = render_html_report(assessment_payload, language="zh-CN")
    ev = _assert_offline_and_safe(assess_html)
    assert "EV-001" in ev
    assert "alice@example.com" not in assess_html

    resume_single = {
        "reportType": "RESUME",
        "language": "zh-CN",
        "targetRole": "后端架构师",
        "person": {"name": "Alice"},
        "professionalSummary": "负责核心交易链路。",
        "experienceBullets": [{"text": "实现幂等锁", "evidenceIds": ["EV-001"]}],
        "evidence": [],
        "warnings": [],
        "limitations": ["仅基于 Git 事实。"],
    }
    single_res_html = render_html_report(resume_single)
    _assert_offline_and_safe(single_res_html)
    assert "Alice 个人简历草稿" in single_res_html

    project_payload = {
        "reportType": "PROJECT",
        "repository": "/opt/private-host/sample-service",
        "summary": {
            "people": 2,
            "commits": 10,
            "filesChanged": 8,
            "insertions": 90,
            "deletions": 5,
        },
        "contributionItems": [],
        "evidence": [],
        "warnings": [],
        "limitations": ["Deterministic."],
    }
    proj_html = render_html_report(project_payload, language="en-US")
    _assert_offline_and_safe(proj_html)
    assert "sample-service" in proj_html
    assert "/opt/private-host/" not in proj_html

    person_payload = {
        "reportType": "PERSON",
        "person": {"name": "Alice", "email": "hidden@example.com"},
        "summary": {"commits": 3, "filesChanged": 4, "insertions": 40, "deletions": 10},
        "contributionItems": [
            {
                "id": "ITEM-001",
                "title": "Add health endpoint",
                "confidence": "HIGH",
                "evidenceIds": ["EV-001"],
            }
        ],
        "evidence": [],
        "warnings": [],
        "limitations": ["Deterministic."],
    }
    person_html = render_html_report(person_payload, language="en-US", include_email=False)
    _assert_offline_and_safe(person_html)
    assert "hidden@example.com" not in person_html

    person_html_email = render_html_report(person_payload, language="en-US", include_email=True)
    assert "hidden@example.com" in person_html_email


def test_cli_html_export_across_single_repo_and_portfolio(tmp_path: Path) -> None:
    # 1. Single repo: gca report --format html & gca recap --format html
    repo_path = tmp_path / "html-repo"
    repo = GitRepoBuilder.create(repo_path)
    repo.commit_text(
        "src/app.py",
        "def run() -> int:\n    return 1\n",
        "feat(app): bootstrap service",
        name="Alice",
        email="alice@example.com",
        authored_at=datetime(2026, 5, 10, 10, 0, tzinfo=UTC),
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
    analyze_contributions(repo_path, person_selector="alice@example.com", llm_provider=None)

    report_html_path = tmp_path / "single-report.html"
    res_rep = runner.invoke(
        app,
        [
            "report",
            str(repo_path),
            "--run",
            "latest",
            "--format",
            "html",
            "--output",
            str(report_html_path),
        ],
    )
    assert res_rep.exit_code == ExitCode.SUCCESS, res_rep.output
    _assert_offline_and_safe(report_html_path.read_text(encoding="utf-8"))

    recap_html_path = tmp_path / "single-recap.html"
    res_rec = runner.invoke(
        app,
        [
            "recap",
            str(repo_path),
            "--person",
            "alice@example.com",
            "--since",
            "2026-05-01",
            "--until",
            "2026-05-31",
            "--format",
            "html",
            "--output",
            str(recap_html_path),
        ],
    )
    assert res_rec.exit_code == ExitCode.SUCCESS, res_rec.output
    _assert_offline_and_safe(recap_html_path.read_text(encoding="utf-8"))

    # 2. Portfolio: assess / resume / recap --format html
    fixture = build_golden_portfolio(tmp_path / "pf-root")
    portfolio_dir = fixture.portfolio_dir
    store = FilePortfolioStore(portfolio_dir)
    store.save_manifest(
        PortfolioManifest(
            name="html-portfolio",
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

    pf_assess_html = tmp_path / "pf-assess.html"
    res_pfa = runner.invoke(
        app,
        [
            "portfolio",
            "assess",
            str(portfolio_dir),
            "--person",
            "Alice",
            "--refresh",
            "--format",
            "html",
            "--output",
            str(pf_assess_html),
        ],
    )
    assert res_pfa.exit_code == ExitCode.SUCCESS, res_pfa.output
    _assert_offline_and_safe(pf_assess_html.read_text(encoding="utf-8"))

    pf_resume_html = tmp_path / "pf-resume.html"
    res_pfr = runner.invoke(
        app,
        [
            "portfolio",
            "resume",
            str(portfolio_dir),
            "--person",
            "Alice",
            "--format",
            "html",
            "--output",
            str(pf_resume_html),
        ],
    )
    assert res_pfr.exit_code == ExitCode.SUCCESS, res_pfr.output
    _assert_offline_and_safe(pf_resume_html.read_text(encoding="utf-8"))

    pf_recap_html = tmp_path / "pf-recap.html"
    res_pfrec = runner.invoke(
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
            "--format",
            "html",
            "--output",
            str(pf_recap_html),
        ],
    )
    assert res_pfrec.exit_code == ExitCode.SUCCESS, res_pfrec.output
    pf_recap_content = pf_recap_html.read_text(encoding="utf-8")
    ev_data = _assert_offline_and_safe(pf_recap_content)
    assert any(k.startswith("platform-api:") for k in ev_data)
