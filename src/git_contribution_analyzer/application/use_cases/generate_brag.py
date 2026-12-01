from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from git_contribution_analyzer.adapters.git.repository_discovery import discover_repository
from git_contribution_analyzer.adapters.outcomes.yaml_store import (
    default_outcomes_path,
    load_outcomes_if_exists,
)
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.ports.cancellation import (
    CancellationToken,
    NeverCancelledToken,
)
from git_contribution_analyzer.application.ports.progress import (
    NullProgressReporter,
    ProgressReporter,
)
from git_contribution_analyzer.application.services.default_person import (
    resolve_portfolio_default_person,
    resolve_repo_default_person,
)
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.assess_portfolio import (
    resolve_portfolio_identity,
)
from git_contribution_analyzer.application.use_cases.assess_work import assess_work
from git_contribution_analyzer.application.use_cases.generate_recap import (
    _confirm_exact_email_identity_if_needed,
    extract_repo_recap_slice,
)
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.application.use_cases.sync_portfolio import sync_portfolio
from git_contribution_analyzer.domain.errors import GcaError, IdentityResolutionError
from git_contribution_analyzer.domain.models.analysis import AnalysisFilters
from git_contribution_analyzer.domain.models.brag import BragDeliveredItem, BragScope
from git_contribution_analyzer.domain.models.resume import VerifiedOutcome
from git_contribution_analyzer.domain.services.brag_rules import (
    build_brag_document,
    resolve_brag_period,
)

IdGenerator = Callable[[], str]


def _load_target_outcomes(
    target_dir: Path,
    outcomes_file: Path | None,
) -> tuple[VerifiedOutcome, ...]:
    path = (
        outcomes_file.expanduser().resolve()
        if outcomes_file is not None
        else default_outcomes_path(target_dir)
    )
    return load_outcomes_if_exists(path)


def generate_brag(
    path: Path,
    *,
    person_selector: str | None = None,
    year: int | None = None,
    quarter: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    branch: str | None = None,
    outcomes_file: Path | None = None,
    auto_sync: bool = False,
    reference_now: datetime | None = None,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
) -> dict[str, Any]:
    """生成单仓库年度/季度 Brag Document(自动关联本地 outcomes.yml)."""
    active_cancellation = cancellation or NeverCancelledToken()
    active_progress = progress or NullProgressReporter()
    active_cancellation.raise_if_cancelled()

    period = resolve_brag_period(
        year=year,
        quarter=quarter,
        since=since,
        until=until,
        reference_now=reference_now,
    )
    repository = discover_repository(path)
    repo_key = repository.root.name

    if auto_sync:
        layout = WorkspaceLayout.for_repository(repository.root)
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

    resolved_selector = (
        person_selector.strip()
        if person_selector and person_selector.strip()
        else resolve_repo_default_person(repository.root)
    )
    if auto_sync:
        _confirm_exact_email_identity_if_needed(repository.root, resolved_selector)

    filters = AnalysisFilters(since=period.since, until=period.until, branch=branch)
    analysis = analyze_contributions(
        repository.root,
        person_selector=resolved_selector,
        filters=filters,
        llm_provider=None,
    )
    assessment = assess_work(
        repository.root,
        person_selectors=(resolved_selector,),
        filters=filters,
        llm_provider=None,
        progress=active_progress,
        cancellation=active_cancellation,
    )
    repo_slice = extract_repo_recap_slice(
        repo_key=repo_key,
        group="repository",
        analysis=analysis,
        assessment=assessment,
    )
    delivered_items = tuple(
        BragDeliveredItem(
            repo_key=item.repo_key,
            group=item.group,
            item_id=item.item_id,
            title=item.title,
            commits=item.commits,
            evidence_ids=item.evidence_ids,
            difficulty=item.difficulty,
            size=item.size,
        )
        for item in repo_slice.items
        if not item.pending
    )
    outcomes = _load_target_outcomes(repository.root, outcomes_file)

    report = build_brag_document(
        report_type="BRAG_DOCUMENT",
        period=period,
        scope=BragScope(
            mode="REPOSITORY",
            name=repo_key,
            repositories=1,
            matched_repositories=1 if repo_slice.commits > 0 else 0,
        ),
        person_name=repo_slice.person_name,
        commits=repo_slice.commits,
        delivered_commits=repo_slice.delivered_commits,
        delivered_items=delivered_items,
        outcomes=outcomes,
        warnings=repo_slice.warnings,
    )
    return {"report": report.to_schema_dict()}


