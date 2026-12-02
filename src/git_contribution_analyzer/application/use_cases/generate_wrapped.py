from __future__ import annotations

from collections import Counter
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
from git_contribution_analyzer.adapters.storage.sqlite.analysis import SqliteAnalysisStore
from git_contribution_analyzer.adapters.storage.sqlite.database import initialize_database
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
    _branch_hashes,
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
from git_contribution_analyzer.domain.models.brag import BragDeliveredItem
from git_contribution_analyzer.domain.models.resume import VerifiedOutcome
from git_contribution_analyzer.domain.models.wrapped import WrappedScope
from git_contribution_analyzer.domain.services.wrapped_rules import (
    build_wrapped_report,
    normalize_privacy_mode,
    resolve_wrapped_period,
)

IdGenerator = Callable[[], str]


def _load_outcomes(target_dir: Path, outcomes_file: Path | None) -> tuple[VerifiedOutcome, ...]:
    path = (
        outcomes_file.expanduser().resolve()
        if outcomes_file is not None
        else default_outcomes_path(target_dir)
    )
    return load_outcomes_if_exists(path)


def _extract_repo_wrapped_metrics(
    repo_root: Path,
    *,
    person_selector: str,
    filters: AnalysisFilters,
    analysis: dict[str, Any],
    period_tz: Any,
) -> tuple[Counter[str], Counter[str], Counter[str]]:
    """从 SQLite 索引与分析结果提取按月交付节奏与模块/领域计数."""
    layout = WorkspaceLayout.for_repository(repo_root)
    initialize_database(layout.database)
    store = SqliteAnalysisStore(layout.database, str(repo_root))
    person_record = store.resolve_confirmed_person(person_selector)
    allowed_hashes = _branch_hashes(repo_root, filters.branch)
    commits = store.load_commits(person_record["id"], filters, allowed_hashes=allowed_hashes)

    monthly_commits: Counter[str] = Counter()
    commit_month_by_hash: dict[str, str] = {}
    for commit in commits:
        local_dt = commit.authored_at.astimezone(period_tz)
        month_key = f"{local_dt.year:04d}-{local_dt.month:02d}"
        commit_month_by_hash[commit.hash] = month_key
        if commit.delivery_status in {"LANDED", "RELEASED"}:
            monthly_commits[month_key] += 1

    monthly_items: Counter[str] = Counter()
    for item in analysis.get("contributionItems", []):
        hashes = [str(h) for h in item.get("commitHashes", []) if str(h) in commit_month_by_hash]
        if not hashes:
            continue
        latest_month = max(commit_month_by_hash[h] for h in hashes)
        monthly_items[latest_month] += 1

    areas: Counter[str] = Counter()
    for mod in analysis.get("modules", []):
        name = str(mod.get("name") or "").strip()
        count = int(mod.get("commits", 0))
        if name and count > 0:
            areas[name] += count
    return monthly_commits, monthly_items, areas


