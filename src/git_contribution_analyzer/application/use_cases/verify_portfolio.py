from __future__ import annotations

import json
from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.storage.sqlite.analysis import SqliteAnalysisStore
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.domain.errors import ReportError
from git_contribution_analyzer.domain.models.portfolio import PortfolioVerificationIssue
from git_contribution_analyzer.domain.services.portfolio_verifier import (
    verify_portfolio_markdown_references,
)


def _check_summary_internal_consistency(
    payload: dict[str, Any],
) -> list[PortfolioVerificationIssue]:
    issues: list[PortfolioVerificationIssue] = []
    repos = payload.get("repositories", [])
    totals = payload.get("totals", {})
    groups = payload.get("groups", [])
    scope = payload.get("scope", {})

    if int(scope.get("matchedRepositories", -1)) != len(repos):
        issues.append(
            PortfolioVerificationIssue(
                code="MATCHED_REPO_COUNT_MISMATCH",
                message="scope.matchedRepositories does not equal len(repositories)",
                location="scope.matchedRepositories",
            )
        )

    for total_key, repo_key in (
        ("commits", "commits"),
        ("deliveredCommits", "delivered"),
        ("authoredOnlyCommits", "authoredOnly"),
        ("completedItems", "completedItems"),
        ("pendingItems", "pendingItems"),
    ):
        expected = sum(int(item.get(repo_key, 0)) for item in repos)
        actual = int(totals.get(total_key, -1))
        if actual != expected:
            issues.append(
                PortfolioVerificationIssue(
                    code="TOTAL_METRIC_MISMATCH",
                    message=(
                        f"totals.{total_key}={actual} != "
                        f"sum(repositories.{repo_key})={expected}"
                    ),
                    location=f"totals.{total_key}",
                )
            )

    for group in groups:
        g_name = str(group.get("name", ""))
        members = [item for item in repos if item.get("group") == g_name]
        if int(group.get("commits", -1)) != sum(int(item.get("commits", 0)) for item in members):
            issues.append(
                PortfolioVerificationIssue(
                    code="GROUP_METRIC_MISMATCH",
                    message=f"groups.{g_name}.commits mismatch",
                    location=f"groups.{g_name}",
                )
            )

    structural = payload.get("structuralObservation", {})
    if structural.get("affectsDifficultyRankingOrResume") is not False:
        issues.append(
            PortfolioVerificationIssue(
                code="STRUCTURAL_OBSERVATION_VIOLATION",
                message="structuralObservation.affectsDifficultyRankingOrResume must be false",
                location="structuralObservation",
            )
        )
    return issues


def _collect_evidence_index(portfolio_dir: Path) -> dict[str, set[str]]:
    store = FilePortfolioStore(portfolio_dir)
    manifest = store.load_manifest()
    index: dict[str, set[str]] = {}
    for repo in manifest.repositories:
        repo_path = store.resolve_repo_path(repo)
        layout = WorkspaceLayout.for_repository(repo_path)
        ev_set: set[str] = set()
        if layout.database.is_file():
            analysis_store = SqliteAnalysisStore(layout.database, str(repo_path.resolve()))
            for run in analysis_store.list_runs():
                try:
                    run_payload = analysis_store.get_report(str(run["id"]))
                except ReportError:
                    continue
                for entry in run_payload.get("evidence", []):
                    raw_id = str(entry.get("id") or "")
                    if raw_id:
                        ev_set.add(raw_id.split(":")[-1])
        index[repo.repo_key] = ev_set
    return index


def verify_portfolio(
    portfolio_dir: Path,
    *,
    run_id: str = "latest",
    resume_markdown_path: Path | None = None,
    evidence_index_override: Mapping[str, AbstractSet[str]] | None = None,
) -> dict[str, Any]:
    """离线校验持久化 Portfolio 运行记录的账实一致性及衍生简历的 `<repoKey>:EV-xxx` 回溯."""
    store = FilePortfolioStore(portfolio_dir)
    payload = store.load_run(run_id)
    report_type = str(payload.get("reportType") or "")

    issues: list[PortfolioVerificationIssue] = []
    checked_repos = 0
    checked_refs = 0

    if report_type == "PORTFOLIO_SUMMARY":
        checked_repos = len(payload.get("repositories", []))
        issues.extend(_check_summary_internal_consistency(payload))
    elif report_type == "PORTFOLIO_RESUME":
        checked_repos = sum(
            int(group.get("repositories", 0)) for group in payload.get("projectGroups", [])
        )
        # 检查简历 JSON 中每条 bullet 是否带 <repoKey>:EV-xxx
        rendered = json.dumps(payload, ensure_ascii=False)
        evidence_index = (
            evidence_index_override
            if evidence_index_override is not None
            else _collect_evidence_index(portfolio_dir)
        )
        md_check = verify_portfolio_markdown_references(rendered, evidence_index)
        issues.extend(md_check.issues)
        checked_refs += md_check.checked_evidence_references
    else:
        raise ReportError(f"Unsupported portfolio run reportType: {report_type!r}")

    if resume_markdown_path is not None:
        if not resume_markdown_path.is_file():
            raise ReportError(f"Resume markdown file not found: {resume_markdown_path}")
        evidence_index = (
            evidence_index_override
            if evidence_index_override is not None
            else _collect_evidence_index(portfolio_dir)
        )
        md_report = verify_portfolio_markdown_references(
            resume_markdown_path.read_text(encoding="utf-8"),
            evidence_index,
        )
        issues.extend(md_report.issues)
        checked_refs += md_report.checked_evidence_references

    return {
        "ok": not issues,
        "reportType": report_type,
        "checkedRepositories": checked_repos,
        "checkedEvidenceReferences": checked_refs,
        "issues": [
            {"code": i.code, "message": i.message, "location": i.location}
            for i in issues
        ],
    }
