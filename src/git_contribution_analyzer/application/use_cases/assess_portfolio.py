from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from git_contribution_analyzer import __version__
from git_contribution_analyzer.adapters.storage.sqlite.analysis import SqliteAnalysisStore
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
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.assess_work import assess_work
from git_contribution_analyzer.application.use_cases.get_status import get_status
from git_contribution_analyzer.application.use_cases.sync_portfolio import sync_portfolio
from git_contribution_analyzer.domain.errors import GcaError, IdentityResolutionError
from git_contribution_analyzer.domain.models.analysis import AnalysisFilters
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityRule,
    PortfolioSummary,
    RepoDifficultyCounts,
    RepoPortfolioObservation,
)
from git_contribution_analyzer.domain.services.portfolio_aggregation import (
    aggregate_portfolio_summary,
)
from git_contribution_analyzer.domain.services.portfolio_verifier import verify_portfolio_summary

Clock = Callable[[], datetime]
IdGenerator = Callable[[], str]


def resolve_portfolio_identity(
    person_selector: str,
    rules: tuple[PortfolioIdentityRule, ...],
) -> PortfolioIdentityRule:
    """按精确选择器从 Portfolio 清单解析规范 Person, 未命中且为邮箱时构造单邮箱规则."""
    selector_low = person_selector.strip().lower()
    if not selector_low:
        raise IdentityResolutionError("person_selector must be non-empty")

    for rule in rules:
        if (
            rule.canonical_email.lower() == selector_low
            or rule.canonical_name.lower() == selector_low
            or any(
                alias.email.lower() == selector_low
                or (alias.name is not None and alias.name.lower() == selector_low)
                for alias in rule.aliases
            )
        ):
            return rule

    if "@" in person_selector:
        local_name = person_selector.split("@", 1)[0]
        return PortfolioIdentityRule(
            canonical_name=local_name,
            canonical_email=person_selector.strip(),
        )
    raise IdentityResolutionError(
        f"Person selector {person_selector!r} is not configured in portfolio identities "
        "and is not an email address"
    )


def _zero_observation(
    repo_key: str,
    group: str,
    branch: str,
    head: str | None,
) -> RepoPortfolioObservation:
    return RepoPortfolioObservation(
        repo_key=repo_key,
        group=group,
        branch=branch,
        indexed_head_commit=head,
        commits=0,
        landed_commits=0,
        released_commits=0,
        authored_only_commits=0,
        reverted_commits=0,
        merge_commits=0,
        file_change_records=0,
        insertions=0,
        deletions=0,
        completed_items=0,
        pending_items=0,
        rework_items=0,
        integration_items=0,
        difficulty=RepoDifficultyCounts(),
        commits_by_email={},
    )


def _collect_repo_observation(
    *,
    repo_key: str,
    group: str,
    repo_path: Path,
    target_branch: str | None,
    identity: PortfolioIdentityRule,
    filters: AnalysisFilters,
) -> RepoPortfolioObservation:
    status = get_status(repo_path)
    branch = target_branch or str(status.get("defaultBranch") or "main")
    head = status.get("indexedCommit")
    indexed_head = str(head) if head else None
    structural_status = status.get("structural") or {}
    baseline_builds = int(structural_status.get("baselineCount", 0))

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
        return _zero_observation(repo_key, group, branch, indexed_head)

    a_sum = analysis.get("summary", {})
    deliveries = analysis.get("deliveryStatuses", {})
    workload = assessment.get("workloadSummary", {})
    difficulty_raw = assessment.get("difficultyDistribution", {})

    commits_total = int(a_sum.get("commits", 0))
    if commits_total == 0:
        return _zero_observation(repo_key, group, branch, indexed_head)

    commit_hashes = tuple(
        str(commit_hash)
        for item in analysis.get("contributionItems", [])
        for commit_hash in item.get("commitHashes", [])
    )
    layout = WorkspaceLayout.for_repository(repo_path)
    analysis_store = SqliteAnalysisStore(layout.database, str(repo_path.resolve()))
    person_id = str(analysis["person"]["id"])
    commits_by_email = analysis_store.count_commits_by_email(
        person_id,
        commit_hashes=commit_hashes or None,
    )
    if not commits_by_email:
        commits_by_email = {identity.canonical_email.lower(): commits_total}

    high_caps = tuple(
        sorted(
            {
                str(cap["capability"])
                for cap in analysis.get("capabilities", [])
                if str(cap.get("confidence", "")).upper() == "HIGH"
            }
        )
    )
    signals = analysis.get("structuralSignals") or {}
    has_hotspot = bool(signals.get("hotspots"))
    has_coupling = bool(signals.get("coChangePairs") or signals.get("couplings"))

    ev_ids = tuple(
        sorted(
            {
                str(entry["id"]).split(":")[-1]
                for entry in (
                    *analysis.get("evidence", []),
                    *assessment.get("evidence", []),
                )
                if entry.get("id")
            }
        )
    )

    return RepoPortfolioObservation(
        repo_key=repo_key,
        group=group,
        branch=branch,
        indexed_head_commit=indexed_head,
        commits=commits_total,
        landed_commits=int(deliveries.get("LANDED", 0)),
        released_commits=int(deliveries.get("RELEASED", 0)),
        authored_only_commits=int(deliveries.get("AUTHORED_ONLY", 0)),
        reverted_commits=int(deliveries.get("REVERTED", 0)),
        merge_commits=int(a_sum.get("mergeCommits", 0)),
        file_change_records=int(a_sum.get("filesChanged", 0)),
        insertions=int(a_sum.get("insertions", 0)),
        deletions=int(a_sum.get("deletions", 0)),
        completed_items=int(workload.get("completedItems", 0)),
        pending_items=int(workload.get("pendingItems", 0)),
        rework_items=int(workload.get("reworkItems", 0)),
        integration_items=int(workload.get("integrationItems", 0)),
        difficulty=RepoDifficultyCounts(
            high_risk=int(difficulty_raw.get("HIGH_RISK", 0)),
            standard=int(difficulty_raw.get("STANDARD", 0)),
            routine=int(difficulty_raw.get("ROUTINE", 0)),
            complex=int(difficulty_raw.get("COMPLEX", 0)),
        ),
        commits_by_email=commits_by_email,
        high_confidence_capabilities=high_caps,
        has_hotspot_signal=has_hotspot,
        has_coupling_signal=has_coupling,
        historical_baseline_builds=baseline_builds,
        first_authored_at=a_sum.get("firstAuthoredAt"),
        last_authored_at=a_sum.get("lastAuthoredAt"),
        evidence_ids=ev_ids,
    )


