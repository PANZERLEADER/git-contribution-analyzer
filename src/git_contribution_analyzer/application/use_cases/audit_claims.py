from __future__ import annotations

from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.git.repository_discovery import discover_repository
from git_contribution_analyzer.adapters.outcomes.yaml_store import (
    default_outcomes_path,
    load_outcomes_if_exists,
)
from git_contribution_analyzer.adapters.storage.sqlite.analysis import SqliteAnalysisStore
from git_contribution_analyzer.adapters.storage.sqlite.database import initialize_database
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.services.default_person import (
    resolve_repo_default_person,
)
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.generate_recap import (
    _confirm_exact_email_identity_if_needed,
)
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.domain.errors import GcaError
from git_contribution_analyzer.domain.models.analysis import AnalysisFilters
from git_contribution_analyzer.domain.models.claim_audit import ClaimAuditEvidenceRecord
from git_contribution_analyzer.domain.services.claim_audit_rules import (
    audit_markdown_claims,
    build_safe_revision_suggestions,
)


def _collect_repo_evidence_records(
    repo_root: Path,
    repo_key: str,
    *,
    person_selector: str | None = None,
    auto_sync: bool = False,
) -> tuple[list[ClaimAuditEvidenceRecord], list[str]]:
    """从单仓已持久化运行或自动分析结果中收集 EV-xxx 与真实提交交付状态."""
    warnings: list[str] = []
    layout = WorkspaceLayout.for_repository(repo_root)
    if auto_sync:
        if not layout.database.is_file():
            init_project(repo_root)
        else:
            index_repository(repo_root, full_rebuild=False)

    if not layout.database.is_file():
        warnings.append(
            f"Repository '{repo_key}' is not initialized yet; run `gca init` or pass --auto-sync."
        )
        return [], warnings

    initialize_database(layout.database)
    store = SqliteAnalysisStore(layout.database, str(repo_root))

    # 构建 commit_hash -> delivery_status 映射(跨所有已索引人员)
    status_by_hash: dict[str, str] = {}
    for person_rec in store.list_people_for_analysis():
        for commit in store.load_commits(person_rec["id"], AnalysisFilters()):
            status_by_hash[commit.hash] = commit.delivery_status

    records: dict[str, ClaimAuditEvidenceRecord] = {}
    runs = store.list_runs()

    # 若尚无持久化分析 run 且允许 auto_sync, 为目标人员跑一次轻量确定性分析以生成 EV-xxx
    if not runs and auto_sync:
        try:
            selector = (
                person_selector.strip()
                if person_selector and person_selector.strip()
                else resolve_repo_default_person(repo_root)
            )
            _confirm_exact_email_identity_if_needed(repo_root, selector)
            analyze_contributions(repo_root, person_selector=selector, llm_provider=None)
            runs = store.list_runs()
        except GcaError as exc:
            warnings.append(f"Auto-analysis skipped for '{repo_key}': {exc}")

    for run in runs:
        try:
            raw_report = store.get_report(run["id"])
        except GcaError:
            continue
        if not raw_report:
            continue
        for ev in raw_report.get("evidence", []):
            ev_id = str(ev.get("id") or "").strip().upper()
            if not ev_id:
                continue
            hashes = [str(h) for h in ev.get("commitHashes", [])]
            statuses = tuple(
                sorted({status_by_hash[h] for h in hashes if h in status_by_hash})
            )
            existing = records.get(ev_id)
            if existing is None or (not existing.delivery_statuses and statuses):
                records[ev_id] = ClaimAuditEvidenceRecord(
                    evidence_id=ev_id,
                    repo_key=repo_key,
                    delivery_statuses=statuses,
                    summary=str(ev.get("summary") or ""),
                )

    return list(records.values()), warnings


def audit_claims(
    path: Path,
    *,
    markdown_text: str,
    person_selector: str | None = None,
    outcomes_file: Path | None = None,
    auto_sync: bool = False,
    include_suggestions: bool = False,
    language: str = "zh-CN",
) -> dict[str, Any]:
    """对简历/周报/述职草稿执行确定性防幻觉审计(自动兼容单仓与多仓 Portfolio)."""
    target = path.expanduser().resolve()
    is_portfolio = (target / "portfolio.yml").is_file()

    evidence_records: list[ClaimAuditEvidenceRecord] = []
    known_repos: list[str] = []
    warnings: list[str] = []

    if is_portfolio:
        store = FilePortfolioStore(target)
        manifest = store.load_manifest()
        scope_mode = "PORTFOLIO"
        scope_name = manifest.name
        for repo in manifest.repositories:
            known_repos.append(repo.repo_key)
            repo_path = store.resolve_repo_path(repo)
            if not repo_path.is_dir():
                warnings.append(f"Member repository path missing: {repo.repo_key}")
                continue
            repo_records, repo_warnings = _collect_repo_evidence_records(
                repo_path,
                repo.repo_key,
                person_selector=person_selector,
                auto_sync=False,
            )
            evidence_records.extend(repo_records)
            warnings.extend(repo_warnings)
        outcomes_target = target
    else:
        repository = discover_repository(target)
        scope_mode = "REPOSITORY"
        scope_name = repository.root.name
        known_repos.append(scope_name)
        repo_records, repo_warnings = _collect_repo_evidence_records(
            repository.root,
            scope_name,
            person_selector=person_selector,
            auto_sync=auto_sync,
        )
        evidence_records.extend(repo_records)
        warnings.extend(repo_warnings)
        outcomes_target = repository.root

    outcomes_path = (
        outcomes_file.expanduser().resolve()
        if outcomes_file is not None
        else default_outcomes_path(outcomes_target)
    )
    outcomes = load_outcomes_if_exists(outcomes_path)
    valid_outcome_ids = tuple(item.id for item in outcomes)
    outcome_ev_map = {item.id: item.evidence_ids for item in outcomes}

    report = audit_markdown_claims(
        markdown_text=markdown_text,
        scope_mode=scope_mode,
        scope_name=scope_name,
        evidence_records=evidence_records,
        known_repos=known_repos,
        verified_outcome_ids=valid_outcome_ids,
        outcome_evidence_map=outcome_ev_map,
        warnings=warnings,
    )
    report_dict = report.to_schema_dict()
    result: dict[str, Any] = {"report": report_dict}
    if include_suggestions:
        result["revisions"] = build_safe_revision_suggestions(
            report_dict,
            language=language,
        )
    return result
