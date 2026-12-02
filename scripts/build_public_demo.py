from __future__ import annotations

import argparse
import os
import re
import subprocess
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from git_contribution_analyzer import __version__
from git_contribution_analyzer.adapters.reporting.audit_markdown import render_audit_markdown
from git_contribution_analyzer.adapters.reporting.brag_markdown import render_brag_markdown
from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.reporting.portfolio_markdown import (
    render_portfolio_resume_markdown,
    render_portfolio_summary_markdown,
)
from git_contribution_analyzer.adapters.reporting.recap_markdown import render_recap_markdown
from git_contribution_analyzer.adapters.reporting.spotlight_markdown import (
    render_spotlight_markdown,
)
from git_contribution_analyzer.adapters.reporting.spotlight_svg import render_spotlight_svg
from git_contribution_analyzer.adapters.reporting.wrapped_markdown import render_wrapped_markdown
from git_contribution_analyzer.adapters.reporting.wrapped_svg import render_wrapped_svg
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.use_cases.assess_portfolio import assess_portfolio
from git_contribution_analyzer.application.use_cases.audit_claims import audit_claims
from git_contribution_analyzer.application.use_cases.generate_brag import generate_portfolio_brag
from git_contribution_analyzer.application.use_cases.generate_portfolio_recap import (
    generate_portfolio_recap,
)
from git_contribution_analyzer.application.use_cases.generate_portfolio_resume import (
    generate_portfolio_resume,
)
from git_contribution_analyzer.application.use_cases.generate_spotlight import generate_spotlight
from git_contribution_analyzer.application.use_cases.generate_wrapped import (
    generate_portfolio_wrapped,
)
from git_contribution_analyzer.application.use_cases.manage_outcomes import add_outcome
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
        text = path.read_text(encoding="utf-8").replace('xmlns="http://www.w3.org/2000/svg"', "")
        for pattern in _PRIVACY_PATTERNS:
            match = pattern.search(text)
            if match is not None:
                violations.append(f"{path.name}: matched forbidden pattern {match.group(0)!r}")
    if violations:
        raise RuntimeError("Privacy verification failed:\n" + "\n".join(violations))


