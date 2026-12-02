from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Final

from git_contribution_analyzer.domain.models.spotlight import (
    SpotlightAreaEntry,
    SpotlightContributorAck,
    SpotlightHighlight,
    SpotlightRange,
    SpotlightReport,
    SpotlightSummary,
)

SPOTLIGHT_RULE_VERSION: Final[str] = "spotlight-rules-v1"

_DIFFICULTY_RANK: Final[dict[str, int]] = {
    "HIGH_RISK": 4,
    "COMPLEX": 3,
    "STANDARD": 2,
    "ROUTINE": 1,
}

DEFAULT_SPOTLIGHT_DISCLAIMERS: Final[tuple[str, ...]] = (
    "Release Spotlight summarizes delivered repository milestones (LANDED/RELEASED) with "
    "deterministic Evidence IDs.",
    "Contributor acknowledgments are sorted alphabetically with zero rankings, scores, or "
    "raw commit/LOC leaderboards.",
    "Author emails and host file paths are intentionally omitted for safe public publication.",
)


def build_spotlight_report(
    *,
    repository_name: str,
    release_range: SpotlightRange,
    delivered_commits: int,
    released_commits: int,
    reverted_commits: int,
    highlights: Sequence[SpotlightHighlight],
    contributor_areas: Mapping[str, Sequence[str]],
    warnings: Sequence[str] = (),
    max_highlights: int = 12,
    generated_at: datetime | None = None,
) -> SpotlightReport:
    """确定性构建开源发版工程聚焦报告(透明致谢, 严格不含个人排名/分数/邮箱)."""
    valid_highlights = [item for item in highlights if item.evidence_ids]
    sorted_highlights = sorted(
        valid_highlights,
        key=lambda item: (
            -_DIFFICULTY_RANK.get(item.difficulty or "", 0),
            -item.commits,
            item.area.casefold(),
            item.title.casefold(),
        ),
    )

    area_items: defaultdict[str, int] = defaultdict(int)
    area_commits: defaultdict[str, int] = defaultdict(int)
    for item in valid_highlights:
        area_name = item.area.strip() or "general"
        area_items[area_name] += 1
        area_commits[area_name] += max(1, item.commits)

    area_breakdown = tuple(
        SpotlightAreaEntry(
            name=area,
            items=area_items[area],
            commits=area_commits[area],
        )
        for area in sorted(
            area_items,
            key=lambda key: (-area_items[key], -area_commits[key], key.casefold()),
        )
    )

    high_difficulty_items = sum(
        1 for item in valid_highlights if item.difficulty in {"COMPLEX", "HIGH_RISK"}
    )

    # 严格按字母序排列贡献者致谢, 绝不按 commit/LOC 排座次
    merged_contributors: defaultdict[str, set[str]] = defaultdict(set)
    display_case: dict[str, str] = {}
    for raw_name, areas in contributor_areas.items():
        cleaned_name = raw_name.strip()
        if not cleaned_name:
            continue
        key = cleaned_name.casefold()
        display_case.setdefault(key, cleaned_name)
        for area in areas:
            cleaned_area = area.strip()
            if cleaned_area:
                merged_contributors[key].add(cleaned_area)

    contributors = tuple(
        SpotlightContributorAck(
            name=display_case[key],
            areas=tuple(sorted(merged_contributors[key], key=str.casefold)[:4]),
        )
        for key in sorted(display_case)
    )

    ts = (generated_at or datetime.now(UTC)).astimezone(UTC).isoformat()
    return SpotlightReport(
        repository_name=repository_name.strip() or "repository",
        generated_at=ts,
        release_range=release_range,
        summary=SpotlightSummary(
            delivered_commits=max(0, delivered_commits),
            released_commits=max(0, released_commits),
            reverted_commits=max(0, reverted_commits),
            completed_items=len(valid_highlights),
            high_difficulty_items=high_difficulty_items,
            contributors=len(contributors),
            areas_touched=len(area_breakdown),
        ),
        area_breakdown=area_breakdown,
        highlights=tuple(sorted_highlights[: max(1, max_highlights)]),
        contributors=contributors,
        disclaimers=DEFAULT_SPOTLIGHT_DISCLAIMERS,
        warnings=tuple(warnings),
    )
