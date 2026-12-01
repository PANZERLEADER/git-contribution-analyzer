from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class BragPeriod:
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
class BragScope:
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
class BragDeliveredItem:
    repo_key: str
    group: str
    item_id: str
    title: str
    commits: int
    evidence_ids: tuple[str, ...]
    difficulty: str | None = None
    size: str | None = None
    outcome_ids: tuple[str, ...] = ()

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "repoKey": self.repo_key,
            "itemId": self.item_id,
            "title": self.title,
            "commits": self.commits,
            "difficulty": self.difficulty,
            "size": self.size,
            "evidenceIds": list(self.evidence_ids),
            "outcomeIds": list(self.outcome_ids),
        }


@dataclass(frozen=True, slots=True)
class BragOutcomeRecord:
    id: str
    text: str
    source: str
    verified_by: str
    verified_at: str
    kind: str
    evidence_ids: tuple[str, ...]
    tags: tuple[str, ...]
    linked: bool

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "source": self.source,
            "verifiedBy": self.verified_by,
            "verifiedAt": self.verified_at,
            "kind": self.kind,
            "evidenceIds": list(self.evidence_ids),
            "tags": list(self.tags),
            "linked": self.linked,
        }


@dataclass(frozen=True, slots=True)
class BragSection:
    group: str
    items: tuple[BragDeliveredItem, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "group": self.group,
            "items": [item.to_schema_dict() for item in self.items],
        }


@dataclass(frozen=True, slots=True)
class BragSummary:
    commits: int
    delivered_commits: int
    completed_items: int
    high_difficulty_items: int
    verified_outcomes: int
    linked_outcomes: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "commits": self.commits,
            "deliveredCommits": self.delivered_commits,
            "completedItems": self.completed_items,
            "highDifficultyItems": self.high_difficulty_items,
            "verifiedOutcomes": self.verified_outcomes,
            "linkedOutcomes": self.linked_outcomes,
        }


@dataclass(frozen=True, slots=True)
class BragDocumentReport:
    report_type: str  # "BRAG_DOCUMENT" | "PORTFOLIO_BRAG_DOCUMENT"
    generated_at: str
    period: BragPeriod
    scope: BragScope
    person_name: str
    summary: BragSummary
    verified_outcomes: tuple[BragOutcomeRecord, ...]
    delivered_sections: tuple[BragSection, ...]
    disclaimers: tuple[str, ...]
    warnings: tuple[str, ...] = ()

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": "1.0",
            "ruleVersion": "brag-rules-v1",
            "reportType": self.report_type,
            "generatedAt": self.generated_at,
            "period": self.period.to_schema_dict(),
            "scope": self.scope.to_schema_dict(),
            "person": {"name": self.person_name},
            "summary": self.summary.to_schema_dict(),
            "verifiedOutcomes": [item.to_schema_dict() for item in self.verified_outcomes],
            "deliveredSections": [sec.to_schema_dict() for sec in self.delivered_sections],
            "disclaimers": list(self.disclaimers),
            "warnings": list(self.warnings),
        }
