from __future__ import annotations

from datetime import datetime, time, timedelta

from git_contribution_analyzer.domain.models.recap import (
    RecapDelta,
    RecapGranularity,
    RecapItemEntry,
    RecapOutcomeTemplate,
    RecapPreviousTotals,
    RecapReport,
    RecapScope,
    RecapStructuralObservation,
    RecapTotals,
    RecapWindow,
)
from git_contribution_analyzer.domain.services.portfolio_resume_rules import (
    qualify_evidence_id,
    qualify_item_id,
)

DIFFICULTY_ORDER = {"HIGH_RISK": 0, "COMPLEX": 1, "STANDARD": 2, "ROUTINE": 3}

SUPPORTED_RECAP_WINDOWS = (
    "today",
    "yesterday",
    "1d",
    "day",
    "7d",
    "14d",
    "30d",
    "week",
    "month",
    "quarter",
)

DEFAULT_RECAP_LIMITATIONS = (
    "Recap reflects indexed Git history and deterministic rules; it does not prove working "
    "hours, production deployment, or business outcomes.",
    "Period deltas describe factual activity changes only and are not performance scores.",
)


def _day_start(dt: datetime) -> datetime:
    return datetime.combine(dt.date(), time(0, 0, 0), tzinfo=dt.tzinfo)


def _day_end(dt: datetime) -> datetime:
    return datetime.combine(dt.date(), time(23, 59, 59, 999999), tzinfo=dt.tzinfo)


def _previous_month_bounds(anchor: datetime) -> tuple[datetime, datetime]:
    first_of_this_month = _day_start(anchor.replace(day=1))
    last_of_prev_month = first_of_this_month - timedelta(microseconds=1)
    first_of_prev_month = _day_start(last_of_prev_month.replace(day=1))
    return first_of_prev_month, last_of_prev_month


