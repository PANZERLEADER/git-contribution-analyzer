from __future__ import annotations

from dataclasses import replace

from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityRule,
    RepoDifficultyCounts,
    RepoPortfolioObservation,
)
from git_contribution_analyzer.domain.services.portfolio_aggregation import (
    aggregate_portfolio_summary,
)
from git_contribution_analyzer.domain.services.portfolio_verifier import (
    verify_portfolio_markdown_references,
    verify_portfolio_summary,
)


def _sample_observations() -> tuple[RepoPortfolioObservation, ...]:
    return (
        RepoPortfolioObservation(
            repo_key="platform-api",
            group="core-platform",
            branch="main",
            indexed_head_commit="1111111",
            commits=4,
            landed_commits=3,
            released_commits=0,
            authored_only_commits=1,
            reverted_commits=0,
            merge_commits=0,
            file_change_records=8,
            insertions=90,
            deletions=20,
            completed_items=2,
            pending_items=1,
            rework_items=0,
            integration_items=0,
            difficulty=RepoDifficultyCounts(high_risk=1, standard=1),
            commits_by_email={"alice@example.com": 4},
            evidence_ids=("EV-001", "EV-002"),
        ),
        RepoPortfolioObservation(
            repo_key="billing-service",
            group="commerce",
            branch="main",
            indexed_head_commit="2222222",
            commits=2,
            landed_commits=2,
            released_commits=0,
            authored_only_commits=0,
            reverted_commits=0,
            merge_commits=0,
            file_change_records=4,
            insertions=50,
            deletions=5,
            completed_items=1,
            pending_items=0,
            rework_items=0,
            integration_items=0,
            difficulty=RepoDifficultyCounts(standard=1),
            commits_by_email={"alice@example.com": 2},
            evidence_ids=("EV-001",),
        ),
    )


def test_verify_portfolio_summary_passes_when_consistent() -> None:
    observations = _sample_observations()
    summary = aggregate_portfolio_summary(
        portfolio_name="backend-portfolio",
        gca_version="0.6.0",
        identity=PortfolioIdentityRule("alice", "alice@example.com"),
        observations=observations,
    )

    report = verify_portfolio_summary(summary, observations)

    assert report.ok is True
    assert report.issues == ()
    assert report.checked_repositories == 2


def test_verify_portfolio_summary_detects_tampered_totals_and_groups() -> None:
    observations = _sample_observations()
    summary = aggregate_portfolio_summary(
        portfolio_name="backend-portfolio",
        gca_version="0.6.0",
        identity=PortfolioIdentityRule("alice", "alice@example.com"),
        observations=observations,
    )
    tampered = replace(
        summary,
        totals=replace(summary.totals, commits=999),
        groups=(replace(summary.groups[0], commits=123), summary.groups[1]),
        repositories=(
            replace(summary.repositories[0], delivered=0),
            summary.repositories[1],
        ),
    )

    report = verify_portfolio_summary(tampered, observations)

    codes = {issue.code for issue in report.issues}
    assert report.ok is False
    assert "TOTAL_METRIC_MISMATCH" in codes
    assert "GROUP_METRIC_MISMATCH" in codes
    assert "REPO_METRIC_MISMATCH" in codes


def test_verify_portfolio_markdown_references_accepts_chains_and_catches_errors() -> None:
    evidence_index = {
        "platform-api": {"EV-001", "EV-002"},
        "billing-service": {"EV-001"},
    }

    valid_md = (
        "- 实现核心路由与单元测试 [Evidence: platform-api:EV-001/EV-002]\n"
        "- 实现幂等退款流程 [Evidence: billing-service:EV-001]\n"
    )
    ok_report = verify_portfolio_markdown_references(valid_md, evidence_index)
    assert ok_report.ok is True
    assert ok_report.checked_evidence_references == 3

    bad_md = (
        "- 遗漏仓库前缀 [Evidence: EV-001]\n"
        "- 引用未知仓库 [Evidence: unknown-repo:EV-001]\n"
        "- 引用不存在证据 [Evidence: billing-service:EV-999]\n"
    )
    bad_report = verify_portfolio_markdown_references(bad_md, evidence_index)
    codes = {issue.code for issue in bad_report.issues}
    assert bad_report.ok is False
    assert codes == {"BARE_EVIDENCE_ID", "UNKNOWN_REPOSITORY", "UNKNOWN_EVIDENCE_ID"}
