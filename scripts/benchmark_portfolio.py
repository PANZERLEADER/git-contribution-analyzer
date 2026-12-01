#!/usr/bin/env python3
"""Benchmark synthetic multi-repository portfolio aggregation, resume and verification."""

from __future__ import annotations

import argparse
import json
import time

from git_contribution_analyzer import __version__
from git_contribution_analyzer.adapters.reporting.portfolio_markdown import (
    render_portfolio_resume_markdown,
    render_portfolio_summary_markdown,
)
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    RepoDifficultyCounts,
    RepoPortfolioObservation,
    RepoResumeCandidateItem,
)
from git_contribution_analyzer.domain.models.resume import (
    ClaimStrength,
    ResumeLanguage,
    ResumeStyle,
)
from git_contribution_analyzer.domain.services.portfolio_aggregation import (
    aggregate_portfolio_summary,
)
from git_contribution_analyzer.domain.services.portfolio_resume_rules import (
    build_deterministic_portfolio_resume,
)
from git_contribution_analyzer.domain.services.portfolio_verifier import (
    verify_portfolio_markdown_references,
    verify_portfolio_summary,
)


def run_benchmark(*, repo_count: int = 50, group_count: int = 5) -> dict[str, object]:
    identity = PortfolioIdentityRule(
        canonical_name="alice",
        canonical_email="alice@example.com",
        aliases=(PortfolioIdentityAlias(email="alice-personal@example.org"),),
    )
    observations = tuple(
        RepoPortfolioObservation(
            repo_key=f"service-{idx:03d}",
            group=f"domain-{idx % group_count}",
            branch="main",
            indexed_head_commit=f"{idx:07x}",
            commits=120,
            landed_commits=85,
            released_commits=15,
            authored_only_commits=20,
            reverted_commits=0,
            merge_commits=18,
            file_change_records=300,
            insertions=4500,
            deletions=1200,
            completed_items=12,
            pending_items=3,
            rework_items=0,
            integration_items=18,
            difficulty=RepoDifficultyCounts(high_risk=2, standard=8, routine=2, complex=0),
            commits_by_email={"alice@example.com": 110, "alice-personal@example.org": 10},
            high_confidence_capabilities=("API_DESIGN", "DATABASE", "TESTING"),
            has_hotspot_signal=(idx % 2 == 0),
            has_coupling_signal=(idx % 3 == 0),
            first_authored_at="2025-01-01T00:00:00+00:00",
            last_authored_at="2026-06-30T00:00:00+00:00",
            evidence_ids=("EV-001", "EV-002", "EV-003"),
        )
        for idx in range(repo_count)
    )
    candidates = tuple(
        RepoResumeCandidateItem(
            repo_key=obs.repo_key,
            group=obs.group,
            item_id=f"CI-{j:03d}",
            evidence_ids=(f"EV-{j:03d}",),
            summary_text=f"Implemented service module {j} in {obs.repo_key}.",
            claim_strength=ClaimStrength.IMPLEMENTED,
            confidence="HIGH",
            pending=False,
            capabilities=obs.high_confidence_capabilities,
        )
        for obs in observations
        for j in (1, 2, 3)
    )
    evidence_index = {obs.repo_key: set(obs.evidence_ids) for obs in observations}

    t0 = time.perf_counter()
    summary = aggregate_portfolio_summary(
        portfolio_name="benchmark-portfolio",
        gca_version=__version__,
        identity=identity,
        observations=observations,
    )
    t1 = time.perf_counter()
    resume = build_deterministic_portfolio_resume(
        summary=summary,
        candidates=candidates,
        target_role="Senior Backend Engineer",
        language=ResumeLanguage.ZH_CN,
        style=ResumeStyle.STAR,
    )
    t2 = time.perf_counter()
    summary_md = render_portfolio_summary_markdown(summary.to_schema_dict())
    resume_md = render_portfolio_resume_markdown(resume.to_schema_dict())
    t3 = time.perf_counter()
    sum_check = verify_portfolio_summary(summary, observations)
    md_check = verify_portfolio_markdown_references(resume_md, evidence_index)
    t4 = time.perf_counter()

    assert sum_check.ok
    assert md_check.ok

    return {
        "repositories": repo_count,
        "groups": group_count,
        "totalCommits": summary.totals.commits,
        "aggregateMs": round((t1 - t0) * 1000, 3),
        "resumeMs": round((t2 - t1) * 1000, 3),
        "renderMs": round((t3 - t2) * 1000, 3),
        "verifyMs": round((t4 - t3) * 1000, 3),
        "totalMs": round((t4 - t0) * 1000, 3),
        "summaryMarkdownBytes": len(summary_md.encode("utf-8")),
        "resumeMarkdownBytes": len(resume_md.encode("utf-8")),
        "checkedEvidenceReferences": md_check.checked_evidence_references,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark GCA portfolio domain pipeline.")
    parser.add_argument("--repos", type=int, default=50)
    parser.add_argument("--groups", type=int, default=5)
    args = parser.parse_args()
    print(json.dumps(run_benchmark(repo_count=args.repos, group_count=args.groups), indent=2))


if __name__ == "__main__":
    main()
