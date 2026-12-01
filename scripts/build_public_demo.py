from __future__ import annotations

import argparse
import os
import re
import subprocess
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.reporting.portfolio_markdown import (
    render_portfolio_resume_markdown,
    render_portfolio_summary_markdown,
)
from git_contribution_analyzer.adapters.reporting.recap_markdown import render_recap_markdown
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.use_cases.assess_portfolio import assess_portfolio
from git_contribution_analyzer.application.use_cases.generate_portfolio_recap import (
    generate_portfolio_recap,
)
from git_contribution_analyzer.application.use_cases.generate_portfolio_resume import (
    generate_portfolio_resume,
)
from git_contribution_analyzer.application.use_cases.sync_portfolio import sync_portfolio
from git_contribution_analyzer.application.use_cases.verify_portfolio import verify_portfolio
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)

_PRIVACY_PATTERNS = (
    re.compile(r"https?://", re.IGNORECASE),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"(?:[A-Za-z]:[\\/]|/Users/|/home/)"),
)


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> None:
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    subprocess.run(
        ["git", *args],
        cwd=repo,
        env=run_env,
        check=True,
        capture_output=True,
        text=True,
    )


def _commit(
    repo: Path,
    rel_path: str,
    content: str,
    message: str,
    *,
    name: str,
    email: str,
    authored_at: datetime,
) -> None:
    target = repo / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    _git(repo, "add", rel_path)
    ts = authored_at.isoformat()
    _git(
        repo,
        "commit",
        "-m",
        message,
        env={
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
            "GIT_AUTHOR_DATE": ts,
            "GIT_COMMITTER_DATE": ts,
        },
    )


def _init_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.name", "Demo Builder")
    _git(path, "config", "user.email", "demo-builder@example.invalid")


def _build_synthetic_portfolio(root: Path, anchor: datetime) -> Path:
    repos_dir = root / "repos"
    portfolio_dir = root / "portfolio"
    portfolio_dir.mkdir(parents=True, exist_ok=True)

    # 1. commerce / checkout-api
    checkout = repos_dir / "checkout-api"
    _init_repo(checkout)
    _commit(
        checkout,
        "src/checkout/idempotency.py",
        "def guard_key(order_id: str) -> str:\n    return f'idem:{order_id}'\n",
        "feat(checkout): add idempotency lock for payment retries",
        name="Alex Chen",
        email="alex@example.com",
        authored_at=anchor - timedelta(days=10),
    )
    _commit(
        checkout,
        "tests/test_idempotency.py",
        "def test_guard_key() -> None:\n    assert True\n",
        "test(checkout): add concurrency guard unit tests",
        name="Alex Chen",
        email="alex-oss@example.org",
        authored_at=anchor - timedelta(days=5),
    )
    _git(checkout, "tag", "-a", "v2.1.0", "-m", "Release 2.1.0")
    _commit(
        checkout,
        "src/checkout/rate_limit.py",
        "MAX_BURST = 120\n",
        "feat(checkout): enforce per-merchant burst rate limiter",
        name="Alex Chen",
        email="alex@example.com",
        authored_at=anchor - timedelta(hours=3),
    )
    _git(checkout, "checkout", "-b", "feat/circuit-breaker")
    _commit(
        checkout,
        "src/checkout/breaker.py",
        "BREAKER_THRESHOLD = 5\n",
        "feat(checkout): prototype upstream gateway circuit breaker",
        name="Alex Chen",
        email="alex@example.com",
        authored_at=anchor - timedelta(hours=1),
    )
    _git(checkout, "checkout", "main")

    # 2. commerce / ledger-worker
    ledger = repos_dir / "ledger-worker"
    _init_repo(ledger)
    _commit(
        ledger,
        "src/ledger/reconcile.py",
        "def reconcile(batch_id: str) -> bool:\n    return bool(batch_id)\n",
        "feat(ledger): implement settlement batch reconciliation",
        name="Alex Chen",
        email="alex@example.com",
        authored_at=anchor - timedelta(days=1),
    )
    _commit(
        ledger,
        "migrations/004_ledger_idx.sql",
        "CREATE INDEX idx_ledger_batch ON ledger_entries(batch_id);\n",
        "perf(ledger): index batch_id for reconciliation scan",
        name="Alex Chen",
        email="alex@example.com",
        authored_at=anchor - timedelta(hours=2),
    )

    # 3. frontend / web-console
    web = repos_dir / "web-console"
    _init_repo(web)
    _commit(
        web,
        "src/components/AuditDrawer.ts",
        "export const drawerVersion = 1;\n",
        "feat(ui): add evidence citation drawer component",
        name="Alex Chen",
        email="alex-oss@example.org",
        authored_at=anchor - timedelta(days=3),
    )

    store = FilePortfolioStore(portfolio_dir)
    store.save_manifest(
        PortfolioManifest(
            name="acme-commerce-demo",
            repositories=(
                PortfolioRepoSpec("checkout-api", "commerce", "../repos/checkout-api", "main"),
                PortfolioRepoSpec("ledger-worker", "commerce", "../repos/ledger-worker", "main"),
                PortfolioRepoSpec("web-console", "frontend", "../repos/web-console", "main"),
            ),
            identities=(
                PortfolioIdentityRule(
                    canonical_name="Alex Chen",
                    canonical_email="alex@example.com",
                    aliases=(PortfolioIdentityAlias(email="alex-oss@example.org"),),
                ),
            ),
        )
    )
    return portfolio_dir


