from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class SpotlightRange:
    label: str
    since_tag: str | None
    until_tag: str | None
    since: str | None
    until: str | None
    commits_in_range: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "sinceTag": self.since_tag,
            "untilTag": self.until_tag,
            "since": self.since,
            "until": self.until,
            "commitsInRange": self.commits_in_range,
        }


@dataclass(frozen=True, slots=True)
class SpotlightAreaEntry:
    name: str
    items: int
    commits: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "items": self.items,
            "commits": self.commits,
        }


@dataclass(frozen=True, slots=True)
class SpotlightHighlight:
    item_id: str
    title: str
    area: str
    commits: int
    evidence_ids: tuple[str, ...]
    difficulty: str | None = None
    size: str | None = None

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "itemId": self.item_id,
            "title": self.title,
            "area": self.area,
            "commits": self.commits,
            "difficulty": self.difficulty,
            "size": self.size,
            "evidenceIds": list(self.evidence_ids),
        }


@dataclass(frozen=True, slots=True)
class SpotlightContributorAck:
    name: str
    areas: tuple[str, ...]

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "areas": list(self.areas),
        }


@dataclass(frozen=True, slots=True)
class SpotlightSummary:
    delivered_commits: int
    released_commits: int
    reverted_commits: int
    completed_items: int
    high_difficulty_items: int
    contributors: int
    areas_touched: int

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "deliveredCommits": self.delivered_commits,
            "releasedCommits": self.released_commits,
            "revertedCommits": self.reverted_commits,
            "completedItems": self.completed_items,
            "highDifficultyItems": self.high_difficulty_items,
            "contributors": self.contributors,
            "areasTouched": self.areas_touched,
        }


@dataclass(frozen=True, slots=True)
class SpotlightReport:
    repository_name: str
    generated_at: str
    release_range: SpotlightRange
    summary: SpotlightSummary
    area_breakdown: tuple[SpotlightAreaEntry, ...]
    highlights: tuple[SpotlightHighlight, ...]
    contributors: tuple[SpotlightContributorAck, ...]
    disclaimers: tuple[str, ...]
    warnings: tuple[str, ...] = ()

    def to_schema_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": "1.0",
            "ruleVersion": "spotlight-rules-v1",
            "reportType": "RELEASE_SPOTLIGHT",
            "repositoryName": self.repository_name,
            "generatedAt": self.generated_at,
            "releaseRange": self.release_range.to_schema_dict(),
            "summary": self.summary.to_schema_dict(),
            "areaBreakdown": [entry.to_schema_dict() for entry in self.area_breakdown],
            "highlights": [item.to_schema_dict() for item in self.highlights],
            "contributors": [ack.to_schema_dict() for ack in self.contributors],
            "disclaimers": list(self.disclaimers),
            "warnings": list(self.warnings),
        }