def generate_wrapped(
    path: Path,
    *,
    person_selector: str | None = None,
    year: int | None = None,
    quarter: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    branch: str | None = None,
    privacy_mode: str = "public",
    display_name: str | None = None,
    outcomes_file: Path | None = None,
    auto_sync: bool = False,
    reference_now: datetime | None = None,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
) -> dict[str, Any]:
    """生成单仓库反水分年度/季度工程画像(支持 public / strict 隐私级别)."""
    active_cancellation = cancellation or NeverCancelledToken()
    active_progress = progress or NullProgressReporter()
    active_cancellation.raise_if_cancelled()

    normalized_privacy = normalize_privacy_mode(privacy_mode)
    period = resolve_wrapped_period(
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
    monthly_commits, monthly_items, areas = _extract_repo_wrapped_metrics(
        repository.root,
        person_selector=resolved_selector,
        filters=filters,
        analysis=analysis,
        period_tz=period.since.tzinfo,
    )
    deliveries = analysis.get("deliveryStatuses") or {}
    outcomes = _load_outcomes(repository.root, outcomes_file)

    report = build_wrapped_report(
        report_type="WRAPPED",
        privacy_mode=normalized_privacy,
        period=period,
        scope=WrappedScope(
            mode="REPOSITORY",
            name=repo_key,
            repositories=1,
            matched_repositories=1 if repo_slice.commits > 0 else 0,
        ),
        person_name=repo_slice.person_name,
        display_name_override=display_name,
        total_commits=repo_slice.commits,
        landed_commits=int(deliveries.get("LANDED", 0)),
        released_commits=int(deliveries.get("RELEASED", 0)),
        authored_only_commits=int(deliveries.get("AUTHORED_ONLY", 0)),
        reverted_commits=int(deliveries.get("REVERTED", 0)),
        delivered_items=delivered_items,
        monthly_delivered_commits=monthly_commits,
        monthly_completed_items=monthly_items,
        area_counts=areas,
        outcomes=outcomes,
        warnings=repo_slice.warnings,
    )
    return {"report": report.to_schema_dict()}


def generate_portfolio_wrapped(
    portfolio_dir: Path,
    *,
    person_selector: str | None = None,
    year: int | None = None,
    quarter: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    privacy_mode: str = "public",
    display_name: str | None = None,
    outcomes_file: Path | None = None,
    refresh: bool = False,
    continue_on_error: bool = True,
    reference_now: datetime | None = None,
    id_generator: IdGenerator | None = None,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
) -> dict[str, Any]:
    """生成多仓反水分年度/季度工程画像并持久化至 `.gca-portfolio/runs/`."""
    active_cancellation = cancellation or NeverCancelledToken()
    active_progress = progress or NullProgressReporter()
    next_id = id_generator or (lambda: str(uuid4()))

    normalized_privacy = normalize_privacy_mode(privacy_mode)
    period = resolve_wrapped_period(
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
    landed_commits = 0
    released_commits = 0
    authored_only_commits = 0
    reverted_commits = 0
    all_delivered: list[BragDeliveredItem] = []
    monthly_commits: Counter[str] = Counter()
    monthly_items: Counter[str] = Counter()
    area_counts: Counter[str] = Counter()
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
        deliveries = analysis.get("deliveryStatuses") or {}
        landed_commits += int(deliveries.get("LANDED", 0))
        released_commits += int(deliveries.get("RELEASED", 0))
        authored_only_commits += int(deliveries.get("AUTHORED_ONLY", 0))
        reverted_commits += int(deliveries.get("REVERTED", 0))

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
            area_counts[repo.group] += max(1, item.commits)

        repo_m_commits, repo_m_items, repo_areas = _extract_repo_wrapped_metrics(
            repo_path,
            person_selector=identity.canonical_email,
            filters=filters,
            analysis=analysis,
            period_tz=period.since.tzinfo,
        )
        monthly_commits.update(repo_m_commits)
        monthly_items.update(repo_m_items)
        if not area_counts:
            area_counts.update(repo_areas)
        warnings.extend(repo_slice.warnings)

    outcomes = _load_outcomes(portfolio_dir, outcomes_file)
    report = build_wrapped_report(
        report_type="PORTFOLIO_WRAPPED",
        privacy_mode=normalized_privacy,
        period=period,
        scope=WrappedScope(
            mode="PORTFOLIO",
            name=manifest.name,
            repositories=len(manifest.repositories),
            matched_repositories=matched_repos,
        ),
        person_name=identity.canonical_name,
        display_name_override=display_name,
        total_commits=total_commits,
        landed_commits=landed_commits,
        released_commits=released_commits,
        authored_only_commits=authored_only_commits,
        reverted_commits=reverted_commits,
        delivered_items=all_delivered,
        monthly_delivered_commits=monthly_commits,
        monthly_completed_items=monthly_items,
        area_counts=area_counts,
        outcomes=outcomes,
        warnings=warnings,
    )
    run_id = next_id()
    payload = report.to_schema_dict()
    store.save_run(run_id, "PORTFOLIO_WRAPPED", payload)
    return {
        "runId": run_id,
        "status": "PARTIAL" if failed else "COMPLETED",
        "report": payload,
        "failedRepositories": failed,
    }
