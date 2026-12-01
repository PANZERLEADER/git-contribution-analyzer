from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.ports.cancellation import (
    CancellationSource,
    OperationCancelled,
)
from git_contribution_analyzer.application.use_cases.assess_portfolio import assess_portfolio
from git_contribution_analyzer.application.use_cases.generate_portfolio_resume import (
    generate_portfolio_resume,
)
from git_contribution_analyzer.application.use_cases.get_portfolio_status import (
    get_portfolio_status,
)
from git_contribution_analyzer.application.use_cases.init_portfolio import init_portfolio
from git_contribution_analyzer.application.use_cases.sync_portfolio import sync_portfolio
from git_contribution_analyzer.application.use_cases.verify_portfolio import verify_portfolio
from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)
from tests.helpers.portfolio_fixture import build_golden_portfolio

ROOT = Path(__file__).parents[2]


def _setup_manifest_with_groups(tmp_path: Path) -> Path:
    fixture = build_golden_portfolio(tmp_path)
    store = FilePortfolioStore(fixture.portfolio_dir)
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
                target_branch="main",
            ),
            PortfolioRepoSpec(
                repo_key="ops-tool",
                group="core-platform",
                path="../repos/ops-tool",
                target_branch="main",
            ),
        ),
        identities=(
            PortfolioIdentityRule(
                canonical_name="Alice",
                canonical_email="alice@example.com",
                aliases=(PortfolioIdentityAlias(email="alice-personal@example.org"),),
            ),
        ),
    )
    store.initialize(manifest)
    return fixture.portfolio_dir


def test_init_portfolio_discovers_repos_and_status_reports_lifecycle(tmp_path: Path) -> None:
    fixture = build_golden_portfolio(tmp_path)
    init_result = init_portfolio(
        fixture.portfolio_dir,
        name="discovered-portfolio",
        scan_roots=(tmp_path / "repos",),
        group_name="engineering",
    )

    assert init_result["discoveredRepositories"] == 3
    status_before = get_portfolio_status(fixture.portfolio_dir)
    assert status_before["totalRepositories"] == 3
    assert status_before["initializedRepositories"] == 0

    sync_result = sync_portfolio(fixture.portfolio_dir)
    assert sync_result["status"] == "COMPLETED"
    assert sync_result["syncedRepositories"] == 3

    status_after = get_portfolio_status(fixture.portfolio_dir)
    assert status_after["initializedRepositories"] == 3
    assert status_after["missingRepositories"] == 0