def _previous_quarter_bounds(anchor: datetime) -> tuple[datetime, datetime]:
    q_start_month = ((anchor.month - 1) // 3) * 3 + 1
    first_of_this_q = _day_start(anchor.replace(month=q_start_month, day=1))
    last_of_prev_q = first_of_this_q - timedelta(microseconds=1)
    prev_q_month = ((last_of_prev_q.month - 1) // 3) * 3 + 1
    first_of_prev_q = _day_start(last_of_prev_q.replace(month=prev_q_month, day=1))
    return first_of_prev_q, last_of_prev_q


def resolve_recap_window(
    window: str | None = None,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    reference_now: datetime | None = None,
) -> RecapWindow:
    """将快捷窗口(含每日 today/yesterday/1d/day 及周/月/季)或显式边界解析为确定性区间."""
    now = reference_now if reference_now is not None else datetime.now().astimezone()
    if now.tzinfo is None:
        now = now.astimezone()

    if since is not None or until is not None:
        if window is not None and window.strip().lower() not in {"", "custom"}:
            raise ValueError("Cannot combine shorthand --window with explicit --since/--until")
        if since is None or until is None:
            raise ValueError("Both --since and --until are required for custom recap windows")
        if since > until:
            raise ValueError("Recap window since cannot be after until")
        span = until - since
        prev_until = since - timedelta(microseconds=1)
        prev_since = prev_until - span
        return RecapWindow(
            label="custom",
            granularity=RecapGranularity.CUSTOM,
            since=since,
            until=until,
            previous_since=prev_since,
            previous_until=prev_until,
        )

    key = (window or "7d").strip().lower()
    if key in {"today", "day", "1d"}:
        w_since = _day_start(now)
        w_until = _day_end(now)
        prev_day = now - timedelta(days=1)
        return RecapWindow(
            label=key,
            granularity=RecapGranularity.DAILY,
            since=w_since,
            until=w_until,
            previous_since=_day_start(prev_day),
            previous_until=_day_end(prev_day),
        )
    if key == "yesterday":
        target = now - timedelta(days=1)
        prev_day = now - timedelta(days=2)
        return RecapWindow(
            label="yesterday",
            granularity=RecapGranularity.DAILY,
            since=_day_start(target),
            until=_day_end(target),
            previous_since=_day_start(prev_day),
            previous_until=_day_end(prev_day),
        )
    if key in {"7d", "14d", "30d"}:
        days = int(key[:-1])
        w_until = _day_end(now)
        w_since = _day_start(now - timedelta(days=days - 1))
        prev_until = w_since - timedelta(microseconds=1)
        prev_since = _day_start(w_since - timedelta(days=days))
        gran = RecapGranularity.MONTHLY if days >= 28 else RecapGranularity.WEEKLY
        return RecapWindow(
            label=key,
            granularity=gran,
            since=w_since,
            until=w_until,
            previous_since=prev_since,
            previous_until=prev_until,
        )
    if key == "week":
        monday = _day_start(now - timedelta(days=now.weekday()))
        w_until = _day_end(now)
        prev_monday = monday - timedelta(days=7)
        prev_sunday = monday - timedelta(microseconds=1)
        return RecapWindow(
            label="week",
            granularity=RecapGranularity.WEEKLY,
            since=monday,
            until=w_until,
            previous_since=prev_monday,
            previous_until=prev_sunday,
        )
    if key == "month":
        first = _day_start(now.replace(day=1))
        prev_since, prev_until = _previous_month_bounds(now)
        return RecapWindow(
            label="month",
            granularity=RecapGranularity.MONTHLY,
            since=first,
            until=_day_end(now),
            previous_since=prev_since,
            previous_until=prev_until,
        )
    if key == "quarter":
        q_start_month = ((now.month - 1) // 3) * 3 + 1
        first = _day_start(now.replace(month=q_start_month, day=1))
        prev_since, prev_until = _previous_quarter_bounds(now)
        return RecapWindow(
            label="quarter",
            granularity=RecapGranularity.QUARTERLY,
            since=first,
            until=_day_end(now),
            previous_since=prev_since,
            previous_until=prev_until,
        )

    supported = ", ".join(SUPPORTED_RECAP_WINDOWS)
    raise ValueError(f"Unsupported recap window {window!r}; expected one of: {supported}")


def build_recap_report(
    *,
    report_type: str,
    window: RecapWindow,
    scope: RecapScope,
    person_name: str,
    totals: RecapTotals,
    previous_totals: RecapPreviousTotals,
    items: tuple[RecapItemEntry, ...],
    structural_observation: RecapStructuralObservation | None = None,
    max_highlights: int = 12,
    max_follow_ups: int = 10,
    max_outcome_templates: int = 3,
    warnings: tuple[str, ...] = (),
) -> RecapReport:
    """将本期与上期确定性工作项组装为可序列化、可核验的 RecapReport."""
    is_portfolio = report_type == "PORTFOLIO_RECAP"

    normalized: list[RecapItemEntry] = []
    for item in items:
        if is_portfolio:
            item_id = qualify_item_id(item.repo_key, item.item_id)
            ev_ids = tuple(qualify_evidence_id(item.repo_key, ev) for ev in item.evidence_ids)
        else:
            item_id = item.item_id
            ev_ids = item.evidence_ids
        normalized.append(
            RecapItemEntry(
                repo_key=item.repo_key,
                group=item.group,
                item_id=item_id,
                title=item.title,
                evidence_ids=ev_ids,
                commits=item.commits,
                pending=item.pending,
                difficulty=item.difficulty,
                size=item.size,
            )
        )

    delivered = sorted(
        (item for item in normalized if not item.pending),
        key=lambda item: (
            DIFFICULTY_ORDER.get(item.difficulty or "ROUTINE", 4),
            -item.commits,
            item.repo_key,
            item.item_id,
        ),
    )[:max_highlights]

    pending = sorted(
        (item for item in normalized if item.pending),
        key=lambda item: (-item.commits, item.repo_key, item.item_id),
    )[:max_follow_ups]

    date_stamp = window.until.strftime("%Y%m%d")
    outcome_templates = tuple(
        RecapOutcomeTemplate(
            id=f"OUT-{date_stamp}-{idx:03d}",
            suggested_item_id=item.item_id,
            suggested_evidence_ids=item.evidence_ids,
            placeholder_text=(
                f"<Verified production outcome for {item.title} ({item.repo_key})>"
            ),
        )
        for idx, item in enumerate(delivered[:max_outcome_templates], start=1)
    )

    delta = RecapDelta(
        commits=totals.commits - previous_totals.commits,
        delivered_commits=totals.delivered_commits - previous_totals.delivered_commits,
        completed_items=totals.completed_items - previous_totals.completed_items,
        pending_items=totals.pending_items - previous_totals.pending_items,
    )

    return RecapReport(
        report_type=report_type,
        window=window,
        scope=scope,
        person_name=person_name,
        totals=totals,
        previous_totals=previous_totals,
        delta=delta,
        delivered_highlights=tuple(delivered),
        pending_follow_ups=tuple(pending),
        structural_observation=structural_observation or RecapStructuralObservation(),
        outcome_templates=outcome_templates,
        warnings=warnings,
        limitations=DEFAULT_RECAP_LIMITATIONS,
    )
