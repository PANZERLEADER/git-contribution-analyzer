from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
    PortfolioStructuralObservation,
    RepoDifficultyCounts,
    RepoPortfolioObservation,
)
from git_contribution_analyzer.domain.services.portfolio_aggregation import (
    aggregate_portfolio_summary,
    compute_portfolio_snapshot_id,
)

ROOT = Path(__file__).parents[2]


def _sample_identity() -> PortfolioIdentityRule:
    return PortfolioIdentityRule(
        canonical_name="alice",
        canonical_email="alice@example.com",
        aliases=(
            PortfolioIdentityAlias(email="alice-personal@example.org", name="Alice Dev"),
        ),
    )


def _sample_observations() -> tuple[RepoPortfolioObservation, ...]:
    return (
        RepoPortfolioObservation(
            repo_key="platform-api",
            group="core-platform",
            branch="main",
            indexed_head_commit="1111111",
            commits=5,
            landed_commits=2,
            released_commits=2,
            authored_only_commits=1,
            reverted_commits=0,
            merge_commits=1,
            file_change_records=10,
            insertions=120,
            deletions=30,
            completed_items=2,
            pending_items=1,
            rework_items=0,
            integration_items=1,
            difficulty=RepoDifficultyCounts(high_risk=1, standard=1, routine=0, complex=0),
            commits_by_email={"alice@example.com": 4, "alice-personal@example.org": 1},
            high_confidence_capabilities=("API_DESIGN", "TESTING"),
            has_hotspot_signal=True,
            has_coupling_signal=True,
            historical_baseline_builds=1,
            first_authored_at="2026-01-10T09:00:00+00:00",
            last_authored_at="2026-03-01T12:00:00+00:00",
            evidence_ids=("EV-001", "EV-002"),
        ),
        RepoPortfolioObservation(
            repo_key="billing-service",
            group="commerce",
            branch="release/v1",
            indexed_head_commit="2222222",
            commits=3,
            landed_commits=3,
            released_commits=0,
            authored_only_commits=0,
            reverted_commits=0,
            merge_commits=0,
            file_change_records=6,
            insertions=80,
            deletions=10,
            completed_items=1,
            pending_items=0,
            rework_items=0,
            integration_items=0,
            difficulty=RepoDifficultyCounts(high_risk=0, standard=1, routine=0, complex=0),
            commits_by_email={"alice@example.com": 3},
            high_confidence_capabilities=("API_DESIGN", "DATABASE"),
            has_hotspot_signal=False,
            has_coupling_signal=True,
            historical_baseline_builds=0,
            first_authored_at="2026-02-05T08:00:00+00:00",
            last_authored_at="2026-04-01T18:00:00+00:00",
            evidence_ids=("EV-001",),
        ),
        RepoPortfolioObservation(
            repo_key="ops-tool",
            group="core-platform",
            branch="main",
            indexed_head_commit="3333333",
            commits=0,
            landed_commits=0,
            released_commits=0,
            authored_only_commits=0,
            reverted_commits=0,
            merge_commits=0,
            file_change_records=0,
            insertions=0,
            deletions=0,
            completed_items=0,
            pending_items=0,
            rework_items=0,
            integration_items=0,
            difficulty=RepoDifficultyCounts(),
            commits_by_email={},
        ),
    )


def test_aggregate_portfolio_summary_validates_against_schema() -> None:
    identity = _sample_identity()
    observations = _sample_observations()

    summary = aggregate_portfolio_summary(
        portfolio_name="backend-portfolio",
        gca_version="0.6.0",
        identity=identity,
        observations=observations,
    )

    schema = json.loads(
        (ROOT / "schemas/portfolio-summary/v1.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(instance=summary.to_schema_dict(), schema=schema)

    assert summary.scope.discovered_repositories == 3
    assert summary.scope.matched_repositories == 2
    assert summary.scope.first_authored_at == "2026-01-10T09:00:00+00:00"
    assert summary.scope.last_authored_at == "2026-04-01T18:00:00+00:00"
    assert summary.totals.commits == 8
    assert summary.totals.delivered_commits == 7
    assert summary.totals.authored_only_commits == 1
    assert summary.totals.difficulty.high_risk == 1
    assert summary.totals.difficulty.standard == 2
    assert summary.identity.commits_by_email == {
        "alice-personal@example.org": 1,
        "alice@example.com": 7,
    }
    assert summary.high_confidence_capabilities[0].capability == "API_DESIGN"
    assert summary.high_confidence_capabilities[0].repositories == 2
    assert summary.structural_observation.hotspot_signal_repositories == 1
    assert summary.structural_observation.coupling_signal_repositories == 2
    assert summary.structural_observation.affects_difficulty_ranking_or_resume is False


def test_snapshot_id_is_order_independent_and_deterministic() -> None:
    identity = _sample_identity()
    observations = _sample_observations()[:2]

    first = compute_portfolio_snapshot_id(
        portfolio_name="backend-portfolio",
        identity=identity,
        observations=observations,
        mode="deterministic-no-llm",
    )
    second = compute_portfolio_snapshot_id(
        portfolio_name="backend-portfolio",
        identity=identity,
        observations=tuple(reversed(observations)),
        mode="deterministic-no-llm",
    )

    assert first == second
    assert len(first) == 64


def test_manifest_and_observation_reject_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="Duplicate repo_key"):
        PortfolioManifest(
            name="dup",
            repositories=(
                PortfolioRepoSpec(repo_key="svc", group="g1", path="../svc1"),
                PortfolioRepoSpec(repo_key="svc", group="g2", path="../svc2"),
            ),
        )

    with pytest.raises(ValueError, match="Invalid repo_key"):
        PortfolioRepoSpec(repo_key="bad/key", group="g1", path="../svc")

    with pytest.raises(ValueError, match="explicit email"):
        PortfolioIdentityAlias(email="not-an-email")

    with pytest.raises(ValueError, match="observation-only"):
        PortfolioStructuralObservation(
            hotspot_signal_repositories=1,
            coupling_signal_repositories=1,
            historical_baseline_builds=0,
            affects_difficulty_ranking_or_resume=True,
        )

    with pytest.raises(ValueError, match="delivered_commits"):
        RepoPortfolioObservation(
            repo_key="svc",
            group="g1",
            branch="main",
            indexed_head_commit=None,
            commits=1,
            landed_commits=2,
            released_commits=0,
            authored_only_commits=0,
            reverted_commits=0,
            merge_commits=0,
            file_change_records=0,
            insertions=0,
            deletions=0,
            completed_items=0,
            pending_items=0,
            rework_items=0,
            integration_items=0,
            difficulty=RepoDifficultyCounts(),
            commits_by_email={},
        )

    with pytest.raises(ValueError, match="Duplicate repo_key"):
        aggregate_portfolio_summary(
            portfolio_name="dup",
            gca_version="0.6.0",
            identity=_sample_identity(),
            observations=(_sample_observations()[0], _sample_observations()[0]),
        )
