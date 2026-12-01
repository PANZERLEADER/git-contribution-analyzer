from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.git.repository_discovery import discover_repository
from git_contribution_analyzer.adapters.storage.sqlite.analysis import SqliteAnalysisStore
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.application.ports.cancellation import (
    CancellationToken,
    NeverCancelledToken,
)
from git_contribution_analyzer.application.ports.progress import (
    NullProgressReporter,
    ProgressReporter,
)
from git_contribution_analyzer.application.services.default_person import (
    resolve_repo_default_person,
)
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.assess_work import assess_work
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.application.use_cases.map_identity import map_identity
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


@dataclass(frozen=True, slots=True)
class RepoRecapSlice:
    person_name: str
    commits: int
    delivered_commits: int
    authored_only_commits: int
    completed_items: int
    pending_items: int
    rework_items: int
    integration_items: int
    items: tuple[RecapItemEntry, ...]
    has_hotspot_signal: bool
    has_coupling_signal: bool
    warnings: tuple[str, ...] = ()


def extract_repo_recap_slice(
    *,
    repo_key: str,
    group: str,
    analysis: dict[str, Any],
    assessment: dict[str, Any],
) -> RepoRecapSlice:
    """从单仓 analyze + assess 确定性输出中提取复盘切片."""
    person_info = analysis.get("person") or {}
    person_name = str(person_info.get("name") or "Unknown")

    summary = analysis.get("summary") or {}
    deliveries = analysis.get("deliveryStatuses") or {}
    workload = assessment.get("workloadSummary") or {}

    commits = int(summary.get("commits", 0))
    delivered_commits = int(deliveries.get("LANDED", 0)) + int(deliveries.get("RELEASED", 0))
    authored_only_commits = int(deliveries.get("AUTHORED_ONLY", 0))

    items_by_id: dict[str, dict[str, Any]] = {
        str(entry["id"]): entry
        for entry in analysis.get("contributionItems", [])
        if entry.get("id")
    }

    recap_items: list[RecapItemEntry] = []
    subjects = assessment.get("subjects") or []
    item_assessments = subjects[0].get("itemAssessments", []) if subjects else []
    for item_assess in item_assessments:
        bucket = str(item_assess.get("completionBucket") or "")
        if bucket not in {"COMPLETED", "PENDING"}:
            continue
        item_id = str(item_assess.get("contributionItemId") or "")
        if not item_id:
            continue
        source_item = items_by_id.get(item_id, {})
        raw_ev = source_item.get("evidenceIds") or item_assess.get("evidenceIds") or []
        ev_ids = tuple(str(ev) for ev in raw_ev if str(ev))
        if not ev_ids:
            continue
        title = str(source_item.get("title") or item_id)
        commit_hashes = source_item.get("commitHashes") or []
        item_commits = max(1, len(commit_hashes))
        difficulty_obj = item_assess.get("difficulty") or {}
        size_obj = item_assess.get("size") or {}
        is_pending = bucket == "PENDING"
        recap_items.append(
            RecapItemEntry(
                repo_key=repo_key,
                group=group,
                item_id=item_id,
                title=title,
                evidence_ids=ev_ids,
                commits=item_commits,
                pending=is_pending,
                difficulty=None if is_pending else (
                    str(difficulty_obj["level"]) if difficulty_obj.get("level") else None
                ),
                size=None if is_pending else (
                    str(size_obj["band"]) if size_obj.get("band") else None
                ),
            )
        )

    signals = analysis.get("structuralSignals") or {}
    has_hotspot = bool(signals.get("hotspots"))
    has_coupling = bool(signals.get("coChangePairs") or signals.get("couplings"))

    warnings_list = [
        str(w) for w in (*analysis.get("warnings", []), *assessment.get("warnings", []))
    ]
    dedup_warnings = tuple(dict.fromkeys(warnings_list))

    return RepoRecapSlice(
        person_name=person_name,
        commits=commits,
        delivered_commits=delivered_commits,
        authored_only_commits=authored_only_commits,
        completed_items=int(workload.get("completedItems", 0)),
        pending_items=int(workload.get("pendingItems", 0)),
        rework_items=int(workload.get("reworkItems", 0)),
        integration_items=int(workload.get("integrationItems", 0)),
        items=tuple(recap_items),
        has_hotspot_signal=has_hotspot,
        has_coupling_signal=has_coupling,
        warnings=dedup_warnings,
    )


