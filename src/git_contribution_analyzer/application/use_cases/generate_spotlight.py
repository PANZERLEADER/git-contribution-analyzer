from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.git.native_git import NativeGitHistory
from git_contribution_analyzer.adapters.git.repository_discovery import discover_repository
from git_contribution_analyzer.adapters.storage.sqlite.analysis import SqliteAnalysisStore
from git_contribution_analyzer.adapters.storage.sqlite.database import initialize_database
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.application.ports.cancellation import (
    CancellationToken,
    NeverCancelledToken,
)
from git_contribution_analyzer.application.ports.progress import (
    NullProgressReporter,
    ProgressReporter,
)
from git_contribution_analyzer.application.use_cases.analyze_contributions import _branch_hashes
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.analysis import AnalysisFilters
from git_contribution_analyzer.domain.models.contribution import ContributionCommit
from git_contribution_analyzer.domain.models.spotlight import SpotlightHighlight, SpotlightRange
from git_contribution_analyzer.domain.models.work_assessment import CompletionBucket
from git_contribution_analyzer.domain.services.contribution_clustering import (
    cluster_contributions,
)
from git_contribution_analyzer.domain.services.difficulty_rules import assess_difficulty
from git_contribution_analyzer.domain.services.spotlight_rules import build_spotlight_report
from git_contribution_analyzer.domain.services.workload_rules import (
    assess_item_size,
    build_workload_baseline,
    classify_completion,
)

SpotlightRangeResolution = tuple[
    str,
    str | None,
    str | None,
    datetime | None,
    datetime | None,
    frozenset[str] | None,
    list[str],
]


def _resolve_spotlight_range(
    history: NativeGitHistory,
    *,
    since_tag: str | None,
    until_tag: str | None,
    since: datetime | None,
    until: datetime | None,
    branch: str | None,
    reference_now: datetime | None,
) -> SpotlightRangeResolution:
    """解析发版 Spotlight 范围: 显式 tag > 显式时间 > 自动最近两 tag > 最近 30 天."""
    warnings: list[str] = []
    has_tags = bool(since_tag or until_tag)
    has_dates = since is not None or until is not None
    if has_tags and has_dates:
        raise ConfigurationError(
            "Specify either tag selectors (--since-tag/--until-tag) or time boundaries "
            "(--since/--until), not both."
        )

    ordered_tags = history.list_tags_ordered()
    tag_time_map = dict(ordered_tags)

    if has_tags:
        effective_until_tag = until_tag.strip() if until_tag and until_tag.strip() else None
        effective_since_tag = since_tag.strip() if since_tag and since_tag.strip() else None
        until_ref = (
            f"refs/tags/{effective_until_tag}"
            if effective_until_tag
            else (branch or "HEAD")
        )
        since_ref = f"refs/tags/{effective_since_tag}" if effective_since_tag else None
        commit_hashes = history.commits_in_range(since_ref, until_ref)
        label = (
            f"{effective_since_tag}..{effective_until_tag or 'HEAD'}"
            if effective_since_tag
            else str(effective_until_tag)
        )
        return (
            label,
            effective_since_tag,
            effective_until_tag,
            tag_time_map.get(effective_since_tag) if effective_since_tag else None,
            tag_time_map.get(effective_until_tag) if effective_until_tag else None,
            commit_hashes,
            warnings,
        )

    if has_dates:
        if since is not None and until is not None and until < since:
            raise ConfigurationError("--until must be on or after --since")
        since_label = since.date().isoformat() if since is not None else "start"
        until_label = until.date().isoformat() if until is not None else "now"
        return (f"{since_label}..{until_label}", None, None, since, until, None, warnings)

    # 自动解析最近两个 Release Tag
    if len(ordered_tags) >= 2:
        prev_tag, prev_dt = ordered_tags[-2]
        latest_tag, latest_dt = ordered_tags[-1]
        commit_hashes = history.commits_in_range(
            f"refs/tags/{prev_tag}",
            f"refs/tags/{latest_tag}",
        )
        return (
            f"{prev_tag}..{latest_tag}",
            prev_tag,
            latest_tag,
            prev_dt,
            latest_dt,
            commit_hashes,
            warnings,
        )

    if len(ordered_tags) == 1:
        only_tag, only_dt = ordered_tags[0]
        commit_hashes = history.commits_in_range(None, f"refs/tags/{only_tag}")
        return (only_tag, None, only_tag, None, only_dt, commit_hashes, warnings)

    now = (reference_now or datetime.now(UTC)).astimezone(UTC)
    start_dt = now - timedelta(days=30)
    warnings.append(
        "No Git release tags found; defaulted Release Spotlight window to the last 30 days."
    )
    return ("last-30d", None, None, start_dt, now, None, warnings)


