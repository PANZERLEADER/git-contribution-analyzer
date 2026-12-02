from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import jsonschema
import pytest

from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.reporting.spotlight_markdown import (
    render_spotlight_markdown,
)
from git_contribution_analyzer.adapters.reporting.spotlight_svg import render_spotlight_svg
from git_contribution_analyzer.adapters.reporting.wrapped_markdown import render_wrapped_markdown
from git_contribution_analyzer.adapters.reporting.wrapped_svg import (
    normalize_svg_theme,
    render_wrapped_svg,
)
from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.brag import BragDeliveredItem
from git_contribution_analyzer.domain.models.resume import VerifiedOutcome
from git_contribution_analyzer.domain.models.spotlight import SpotlightHighlight, SpotlightRange
from git_contribution_analyzer.domain.models.wrapped import WrappedScope
from git_contribution_analyzer.domain.services.spotlight_rules import build_spotlight_report
from git_contribution_analyzer.domain.services.wrapped_rules import (
    build_wrapped_report,
    normalize_privacy_mode,
    resolve_wrapped_period,
)

ROOT = Path(__file__).parents[2]
WRAPPED_SCHEMA = json.loads((ROOT / "schemas/wrapped/v1.json").read_text(encoding="utf-8"))
SPOTLIGHT_SCHEMA = json.loads((ROOT / "schemas/spotlight/v1.json").read_text(encoding="utf-8"))


def _sample_items() -> tuple[BragDeliveredItem, ...]:
    return (
        BragDeliveredItem(
            repo_key="checkout-api",
            group="commerce",
            item_id="CI-001",
            title="Implement idempotent <payment> lock & retry guard",
            commits=4,
            evidence_ids=("EV-001", "EV-002"),
            difficulty="HIGH_RISK",
            size="LARGE",
        ),
        BragDeliveredItem(
            repo_key="ledger-worker",
            group="commerce",
            item_id="CI-002",
            title="Optimize settlement batch reconciliation",
            commits=2,
            evidence_ids=("EV-003",),
            difficulty="COMPLEX",
            size="MEDIUM",
        ),
    )


def _sample_outcomes() -> tuple[VerifiedOutcome, ...]:
    return (
        VerifiedOutcome(
            id="OUT-001",
            text="Cut duplicate payment retry incidents to 0 across peak load",
            source="loadtest-2026.md",
            verified_by="staff-reviewer",
            verified_at=date(2026, 6, 15),
            evidence_ids=("checkout-api:EV-001",),
            tags=("reliability",),
        ),
    )


def test_wrapped_rules_public_and_strict_redaction_and_schema() -> None:
    period = resolve_wrapped_period(
        year=2026,
        reference_now=datetime(2026, 12, 2, tzinfo=UTC),
    )
    scope = WrappedScope(
        mode="PORTFOLIO",
        name="acme-secret-corp",
        repositories=3,
        matched_repositories=2,
    )

    public_report = build_wrapped_report(
        report_type="PORTFOLIO_WRAPPED",
        privacy_mode="public",
        period=period,
        scope=scope,
        person_name="Alex Chen",
        display_name_override=None,
        total_commits=10,
        landed_commits=5,
        released_commits=2,
        authored_only_commits=2,
        reverted_commits=1,
        delivered_items=_sample_items(),
        monthly_delivered_commits={"2026-03": 3, "2026-06": 4},
        monthly_completed_items={"2026-03": 1, "2026-06": 1},
        area_counts={"checkout": 5, "ledger": 2},
        outcomes=_sample_outcomes(),
        generated_at=datetime(2026, 12, 2, 10, 0, tzinfo=UTC),
    ).to_schema_dict()

    jsonschema.validate(public_report, WRAPPED_SCHEMA)
    assert public_report["summary"]["deliveredCommits"] == 7
    assert public_report["summary"]["authoredOnlyExcluded"] == 2
    assert public_report["summary"]["revertedExcluded"] == 1
    assert public_report["summary"]["deliveryRate"] == 0.7
    assert public_report["summary"]["highDifficultyItems"] == 2
    assert public_report["summary"]["activeMonths"] == 2
    assert len(public_report["topMilestones"]) == 2
    assert public_report["topMilestones"][0]["evidenceIds"] == [
        "checkout-api:EV-001",
        "checkout-api:EV-002",
    ]
    assert len(public_report["verifiedOutcomes"]) == 1

    # Strict 模式必须完全匿名化仓库名、隐藏里程碑标题/EV 与成果正文
    strict_report = build_wrapped_report(
        report_type="PORTFOLIO_WRAPPED",
        privacy_mode="strict",
        period=period,
        scope=scope,
        person_name="Alex Chen",
        display_name_override="Staff Dev",
        total_commits=10,
        landed_commits=5,
        released_commits=2,
        authored_only_commits=2,
        reverted_commits=1,
        delivered_items=_sample_items(),
        monthly_delivered_commits={"2026-03": 3, "2026-06": 4},
        monthly_completed_items={"2026-03": 1, "2026-06": 1},
        area_counts={"checkout": 5, "ledger": 2},
        outcomes=_sample_outcomes(),
        generated_at=datetime(2026, 12, 2, 10, 0, tzinfo=UTC),
    ).to_schema_dict()

    jsonschema.validate(strict_report, WRAPPED_SCHEMA)
    serialized_strict = json.dumps(strict_report)
    assert "acme-secret-corp" not in serialized_strict
    assert "checkout-api" not in serialized_strict
    assert "idempotent" not in serialized_strict
    assert "duplicate payment" not in serialized_strict
    assert "EV-001" not in serialized_strict
    assert strict_report["scope"]["name"] == "Private Portfolio"
    assert strict_report["person"]["displayName"] == "Staff Dev"
    assert strict_report["topMilestones"] == []
    assert strict_report["verifiedOutcomes"] == []
    assert strict_report["summary"]["verifiedOutcomes"] == 1
    assert [a["label"] for a in strict_report["areaBreakdown"]] == ["Domain #1", "Domain #2"]


