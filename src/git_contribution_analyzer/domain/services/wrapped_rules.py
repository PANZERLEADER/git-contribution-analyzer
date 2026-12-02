from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Final

from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.brag import BragDeliveredItem
from git_contribution_analyzer.domain.models.resume import VerifiedOutcome
from git_contribution_analyzer.domain.models.wrapped import (
    WrappedDistributionEntry,
    WrappedMilestone,
    WrappedMonthlyPoint,
    WrappedOutcomeItem,
    WrappedPeriod,
    WrappedReport,
    WrappedScope,
    WrappedSummary,
)
from git_contribution_analyzer.domain.services.brag_rules import resolve_brag_period

WRAPPED_RULE_VERSION: Final[str] = "wrapped-rules-v1"

_VALID_PRIVACY_MODES: Final[frozenset[str]] = frozenset({"public", "strict"})
_DIFFICULTY_ORDER: Final[tuple[str, ...]] = ("HIGH_RISK", "COMPLEX", "STANDARD", "ROUTINE")
_DIFFICULTY_RANK: Final[dict[str, int]] = {
    "HIGH_RISK": 4,
    "COMPLEX": 3,
    "STANDARD": 2,
    "ROUTINE": 1,
}

_PUBLIC_DISCLAIMERS: Final[tuple[str, ...]] = (
    "Only LANDED and RELEASED commits are counted as delivered; AUTHORED_ONLY and REVERTED "
    "commits are explicitly separated.",
    "Patch-ID deduplication prevents cherry-picks and merge noise from inflating activity.",
    "Raw author emails, host paths, team rankings, and comparative performance scores are "
    "omitted for safe public sharing.",
)

_STRICT_EXTRA_DISCLAIMER: Final[str] = (
    "Strict privacy mode anonymized repository names, omitted milestone titles, raw evidence IDs, "
    "and outcome text so aggregate engineering rhythms can be shared safely from private repos."
)


def normalize_privacy_mode(mode: str) -> str:
    normalized = mode.strip().lower()
    if normalized not in _VALID_PRIVACY_MODES:
        raise ConfigurationError(
            f"Unsupported privacy mode {mode!r}; expected 'public' or 'strict'"
        )
    return normalized


def resolve_wrapped_period(
    *,
    year: int | None = None,
    quarter: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    reference_now: datetime | None = None,
) -> WrappedPeriod:
    """确定性解析工程画像统计周期(复用 Brag 周期语义)."""
    period = resolve_brag_period(
        year=year,
        quarter=quarter,
        since=since,
        until=until,
        reference_now=reference_now,
    )
    return WrappedPeriod(label=period.label, since=period.since, until=period.until)


def _month_keys_between(since: datetime, until: datetime) -> tuple[str, ...]:
    start_year, start_month = since.year, since.month
    end_year, end_month = until.year, until.month
    months: list[str] = []
    year, month = start_year, start_month
    while (year, month) <= (end_year, end_month) and len(months) < 24:
        months.append(f"{year:04d}-{month:02d}")
        if month == 12:
            year += 1
            month = 1
        else:
            month += 1
    return tuple(months)


def _normalize_ev(ev: str, repo_key: str, *, qualify: bool) -> str:
    cleaned = ev.strip()
    if qualify and ":" not in cleaned:
        return f"{repo_key}:{cleaned}"
    return cleaned


