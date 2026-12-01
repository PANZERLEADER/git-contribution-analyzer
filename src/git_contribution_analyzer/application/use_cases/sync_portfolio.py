from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any

from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.ports.cancellation import (
    CancellationToken,
    NeverCancelledToken,
)
from git_contribution_analyzer.application.ports.progress import (
    NullProgressReporter,
    ProgressEvent,
    ProgressReporter,
)
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.application.use_cases.list_identities import list_identities
from git_contribution_analyzer.application.use_cases.map_identity import map_identity
from git_contribution_analyzer.domain.errors import ConfigurationError, GcaError
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityRule,
    PortfolioRepoSpec,
)

RepoProgressCallback = Callable[[str, int, int, str], None]


def apply_portfolio_identities(
    repo_path: Path,
    rules: tuple[PortfolioIdentityRule, ...],
) -> int:
    """将 Portfolio 级精确邮箱/别名规则幂等地同步到单个成员仓."""
    if not rules:
        return 0
    persons = list_identities(repo_path)["persons"]
    mapped = 0
    for rule in rules:
        canonical_email_low = rule.canonical_email.lower()
        alias_matchers = [
            (alias.email.lower(), alias.name) for alias in rule.aliases
        ]
        for person in persons:
            person_email = str(person.get("email") or "").lower()
            person_confirmed = bool(person.get("confirmed"))
            for alias in person.get("aliases", []):
                alias_email = str(alias.get("email") or "")
                alias_name = str(alias.get("name") or "")
                alias_email_low = alias_email.lower()
                is_canonical_match = alias_email_low == canonical_email_low
                is_alias_match = any(
                    email_low == alias_email_low
                    and (expected_name is None or expected_name == alias_name)
                    for email_low, expected_name in alias_matchers
                )
                if not (is_canonical_match or is_alias_match):
                    continue
                if (
                    person_confirmed
                    and person_email == canonical_email_low
                    and bool(alias.get("confirmed"))
                ):
                    continue
                map_identity(
                    repo_path,
                    name=alias_name,
                    email=alias_email,
                    person_name=rule.canonical_name,
                    person_email=rule.canonical_email,
                )
                mapped += 1
    return mapped


def _sync_single_repo(
    *,
    repo: PortfolioRepoSpec,
    repo_path: Path,
    identities: tuple[PortfolioIdentityRule, ...],
    full_rebuild: bool,
    progress: ProgressReporter,
    cancellation: CancellationToken,
) -> dict[str, Any]:
    cancellation.raise_if_cancelled()
    if not repo_path.is_dir():
        raise GcaError(f"Repository path does not exist: {repo.repo_key}")
    layout = WorkspaceLayout.for_repository(repo_path)
    if not layout.root.is_dir():
        init_project(
            repo_path,
            progress=progress,
            cancellation=cancellation,
        )
        action = "initialized"
    else:
        index_repository(
            repo_path,
            full_rebuild=full_rebuild,
            progress=progress,
            cancellation=cancellation,
        )
        action = "rebuilt" if full_rebuild else "synced"

    mapped_count = apply_portfolio_identities(repo_path, identities)
    return {
        "repoKey": repo.repo_key,
        "group": repo.group,
        "action": action,
        "identitiesMapped": mapped_count,
    }


def sync_portfolio(
    portfolio_dir: Path,
    *,
    full_rebuild: bool = False,
    continue_on_error: bool = True,
    concurrency: int = 1,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
    on_repo_progress: RepoProgressCallback | None = None,
) -> dict[str, Any]:
    """批量初始化/同步全部成员仓并统一应用 Portfolio 身份归一规则, 支持并发与逐仓进度."""
    if concurrency < 1:
        raise ConfigurationError("concurrency must be at least 1")

    active_progress = progress or NullProgressReporter()
    active_cancellation = cancellation or NeverCancelledToken()
    store = FilePortfolioStore(portfolio_dir)
    manifest = store.load_manifest()

    repos = manifest.repositories
    total = len(repos)
    order_index = {repo.repo_key: idx for idx, repo in enumerate(repos)}
    synced: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    completed_count = 0
    progress_lock = Lock()

    def _notify(repo: PortfolioRepoSpec, repo_path: Path, detail: str) -> None:
        nonlocal completed_count
        with progress_lock:
            completed_count += 1
            current = completed_count
            active_progress.report(
                ProgressEvent(
                    task_id=f"portfolio-sync:{manifest.name}",
                    operation="portfolio-sync",
                    stage="syncing",
                    repository=repo_path,
                    current=current,
                    total=total,
                    message=f"{repo.repo_key}: {detail}",
                    occurred_at=datetime.now(UTC),
                )
            )
            if on_repo_progress is not None:
                on_repo_progress(repo.repo_key, current, total, detail)

    if concurrency == 1 or total <= 1:
        for repo in repos:
            active_cancellation.raise_if_cancelled()
            repo_path = store.resolve_repo_path(repo)
            try:
                outcome = _sync_single_repo(
                    repo=repo,
                    repo_path=repo_path,
                    identities=manifest.identities,
                    full_rebuild=full_rebuild,
                    progress=active_progress,
                    cancellation=active_cancellation,
                )
                synced.append(outcome)
                _notify(
                    repo,
                    repo_path,
                    f"{outcome['action']} ({outcome['identitiesMapped']} identities mapped)",
                )
            except GcaError as exc:
                if not continue_on_error:
                    raise
                failed.append({"repoKey": repo.repo_key, "error": str(exc)})
                _notify(repo, repo_path, f"failed ({exc})")
    else:
        max_workers = min(concurrency, total)
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {
                executor.submit(
                    _sync_single_repo,
                    repo=repo,
                    repo_path=store.resolve_repo_path(repo),
                    identities=manifest.identities,
                    full_rebuild=full_rebuild,
                    progress=active_progress,
                    cancellation=active_cancellation,
                ): (repo, store.resolve_repo_path(repo))
                for repo in repos
            }
            for future in as_completed(future_map):
                repo, repo_path = future_map[future]
                try:
                    outcome = future.result()
                    synced.append(outcome)
                    _notify(
                        repo,
                        repo_path,
                        f"{outcome['action']} ({outcome['identitiesMapped']} identities mapped)",
                    )
                except GcaError as exc:
                    if not continue_on_error:
                        raise
                    failed.append({"repoKey": repo.repo_key, "error": str(exc)})
                    _notify(repo, repo_path, f"failed ({exc})")

    synced.sort(key=lambda item: order_index[str(item["repoKey"])])
    failed.sort(key=lambda item: order_index[str(item["repoKey"])])

    status = "COMPLETED" if not failed else ("PARTIAL" if synced else "FAILED")
    return {
        "portfolioName": manifest.name,
        "status": status,
        "totalRepositories": total,
        "syncedRepositories": len(synced),
        "failedRepositories": len(failed),
        "synced": synced,
        "failed": failed,
    }