def test_wrapped_renderers_svg_markdown_html_and_validation() -> None:
    with pytest.raises(ConfigurationError):
        normalize_privacy_mode("secret-invalid")
    with pytest.raises(ConfigurationError):
        normalize_svg_theme("neon")

    period = resolve_wrapped_period(quarter="2026-Q2")
    report = build_wrapped_report(
        report_type="WRAPPED",
        privacy_mode="public",
        period=period,
        scope=WrappedScope(
            mode="REPOSITORY",
            name="demo-repo",
            repositories=1,
            matched_repositories=1,
        ),
        person_name="Alex <script>",
        display_name_override=None,
        total_commits=4,
        landed_commits=4,
        released_commits=0,
        authored_only_commits=0,
        reverted_commits=0,
        delivered_items=_sample_items()[:1],
        monthly_delivered_commits={"2026-05": 4},
        monthly_completed_items={"2026-05": 1},
        area_counts={"checkout": 4},
        outcomes=_sample_outcomes(),
        generated_at=datetime(2026, 6, 30, tzinfo=UTC),
    ).to_schema_dict()

    for lang in ("zh-CN", "en-US"):
        for theme in ("dark", "light"):
            svg = render_wrapped_svg(report, language=lang, theme=theme)
            assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
            assert 'viewBox="0 0 1200 630"' in svg
            assert "<script>" not in svg
            assert "&lt;script&gt;" in svg
            assert "https://" not in svg

        md = render_wrapped_markdown(report, language=lang)
        assert "2026-Q2" in md
        assert "Verified by **GCA**" in md

        html_doc = render_html_report(report, language=lang)
        assert "<!DOCTYPE html>" in html_doc
        assert "share-card-frame" in html_doc
        assert "<script>alert" not in html_doc

    # Strict + 空数据渲染分支
    empty_strict = build_wrapped_report(
        report_type="WRAPPED",
        privacy_mode="strict",
        period=period,
        scope=WrappedScope(
            mode="REPOSITORY",
            name="hidden",
            repositories=1,
            matched_repositories=0,
        ),
        person_name="Alex",
        display_name_override=None,
        total_commits=0,
        landed_commits=0,
        released_commits=0,
        authored_only_commits=0,
        reverted_commits=0,
        delivered_items=(),
        monthly_delivered_commits={},
        monthly_completed_items={},
        area_counts={},
        outcomes=(),
    ).to_schema_dict()
    assert "Private Repository" in render_wrapped_svg(empty_strict, language="en-US", theme="light")
    assert "Strict Anonymization Active" in render_html_report(empty_strict, language="en-US")


def test_spotlight_rules_alphabetical_unranked_and_renderers() -> None:
    report = build_spotlight_report(
        repository_name="oss-engine",
        release_range=SpotlightRange(
            label="v1.0.0..v1.1.0",
            since_tag="v1.0.0",
            until_tag="v1.1.0",
            since="2026-01-01T00:00:00+00:00",
            until="2026-06-01T00:00:00+00:00",
            commits_in_range=9,
        ),
        delivered_commits=8,
        released_commits=8,
        reverted_commits=1,
        highlights=(
            SpotlightHighlight(
                item_id="CI-001",
                title="Add zero-copy streaming parser",
                area="parser",
                commits=5,
                evidence_ids=("EV-001",),
                difficulty="HIGH_RISK",
                size="LARGE",
            ),
            SpotlightHighlight(
                item_id="CI-002",
                title="Fix CLI flag help text",
                area="cli",
                commits=1,
                evidence_ids=("EV-002",),
                difficulty="ROUTINE",
                size="SMALL",
            ),
        ),
        contributor_areas={
            "Zoe Lin": ("parser", "tests"),
            "Alice Wang": ("cli",),
            "Bob Xu": ("parser",),
        },
        generated_at=datetime(2026, 6, 2, tzinfo=UTC),
    ).to_schema_dict()

    jsonschema.validate(report, SPOTLIGHT_SCHEMA)
    # 贡献者严格按字母序排列且不含任何排名或提交计数字段
    assert [c["name"] for c in report["contributors"]] == ["Alice Wang", "Bob Xu", "Zoe Lin"]
    assert all(set(c.keys()) == {"name", "areas"} for c in report["contributors"])
    assert report["highlights"][0]["difficulty"] == "HIGH_RISK"

    for lang in ("zh-CN", "en-US"):
        for theme in ("dark", "light"):
            svg = render_spotlight_svg(report, language=lang, theme=theme)
            assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
            assert "v1.0.0..v1.1.0" in svg
            assert "Alice Wang" in svg
            assert "https://" not in svg

        md = render_spotlight_markdown(report, language=lang)
        assert "v1.0.0..v1.1.0" in md
        assert "Alice Wang" in md
        assert "Generated with **GCA**" in md

        html_doc = render_html_report(report, language=lang)
        assert "<!DOCTYPE html>" in html_doc
        assert "ack-grid" in html_doc
        assert "EV-001" in html_doc