def build_wrapped_report(
    *,
    report_type: str,
    privacy_mode: str,
    period: WrappedPeriod,
    scope: WrappedScope,
    person_name: str,
    display_name_override: str | None,
    total_commits: int,
    landed_commits: int,
    released_commits: int,
    authored_only_commits: int,
    reverted_commits: int,
    delivered_items: Sequence[BragDeliveredItem],
    monthly_delivered_commits: Mapping[str, int],
    monthly_completed_items: Mapping[str, int],
    area_counts: Mapping[str, int],
    outcomes: Sequence[VerifiedOutcome],
    warnings: Sequence[str] = (),
    generated_at: datetime | None = None,
) -> WrappedReport:
    """确定性构建反水分年度/季度工程画像报告, 并在纯领域层强制执行 public/strict 隐私脱敏."""
    privacy = normalize_privacy_mode(privacy_mode)
    qualify = scope.mode == "PORTFOLIO"
    is_strict = privacy == "strict"

    delivered_commits = landed_commits + released_commits
    effective_total = max(
        total_commits,
        delivered_commits + authored_only_commits + reverted_commits,
    )
    delivery_rate = round(delivered_commits / effective_total, 4) if effective_total > 0 else 0.0

    # 难度分布统计
    difficulty_counter: Counter[str] = Counter()
    for item in delivered_items:
        level = item.difficulty if item.difficulty in _DIFFICULTY_RANK else "ROUTINE"
        difficulty_counter[level] += 1

    difficulty_breakdown = tuple(
        WrappedDistributionEntry(label=level, count=difficulty_counter[level])
        for level in _DIFFICULTY_ORDER
        if difficulty_counter[level] > 0
    )
    high_difficulty_items = difficulty_counter["COMPLEX"] + difficulty_counter["HIGH_RISK"]

    # 月度节奏序列
    all_months = set(_month_keys_between(period.since, period.until))
    all_months.update(monthly_delivered_commits.keys())
    all_months.update(monthly_completed_items.keys())
    ordered_months = sorted(all_months)[-12:]
    monthly_rhythm = tuple(
        WrappedMonthlyPoint(
            month=month_key,
            delivered_commits=max(0, int(monthly_delivered_commits.get(month_key, 0))),
            completed_items=max(0, int(monthly_completed_items.get(month_key, 0))),
        )
        for month_key in ordered_months
    )
    active_months = sum(
        1
        for point in monthly_rhythm
        if point.delivered_commits > 0 or point.completed_items > 0
    )

    # 领域分布(strict 模式下对具体仓库/内部模块名进行匿名化泛化)
    sorted_areas = sorted(
        ((str(k).strip(), int(v)) for k, v in area_counts.items() if str(k).strip() and int(v) > 0),
        key=lambda pair: (-pair[1], pair[0].casefold()),
    )[:6]
    if is_strict:
        area_breakdown = tuple(
            WrappedDistributionEntry(label=f"Domain #{idx}", count=count)
            for idx, (_, count) in enumerate(sorted_areas, start=1)
        )
    else:
        area_breakdown = tuple(
            WrappedDistributionEntry(label=label, count=count)
            for label, count in sorted_areas
        )

    # 过滤周期内或与已交付工作项关联的 Verified Outcomes
    period_start_date = period.since.date()
    period_end_date = period.until.date()
    delivered_ev_set: set[str] = set()
    for item in delivered_items:
        for ev in item.evidence_ids:
            delivered_ev_set.add(_normalize_ev(ev, item.repo_key, qualify=qualify).lower())
            delivered_ev_set.add(ev.strip().lower())

    matched_outcomes: list[VerifiedOutcome] = []
    for outcome in outcomes:
        in_period = period_start_date <= outcome.verified_at <= period_end_date
        is_linked = any(ev.strip().lower() in delivered_ev_set for ev in outcome.evidence_ids)
        if in_period or is_linked:
            matched_outcomes.append(outcome)
    matched_outcomes.sort(key=lambda entry: (entry.verified_at.isoformat(), entry.id), reverse=True)

    # Top 里程碑与 Outcomes 隐私裁剪
    if is_strict:
        top_milestones: tuple[WrappedMilestone, ...] = ()
        public_outcomes: tuple[WrappedOutcomeItem, ...] = ()
        effective_scope = WrappedScope(
            mode=scope.mode,
            name="Private Portfolio" if scope.mode == "PORTFOLIO" else "Private Repository",
            repositories=scope.repositories,
            matched_repositories=scope.matched_repositories,
        )
        effective_person = (
            display_name_override.strip()
            if display_name_override and display_name_override.strip()
            else "Engineer"
        )
        disclaimers = (*_PUBLIC_DISCLAIMERS, _STRICT_EXTRA_DISCLAIMER)
    else:
        sorted_items = sorted(
            delivered_items,
            key=lambda item: (
                -_DIFFICULTY_RANK.get(item.difficulty or "", 0),
                -item.commits,
                item.repo_key.casefold(),
                item.title.casefold(),
            ),
        )[:6]
        top_milestones = tuple(
            WrappedMilestone(
                repo_label=item.repo_key,
                title=item.title,
                commits=item.commits,
                difficulty=item.difficulty,
                size=item.size,
                evidence_ids=tuple(
                    dict.fromkeys(
                        _normalize_ev(ev, item.repo_key, qualify=qualify)
                        for ev in item.evidence_ids
                    )
                ),
            )
            for item in sorted_items
            if item.evidence_ids
        )
        public_outcomes = tuple(
            WrappedOutcomeItem(
                id=out.id,
                text=out.text,
                verified_at=out.verified_at.isoformat(),
                evidence_ids=out.evidence_ids,
            )
            for out in matched_outcomes[:6]
        )
        effective_scope = scope
        effective_person = (
            display_name_override.strip()
            if display_name_override and display_name_override.strip()
            else (person_name.strip() or "Engineer")
        )
        disclaimers = _PUBLIC_DISCLAIMERS

    ts = (generated_at or datetime.now(UTC)).astimezone(UTC).isoformat()
    return WrappedReport(
        report_type=report_type,
        privacy_mode=privacy,
        generated_at=ts,
        period=period,
        scope=effective_scope,
        person_display_name=effective_person,
        summary=WrappedSummary(
            total_commits=effective_total,
            delivered_commits=delivered_commits,
            landed_commits=landed_commits,
            released_commits=released_commits,
            authored_only_excluded=authored_only_commits,
            reverted_excluded=reverted_commits,
            completed_items=len(delivered_items),
            high_difficulty_items=high_difficulty_items,
            verified_outcomes=len(matched_outcomes),
            delivery_rate=delivery_rate,
            active_months=active_months,
        ),
        monthly_rhythm=monthly_rhythm,
        difficulty_breakdown=difficulty_breakdown,
        area_breakdown=area_breakdown,
        top_milestones=top_milestones,
        verified_outcomes=public_outcomes,
        disclaimers=disclaimers,
        warnings=tuple(warnings),
    )
