from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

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
)
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.assess_portfolio import (
    resolve_portfolio_identity,
)
from git_contribution_analyzer.application.use_cases.assess_work import assess_work
from git_contribution_analyzer.application.use_cases.generate_recap import (
    RepoRecapSlice,
    extract_repo_recap_slice,
)
from git_contribution_analyzer.application.use_cases.sync_portfolio import sync_portfolio
from git_contribution_analyzer.domain.errors import GcaError, IdentityResolutionError
from git_contribution_analyzer.domain.models.analysis import AnalysisFilters
from git_contribution_analyzer.domain.models.recap import (
    RecapItemEntry,
    RecapPreviousTotals,
    RecapScope,
    RecapStructuralObservation,
    RecapTotals,
)
from git_contribution_analyzer.domain.services.recap_rules import (
    build_recap_report,
    resolve_recap_window,
)

IdGenerator = Callable[[], str]


def _collect_window_slice(
    *,
    repo_key: str,
    group: str,
    repo_path: Path,
    canonical_email: str,
    filters: AnalysisFilters,
) -> RepoRecapSlice | None:
    try:
        analysis = analyze_contributions(
            repo_path,
            person_selector=canonical_email,
            filters=filters,
            llm_provider=None,
        )
        assessment = assess_work(
            repo_path,
            person_selectors=(canonical_email,),
            filters=filters,
            llm_provider=None,
        )
    except IdentityResolutionError:
        return None
    return extract_repo_recap_slice(
        repo_key=repo_key,
        group=group,
        analysis=analysis,
        assessment=assessment,
    )


def generate_portfolio_recap(
    portfolio_dir: Path,
    *,
    person_selector: str | None = None,
    window: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    refresh: bool = False,
    continue_on_error: bool = True,
    reference_now: datetime | None = None,
    id_generator: IdGenerator | None = None,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
) -> dict[str, Any]:
    """生成多仓库组合高频周期复盘报告并持久化至 `.gca-portfolio/runs/`."""
    active_cancellation = cancellation or NeverCancelledToken()
    active_progress = progress or NullProgressReporter()
    next_id = id_generator or (lambda: str(uuid4()))

    recap_window = resolve_recap_window(
        window,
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

    current_filters = AnalysisFilters(since=recap_window.since, until=recap_window.until)
    previous_filters = AnalysisFilters(
        since=recap_window.previous_since,
        until=recap_window.previous_until,
    )

    matched_repos = 0
    hotspot_repos = 0
    coupling_repos = 0

    cur_commits = 0
    cur_delivered = 0
    cur_authored_only = 0
    cur_completed = 0
    cur_pending = 0
    cur_rework = 0
    cur_integration = 0

    prev_commits = 0
    prev_delivered = 0
    prev_authored_only = 0
    prev_completed = 0
    prev_pending = 0

    all_items: list[RecapItemEntry] = []
    failed: list[dict[str, str]] = []
    warnings: list[str] = []

    for repo in manifest.repositories:
        active_cancellation.raise_if_cancelled()
        repo_path = store.resolve_repo_path(repo)
        try:
            if not repo_path.is_dir():
                raise GcaError(f"Repository path does not exist: {repo.repo_key}")
            cur_slice = _collect_window_slice(
                repo_key=repo.repo_key,
                group=repo.group,
                repo_path=repo_path,
                canonical_email=identity.canonical_email,
                filters=current_filters,
            )
            prev_slice = _collect_window_slice(
                repo_key=repo.repo_key,
                group=repo.group,
                repo_path=repo_path,
                canonical_email=identity.canonical_email,
                filters=previous_filters,
            )
        except GcaError as exc:
            if not continue_on_error:
                raise
            failed.append({"repoKey": repo.repo_key, "error": str(exc)})
            warnings.append(f"Repository {repo.repo_key} skipped due to error: {exc}")
            continue

        if cur_slice is not None:
            if cur_slice.commits > 0:
                matched_repos += 1
            if cur_slice.has_hotspot_signal:
                hotspot_repos += 1
            if cur_slice.has_coupling_signal:
                coupling_repos += 1
            cur_commits += cur_slice.commits
            cur_delivered += cur_slice.delivered_commits
            cur_authored_only += cur_slice.authored_only_commits
            cur_completed += cur_slice.completed_items
            cur_pending += cur_slice.pending_items
            cur_rework += cur_slice.rework_items
            cur_integration += cur_slice.integration_items
            all_items.extend(cur_slice.items)

        if prev_slice is not None:
            prev_commits += prev_slice.commits
            prev_delivered += prev_slice.delivered_commits
            prev_authored_only += prev_slice.authored_only_commits
            prev_completed += prev_slice.completed_items
            prev_pending += prev_slice.pending_items

    report = build_recap_report(
        report_type="PORTFOLIO_RECAP",
        window=recap_window,
        scope=RecapScope(
            mode="PORTFOLIO",
            name=manifest.name,
            repositories=max(1, len(manifest.repositories)),
            matched_repositories=matched_repos,
        ),
        person_name=identity.canonical_name,
        totals=RecapTotals(
            commits=cur_commits,
            delivered_commits=cur_delivered,
            authored_only_commits=cur_authored_only,
            completed_items=cur_completed,
            pending_items=cur_pending,
            rework_items=cur_rework,
            integration_items=cur_integration,
        ),
        previous_totals=RecapPreviousTotals(
            commits=prev_commits,
            delivered_commits=prev_delivered,
            authored_only_commits=prev_authored_only,
            completed_items=prev_completed,
            pending_items=prev_pending,
        ),
        items=tuple(all_items),
        structural_observation=RecapStructuralObservation(
            hotspot_signal_repositories=hotspot_repos,
            coupling_signal_repositories=coupling_repos,
        ),
        warnings=tuple(warnings),
    )

    payload = report.to_schema_dict()
    run_id = next_id()
    store.save_run(run_id, "PORTFOLIO_RECAP", payload)
    return {
        "runId": run_id,
        "status": "PARTIAL" if failed else "COMPLETED",
        "failed": failed,
        "report": payload,
    }
