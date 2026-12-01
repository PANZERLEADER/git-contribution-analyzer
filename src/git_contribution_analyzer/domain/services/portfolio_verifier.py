from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping
from collections.abc import Set as AbstractSet

from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioSummary,
    PortfolioVerificationIssue,
    PortfolioVerificationReport,
    RepoPortfolioObservation,
)

PREFIXED_EV_CHAIN_RE = re.compile(r"([A-Za-z0-9_.-]+):(EV-\d+(?:/EV-\d+)*)")
BARE_EV_IN_TEXT_RE = re.compile(r"(?<![:/A-Za-z0-9_-])EV-\d+")


def verify_portfolio_summary(
    summary: PortfolioSummary,
    observations: tuple[RepoPortfolioObservation, ...],
) -> PortfolioVerificationReport:
    """校验 PortfolioSummary 与成员仓原始观测之间的账实一致性不变量。"""
    issues: list[PortfolioVerificationIssue] = []
    matched = [obs for obs in observations if obs.commits > 0]
    obs_by_key = {obs.repo_key: obs for obs in matched}
    summary_by_key = {repo.repo_key: repo for repo in summary.repositories}

    if summary.scope.matched_repositories != len(summary.repositories):
        issues.append(
            PortfolioVerificationIssue(
                code="MATCHED_REPO_COUNT_MISMATCH",
                message=(
                    f"scope.matchedRepositories ({summary.scope.matched_repositories}) != "
                    f"len(repositories) ({len(summary.repositories)})"
                ),
                location="scope.matchedRepositories",
            )
        )

    missing_keys = sorted(set(obs_by_key) - set(summary_by_key))
    extra_keys = sorted(set(summary_by_key) - set(obs_by_key))
    for key in missing_keys:
        issues.append(
            PortfolioVerificationIssue(
                code="MISSING_REPOSITORY_IN_SUMMARY",
                message=f"Matched repository {key!r} is absent from PortfolioSummary",
                location=key,
            )
        )
    for key in extra_keys:
        issues.append(
            PortfolioVerificationIssue(
                code="UNKNOWN_REPOSITORY_IN_SUMMARY",
                message=f"Summary repository {key!r} has no matching observation",
                location=key,
            )
        )

    for key in sorted(set(obs_by_key) & set(summary_by_key)):
        obs = obs_by_key[key]
        rep = summary_by_key[key]
        per_repo_checks = (
            ("commits", rep.commits, obs.commits),
            ("delivered", rep.delivered, obs.delivered_commits),
            ("authoredOnly", rep.authored_only, obs.authored_only_commits),
            ("completedItems", rep.completed_items, obs.completed_items),
            ("pendingItems", rep.pending_items, obs.pending_items),
        )
        for field_name, actual, expected in per_repo_checks:
            if actual != expected:
                issues.append(
                    PortfolioVerificationIssue(
                        code="REPO_METRIC_MISMATCH",
                        message=f"{key}.{field_name}: summary={actual} != observation={expected}",
                        location=f"{key}.{field_name}",
                    )
                )

    totals_checks = (
        ("commits", summary.totals.commits, sum(obs.commits for obs in matched)),
        (
            "deliveredCommits",
            summary.totals.delivered_commits,
            sum(obs.delivered_commits for obs in matched),
        ),
        (
            "landedCommits",
            summary.totals.landed_commits,
            sum(obs.landed_commits for obs in matched),
        ),
        (
            "releasedCommits",
            summary.totals.released_commits,
            sum(obs.released_commits for obs in matched),
        ),
        (
            "authoredOnlyCommits",
            summary.totals.authored_only_commits,
            sum(obs.authored_only_commits for obs in matched),
        ),
        (
            "completedItems",
            summary.totals.completed_items,
            sum(obs.completed_items for obs in matched),
        ),
        (
            "pendingItems",
            summary.totals.pending_items,
            sum(obs.pending_items for obs in matched),
        ),
        (
            "reworkItems",
            summary.totals.rework_items,
            sum(obs.rework_items for obs in matched),
        ),
        (
            "integrationItems",
            summary.totals.integration_items,
            sum(obs.integration_items for obs in matched),
        ),
        (
            "difficulty.HIGH_RISK",
            summary.totals.difficulty.high_risk,
            sum(obs.difficulty.high_risk for obs in matched),
        ),
        (
            "difficulty.STANDARD",
            summary.totals.difficulty.standard,
            sum(obs.difficulty.standard for obs in matched),
        ),
        (
            "difficulty.ROUTINE",
            summary.totals.difficulty.routine,
            sum(obs.difficulty.routine for obs in matched),
        ),
        (
            "difficulty.COMPLEX",
            summary.totals.difficulty.complex,
            sum(obs.difficulty.complex for obs in matched),
        ),
    )
    for field_name, actual, expected in totals_checks:
        if actual != expected:
            issues.append(
                PortfolioVerificationIssue(
                    code="TOTAL_METRIC_MISMATCH",
                    message=f"totals.{field_name}: summary={actual} != sum={expected}",
                    location=f"totals.{field_name}",
                )
            )

    grouped_obs: dict[str, list[RepoPortfolioObservation]] = defaultdict(list)
    for obs in matched:
        grouped_obs[obs.group].append(obs)
    for group in summary.groups:
        members = grouped_obs.get(group.name, [])
        if group.commits != sum(obs.commits for obs in members):
            issues.append(
                PortfolioVerificationIssue(
                    code="GROUP_METRIC_MISMATCH",
                    message=(
                        f"group.{group.name}.commits: summary={group.commits} != "
                        f"sum={sum(obs.commits for obs in members)}"
                    ),
                    location=f"groups.{group.name}",
                )
            )
        if group.delivered_commits != sum(obs.delivered_commits for obs in members):
            issues.append(
                PortfolioVerificationIssue(
                    code="GROUP_METRIC_MISMATCH",
                    message=(
                        f"group.{group.name}.deliveredCommits: summary={group.delivered_commits}"
                        f" != sum={sum(obs.delivered_commits for obs in members)}"
                    ),
                    location=f"groups.{group.name}",
                )
            )

    return PortfolioVerificationReport(
        ok=not issues,
        issues=tuple(issues),
        checked_repositories=len(matched),
        checked_evidence_references=0,
    )