def _render_anti_hallucination_html() -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>GCA vs. Raw LLM over git log - Anti-Hallucination Comparison</title>\n"
        "<style>"
        ":root{--bg:#f8fafc;--surface:#fff;--border:#e2e8f0;--text:#0f172a;--muted:#475569;"
        "--good:#15803d;--good-bg:#dcfce7;--bad:#b91c1c;--bad-bg:#fee2e2;--accent:#2563eb;}"
        "@media(prefers-color-scheme:dark){:root{--bg:#0b1120;--surface:#111827;--border:#334155;"
        "--text:#f1f5f9;--muted:#94a3b8;--good:#4ade80;--good-bg:#14532d;--bad:#f87171;"
        "--bad-bg:#450a0a;--accent:#60a5fa;}}"
        "body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;"
        "max-width:960px;margin:40px auto;padding:0 20px;background:var(--bg);color:var(--text);"
        "line-height:1.6;}"
        "a{color:var(--accent);text-decoration:none;}"
        "table{width:100%;border-collapse:collapse;background:var(--surface);"
        "border:1px solid var(--border);border-radius:12px;overflow:hidden;margin-top:20px;}"
        "th,td{padding:14px 16px;border-bottom:1px solid var(--border);text-align:left;"
        "vertical-align:top;}"
        "th{background:rgba(148,163,184,0.12);font-size:0.88rem;text-transform:uppercase;}"
        ".badge-bad{display:inline-block;padding:2px 8px;border-radius:999px;font-size:0.75rem;"
        "background:var(--bad-bg);color:var(--bad);font-weight:600;margin-bottom:4px;}"
        ".badge-good{display:inline-block;padding:2px 8px;border-radius:999px;font-size:0.75rem;"
        "background:var(--good-bg);color:var(--good);font-weight:600;margin-bottom:4px;}"
        "code{background:rgba(148,163,184,0.15);padding:2px 6px;border-radius:5px;"
        "font-size:0.86rem;}"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        '<p><a href="index.html">&larr; Back to Demo Gallery</a></p>\n'
        "<h1>Why GCA vs. Asking an LLM Directly Over <code>git log</code>?</h1>\n"
        "<p style=\"color:var(--muted)\">Four common hallucination failure modes observed when "
        "pasting raw Git history into chat prompts, and how GCA's deterministic rules + offline "
        "<code>gca_verify_citations</code> MCP tool prevent them.</p>\n"
        "<table>\n"
        "<thead><tr><th>Failure Mode</th><th>Raw LLM over <code>git log</code></th>"
        f"<th>GCA {__version__} Deterministic Guardrail</th></tr></thead>\n"
        "<tbody>\n"
        "<tr><td><strong>1. Unmerged Branch Inflation</strong></td>"
        '<td><span class="badge-bad">Hallucination</span><br>'
        "Treats commits on <code>feat/circuit-breaker</code> as shipped production features.</td>"
        '<td><span class="badge-good">Blocked</span><br>'
        "Strictly separates <code>LANDED</code> / <code>RELEASED</code> from "
        "<code>AUTHORED_ONLY</code> pending follow-ups.</td></tr>\n"
        "<tr><td><strong>2. Invented Impact Percentages</strong></td>"
        '<td><span class="badge-bad">Hallucination</span><br>'
        'Fabricates "improved checkout latency by 40%" from a commit title alone.</td>'
        '<td><span class="badge-good">Blocked</span><br>'
        "Rejects unbacked numbers unless tied to a signed entry in <code>outcomes.yml</code> "
        "(e.g. <code>OUT-001</code>).</td></tr>\n"
        "<tr><td><strong>3. Overclaimed Leadership</strong></td>"
        '<td><span class="badge-bad">Hallucination</span><br>'
        'Rewrites bug fixes into "Led end-to-end payment platform architecture".</td>'
        '<td><span class="badge-good">Blocked</span><br>'
        "Enforces deterministic claim ceilings: pure Git evidence never unlocks "
        "<code>LED</code>.</td></tr>\n"
        "<tr><td><strong>4. Broken or Ambiguous Citations</strong></td>"
        '<td><span class="badge-bad">Hallucination</span><br>'
        "Cites bare <code>EV-001</code> across multiple repos or invents fake IDs.</td>"
        '<td><span class="badge-good">Blocked</span><br>'
        "<code>gca portfolio verify</code> &amp; MCP <code>gca_verify_citations</code> require "
        "qualified <code>&lt;repoKey&gt;:EV-xxx</code> IDs backed by SQLite runs.</td></tr>\n"
        "</tbody>\n"
        "</table>\n"
        "</body>\n"
        "</html>\n"
    )


