from __future__ import annotations

from pathlib import Path

import pytest

from git_contribution_analyzer.adapters.workspace.portfolio_workspace import (
    FilePortfolioStore,
    discover_git_repositories,
)
from git_contribution_analyzer.domain.errors import ConfigurationError, ReportError
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)
from tests.helpers.portfolio_fixture import build_golden_portfolio


def test_file_portfolio_store_round_trip_and_run_persistence(tmp_path: Path) -> None:
    fixture = build_golden_portfolio(tmp_path)
    store = FilePortfolioStore(fixture.portfolio_dir)
    assert store.exists() is False

    manifest = PortfolioManifest(
        name="backend-portfolio",
        repositories=(
            PortfolioRepoSpec(
                repo_key="platform-api",
                group="core-platform",
                path="../repos/platform-api",
                target_branch="main",
            ),
            PortfolioRepoSpec(
                repo_key="billing-service",
                group="commerce",
                path="../repos/billing-service",
            ),
        ),
        identities=(
            PortfolioIdentityRule(
                canonical_name="alice",
                canonical_email="alice@example.com",
                aliases=(PortfolioIdentityAlias(email="alice-personal@example.org"),),
            ),
        ),
    )

    store.initialize(manifest)
    assert store.exists() is True

    reloaded = store.load_manifest()
    assert reloaded == manifest
    assert store.resolve_repo_path(reloaded.repositories[0]) == fixture.repos["platform-api"]

    run_path = store.save_run(
        "run-001",
        "PORTFOLIO_SUMMARY",
        {"reportType": "PORTFOLIO_SUMMARY", "portfolioSnapshotId": "a" * 64},
    )
    assert run_path.is_file()
    assert store.load_run("latest")["portfolioSnapshotId"] == "a" * 64
    assert len(store.list_runs()) == 1

    report_path = store.save_report("summary.md", "# Summary\n")
    assert report_path.is_file()
    assert report_path.read_text(encoding="utf-8") == "# Summary\n"


def test_file_portfolio_store_rejects_invalid_manifest_and_missing_run(tmp_path: Path) -> None:
    store = FilePortfolioStore(tmp_path / "empty-portfolio")
    with pytest.raises(ConfigurationError, match="not found"):
        store.load_manifest()

    with pytest.raises(ReportError, match="No persisted portfolio runs"):
        store.load_run("latest")

    store.layout.create_directories()
    store.layout.manifest.write_text(
        "schemaVersion: '1.0'\n"
        "name: dup\n"
        "groups:\n"
        "  - name: g1\n"
        "    repositories:\n"
        "      - key: same\n"
        "        path: ../a\n"
        "      - key: same\n"
        "        path: ../b\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError, match="Duplicate repo_key"):
        store.load_manifest()


def test_discover_git_repositories_finds_all_fixture_repos_and_respects_excludes(
    tmp_path: Path,
) -> None:
    build_golden_portfolio(tmp_path)
    repos_root = tmp_path / "repos"

    found = discover_git_repositories((repos_root,))
    assert {p.name for p in found} == {"platform-api", "billing-service", "ops-tool"}

    filtered = discover_git_repositories((repos_root,), exclude_patterns=("ops-*",))
    assert {p.name for p in filtered} == {"platform-api", "billing-service"}
