from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

from git_contribution_analyzer.adapters.git.native_git import NativeGitHistory
from git_contribution_analyzer.adapters.git.repository_discovery import discover_repository
from git_contribution_analyzer.adapters.storage.sqlite.database import (
    create_database_engine,
    initialize_database,
)
from git_contribution_analyzer.adapters.storage.sqlite.models import (
    commit_delivery,
    commits,
    file_changes,
    identity_aliases,
    repositories,
)
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.domain.errors import WorkspaceError
from git_contribution_analyzer.domain.models.insights import InsightsCommitInput
from git_contribution_analyzer.domain.services.insights_rules import compute_repository_insights


def _load_insights_commits(
    database_path: Path,
    repository_root: Path,
    *,
    since: datetime | None,
    until: datetime | None,
) -> tuple[InsightsCommitInput, ...]:
    engine = create_database_engine(database_path)
    try:
        with engine.connect() as connection:
            repo_row = connection.execute(
                select(repositories.c.id).where(
                    repositories.c.root_path == str(repository_root.resolve())
                )
            ).first()
            if repo_row is None:
                return ()
            repo_id = str(repo_row[0])

            stmt = (
                select(
                    commits.c.hash,
                    commits.c.body,
                    commits.c.is_merge,
                    commits.c.authored_at,
                    identity_aliases.c.person_id,
                    commit_delivery.c.status,
                )
                .select_from(
                    commits.join(
                        identity_aliases,
                        commits.c.author_alias_id == identity_aliases.c.id,
                    ).join(
                        commit_delivery,
                        (commit_delivery.c.repository_id == commits.c.repository_id)
                        & (commit_delivery.c.commit_hash == commits.c.hash),
                    )
                )
                .where(commits.c.repository_id == repo_id)
            )
            if since is not None:
                stmt = stmt.where(commits.c.authored_at >= since)
            if until is not None:
                stmt = stmt.where(commits.c.authored_at <= until)

            commit_rows = list(connection.execute(stmt).all())
            if not commit_rows:
                return ()

            commit_hashes = [str(row[0]) for row in commit_rows]
            paths_by_hash: dict[str, list[str]] = defaultdict(list)
            # 分批查询 file_changes 避免 SQLite IN 参数上限
            chunk_size = 500
            for start in range(0, len(commit_hashes), chunk_size):
                batch = commit_hashes[start : start + chunk_size]
                fc_rows = connection.execute(
                    select(
                        file_changes.c.commit_hash,
                        file_changes.c.new_path,
                        file_changes.c.old_path,
                    ).where(
                        (file_changes.c.repository_id == repo_id)
                        & (file_changes.c.commit_hash.in_(batch))
                        & (file_changes.c.is_excluded.is_(False))
                    )
                ).all()
                for c_hash, new_path, old_path in fc_rows:
                    resolved_path = str(new_path or old_path or "").strip()
                    if resolved_path:
                        paths_by_hash[str(c_hash)].append(resolved_path)

            return tuple(
                InsightsCommitInput(
                    commit_hash=str(row[0]),
                    author_key=str(row[4]),
                    body=str(row[1] or ""),
                    is_merge=bool(row[2]),
                    delivery_status=str(row[5]),
                    paths=tuple(paths_by_hash.get(str(row[0]), ())),
                    authored_at=row[3] if isinstance(row[3], datetime) else None,
                )
                for row in commit_rows
            )
    finally:
        engine.dispose()


def generate_insights(
    path: Path,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    auto_sync: bool = False,
    language: str = "zh-CN",
    max_modules: int = 30,
) -> dict[str, Any]:
    """生成仓库级协同署名轨迹与 Bus Factor 知识孤岛观察报告(零迁移、observation-only)."""
    repository = discover_repository(path)
    layout = WorkspaceLayout.for_repository(repository.root)
    if auto_sync:
        if not layout.root.is_dir():
            init_project(repository.root)
        index_repository(repository.root, full_rebuild=False)
    if not layout.database.is_file():
        raise WorkspaceError(
            "GCA workspace is not indexed yet; run 'gca init && gca index' or pass --auto-sync."
        )
    initialize_database(layout.database)

    commit_inputs = _load_insights_commits(
        layout.database,
        repository.root,
        since=since,
        until=until,
    )
    extra_gaps: list[str] = []
    if NativeGitHistory(repository.root).is_shallow_repository():
        extra_gaps.append(
            "Shallow Git clone detected; collaboration and Bus Factor observations "
            "may be incomplete."
        )

    report = compute_repository_insights(
        commit_inputs,
        repository_name=repository.root.name,
        language=language,
        since=since.isoformat() if since is not None else None,
        until=until.isoformat() if until is not None else None,
        extra_gaps=tuple(extra_gaps),
        max_modules=max_modules,
    )
    return report.to_schema_dict()
