from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Final

from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.brag import (
    BragDeliveredItem,
    BragDocumentReport,
    BragOutcomeRecord,
    BragPeriod,
    BragScope,
    BragSection,
    BragSummary,
)
from git_contribution_analyzer.domain.models.resume import VerifiedOutcome

BRAG_RULE_VERSION: Final[str] = "brag-rules-v1"

_QUARTER_RE = re.compile(r"^(\d{4})-Q([1-4])$", re.IGNORECASE)
_DIFFICULTY_RANK: dict[str, int] = {
    "HIGH_RISK": 4,
    "COMPLEX": 3,
    "STANDARD": 2,
    "ROUTINE": 1,
}

DEFAULT_BRAG_DISCLAIMERS: tuple[str, ...] = (
    "Git delivery status (LANDED/RELEASED) reflects repository integration, not automatic "
    "production deployment or business outcome.",
    "Pure Git evidence never unlocks LED claims; quantitative metrics must cite verified "
    "entries in outcomes.yml.",
    "Raw author emails, team rankings, and comparative performance scores are intentionally "
    "omitted.",
)


def resolve_brag_period(
    *,
    year: int | None = None,
    quarter: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    reference_now: datetime | None = None,
) -> BragPeriod:
    """确定性解析 Brag Document 统计周期(支持 --year, --quarter YYYY-Q[1-4] 或 --since/--until)."""
    now = reference_now if reference_now is not None else datetime.now().astimezone()
    tz = now.tzinfo or UTC

    modes_used = sum(
        1 for flag in (year is not None, bool(quarter), since is not None or until is not None)
        if flag
    )
    if modes_used > 1:
        raise ConfigurationError(
            "Specify only one period selector: --year, --quarter, or --since/--until"
        )

    if since is not None or until is not None:
        if since is None or until is None:
            raise ConfigurationError("Both --since and --until are required for a custom range")
        start = since if since.tzinfo is not None else since.replace(tzinfo=tz)
        end = until if until.tzinfo is not None else until.replace(tzinfo=tz)
        if end < start:
            raise ConfigurationError("--until must be on or after --since")
        return BragPeriod(
            label=f"{start.date().isoformat()}..{end.date().isoformat()}",
            since=start,
            until=end,
        )

    if quarter:
        match = _QUARTER_RE.match(quarter.strip())
        if not match:
            raise ConfigurationError(
                f"Invalid --quarter value {quarter!r}; expected YYYY-Q1..YYYY-Q4"
            )
        q_year = int(match.group(1))
        q_num = int(match.group(2))
        start_month = (q_num - 1) * 3 + 1
        start_dt = datetime(q_year, start_month, 1, 0, 0, 0, tzinfo=tz)
        if start_month == 10:
            next_start = datetime(q_year + 1, 1, 1, 0, 0, 0, tzinfo=tz)
        else:
            next_start = datetime(q_year, start_month + 3, 1, 0, 0, 0, tzinfo=tz)
        end_dt = next_start - timedelta(microseconds=1)
        return BragPeriod(label=f"{q_year}-Q{q_num}", since=start_dt, until=end_dt)

    target_year = year if year is not None else now.year
    if target_year < 1970 or target_year > 2100:
        raise ConfigurationError(f"Year out of supported range: {target_year}")
    start_dt = datetime(target_year, 1, 1, 0, 0, 0, tzinfo=tz)
    end_dt = datetime(target_year + 1, 1, 1, 0, 0, 0, tzinfo=tz) - timedelta(microseconds=1)
    return BragPeriod(label=str(target_year), since=start_dt, until=end_dt)


def _normalize_ev(ev: str, repo_key: str, *, qualify: bool) -> str:
    cleaned = ev.strip()
    if qualify and ":" not in cleaned:
        return f"{repo_key}:{cleaned}"
    return cleaned


def _evidence_matches(outcome_ev: str, item_ev_set: set[str]) -> bool:
    low = outcome_ev.strip().lower()
    if not low:
        return False
    for candidate in item_ev_set:
        c_low = candidate.lower()
        if c_low == low or c_low.endswith(f":{low}") or low.endswith(f":{c_low}"):
            return True
    return False


