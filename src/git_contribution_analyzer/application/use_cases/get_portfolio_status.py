from __future__ import annotations

from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.use_cases.get_status import get_status
from git_contribution_analyzer.domain.errors import GcaError


def get_portfolio_status(portfolio_dir: Path) -> dict[str, Any]:
    """读取 Portfolio 清单与全部成员仓状态, 不因单个缺失仓库中断."""
    store = FilePortfolioStore(portfolio_dir)
    manifest = store.load_manifest()

    repo_statuses: list[dict[str, Any]] = []
    initialized_count = 0
    missing_count = 0
    unresolved_identities = 0

    for repo in manifest.repositories:
        resolved = store.resolve_repo_path(repo)
        if not resolved.is_dir():
            missing_count += 1
            repo_statuses.append(
                {
                    "repoKey": repo.repo_key,
                    "group": repo.group,
                    "status": "MISSING",
                    "workspaceInitialized": False,
                    "indexedCommits": 0,
                    "unresolvedIdentities": 0,
                }
            )
            continue
        try:
            st = get_status(resolved)
        except GcaError as exc:
            missing_count += 1
            repo_statuses.append(
                {
                    "repoKey": repo.repo_key,
                    "group": repo.group,
                    "status": "ERROR",
                    "error": str(exc),
                    "workspaceInitialized": False,
                    "indexedCommits": 0,
                    "unresolvedIdentities": 0,
                }
            )
            continue

        initialized = bool(st.get("workspaceInitialized"))
        if initialized:
            initialized_count += 1
        unresolved = int(st.get("unresolvedIdentities", 0))
        unresolved_identities += unresolved
        repo_statuses.append(
            {
                "repoKey": repo.repo_key,
                "group": repo.group,
                "status": "READY" if initialized else "NOT_INITIALIZED",
                "workspaceInitialized": initialized,
                "defaultBranch": repo.target_branch or st.get("defaultBranch"),
                "indexedCommit": st.get("indexedCommit"),
                "indexedCommits": int(st.get("indexedCommits", 0)),
                "unresolvedIdentities": unresolved,
                "lastSync": st.get("lastSync"),
            }
        )

    runs = store.list_runs()
    return {
        "portfolioName": manifest.name,
        "schemaVersion": manifest.schema_version,
        "totalRepositories": len(manifest.repositories),
        "initializedRepositories": initialized_count,
        "missingRepositories": missing_count,
        "unresolvedIdentities": unresolved_identities,
        "runs": len(runs),
        "latestRun": runs[-1] if runs else None,
        "repositories": repo_statuses,
    }