def _confirm_exact_email_identity_if_needed(repo_root: Path, selector: str) -> None:
    """仅对精确邮箱匹配的单一未确认 HUMAN 身份做 1 对 1 自确认, 绝不自动合并模糊身份."""
    if "@" not in selector:
        return
    layout = WorkspaceLayout.for_repository(repo_root)
    if not layout.database.is_file():
        return
    store = SqliteAnalysisStore(layout.database, str(repo_root))
    target = selector.strip().lower()
    matches = [
        person
        for person in store.list_people_for_analysis()
        if bool(person.get("active", True))
        and str(person.get("kind", "")) == "HUMAN"
        and str(person.get("email") or "").strip().lower() == target
    ]
    if len(matches) != 1 or bool(matches[0].get("confirmed")):
        return
    person = matches[0]
    email = str(person["email"])
    name = str(person["name"])
    map_identity(
        repo_root,
        name=name,
        email=email,
        person_name=name,
        person_email=email,
    )


def generate_recap(
    path: Path,
    *,
    person_selector: str | None = None,
    window: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    branch: str | None = None,
    auto_sync: bool = False,
    reference_now: datetime | None = None,
    progress: ProgressReporter | None = None,
    cancellation: CancellationToken | None = None,
) -> dict[str, Any]:
    """生成单仓库高频周期复盘报告(支持日报 today/yesterday/1d/day 及周/月/季)."""
    active_cancellation = cancellation or NeverCancelledToken()
    active_progress = progress or NullProgressReporter()
    active_cancellation.raise_if_cancelled()

    recap_window = resolve_recap_window(
        window,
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

    current_filters = AnalysisFilters(
        since=recap_window.since,
        until=recap_window.until,
        branch=branch,
    )
    previous_filters = AnalysisFilters(
        since=recap_window.previous_since,
        until=recap_window.previous_until,
        branch=branch,
    )

    current_analysis = analyze_contributions(
        repository.root,
        person_selector=resolved_selector,
        filters=current_filters,
        llm_provider=None,
    )
    current_assessment = assess_work(
        repository.root,
        person_selectors=(resolved_selector,),
        filters=current_filters,
        llm_provider=None,
        progress=active_progress,
        cancellation=active_cancellation,
    )
    current_slice = extract_repo_recap_slice(
        repo_key=repo_key,
        group="repository",
        analysis=current_analysis,
        assessment=current_assessment,
    )

    active_cancellation.raise_if_cancelled()
    prev_analysis = analyze_contributions(
        repository.root,
        person_selector=resolved_selector,
        filters=previous_filters,
        llm_provider=None,
    )
    prev_assessment = assess_work(
        repository.root,
        person_selectors=(resolved_selector,),
        filters=previous_filters,
        llm_provider=None,
        progress=active_progress,
        cancellation=active_cancellation,
    )
    prev_slice = extract_repo_recap_slice(
        repo_key=repo_key,
        group="repository",
        analysis=prev_analysis,
        assessment=prev_assessment,
    )

    report = build_recap_report(
        report_type="RECAP",
        window=recap_window,
        scope=RecapScope(
            mode="REPOSITORY",
            name=repo_key,
            repositories=1,
            matched_repositories=1 if current_slice.commits > 0 else 0,
        ),
        person_name=current_slice.person_name,
        totals=RecapTotals(
            commits=current_slice.commits,
            delivered_commits=current_slice.delivered_commits,
            authored_only_commits=current_slice.authored_only_commits,
            completed_items=current_slice.completed_items,
            pending_items=current_slice.pending_items,
            rework_items=current_slice.rework_items,
            integration_items=current_slice.integration_items,
        ),
        previous_totals=RecapPreviousTotals(
            commits=prev_slice.commits,
            delivered_commits=prev_slice.delivered_commits,
            authored_only_commits=prev_slice.authored_only_commits,
            completed_items=prev_slice.completed_items,
            pending_items=prev_slice.pending_items,
        ),
        items=current_slice.items,
        structural_observation=RecapStructuralObservation(
            hotspot_signal_repositories=1 if current_slice.has_hotspot_signal else 0,
            coupling_signal_repositories=1 if current_slice.has_coupling_signal else 0,
        ),
        warnings=current_slice.warnings,
    )
    return {"report": report.to_schema_dict()}