def assess_portfolio_with_observations(
    portfolio_dir: Path,
    *,
    person_selector: str,
    filters: AnalysisFilters | None = None,
    refresh: bool = False,
    continue_on_error: bool = True,
    clock: Clock | None = None,
    id_generator: IdGenerator | None = None,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
) -> tuple[str, PortfolioSummary, tuple[RepoPortfolioObservation, ...], list[dict[str, str]]]:
    active_cancellation = cancellation or NeverCancelledToken()
    active_progress = progress or NullProgressReporter()
    active_filters = filters or AnalysisFilters()
    _ = clock or (lambda: datetime.now(UTC))
    next_id = id_generator or (lambda: str(uuid4()))

    store = FilePortfolioStore(portfolio_dir)
    manifest = store.load_manifest()
    identity = resolve_portfolio_identity(person_selector, manifest.identities)

    if refresh:
        sync_portfolio(
            portfolio_dir,
            continue_on_error=continue_on_error,
            progress=active_progress,
            cancellation=active_cancellation,
        )

    observations: list[RepoPortfolioObservation] = []
    failed: list[dict[str, str]] = []
    warnings: list[str] = []

    for repo in manifest.repositories:
        active_cancellation.raise_if_cancelled()
        repo_path = store.resolve_repo_path(repo)
        try:
            if not repo_path.is_dir():
                raise GcaError(f"Repository path does not exist: {repo.repo_key}")
            obs = _collect_repo_observation(
                repo_key=repo.repo_key,
                group=repo.group,
                repo_path=repo_path,
                target_branch=repo.target_branch,
                identity=identity,
                filters=active_filters,
            )
            observations.append(obs)
        except GcaError as exc:
            if not continue_on_error:
                raise
            failed.append({"repoKey": repo.repo_key, "error": str(exc)})
            warnings.append(f"Repository {repo.repo_key} skipped due to error: {exc}")

    obs_tuple = tuple(observations)
    summary = aggregate_portfolio_summary(
        portfolio_name=manifest.name,
        gca_version=__version__,
        identity=identity,
        observations=obs_tuple,
        discovered_repositories=len(manifest.repositories),
        failed_repositories=len(failed),
        warnings=tuple(warnings),
    )
    verification = verify_portfolio_summary(summary, obs_tuple)
    if not verification.ok:
        raise GcaError(
            "Internal portfolio summary accounting check failed: "
            + "; ".join(issue.message for issue in verification.issues)
        )

    run_id = next_id()
    store.save_run(run_id, "PORTFOLIO_SUMMARY", summary.to_schema_dict())
    return run_id, summary, obs_tuple, failed


def assess_portfolio(
    portfolio_dir: Path,
    *,
    person_selector: str,
    filters: AnalysisFilters | None = None,
    refresh: bool = False,
    continue_on_error: bool = True,
    clock: Clock | None = None,
    id_generator: IdGenerator | None = None,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
) -> dict[str, Any]:
    """执行跨仓确定性汇总评估并持久化 `portfolio-summary/v1` 运行记录."""
    run_id, summary, _, failed = assess_portfolio_with_observations(
        portfolio_dir,
        person_selector=person_selector,
        filters=filters,
        refresh=refresh,
        continue_on_error=continue_on_error,
        clock=clock,
        id_generator=id_generator,
        progress=progress,
        cancellation=cancellation,
    )
    status = "COMPLETED" if not failed else "PARTIAL"
    return {
        "runId": run_id,
        "status": status,
        "failed": failed,
        "report": summary.to_schema_dict(),
    }
