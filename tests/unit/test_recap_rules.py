from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from git_contribution_analyzer.domain.models.recap import (
    RecapGranularity,
    RecapItemEntry,
    RecapPreviousTotals,
    RecapReport,
    RecapScope,
    RecapStructuralObservation,
    RecapTotals,
    RecapWindow,
)
from git_contribution_analyzer.domain.services.recap_rules import (
    build_recap_report,
    resolve_recap_window,
)

CST = timezone(timedelta(hours=8))


@pytest.mark.parametrize("window_key", ["today", "day", "1d"])
def test_resolve_daily_today_aliases(window_key: str) -> None:
    anchor = datetime(2026, 7, 17, 15, 20, 0, tzinfo=CST)
    win = resolve_recap_window(window_key, reference_now=anchor)

    assert win.label == window_key
    assert win.granularity is RecapGranularity.DAILY
    assert win.since == datetime(2026, 7, 17, 0, 0, 0, tzinfo=CST)
    assert win.until == datetime(2026, 7, 17, 23, 59, 59, 999999, tzinfo=CST)
    assert win.previous_since == datetime(2026, 7, 16, 0, 0, 0, tzinfo=CST)
    assert win.previous_until == datetime(2026, 7, 16, 23, 59, 59, 999999, tzinfo=CST)


def test_resolve_yesterday_window() -> None:
    anchor = datetime(2026, 3, 1, 9, 0, 0, tzinfo=CST)
    win = resolve_recap_window("yesterday", reference_now=anchor)

    assert win.label == "yesterday"
    assert win.granularity is RecapGranularity.DAILY
    assert win.since == datetime(2026, 2, 28, 0, 0, 0, tzinfo=CST)
    assert win.until == datetime(2026, 2, 28, 23, 59, 59, 999999, tzinfo=CST)
    assert win.previous_since == datetime(2026, 2, 27, 0, 0, 0, tzinfo=CST)
    assert win.previous_until == datetime(2026, 2, 27, 23, 59, 59, 999999, tzinfo=CST)


def test_resolve_rolling_windows_7d_14d_30d() -> None:
    anchor = datetime(2026, 7, 17, 12, 0, 0, tzinfo=UTC)

    w7 = resolve_recap_window("7d", reference_now=anchor)
    assert w7.granularity is RecapGranularity.WEEKLY
    assert w7.since == datetime(2026, 7, 11, 0, 0, 0, tzinfo=UTC)
    assert w7.until == datetime(2026, 7, 17, 23, 59, 59, 999999, tzinfo=UTC)
    assert w7.previous_since == datetime(2026, 7, 4, 0, 0, 0, tzinfo=UTC)
    assert w7.previous_until == datetime(2026, 7, 10, 23, 59, 59, 999999, tzinfo=UTC)

    w14 = resolve_recap_window("14d", reference_now=anchor)
    assert w14.granularity is RecapGranularity.WEEKLY
    assert w14.since == datetime(2026, 7, 4, 0, 0, 0, tzinfo=UTC)

    w30 = resolve_recap_window("30d", reference_now=anchor)
    assert w30.granularity is RecapGranularity.MONTHLY
    assert w30.since == datetime(2026, 6, 18, 0, 0, 0, tzinfo=UTC)


def test_resolve_calendar_week_month_quarter_windows() -> None:
    # 2026-01-15 is a Thursday in Q1
    anchor = datetime(2026, 1, 15, 10, 0, 0, tzinfo=UTC)

    week = resolve_recap_window("week", reference_now=anchor)
    assert week.granularity is RecapGranularity.WEEKLY
    assert week.since == datetime(2026, 1, 12, 0, 0, 0, tzinfo=UTC)
    assert week.previous_since == datetime(2026, 1, 5, 0, 0, 0, tzinfo=UTC)
    assert week.previous_until == datetime(2026, 1, 11, 23, 59, 59, 999999, tzinfo=UTC)

    month = resolve_recap_window("month", reference_now=anchor)
    assert month.granularity is RecapGranularity.MONTHLY
    assert month.since == datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
    assert month.previous_since == datetime(2025, 12, 1, 0, 0, 0, tzinfo=UTC)
    assert month.previous_until == datetime(2025, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)

    quarter = resolve_recap_window("quarter", reference_now=anchor)
    assert quarter.granularity is RecapGranularity.QUARTERLY
    assert quarter.since == datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
    assert quarter.previous_since == datetime(2025, 10, 1, 0, 0, 0, tzinfo=UTC)
    assert quarter.previous_until == datetime(2025, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)


def test_resolve_custom_window_and_validation_errors() -> None:
    s = datetime(2026, 7, 1, 0, 0, 0, tzinfo=UTC)
    u = datetime(2026, 7, 10, 23, 59, 59, 999999, tzinfo=UTC)
    win = resolve_recap_window(since=s, until=u)
    assert win.label == "custom"
    assert win.granularity is RecapGranularity.CUSTOM
    assert win.previous_until == s - timedelta(microseconds=1)
    assert (win.previous_until - win.previous_since) == (u - s)

    with pytest.raises(ValueError, match="Cannot combine"):
        resolve_recap_window("7d", since=s, until=u)
    with pytest.raises(ValueError, match="Both --since and --until"):
        resolve_recap_window(since=s)
    with pytest.raises(ValueError, match="cannot be after"):
        resolve_recap_window(since=u, until=s)
    with pytest.raises(ValueError, match="Unsupported recap window"):
        resolve_recap_window("90d")


