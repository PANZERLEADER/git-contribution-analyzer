from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


class RecapGranularity(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    CUSTOM = "custom"


@dataclass(frozen=True, slots=True)
class RecapWindow:
    label: str
    granularity: RecapGranularity
    since: datetime
    until: datetime
    previous_since: datetime
    previous_until: datetime

    def __post_init__(self) -> None:
        if self.since > self.until:
            raise ValueError("Recap window since cannot be after until")
        if self.previous_since > self.previous_until:
            raise ValueError("Recap previous window since cannot be after until")

    def to_schema_dict(self) -> dict[str, str]:
        return {
            "label": self.label,
            "granularity": self.granularity.value,
            "since": self.since.isoformat(),
            "until": self.until.isoformat(),
            "previousSince": self.previous_since.isoformat(),
            "previousUntil": self.previous_until.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class RecapScope:
    mode: str
    name: str
    repositories: int
    matched_repositories: int

    def __post_init__(self) -> None:
        if self.mode not in {"REPOSITORY", "PORTFOLIO"}:
            raise ValueError(f"Unsupported recap scope mode: {self.mode!r}")
        if self.repositories < 1:
            raise ValueError("repositories must be at least 1")
        if self.matched_repositories < 0:
            raise ValueError("matched_repositories must be non-negative")

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "name": self.name,
            "repositories": self.repositories,
            "matchedRepositories": self.matched_repositories,
        }


@dataclass(frozen=True, slots=True)
class RecapTotals:
    commits: int = 0
    delivered_commits: int = 0
    authored_only_commits: int = 0
    completed_items: int = 0
    pending_items: int = 0
    rework_items: int = 0
    integration_items: int = 0

    def to_schema_dict(self) -> dict[str, int]:
        return {
            "commits": self.commits,
            "deliveredCommits": self.delivered_commits,
            "authoredOnlyCommits": self.authored_only_commits,
            "completedItems": self.completed_items,
            "pendingItems": self.pending_items,
            "reworkItems": self.rework_items,
            "integrationItems": self.integration_items,
        }


@dataclass(frozen=True, slots=True)
class RecapPreviousTotals:
    commits: int = 0
    delivered_commits: int = 0
    authored_only_commits: int = 0
    completed_items: int = 0
    pending_items: int = 0

    def to_schema_dict(self) -> dict[str, int]:
        return {
            "commits": self.commits,
            "deliveredCommits": self.delivered_commits,
            "authoredOnlyCommits": self.authored_only_commits,
            "completedItems": self.completed_items,
            "pendingItems": self.pending_items,
        }


@dataclass(frozen=True, slots=True)
class RecapDelta:
    commits: int
    delivered_commits: int
    completed_items: int
    pending_items: int

    def to_schema_dict(self) -> dict[str, int]:
        return {
            "commits": self.commits,
            "deliveredCommits": self.delivered_commits,
            "completedItems": self.completed_items,
            "pendingItems": self.pending_items,
        }


@dataclass(frozen=True, slots=True)
class RecapItemEntry:
    repo_key: str
    group: str
    item_id: str
    title: str
    evidence_ids: tuple[str, ...]
    commits: int
    pending: bool
    difficulty: str | None = None
    size: str | None = None

    def __post_init__(self) -> None:
        if not self.evidence_ids:
            raise ValueError("Recap item requires at least one evidence ID")
        if self.commits < 1:
            raise ValueError("Recap item commits must be positive")


@dataclass(frozen=True, slots=True)
class RecapOutcomeTemplate:
    id: str
    suggested_item_id: str
    suggested_evidence_ids: tuple[str, ...]
    placeholder_text: str

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "suggestedItemId": self.suggested_item_id,
            "suggestedEvidenceIds": list(self.suggested_evidence_ids),
            "placeholderText": self.placeholder_text,
        }


@dataclass(frozen=True, slots=True)
class RecapStructuralObservation:
    hotspot_signal_repositories: int = 0
    coupling_signal_repositories: int = 0
    affects_difficulty_ranking_or_resume: bool = False

    def __post_init__(self) -> None:
        if self.affects_difficulty_ranking_or_resume:
            raise ValueError("Recap structural observations must remain observation-only")

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "hotspotSignalRepositories": self.hotspot_signal_repositories,
            "couplingSignalRepositories": self.coupling_signal_repositories,
            "affectsDifficultyRankingOrResume": False,
        }


@dataclass(frozen=True, slots=True)
class RecapReport:
    report_type: str
    window: RecapWindow
    scope: RecapScope
    person_name: str
    totals: RecapTotals
    previous_totals: RecapPreviousTotals
    delta: RecapDelta
    delivered_highlights: tuple[RecapItemEntry, ...]
    pending_follow_ups: tuple[RecapItemEntry, ...]
    structural_observation: RecapStructuralObservation
    outcome_templates: tuple[RecapOutcomeTemplate, ...]
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        if self.report_type not in {"RECAP", "PORTFOLIO_RECAP"}:
            raise ValueError(f"Unsupported recap report_type: {self.report_type!r}")

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": self.schema_version,
            "reportType": self.report_type,
            "window": self.window.to_schema_dict(),
            "scope": self.scope.to_schema_dict(),
            "person": {"name": self.person_name},
            "totals": self.totals.to_schema_dict(),
            "previousTotals": self.previous_totals.to_schema_dict(),
            "delta": self.delta.to_schema_dict(),
            "deliveredHighlights": [
                {
                    "repoKey": item.repo_key,
                    "group": item.group,
                    "itemId": item.item_id,
                    "title": item.title,
                    "evidenceIds": list(item.evidence_ids),
                    "difficulty": item.difficulty,
                    "size": item.size,
                    "commits": item.commits,
                }
                for item in self.delivered_highlights
            ],
            "pendingFollowUps": [
                {
                    "repoKey": item.repo_key,
                    "group": item.group,
                    "itemId": item.item_id,
                    "title": item.title,
                    "evidenceIds": list(item.evidence_ids),
                    "commits": item.commits,
                }
                for item in self.pending_follow_ups
            ],
            "structuralObservation": self.structural_observation.to_schema_dict(),
            "outcomeTemplates": [tpl.to_schema_dict() for tpl in self.outcome_templates],
            "warnings": list(self.warnings),
            "limitations": list(self.limitations),
        }