def generate_portfolio_brag(
    portfolio_dir: Path,
    *,
    person_selector: str | None = None,
    year: int | None = None,
    quarter: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    outcomes_file: Path | None = None,
    refresh: bool = False,
    continue_on_error: bool = True,
    reference_now: datetime | None = None,
    id_generator: IdGenerator | None = None,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
) -> dict[str, Any]:
    """生成多仓年度/季度 Brag Document 并持久化至 `.gca-portfolio/runs/`."""
    active_cancellation = cancellation or NeverCancelledToken()
    active_progress = progress or NullProgressReporter()
    next_id = id_generator or (lambda: str(uuid4()))

    period = resolve_brag_period(
        year=year,
        quarter=quarter,
        since=since,
        until=until,
        reference_now=reference_now,
    )
    store = FilePortfolioStore(portfolio_dir)
    manifest = store.load_manifest()
    resolved_selector = (
        person_selector.strip()
        if person_selector and person_selector.strip()
        else resolve_portfolio_default_person(portfolio_dir)
    )
    identity = resolve_portfolio_identity(resolved_selector, manifest.identities)

    if refresh:
        sync_portfolio(
            portfolio_dir,
            continue_on_error=continue_on_error,
            progress=active_progress,
            cancellation=active_cancellation,
        )

    filters = AnalysisFilters(since=period.since, until=period.until)
    matched_repos = 0
    total_commits = 0
    delivered_commits = 0
    all_delivered: list[BragDeliveredItem] = []
    failed: list[dict[str, str]] = []
    warnings: list[str] = []

    for repo in manifest.repositories:
        active_cancellation.raise_if_cancelled()
        repo_path = store.resolve_repo_path(repo)
        try:
            if not repo_path.is_dir():
                raise GcaError(f"Repository path does not exist: {repo.repo_key}")
            try:
                analysis = analyze_contributions(
                    repo_path,
                    person_selector=identity.canonical_email,
                    filters=filters,
                    llm_provider=None,
                )
                assessment = assess_work(
                    repo_path,
                    person_selectors=(identity.canonical_email,),
                    filters=filters,
                    llm_provider=None,
                )
            except IdentityResolutionError:
                continue
        except GcaError as exc:
            if not continue_on_error:
                raise
            failed.append({"repoKey": repo.repo_key, "error": str(exc)})
            warnings.append(f"Repository {repo.repo_key} skipped due to error: {exc}")
            continue

        repo_slice = extract_repo_recap_slice(
            repo_key=repo.repo_key,
            group=repo.group,
            analysis=analysis,
            assessment=assessment,
        )
        if repo_slice.commits > 0:
            matched_repos += 1
        total_commits += repo_slice.commits
        delivered_commits += repo_slice.delivered_commits
        for item in repo_slice.items:
            if item.pending:
                continue
            all_delivered.append(
                BragDeliveredItem(
                    repo_key=item.repo_key,
                    group=item.group,
                    item_id=item.item_id,
                    title=item.title,
                    commits=item.commits,
                    evidence_ids=item.evidence_ids,
                    difficulty=item.difficulty,
                    size=item.size,
                )
            )

    outcomes = _load_target_outcomes(portfolio_dir, outcomes_file)
    report = build_brag_document(
        report_type="PORTFOLIO_BRAG_DOCUMENT",
        period=period,
        scope=BragScope(
            mode="PORTFOLIO",
            name=manifest.name,
            repositories=max(1, len(manifest.repositories)),
            matched_repositories=matched_repos,
        ),
        person_name=identity.canonical_name,
        commits=total_commits,
        delivered_commits=delivered_commits,
        delivered_items=all_delivered,
        outcomes=outcomes,
        warnings=warnings,
    )
    payload = report.to_schema_dict()
    run_id = next_id()
    store.save_run(run_id, "PORTFOLIO_BRAG_DOCUMENT", payload)
    return {
        "runId": run_id,
        "status": "PARTIAL" if failed else "COMPLETED",
        "failed": failed,
        "report": payload,
    }
