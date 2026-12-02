from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class WrappedPeriod:
    label: str
    since: datetime
    until: datetime

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "since": self.since.isoformat(),
            "until": self.until.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class WrappedScope:
    mode: str  # "REPOSITORY" | "PORTFOLIO"
    name: str
    repositories: int
    matched_repositories: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "name": self.name,
            "repositories": self.repositories,
            "matchedRepositories": self.matched_repositories,
        }


@dataclass(frozen=True, slots=True)
class WrappedMonthlyPoint:
    month: str  # YYYY-MM
    delivered_commits: int
    completed_items: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "deliveredCommits": self.delivered_commits,
            "completedItems": self.completed_items,
        }


@dataclass(frozen=True, slots=True)
class WrappedDistributionEntry:
    label: str
    count: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "count": self.count,
        }


@dataclass(frozen=True, slots=True)
class WrappedMilestone:
    repo_label: str
    title: str
    commits: int
    evidence_ids: tuple[str, ...]
    difficulty: str | None = None
    size: str | None = None

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "repoLabel": self.repo_label,
            "title": self.title,
            "commits": self.commits,
            "difficulty": self.difficulty,
            "size": self.size,
            "evidenceIds": list(self.evidence_ids),
        }


@dataclass(frozen=True, slots=True)
class WrappedOutcomeItem:
    id: str
    text: str
    verified_at: str
    evidence_ids: tuple[str, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "verifiedAt": self.verified_at,
            "evidenceIds": list(self.evidence_ids),
        }


@dataclass(frozen=True, slots=True)
class WrappedSummary:
    total_commits: int
    delivered_commits: int
    landed_commits: int
    released_commits: int
    authored_only_excluded: int
    reverted_excluded: int
    completed_items: int
    high_difficulty_items: int
    verified_outcomes: int
    delivery_rate: float
    active_months: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "totalCommits": self.total_commits,
            "deliveredCommits": self.delivered_commits,
            "landedCommits": self.landed_commits,
            "releasedCommits": self.released_commits,
            "authoredOnlyExcluded": self.authored_only_excluded,
            "revertedExcluded": self.reverted_excluded,
            "completedItems": self.completed_items,
            "highDifficultyItems": self.high_difficulty_items,
            "verifiedOutcomes": self.verified_outcomes,
            "deliveryRate": self.delivery_rate,
            "activeMonths": self.active_months,
        }


@dataclass(frozen=True, slots=True)
class WrappedReport:
    report_type: str  # "WRAPPED" | "PORTFOLIO_WRAPPED"
    privacy_mode: str  # "public" | "strict"
    generated_at: str
    period: WrappedPeriod
    scope: WrappedScope
    person_display_name: str
    summary: WrappedSummary
    monthly_rhythm: tuple[WrappedMonthlyPoint, ...]
    difficulty_breakdown: tuple[WrappedDistributionEntry, ...]
    area_breakdown: tuple[WrappedDistributionEntry, ...]
    top_milestones: tuple[WrappedMilestone, ...]
    verified_outcomes: tuple[WrappedOutcomeItem, ...]
    disclaimers: tuple[str, ...]
    warnings: tuple[str, ...] = ()

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": "1.0",
            "ruleVersion": "wrapped-rules-v1",
            "reportType": self.report_type,
            "privacyMode": self.privacy_mode,
            "generatedAt": self.generated_at,
            "period": self.period.to_schema_dict(),
            "scope": self.scope.to_schema_dict(),
            "person": {"displayName": self.person_display_name},
            "summary": self.summary.to_schema_dict(),
            "monthlyRhythm": [point.to_schema_dict() for point in self.monthly_rhythm],
            "difficultyBreakdown": [
                entry.to_schema_dict() for entry in self.difficulty_breakdown
            ],
            "areaBreakdown": [entry.to_schema_dict() for entry in self.area_breakdown],
            "topMilestones": [item.to_schema_dict() for item in self.top_milestones],
            "verifiedOutcomes": [item.to_schema_dict() for item in self.verified_outcomes],
            "disclaimers": list(self.disclaimers),
            "warnings": list(self.warnings),
        }