def _render_index_html() -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>GCA {__version__} Live Interactive Demo Gallery</title>\n"
        "<style>"
        ":root{--bg:#f8fafc;--surface:#fff;--border:#e2e8f0;--text:#0f172a;--muted:#475569;"
        "--accent:#2563eb;--code-bg:#0f172a;--code-text:#e2e8f0;}"
        "@media(prefers-color-scheme:dark){:root{--bg:#0b1120;--surface:#111827;--border:#334155;"
        "--text:#f1f5f9;--muted:#94a3b8;--accent:#60a5fa;--code-bg:#020617;--code-text:#e2e8f0;}}"
        "body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;"
        "max-width:860px;margin:48px auto;padding:0 20px 64px;"
        "color:var(--text);background:var(--bg);}"
        ".hero{padding:24px;border:1px solid var(--border);border-radius:14px;"
        "background:var(--surface);margin-bottom:24px;}"
        ".cmd{background:var(--code-bg);color:var(--code-text);padding:12px 16px;"
        "border-radius:8px;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;"
        "font-size:0.88rem;overflow-x:auto;margin-top:12px;}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px;}"
        ".card{display:block;padding:18px 20px;background:var(--surface);"
        "border:1px solid var(--border);border-radius:12px;text-decoration:none;color:inherit;}"
        ".card:hover{border-color:var(--accent);transform:translateY(-1px);}"
        ".tag{display:inline-block;font-size:0.72rem;font-weight:600;padding:2px 8px;"
        "border-radius:999px;background:rgba(37,99,235,0.12);color:var(--accent);margin-bottom:8px;}"
        ".muted{color:var(--muted);font-size:0.9rem;margin-top:6px;line-height:1.5;}"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        '<section class="hero">\n'
        f'<span class="tag">GCA {__version__} · Offline Single-File HTML · Zero CDN</span>\n'
        "<h1 style=\"margin:6px 0 8px\">Git Contribution Analyzer — Live Demo Gallery</h1>\n"
        "<p class=\"muted\" style=\"margin:0\">Every report below is a self-contained HTML file "
        "generated from a sanitized multi-repository portfolio (zero emails, zero host paths, "
        "clickable <code>&lt;repoKey&gt;:EV-xxx</code> evidence drawer, dark/light toggle, "
        "and print-to-PDF styles).</p>\n"
        '<div class="cmd">uvx --from git-contribution-analyzer gca recap --open</div>\n'
        "</section>\n"
        '<div class="grid">\n'
        '<a class="card" href="portfolio-summary.html">'
        '<span class="tag">Multi-Repo</span><div><strong>Portfolio Summary</strong></div>'
        '<div class="muted">Cross-repository totals, SVG group charts, search filter, '
        "and evidence drawer.</div></a>\n"
        '<a class="card" href="portfolio-brag-2026.html">'
        '<span class="tag">Brag Ledger</span><div><strong>Brag Document (2026)</strong></div>'
        '<div class="muted">Annual impact portfolio linking delivered Git clusters with '
        "signed <code>OUT-001</code> verified outcomes.</div></a>\n"
        '<div class="card">'
        '<span class="tag">Shareable Card</span>'
        '<div><strong><a href="wrapped-public.html" style="color:inherit;text-decoration:none">'
        "Engineering Wrapped (Public &amp; Strict)</a></strong></div>"
        '<div class="muted">Anti-vanity annual card ('
        '<a href="wrapped-public.html">Interactive HTML</a> · '
        '<a href="wrapped-public.svg">Public SVG</a> · '
        '<a href="wrapped-strict.svg">Strict Anonymized SVG</a>) with monthly rhythm and '
        "difficulty profile.</div></div>\n"
        '<div class="card">'
        '<span class="tag">Open-Source Action</span>'
        '<div><strong><a href="release-spotlight.html" style="color:inherit;text-decoration:none">'
        "Release Engineering Spotlight</a></strong></div>"
        '<div class="muted">Transparent release milestones &amp; alphabetical contributor '
        'acknowledgments (<a href="release-spotlight.html">Interactive HTML</a> · '
        '<a href="release-spotlight.svg">SVG Card</a> · zero rankings).'
        "</div></div>\n"
        '<a class="card" href="portfolio-resume.html">'
        '<span class="tag">Anti-Hallucination</span><div><strong>Portfolio Resume Draft</strong>'
        '</div><div class="muted">Evidence-backed project bullets under strict '
        "<code>CONTRIBUTED / IMPLEMENTED / LED</code> ceilings.</div></a>\n"
        '<a class="card" href="weekly-recap.html">'
        '<span class="tag">Weekly</span><div><strong>Weekly Recap (7d)</strong></div>'
        '<div class="muted">7-day delivered highlights, period deltas, and unmerged '
        "<code>AUTHORED_ONLY</code> follow-ups.</div></a>\n"
        '<a class="card" href="daily-recap.html">'
        '<span class="tag">Standup</span><div><strong>Daily Recap (Today)</strong></div>'
        '<div class="muted">Same-day standup recap with yesterday delta and ready-to-paste '
        "<code>outcomes.yml</code> template.</div></a>\n"
        '<a class="card" href="claim-audit-demo.html">'
        '<span class="tag">Claim Auditor</span>'
        '<div><strong>Resume &amp; Draft Hallucination Audit</strong></div>'
        '<div class="muted">Live traffic-light audit catching unverified metrics, LED '
        "overclaims, bare IDs, and fake <code>EV-999</code> citations.</div></a>\n"
        '<a class="card" href="anti-hallucination-comparison.html">'
        '<span class="tag">Why GCA?</span><div><strong>GCA vs. Raw LLM over git log</strong>'
        '</div><div class="muted">Side-by-side comparison of 4 common LLM hallucination modes '
        "blocked by GCA rules and MCP verification.</div></a>\n"
        "</div>\n"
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
        add_outcome(
            portfolio_dir,
            text="Reduced payment retry duplicate-charge incidents by 100% across peak load",
            source="checkout-loadtest-2026-07.md",
            verified_by="staff-reviewer",
            verified_at=date(2026, 7, 15),
            evidence_ids=("checkout-api:EV-001",),
            tags=("reliability", "payments"),
            verify_evidence=False,
        )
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
        brag_res = generate_portfolio_brag(
            portfolio_dir,
            person_selector="Alex Chen",
            year=2026,
            reference_now=anchor,
        )
        wrapped_public = generate_portfolio_wrapped(
            portfolio_dir,
            person_selector="Alex Chen",
            year=2026,
            privacy_mode="public",
            reference_now=anchor,
        )
        wrapped_strict = generate_portfolio_wrapped(
            portfolio_dir,
            person_selector="Alex Chen",
            year=2026,
            privacy_mode="strict",
            reference_now=anchor,
        )
        spotlight_res = generate_spotlight(
            Path(tmp) / "repos" / "checkout-api",
            auto_sync=False,
            reference_now=anchor,
        )
        sample_draft = (
            "# Sample Draft Resume for Claim Audit\n\n"
            "- Implemented payment idempotency lock preventing duplicate charges "
            "[checkout-api:EV-001] [OUT-001]\n"
            "- Reduced settlement query P95 latency by 45% across peak load "
            "[ledger-worker:EV-001]\n"
            "- Led end-to-end payment platform architecture redesign [checkout-api:EV-001]\n"
            "- Built distributed zero-trust service mesh [checkout-api:EV-999]\n"
            "- Refactored frontend checkout widget [EV-001]\n"
        )
        audit_res = audit_claims(
            portfolio_dir,
            markdown_text=sample_draft,
        )

        verification = verify_portfolio(portfolio_dir, run_id=resume_res["runId"])
        if not verification["ok"]:
            raise RuntimeError(f"Demo portfolio verification failed: {verification['issues']}")

        files: dict[str, str] = {
            "index.html": _render_index_html(),
            "anti-hallucination-comparison.html": _render_anti_hallucination_html(),
            "claim-audit-demo.html": render_html_report(audit_res["report"], language=language),
            "claim-audit-demo.md": render_audit_markdown(audit_res["report"], language=language),
            "portfolio-summary.html": render_html_report(
                summary_res["report"], language=language
            ),
            "portfolio-summary.md": render_portfolio_summary_markdown(summary_res["report"]),
            "portfolio-resume.html": render_html_report(resume_res["report"], language=language),
            "portfolio-resume.md": render_portfolio_resume_markdown(resume_res["report"]),
            "portfolio-brag-2026.html": render_html_report(brag_res["report"], language=language),
            "portfolio-brag-2026.md": render_brag_markdown(brag_res["report"], language=language),
            "wrapped-public.html": render_html_report(
                wrapped_public["report"], language=language
            ),
            "wrapped-public.svg": render_wrapped_svg(
                wrapped_public["report"], language=language, theme="dark"
            ),
            "wrapped-public.md": render_wrapped_markdown(
                wrapped_public["report"], language=language
            ),
            "wrapped-strict.svg": render_wrapped_svg(
                wrapped_strict["report"], language=language, theme="dark"
            ),
            "release-spotlight.html": render_html_report(
                spotlight_res["report"], language=language
            ),
            "release-spotlight.svg": render_spotlight_svg(
                spotlight_res["report"], language=language, theme="dark"
            ),
            "release-spotlight.md": render_spotlight_markdown(
                spotlight_res["report"], language=language
            ),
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