def test_full_portfolio_sync_assess_resume_and_verify_lifecycle(tmp_path: Path) -> None:
    portfolio_dir = _setup_manifest_with_groups(tmp_path)

    first_sync = sync_portfolio(portfolio_dir)
    assert first_sync["status"] == "COMPLETED"
    assert first_sync["syncedRepositories"] == 3

    # 幂等复同步不应重复报错
    second_sync = sync_portfolio(portfolio_dir)
    assert second_sync["status"] == "COMPLETED"
    assert all(item["action"] == "synced" for item in second_sync["synced"])

    assess_result = assess_portfolio(portfolio_dir, person_selector="alice@example.com")
    assert assess_result["status"] == "COMPLETED"
    summary_payload = assess_result["report"]

    summary_schema = json.loads(
        (ROOT / "schemas/portfolio-summary/v1.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(instance=summary_payload, schema=summary_schema)

    # ops-tool 仅有 Bob 提交, Alice 命中 2 个仓库且双邮箱归并统计准确
    assert summary_payload["scope"]["discoveredRepositories"] == 3
    assert summary_payload["scope"]["matchedRepositories"] == 2
    assert summary_payload["totals"]["commits"] == 4
    assert summary_payload["totals"]["deliveredCommits"] == 3
    assert summary_payload["totals"]["authoredOnlyCommits"] == 1
    assert summary_payload["identity"]["commitsByEmail"] == {
        "alice-personal@example.org": 1,
        "alice@example.com": 3,
    }
    assert summary_payload["structuralObservation"]["affectsDifficultyRankingOrResume"] is False

    resume_result = generate_portfolio_resume(
        portfolio_dir,
        person_selector="Alice",
        target_role="Backend Engineer",
        language="zh-CN",
        style="star",
    )
    assert resume_result["status"] == "COMPLETED"
    resume_payload = resume_result["report"]

    resume_schema = json.loads(
        (ROOT / "schemas/portfolio-resume/v1.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(instance=resume_payload, schema=resume_schema)
    assert resume_payload["person"] == {"name": "Alice"}
    assert len(resume_payload["projectGroups"]) == 2
    assert any(group["bullets"] for group in resume_payload["projectGroups"])

    # 验证持久化 summary run 与 resume run
    summary_check = verify_portfolio(portfolio_dir, run_id=assess_result["runId"])
    assert summary_check["ok"] is True

    resume_check = verify_portfolio(portfolio_dir, run_id=resume_result["runId"])
    assert resume_check["ok"] is True
    assert resume_check["checkedEvidenceReferences"] >= 2

    # 验证外部人工审阅版 Markdown 的正反例校验
    good_md = portfolio_dir / "reviewed-good.md"
    first_ev = resume_payload["projectGroups"][0]["bullets"][0]["evidenceIds"][0]
    good_md.write_text(f"- 核心功能交付 [Evidence: {first_ev}]\n", encoding="utf-8")
    good_md_check = verify_portfolio(
        portfolio_dir,
        run_id=assess_result["runId"],
        resume_markdown_path=good_md,
    )
    assert good_md_check["ok"] is True

    bad_md = portfolio_dir / "reviewed-bad.md"
    bad_md.write_text("- 裸写编号 [Evidence: EV-001]\n", encoding="utf-8")
    bad_md_check = verify_portfolio(
        portfolio_dir,
        run_id=assess_result["runId"],
        resume_markdown_path=bad_md,
    )
    assert bad_md_check["ok"] is False
    assert any(issue["code"] == "BARE_EVIDENCE_ID" for issue in bad_md_check["issues"])


def test_sync_portfolio_isolates_missing_repo_and_respects_cancellation(tmp_path: Path) -> None:
    portfolio_dir = _setup_manifest_with_groups(tmp_path)
    store = FilePortfolioStore(portfolio_dir)
    manifest = store.load_manifest()
    store.save_manifest(
        PortfolioManifest(
            name=manifest.name,
            repositories=(
                *manifest.repositories,
                PortfolioRepoSpec(
                    repo_key="missing-svc",
                    group="commerce",
                    path="../repos/does-not-exist",
                ),
            ),
            identities=manifest.identities,
        )
    )

    partial = sync_portfolio(portfolio_dir, continue_on_error=True)
    assert partial["status"] == "PARTIAL"
    assert partial["syncedRepositories"] == 3
    assert partial["failedRepositories"] == 1
    assert partial["failed"][0]["repoKey"] == "missing-svc"

    source = CancellationSource()
    source.cancel()
    with pytest.raises(OperationCancelled):
        sync_portfolio(portfolio_dir, cancellation=source.token)

    with pytest.raises(ConfigurationError, match="concurrency"):
        sync_portfolio(portfolio_dir, concurrency=0)


def test_sync_portfolio_concurrent_mode_preserves_order_and_emits_progress(
    tmp_path: Path,
) -> None:
    portfolio_dir = _setup_manifest_with_groups(tmp_path)
    events: list[tuple[str, int, int, str]] = []

    result = sync_portfolio(
        portfolio_dir,
        concurrency=2,
        on_repo_progress=lambda key, current, total, detail: events.append(
            (key, current, total, detail)
        ),
    )

    assert result["status"] == "COMPLETED"
    assert result["syncedRepositories"] == 3
    assert [item["repoKey"] for item in result["synced"]] == [
        "platform-api",
        "ops-tool",
        "billing-service",
    ]
    assert len(events) == 3
    assert sorted(current for _, current, _, _ in events) == [1, 2, 3]
    assert all(total == 3 for _, _, total, _ in events)