def build_brag_document(
    *,
    report_type: str,
    period: BragPeriod,
    scope: BragScope,
    person_name: str,
    commits: int,
    delivered_commits: int,
    delivered_items: Sequence[BragDeliveredItem],
    outcomes: Sequence[VerifiedOutcome],
    warnings: Sequence[str] = (),
    generated_at: datetime | None = None,
) -> BragDocumentReport:
    """确定性组装个人年度/季度 Brag Document, 自动关联 VerifiedOutcome 与证据 ID."""
    qualify = scope.mode == "PORTFOLIO"
    period_start_date = period.since.date()
    period_end_date = period.until.date()

    # Filter outcomes whose verified_at falls inside period OR explicitly linked to delivered items
    normalized_items: list[BragDeliveredItem] = []
    item_ev_sets: list[set[str]] = []
    for raw_item in delivered_items:
        ev_tuple = tuple(
            dict.fromkeys(
                _normalize_ev(ev, raw_item.repo_key, qualify=qualify)
                for ev in raw_item.evidence_ids
            )
        )
        if not ev_tuple:
            continue
        normalized_items.append(
            BragDeliveredItem(
                repo_key=raw_item.repo_key,
                group=raw_item.group,
                item_id=raw_item.item_id,
                title=raw_item.title,
                commits=max(1, raw_item.commits),
                evidence_ids=ev_tuple,
                difficulty=raw_item.difficulty,
                size=raw_item.size,
                outcome_ids=(),
            )
        )
        item_ev_sets.append(set(ev_tuple))

    item_outcome_ids: list[list[str]] = [[] for _ in normalized_items]
    outcome_records: list[BragOutcomeRecord] = []
    linked_outcome_count = 0

    for outcome in outcomes:
        matched_any = False
        if outcome.evidence_ids:
            for idx, ev_set in enumerate(item_ev_sets):
                if any(_evidence_matches(ev, ev_set) for ev in outcome.evidence_ids):
                    item_outcome_ids[idx].append(outcome.id)
                    matched_any = True
        in_period = period_start_date <= outcome.verified_at <= period_end_date
        if not in_period and not matched_any:
            continue
        if matched_any:
            linked_outcome_count += 1
        outcome_records.append(
            BragOutcomeRecord(
                id=outcome.id,
                text=outcome.text,
                source=outcome.source,
                verified_by=outcome.verified_by,
                verified_at=outcome.verified_at.isoformat(),
                kind=outcome.kind.upper(),
                evidence_ids=outcome.evidence_ids,
                tags=outcome.tags,
                linked=matched_any,
            )
        )

    enriched_items: list[BragDeliveredItem] = []
    for idx, item in enumerate(normalized_items):
        enriched_items.append(
            BragDeliveredItem(
                repo_key=item.repo_key,
                group=item.group,
                item_id=item.item_id,
                title=item.title,
                commits=item.commits,
                evidence_ids=item.evidence_ids,
                difficulty=item.difficulty,
                size=item.size,
                outcome_ids=tuple(dict.fromkeys(item_outcome_ids[idx])),
            )
        )

    grouped: dict[str, list[BragDeliveredItem]] = defaultdict(list)
    for item in enriched_items:
        grouped[item.group].append(item)

    sections: list[BragSection] = []
    for group_name in sorted(grouped):
        ordered = sorted(
            grouped[group_name],
            key=lambda it: (
                -len(it.outcome_ids),
                -_DIFFICULTY_RANK.get(it.difficulty or "", 0),
                -it.commits,
                it.repo_key,
                it.item_id,
            ),
        )
        sections.append(BragSection(group=group_name, items=tuple(ordered)))

    high_diff = sum(
        1 for item in enriched_items if item.difficulty in {"COMPLEX", "HIGH_RISK"}
    )
    gen_ts = (generated_at or datetime.now(UTC)).isoformat()

    return BragDocumentReport(
        report_type=report_type,
        generated_at=gen_ts,
        period=period,
        scope=scope,
        person_name=person_name,
        summary=BragSummary(
            commits=commits,
            delivered_commits=delivered_commits,
            completed_items=len(enriched_items),
            high_difficulty_items=high_diff,
            verified_outcomes=len(outcome_records),
            linked_outcomes=linked_outcome_count,
        ),
        verified_outcomes=tuple(outcome_records),
        delivered_sections=tuple(sections),
        disclaimers=DEFAULT_BRAG_DISCLAIMERS,
        warnings=tuple(dict.fromkeys(warnings)),
    )