def verify_portfolio_markdown_references(
    markdown_text: str,
    evidence_index_by_repo: Mapping[str, AbstractSet[str]],
) -> PortfolioVerificationReport:
    """校验跨项目 Markdown 文档中的 `<repoKey>:EV-xxx` 引用合法性与存在性。"""
    issues: list[PortfolioVerificationIssue] = []

    for bare in BARE_EV_IN_TEXT_RE.findall(markdown_text):
        issues.append(
            PortfolioVerificationIssue(
                code="BARE_EVIDENCE_ID",
                message=f"Evidence ID {bare!r} is missing required '<repoKey>:' prefix",
                location=bare,
            )
        )

    checked_refs = 0
    for match in PREFIXED_EV_CHAIN_RE.finditer(markdown_text):
        repo_key = match.group(1)
        ev_ids = match.group(2).split("/")
        if repo_key not in evidence_index_by_repo:
            for ev_id in ev_ids:
                checked_refs += 1
                issues.append(
                    PortfolioVerificationIssue(
                        code="UNKNOWN_REPOSITORY",
                        message=f"Evidence reference uses unknown repository {repo_key!r}",
                        location=f"{repo_key}:{ev_id}",
                    )
                )
            continue

        valid_evs = evidence_index_by_repo[repo_key]
        for ev_id in ev_ids:
            checked_refs += 1
            if ev_id not in valid_evs and f"{repo_key}:{ev_id}" not in valid_evs:
                issues.append(
                    PortfolioVerificationIssue(
                        code="UNKNOWN_EVIDENCE_ID",
                        message=f"Evidence ID {ev_id!r} not found in repository {repo_key!r}",
                        location=f"{repo_key}:{ev_id}",
                    )
                )

    return PortfolioVerificationReport(
        ok=not issues,
        issues=tuple(issues),
        checked_repositories=len(evidence_index_by_repo),
        checked_evidence_references=checked_refs,
    )
