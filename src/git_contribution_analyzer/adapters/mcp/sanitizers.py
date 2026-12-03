from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.storage.sqlite.analysis import SqliteAnalysisStore
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.application.services.default_person import (
    resolve_portfolio_default_person,
    resolve_repo_default_person,
)
from git_contribution_analyzer.application.use_cases.get_status import get_status
from git_contribution_analyzer.domain.errors import ReportError

_SINGLE_REPO_EVIDENCE_RE = re.compile(r"\bEV-[A-Za-z0-9_-]+\b")


def sanitize_portfolio_summary(report: dict[str, Any]) -> dict[str, Any]:
    """移除原始邮箱与邮箱计数映射, 防止敏感身份信息外泄给外部模型."""
    sanitized = dict(report)
    raw_identity = report.get("identity")
    if isinstance(raw_identity, dict):
        sanitized["identity"] = {
            "canonicalName": raw_identity.get("canonicalName"),
            "notes": list(raw_identity.get("notes", [])),
        }
    return sanitized


def sanitize_single_repo_assessment(report: dict[str, Any]) -> dict[str, Any]:
    """移除单仓评估报告中的原始邮箱与本机路径, 保证 MCP 输出隐私安全."""
    sanitized = dict(report)
    sanitized.pop("repository", None)
    selection = report.get("selection")
    if isinstance(selection, dict):
        clean_selection = dict(selection)
        clean_selection["requestedSelectors"] = []
        sanitized["selection"] = clean_selection
    parameters = report.get("parameters")
    if isinstance(parameters, dict):
        clean_params = dict(parameters)
        if "people" in clean_params:
            clean_params["people"] = []
        sanitized["parameters"] = clean_params
    subjects = report.get("subjects")
    if isinstance(subjects, list):
        clean_subjects: list[dict[str, Any]] = []
        for subject in subjects:
            if not isinstance(subject, dict):
                continue
            item = dict(subject)
            person = item.get("person")
            if isinstance(person, dict):
                item["person"] = {
                    "id": person.get("id"),
                    "name": person.get("name"),
                }
            clean_subjects.append(item)
        sanitized["subjects"] = clean_subjects
    return sanitized


def sanitize_single_repo_status(repo_dir: Path) -> dict[str, Any]:
    raw = get_status(repo_dir)
    return {
        "mode": "REPOSITORY",
        "repositoryName": repo_dir.name,
        "workspaceInitialized": bool(raw.get("workspaceInitialized")),
        "databaseHealthy": bool(raw.get("databaseHealthy")),
        "defaultBranch": raw.get("defaultBranch"),
        "counts": dict(raw.get("counts") or {}),
    }


def collect_repo_evidence(
    repo_key: str,
    repo_path: Path,
    *,
    qualify: bool,
) -> list[dict[str, Any]]:
    layout = WorkspaceLayout.for_repository(repo_path)
    if not layout.database.is_file():
        return []
    store = SqliteAnalysisStore(layout.database, str(repo_path.resolve()))
    seen: dict[str, dict[str, Any]] = {}
    for run in store.list_runs():
        try:
            run_payload = store.get_report(str(run["id"]))
        except ReportError:
            continue
        for entry in run_payload.get("evidence", []):
            raw_id = str(entry.get("id") or "")
            if not raw_id:
                continue
            bare_id = raw_id.split(":")[-1]
            ev_id = f"{repo_key}:{bare_id}" if qualify else bare_id
            if ev_id in seen:
                continue
            seen[ev_id] = {
                "evidenceId": ev_id,
                "repoKey": repo_key,
                "type": entry.get("type"),
                "summary": entry.get("summary"),
                "commitHashes": list(entry.get("commitHashes", [])),
                "paths": list(entry.get("paths", [])),
                "metrics": dict(entry.get("metrics", {})),
            }
    return list(seen.values())


def is_portfolio_dir(target: Path) -> bool:
    return (target / "portfolio.yml").is_file()


def resolve_target_person(target_dir: Path, explicit: str | None) -> str:
    if explicit:
        return explicit
    if is_portfolio_dir(target_dir):
        return resolve_portfolio_default_person(target_dir)
    return resolve_repo_default_person(target_dir)


def verify_single_repo_markdown(
    repo_dir: Path,
    markdown_text: str,
) -> dict[str, Any]:
    records = collect_repo_evidence(repo_dir.name, repo_dir, qualify=False)
    valid_ids = {str(item["evidenceId"]) for item in records}
    refs = _SINGLE_REPO_EVIDENCE_RE.findall(markdown_text)
    issues: list[dict[str, str]] = []
    for ref in refs:
        if ref not in valid_ids:
            issues.append(
                {
                    "code": "UNKNOWN_EVIDENCE_ID",
                    "message": f"Evidence ID not found in indexed repository runs: {ref}",
                    "location": ref,
                }
            )
    return {
        "ok": not issues,
        "scope": "REPOSITORY",
        "checkedEvidenceReferences": len(refs),
        "issues": issues,
    }
