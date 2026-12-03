from __future__ import annotations

from pathlib import Path
from typing import Any


def optional_text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def split_values(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())


def flatten_work_items(report: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in report.get("contributionItems", []):
        row = dict(item)
        assessment = row.get("assessment", {})
        if isinstance(assessment, dict):
            row.setdefault("completion", assessment.get("completion", ""))
            row.setdefault("size", assessment.get("size", ""))
            row.setdefault("difficulty", assessment.get("difficulty", ""))
        rows.append(row)
    for subject in report.get("subjects", []):
        person = subject.get("person", {})
        for assessment in subject.get("itemAssessments", []):
            size = assessment.get("size", {})
            difficulty = assessment.get("difficulty", {})
            item_id = str(assessment.get("contributionItemId", ""))
            rows.append(
                {
                    "id": item_id,
                    "title": item_id,
                    "person": person.get("name", ""),
                    "completion": assessment.get("completionBucket", ""),
                    "size": size.get("band", "") if isinstance(size, dict) else size,
                    "difficulty": (
                        difficulty.get("level", "")
                        if isinstance(difficulty, dict)
                        else difficulty
                    ),
                    "evidenceIds": assessment.get("evidenceIds", []),
                }
            )
    return rows


def flatten_periods(report: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index, period in enumerate(report.get("periods", []), start=1):
        row = dict(period)
        row["periodIndex"] = index
        metrics = period.get("metrics", {})
        if isinstance(metrics, dict):
            row.update(metrics)
        rows.append(row)
    return rows


def format_portfolio_summary_text(status: dict[str, Any]) -> str:
    """将 Portfolio 状态字典格式化为人类可读摘要."""
    name = str(status.get("portfolioName") or status.get("name") or "Portfolio")
    repos = status.get("repositories") or []
    ready = sum(1 for item in repos if isinstance(item, dict) and item.get("workspaceInitialized"))
    commits = sum(int(item.get("indexedCommits", 0)) for item in repos if isinstance(item, dict))
    return f"{name} · {ready}/{len(repos)} repos initialized · {commits} indexed commits"


def resolve_local_path_string(raw: str, local_file_converter: Any) -> Path:
    converted = local_file_converter(raw)
    return Path(converted) if converted else Path(raw)