def _verify_privacy(output_dir: Path) -> None:
    violations: list[str] = []
    for path in sorted(output_dir.glob("*")):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for pattern in _PRIVACY_PATTERNS:
            match = pattern.search(text)
            if match is not None:
                violations.append(f"{path.name}: matched forbidden pattern {match.group(0)!r}")
    if violations:
        raise RuntimeError("Privacy verification failed:\n" + "\n".join(violations))


def _render_index_html() -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>GCA 0.7.0 Interactive Demo Gallery</title>\n"
        "<style>"
        "body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;"
        "max-width:780px;margin:48px auto;padding:0 20px;color:#0f172a;background:#f8fafc;}"
        ".card{display:block;padding:16px 20px;margin:12px 0;background:#fff;"
        "border:1px solid #e2e8f0;border-radius:10px;text-decoration:none;color:inherit;}"
        ".card:hover{border-color:#2563eb;}"
        ".muted{color:#475569;font-size:0.9rem;margin-top:4px;}"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        "<h1>Git Contribution Analyzer (GCA) - Public Demo Gallery</h1>\n"
        "<p class=\"muted\">All reports below are deterministic, offline single-file HTML "
        "exports generated from a synthetic multi-repository portfolio (zero emails, zero "
        "external CDNs, clickable EV citations).</p>\n"
        '<a class="card" href="portfolio-summary.html"><strong>Portfolio Summary</strong>'
        '<div class="muted">Cross-repository totals, SVG charts, and repo table</div></a>\n'
        '<a class="card" href="portfolio-resume.html"><strong>Portfolio Resume Draft</strong>'
        '<div class="muted">Evidence-backed project bullets with &lt;repoKey&gt;:EV-xxx</div></a>\n'
        '<a class="card" href="daily-recap.html"><strong>Daily Recap (Today)</strong>'
        '<div class="muted">Standup / daily report with yesterday delta</div></a>\n'
        '<a class="card" href="weekly-recap.html"><strong>Weekly Recap (7d)</strong>'
        '<div class="muted">7-day delivered highlights &amp; pending follow-ups</div></a>\n'
        "</body>\n"
        "</html>\n"
    )


def build_public_demo(output_dir: Path, *, language: str = "en-US") -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    anchor = datetime(2026, 7, 17, 16, 0, tzinfo=UTC)

    with tempfile.TemporaryDirectory(prefix="gca-public-demo-") as tmp:
        portfolio_dir = _build_synthetic_portfolio(Path(tmp), anchor)
        sync_portfolio(portfolio_dir)

        summary_res = assess_portfolio(portfolio_dir, person_selector="Alex Chen")
        resume_res = generate_portfolio_resume(
            portfolio_dir,
            person_selector="Alex Chen",
            target_role="Staff Backend Engineer",
            language=language,
            style="star",
        )
        daily_res = generate_portfolio_recap(
            portfolio_dir,
            person_selector="Alex Chen",
            window="today",
            reference_now=anchor,
        )
        weekly_res = generate_portfolio_recap(
            portfolio_dir,
            person_selector="Alex Chen",
            window="7d",
            reference_now=anchor,
        )

        verification = verify_portfolio(portfolio_dir, run_id=resume_res["runId"])
        if not verification["ok"]:
            raise RuntimeError(f"Demo portfolio verification failed: {verification['issues']}")

        files: dict[str, str] = {
            "index.html": _render_index_html(),
            "portfolio-summary.html": render_html_report(
                summary_res["report"], language=language
            ),
            "portfolio-summary.md": render_portfolio_summary_markdown(summary_res["report"]),
            "portfolio-resume.html": render_html_report(resume_res["report"], language=language),
            "portfolio-resume.md": render_portfolio_resume_markdown(resume_res["report"]),
            "daily-recap.html": render_html_report(daily_res["report"], language=language),
            "daily-recap.md": render_recap_markdown(daily_res["report"], language=language),
            "weekly-recap.html": render_html_report(weekly_res["report"], language=language),
            "weekly-recap.md": render_recap_markdown(weekly_res["report"], language=language),
        }

        written: list[Path] = []
        for name, content in files.items():
            target = output_dir / name
            target.write_text(content, encoding="utf-8", newline="\n")
            written.append(target)

    _verify_privacy(output_dir)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build a sanitized offline HTML & Markdown demo bundle for GCA."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("dist/public-demo"),
        help="Target directory for generated public demo files.",
    )
    parser.add_argument(
        "--language",
        default="en-US",
        choices=("en-US", "zh-CN"),
        help="Display language for demo reports.",
    )
    args = parser.parse_args()
    written = build_public_demo(args.output, language=args.language)
    print(f"Generated {len(written)} privacy-verified demo files in {args.output}")


if __name__ == "__main__":
    main()