def test_build_recap_report_qualifies_portfolio_ids_and_ranks_highlights() -> None:
    window = resolve_recap_window(
        "7d",
        reference_now=datetime(2026, 7, 17, 10, 0, 0, tzinfo=UTC),
    )
    items = (
        RecapItemEntry(
            repo_key="web-ui",
            group="frontend",
            item_id="ITEM-001",
            title="Refine table sorting",
            evidence_ids=("EV-010",),
            commits=2,
            pending=False,
            difficulty="ROUTINE",
            size="S",
        ),
        RecapItemEntry(
            repo_key="pay-core",
            group="payments",
            item_id="ITEM-002",
            title="Harden ledger reconciliation lock",
            evidence_ids=("EV-001", "EV-002"),
            commits=4,
            pending=False,
            difficulty="HIGH_RISK",
            size="L",
        ),
        RecapItemEntry(
            repo_key="pay-core",
            group="payments",
            item_id="ITEM-003",
            title="Draft settlement retry queue",
            evidence_ids=("EV-003",),
            commits=3,
            pending=True,
        ),
    )

    report = build_recap_report(
        report_type="PORTFOLIO_RECAP",
        window=window,
        scope=RecapScope(
            mode="PORTFOLIO",
            name="commerce-suite",
            repositories=3,
            matched_repositories=2,
        ),
        person_name="Bob",
        totals=RecapTotals(
            commits=9,
            delivered_commits=6,
            authored_only_commits=3,
            completed_items=2,
            pending_items=1,
            rework_items=0,
            integration_items=1,
        ),
        previous_totals=RecapPreviousTotals(
            commits=5,
            delivered_commits=4,
            authored_only_commits=1,
            completed_items=1,
            pending_items=2,
        ),
        items=items,
    )

    assert report.delta.commits == 4
    assert report.delta.delivered_commits == 2
    assert report.delta.completed_items == 1
    assert report.delta.pending_items == -1

    assert [h.item_id for h in report.delivered_highlights] == [
        "pay-core:ITEM-002",
        "web-ui:ITEM-001",
    ]
    assert report.delivered_highlights[0].evidence_ids == ("pay-core:EV-001", "pay-core:EV-002")
    assert report.pending_follow_ups[0].item_id == "pay-core:ITEM-003"
    assert report.pending_follow_ups[0].evidence_ids == ("pay-core:EV-003",)
    assert [tpl.id for tpl in report.outcome_templates] == [
        "OUT-20260717-001",
        "OUT-20260717-002",
    ]
    assert report.outcome_templates[0].suggested_item_id == "pay-core:ITEM-002"


def test_recap_model_invariants() -> None:
    now = datetime(2026, 7, 17, 10, 0, 0, tzinfo=UTC)
    earlier = now - timedelta(days=1)

    with pytest.raises(ValueError, match="since cannot be after"):
        RecapWindow("bad", RecapGranularity.DAILY, now, earlier, earlier, earlier)
    with pytest.raises(ValueError, match="previous window"):
        RecapWindow("bad", RecapGranularity.DAILY, earlier, now, now, earlier)
    with pytest.raises(ValueError, match="Unsupported recap scope"):
        RecapScope(mode="INVALID", name="x", repositories=1, matched_repositories=0)
    with pytest.raises(ValueError, match="repositories"):
        RecapScope(mode="REPOSITORY", name="x", repositories=0, matched_repositories=0)
    with pytest.raises(ValueError, match="matched_repositories"):
        RecapScope(mode="REPOSITORY", name="x", repositories=1, matched_repositories=-1)
    with pytest.raises(ValueError, match="evidence ID"):
        RecapItemEntry("r", "g", "I-1", "title", (), 1, False)
    with pytest.raises(ValueError, match="positive"):
        RecapItemEntry("r", "g", "I-1", "title", ("EV-1",), 0, False)
    with pytest.raises(ValueError, match="observation-only"):
        RecapStructuralObservation(affects_difficulty_ranking_or_resume=True)
    with pytest.raises(ValueError, match="Unsupported recap report_type"):
        RecapReport(
            report_type="INVALID",
            window=resolve_recap_window("today", reference_now=now),
            scope=RecapScope("REPOSITORY", "repo", 1, 0),
            person_name="Alice",
            totals=RecapTotals(),
            previous_totals=RecapPreviousTotals(),
            delta=build_recap_report(
                report_type="RECAP",
                window=resolve_recap_window("today", reference_now=now),
                scope=RecapScope("REPOSITORY", "repo", 1, 0),
                person_name="Alice",
                totals=RecapTotals(),
                previous_totals=RecapPreviousTotals(),
                items=(),
            ).delta,
            delivered_highlights=(),
            pending_follow_ups=(),
            structural_observation=RecapStructuralObservation(),
            outcome_templates=(),
            warnings=(),
            limitations=("lim",),
        )
