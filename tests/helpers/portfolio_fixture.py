from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from tests.helpers.git_repo_builder import GitRepoBuilder


@dataclass(frozen=True, slots=True)
class GoldenPortfolioFixture:
    root: Path
    portfolio_dir: Path
    repos: dict[str, Path]
    outcomes_path: Path


def build_golden_portfolio(root: Path) -> GoldenPortfolioFixture:
    """构建确定性多仓库 Golden Portfolio 夹具(3 个成员仓、2 个分组、双邮箱与待交付分支)."""
    repos_dir = root / "repos"
    portfolio_dir = root / "portfolio"
    portfolio_dir.mkdir(parents=True, exist_ok=True)

    # 1. core-platform / platform-api: 含公司邮箱、个人邮箱、release tag 与未合并分支
    api_path = repos_dir / "platform-api"
    api = GitRepoBuilder.create(api_path)
    api.commit_text(
        "src/api/router.py",
        "def route() -> str:\n    return 'ok'\n",
        "feat(api): add core router endpoint",
        name="Alice",
        email="alice@example.com",
        authored_at=datetime(2026, 2, 1, 9, 0, tzinfo=UTC),
    )
    api.commit_text(
        "tests/test_router.py",
        "def test_route() -> None:\n    assert True\n",
        "test(api): cover core router endpoint",
        name="Alice",
        email="alice-personal@example.org",
        authored_at=datetime(2026, 2, 2, 10, 0, tzinfo=UTC),
    )
    api.run("tag", "-a", "v1.0.0", "-m", "Release 1.0.0")
    api.checkout("feat/draft-cache", create=True)
    api.commit_text(
        "src/api/cache.py",
        "CACHE_TTL = 60\n",
        "feat(cache): prototype response cache",
        name="Alice",
        email="alice@example.com",
        authored_at=datetime(2026, 2, 5, 11, 0, tzinfo=UTC),
    )
    api.checkout("main")

    # 2. commerce / billing-service: 含合并提交与协作者提交
    billing_path = repos_dir / "billing-service"
    billing = GitRepoBuilder.create(billing_path)
    billing.commit_text(
        "src/billing/ledger.py",
        "def charge(amount: int) -> int:\n    return amount\n",
        "feat(billing): initialize ledger service",
        name="Bob",
        email="bob@example.com",
        authored_at=datetime(2026, 3, 1, 8, 0, tzinfo=UTC),
    )
    billing.checkout("feat/refunds", create=True)
    billing.commit_text(
        "src/billing/refund.py",
        "def refund(amount: int) -> int:\n    return -amount\n",
        "feat(billing): support idempotent refund workflow",
        name="Alice",
        email="alice@example.com",
        authored_at=datetime(2026, 3, 3, 14, 0, tzinfo=UTC),
    )
    billing.checkout("main")
    billing.run("merge", "--no-ff", "feat/refunds", "-m", "Merge branch 'feat/refunds'")

    # 3. core-platform / ops-tool: Alice 零命中仓库(仅 Bob 提交)
    ops_path = repos_dir / "ops-tool"
    ops = GitRepoBuilder.create(ops_path)
    ops.commit_text(
        "scripts/health.py",
        "print('healthy')\n",
        "chore(ops): add health check script",
        name="Bob",
        email="bob@example.com",
        authored_at=datetime(2026, 4, 1, 10, 0, tzinfo=UTC),
    )

    outcomes_path = portfolio_dir / "verified-outcomes.yml"
    outcomes_path.write_text(
        "outcomes:\n"
        "  - id: OUT-001\n"
        "    text: Reduced API P95 latency from 320ms to 140ms\n"
        "    source: load-test-2026-03.md\n"
        "    verifiedBy: tech-lead\n"
        "    verifiedAt: 2026-03-20\n",
        encoding="utf-8",
    )

    return GoldenPortfolioFixture(
        root=root,
        portfolio_dir=portfolio_dir,
        repos={
            "platform-api": api_path,
            "billing-service": billing_path,
            "ops-tool": ops_path,
        },
        outcomes_path=outcomes_path,
    )
