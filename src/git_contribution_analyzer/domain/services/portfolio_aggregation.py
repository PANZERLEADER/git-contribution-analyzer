from __future__ import annotations

import hashlib
import json
from collections import defaultdict

from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioCapabilityCoverage,
    PortfolioGroupSummary,
    PortfolioIdentityRule,
    PortfolioIdentitySummary,
    PortfolioRepoSummary,
    PortfolioScopeSummary,
    PortfolioStructuralObservation,
    PortfolioSummary,
    PortfolioTotals,
    RepoDifficultyCounts,
    RepoPortfolioObservation,
)

PORTFOLIO_RULE_VERSION = "portfolio-rules-v1"

DEFAULT_PORTFOLIO_LIMITATIONS = (
    "Git evidence does not prove revenue, user growth, online performance, working hours, "
    "production deployment status, or sole ownership.",
    "Delivered commits (LANDED + RELEASED) mean reachable from each repository's configured "
    "target branch and are not equivalent to production release.",
    "Commit counts, line counts, and observation-only structural signals are not performance "
    "ratings or ranking inputs.",
)


def compute_portfolio_snapshot_id(
    *,
    portfolio_name: str,
    identity: PortfolioIdentityRule,
    observations: tuple[RepoPortfolioObservation, ...],
    mode: str,
    rule_version: str = PORTFOLIO_RULE_VERSION,
) -> str:
    """根据规范化 JSON 计算确定性 Portfolio 快照 ID (SHA-256)."""
    sorted_aliases = sorted(
        identity.aliases,
        key=lambda alias: (alias.email, alias.name or ""),
    )
    canonical_payload = {
        "portfolioName": portfolio_name,
        "ruleVersion": rule_version,
        "mode": mode,
        "identity": {
            "canonicalName": identity.canonical_name,
            "canonicalEmail": identity.canonical_email,
            "aliases": [
                {"email": alias.email, "name": alias.name} for alias in sorted_aliases
            ],
        },
        "repositories": [
            {
                "repoKey": obs.repo_key,
                "group": obs.group,
                "branch": obs.branch,
                "indexedHeadCommit": obs.indexed_head_commit,
                "commits": obs.commits,
                "delivered": obs.delivered_commits,
            }
            for obs in sorted(observations, key=lambda item: item.repo_key)
        ],
    }
    encoded = json.dumps(
        canonical_payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def aggregate_portfolio_summary(
    *,
    portfolio_name: str,
    gca_version: str,
    identity: PortfolioIdentityRule,
    observations: tuple[RepoPortfolioObservation, ...],
    mode: str = "deterministic-no-llm",
    discovered_repositories: int | None = None,
    failed_repositories: int = 0,
    warnings: tuple[str, ...] = (),
    identity_notes: tuple[str, ...] = (),
) -> PortfolioSummary:
    """将多个成员仓的确定性观测聚合为不可变 PortfolioSummary。"""
    if failed_repositories < 0:
        raise ValueError("failed_repositories must be non-negative")

    seen_keys: set[str] = set()
    for obs in observations:
        if obs.repo_key in seen_keys:
            raise ValueError(f"Duplicate repo_key in observations: {obs.repo_key!r}")
        seen_keys.add(obs.repo_key)

    matched = tuple(obs for obs in observations if obs.commits > 0)
    discovered = (
        discovered_repositories
        if discovered_repositories is not None
        else len(observations) + failed_repositories
    )

    commits_by_email: dict[str, int] = defaultdict(int)
    capability_repos: dict[str, set[str]] = defaultdict(set)
    group_order: list[str] = []
    group_buckets: dict[str, list[RepoPortfolioObservation]] = defaultdict(list)

    first_authored_candidates: list[str] = []
    last_authored_candidates: list[str] = []

    for obs in matched:
        if obs.group not in group_buckets:
            group_order.append(obs.group)
        group_buckets[obs.group].append(obs)
        for email, count in obs.commits_by_email.items():
            commits_by_email[email] += count
        for capability in obs.high_confidence_capabilities:
            capability_repos[capability].add(obs.repo_key)
        if obs.first_authored_at:
            first_authored_candidates.append(obs.first_authored_at)
        if obs.last_authored_at:
            last_authored_candidates.append(obs.last_authored_at)

    selectors: list[str] = [identity.canonical_name, identity.canonical_email]
    for alias in identity.aliases:
        if alias.name and alias.name not in selectors:
            selectors.append(alias.name)
        if alias.email not in selectors:
            selectors.append(alias.email)

    identity_summary = PortfolioIdentitySummary(
        canonical_name=identity.canonical_name,
        canonical_email=identity.canonical_email,
        merged_selectors=tuple(selectors),
        commits_by_email=dict(sorted(commits_by_email.items())),
        notes=identity_notes
        or (
            "Alias email commits are merged into the canonical person without double counting.",
        ),
    )

    scope_summary = PortfolioScopeSummary(
        discovered_repositories=discovered,
        matched_repositories=len(matched),
        failed_repositories=failed_repositories,
        first_authored_at=min(first_authored_candidates) if first_authored_candidates else None,
        last_authored_at=max(last_authored_candidates) if last_authored_candidates else None,
    )

    totals = PortfolioTotals(
        commits=sum(obs.commits for obs in matched),
        delivered_commits=sum(obs.delivered_commits for obs in matched),
        landed_commits=sum(obs.landed_commits for obs in matched),
        released_commits=sum(obs.released_commits for obs in matched),
        authored_only_commits=sum(obs.authored_only_commits for obs in matched),
        reverted_commits=sum(obs.reverted_commits for obs in matched),
        merge_commits=sum(obs.merge_commits for obs in matched),
        file_change_records=sum(obs.file_change_records for obs in matched),
        insertions=sum(obs.insertions for obs in matched),
        deletions=sum(obs.deletions for obs in matched),
        completed_items=sum(obs.completed_items for obs in matched),
        pending_items=sum(obs.pending_items for obs in matched),
        rework_items=sum(obs.rework_items for obs in matched),
        integration_items=sum(obs.integration_items for obs in matched),
        difficulty=RepoDifficultyCounts(
            high_risk=sum(obs.difficulty.high_risk for obs in matched),
            standard=sum(obs.difficulty.standard for obs in matched),
            routine=sum(obs.difficulty.routine for obs in matched),
            complex=sum(obs.difficulty.complex for obs in matched),
        ),
    )

    groups = tuple(
        PortfolioGroupSummary(
            name=group_name,
            repositories=len(group_buckets[group_name]),
            commits=sum(obs.commits for obs in group_buckets[group_name]),
            delivered_commits=sum(obs.delivered_commits for obs in group_buckets[group_name]),
            authored_only_commits=sum(
                obs.authored_only_commits for obs in group_buckets[group_name]
            ),
            merge_commits=sum(obs.merge_commits for obs in group_buckets[group_name]),
            file_change_records=sum(
                obs.file_change_records for obs in group_buckets[group_name]
            ),
            insertions=sum(obs.insertions for obs in group_buckets[group_name]),
            deletions=sum(obs.deletions for obs in group_buckets[group_name]),
            completed_items=sum(obs.completed_items for obs in group_buckets[group_name]),
            pending_items=sum(obs.pending_items for obs in group_buckets[group_name]),
            high_risk_items=sum(obs.difficulty.high_risk for obs in group_buckets[group_name]),
        )
        for group_name in group_order
    )

    capabilities = tuple(
        PortfolioCapabilityCoverage(capability=cap, repositories=len(repo_set))
        for cap, repo_set in sorted(
            capability_repos.items(),
            key=lambda pair: (-len(pair[1]), pair[0]),
        )
    )

    structural_observation = PortfolioStructuralObservation(
        hotspot_signal_repositories=sum(1 for obs in matched if obs.has_hotspot_signal),
        coupling_signal_repositories=sum(1 for obs in matched if obs.has_coupling_signal),
        historical_baseline_builds=sum(obs.historical_baseline_builds for obs in matched),
        affects_difficulty_ranking_or_resume=False,
    )

    repo_summaries = tuple(
        PortfolioRepoSummary(
            repo_key=obs.repo_key,
            group=obs.group,
            branch=obs.branch,
            indexed_head_commit=obs.indexed_head_commit,
            commits=obs.commits,
            delivered=obs.delivered_commits,
            authored_only=obs.authored_only_commits,
            completed_items=obs.completed_items,
            pending_items=obs.pending_items,
        )
        for obs in matched
    )

    snapshot_id = compute_portfolio_snapshot_id(
        portfolio_name=portfolio_name,
        identity=identity,
        observations=matched,
        mode=mode,
    )

    return PortfolioSummary(
        portfolio_snapshot_id=snapshot_id,
        portfolio_name=portfolio_name,
        gca_version=gca_version,
        mode=mode,
        identity=identity_summary,
        scope=scope_summary,
        totals=totals,
        groups=groups,
        high_confidence_capabilities=capabilities,
        structural_observation=structural_observation,
        repositories=repo_summaries,
        warnings=warnings,
        limitations=DEFAULT_PORTFOLIO_LIMITATIONS,
    )