def generate_spotlight(
    path: Path,
    *,
    since_tag: str | None = None,
    until_tag: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    branch: str | None = None,
    max_highlights: int = 12,
    auto_sync: bool = False,
    reference_now: datetime | None = None,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
) -> dict[str, Any]:
    """生成面向开源维护者的发版工程聚焦报告(确定性里程碑与字母序贡献致谢, 零排名)."""
    active_cancellation = cancellation or NeverCancelledToken()
    active_progress = progress or NullProgressReporter()
    active_cancellation.raise_if_cancelled()

    repository = discover_repository(path)
    layout = WorkspaceLayout.for_repository(repository.root)
    if auto_sync:
        if not layout.database.is_file():
            init_project(
                repository.root,
                progress=active_progress,
                cancellation=active_cancellation,
            )
        else:
            index_repository(
                repository.root,
                full_rebuild=False,
                progress=active_progress,
                cancellation=active_cancellation,
            )

    initialize_database(layout.database)
    store = SqliteAnalysisStore(layout.database, str(repository.root))
    history = NativeGitHistory(repository.root)

    (
        label,
        resolved_since_tag,
        resolved_until_tag,
        resolved_since_dt,
        resolved_until_dt,
        tag_hashes,
        warnings,
    ) = _resolve_spotlight_range(
        history,
        since_tag=since_tag,
        until_tag=until_tag,
        since=since,
        until=until,
        branch=branch,
        reference_now=reference_now,
    )

    branch_hashes = _branch_hashes(repository.root, branch)
    if tag_hashes is not None and branch_hashes is not None:
        allowed_hashes: set[str] | None = set(tag_hashes) & branch_hashes
    elif tag_hashes is not None:
        allowed_hashes = set(tag_hashes)
    else:
        allowed_hashes = branch_hashes

    filters = AnalysisFilters(
        since=None if tag_hashes is not None else resolved_since_dt,
        until=None if tag_hashes is not None else resolved_until_dt,
        branch=branch,
    )

    all_commits_in_range: list[ContributionCommit] = []
    delivered_commits = 0
    released_commits = 0
    reverted_commits = 0
    contributor_areas: defaultdict[str, set[str]] = defaultdict(set)
    seen_commit_hashes: set[str] = set()

    for person_record in store.list_people_for_analysis():
        active_cancellation.raise_if_cancelled()
        commits = store.load_commits(
            person_record["id"],
            filters,
            allowed_hashes=allowed_hashes,
        )
        if not commits:
            continue
        delivered_subset = tuple(
            c for c in commits if c.delivery_status in {"LANDED", "RELEASED", "REVERTED"}
        )
        if not delivered_subset:
            continue

        person_name = str(person_record.get("name") or "").strip()
        for commit in delivered_subset:
            if commit.hash not in seen_commit_hashes:
                seen_commit_hashes.add(commit.hash)
                all_commits_in_range.append(commit)
                if commit.delivery_status == "RELEASED":
                    delivered_commits += 1
                    released_commits += 1
                elif commit.delivery_status == "LANDED":
                    delivered_commits += 1
                elif commit.delivery_status == "REVERTED":
                    reverted_commits += 1
            if person_name and commit.delivery_status in {"LANDED", "RELEASED"}:
                mods = commit.modules or ("root",)
                contributor_areas[person_name].update(mods)

    # 在仓库全局维度聚类非 merge 已交付提交, 确保 Evidence ID 全局唯一且跨协作者聚合自然
    non_merge_commits = tuple(
        sorted(
            (c for c in all_commits_in_range if not c.merge),
            key=lambda c: (c.authored_at, c.hash),
        )
    )
    clustered_items = cluster_contributions(non_merge_commits)
    baseline = build_workload_baseline(clustered_items) if clustered_items else None
    highlights: list[SpotlightHighlight] = []
    for item in clustered_items:
        bucket = classify_completion(item)
        if bucket != CompletionBucket.COMPLETED:
            continue
        size_res = assess_item_size(item, baseline=baseline)
        diff_res = assess_difficulty(item)
        area = item.modules[0] if item.modules else "root"
        highlights.append(
            SpotlightHighlight(
                item_id=item.id,
                title=item.title,
                area=area,
                commits=max(1, len(item.commits)),
                evidence_ids=item.evidence_ids,
                difficulty=diff_res.level.value,
                size=size_res.band.value,
            )
        )

    release_range = SpotlightRange(
        label=label,
        since_tag=resolved_since_tag,
        until_tag=resolved_until_tag,
        since=resolved_since_dt.isoformat() if resolved_since_dt is not None else None,
        until=resolved_until_dt.isoformat() if resolved_until_dt is not None else None,
        commits_in_range=len(all_commits_in_range),
    )

    report = build_spotlight_report(
        repository_name=repository.root.name,
        release_range=release_range,
        delivered_commits=delivered_commits,
        released_commits=released_commits,
        reverted_commits=reverted_commits,
        highlights=highlights,
        contributor_areas={k: tuple(sorted(v)) for k, v in contributor_areas.items()},
        warnings=warnings,
        max_highlights=max_highlights,
    )
    return {"report": report.to_schema_dict()}
