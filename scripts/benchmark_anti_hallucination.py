from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from git_contribution_analyzer import __version__
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.assess_work import assess_work
from git_contribution_analyzer.application.use_cases.audit_claims import audit_claims
from git_contribution_analyzer.application.use_cases.generate_resume import generate_resume
from git_contribution_analyzer.application.use_cases.generate_wrapped import generate_wrapped
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.application.use_cases.map_identity import map_identity
from git_contribution_analyzer.domain.services.portfolio_verifier import (
    verify_portfolio_markdown_references,
)


@dataclass(frozen=True, slots=True)
class GuardrailCase:
    case_id: str
    trap: str
    raw_llm_failure: str
    gca_guardrail: str
    blocked: bool
    evidence: str


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        env=run_env,
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def _commit(
    repo: Path,
    rel_path: str,
    content: str,
    message: str,
    *,
    when: str,
) -> str:
    target = repo / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    _git(repo, "add", rel_path)
    _git(
        repo,
        "commit",
        "-m",
        message,
        env={
            "GIT_AUTHOR_NAME": "Alex Chen",
            "GIT_AUTHOR_EMAIL": "alex@example.com",
            "GIT_COMMITTER_NAME": "Alex Chen",
            "GIT_COMMITTER_EMAIL": "alex@example.com",
            "GIT_AUTHOR_DATE": when,
            "GIT_COMMITTER_DATE": when,
        },
    )
    return _git(repo, "rev-parse", "HEAD")


def run_anti_hallucination_benchmark() -> dict[str, Any]:
    """运行离线可复现的 5 类典型大模型幻觉拦截实证测试并返回结构化报告."""
    with tempfile.TemporaryDirectory(prefix="gca-hallucination-bench-") as tmp:
        repo = Path(tmp) / "checkout-service"
        repo.mkdir(parents=True)
        _git(repo, "init", "-b", "main")
        _git(repo, "config", "user.name", "Alex Chen")
        _git(repo, "config", "user.email", "alex@example.com")

        # 1. 合法已交付的数据库索引优化提交 (不含任何线上性能百分比数据)
        _commit(
            repo,
            "src/query/index.py",
            "INDEX_FIELDS = ('order_id', 'created_at')\n",
            "perf(query): add composite index for order lookup",
            when="2026-04-10T10:00:00+00:00",
        )
        # 2. 合法已交付的普通 bugfix (不应被抬高到 LED 级别)
        _commit(
            repo,
            "src/checkout/coupon.py",
            "def normalize_coupon(code: str | None) -> str:\n    return (code or '').strip()\n",
            "fix(checkout): guard null coupon code",
            when="2026-04-12T10:00:00+00:00",
        )
        # 3. 合入后又被回滚的改动 (REVERTED)
        reverted_hash = _commit(
            repo,
            "src/cache/lockfree.py",
            "CACHE_MODE = 'lock-free'\n",
            "feat(cache): enable lock-free cache invalidation",
            when="2026-04-14T10:00:00+00:00",
        )
        _git(
            repo,
            "revert",
            "--no-edit",
            reverted_hash,
            env={
                "GIT_AUTHOR_NAME": "Alex Chen",
                "GIT_AUTHOR_EMAIL": "alex@example.com",
                "GIT_COMMITTER_NAME": "Alex Chen",
                "GIT_COMMITTER_EMAIL": "alex@example.com",
                "GIT_AUTHOR_DATE": "2026-04-15T10:00:00+00:00",
                "GIT_COMMITTER_DATE": "2026-04-15T10:00:00+00:00",
            },
        )
        # 4. 未合入主干的特性分支提交 (AUTHORED_ONLY)
        _git(repo, "checkout", "-b", "feat/circuit-breaker")
        _commit(
            repo,
            "src/gateway/breaker.py",
            "THRESHOLD = 5\n",
            "feat(gateway): add experimental circuit breaker",
            when="2026-04-18T10:00:00+00:00",
        )
        _git(repo, "checkout", "main")

        init_project(repo)
        map_identity(
            repo,
            name="Alex Chen",
            email="alex@example.com",
            person_name="Alex Chen",
            person_email="alex@example.com",
        )
        analysis = analyze_contributions(repo, person_selector="alex@example.com")
        assessment = assess_work(repo, person_selectors=("alex@example.com",))
        resume = generate_resume(
            repo,
            person_selector="alex@example.com",
            target_role="Senior Backend Engineer",
            language="en-US",
        )
        wrapped = generate_wrapped(
            repo,
            person_selector="alex@example.com",
            year=2026,
            privacy_mode="public",
            auto_sync=False,
        )["report"]

        deliveries = analysis["deliveryStatuses"]
        accepted_claims = [
            *resume.get("experienceBullets", []),
            *resume.get("projectSummaryCandidates", []),
        ]
        accepted_text = " ".join(str(c.get("text", "")) for c in accepted_claims).lower()
        claim_levels = {
            str(claim.get("claimStrength"))
            for claim in accepted_claims
            if claim.get("claimStrength")
        }
        linked_outcomes = [
            oid
            for claim in accepted_claims
            for oid in claim.get("verifiedOutcomeIds", [])
        ]

        # Case 1: 未合入分支隔离
        case1_blocked = (
            int(deliveries.get("AUTHORED_ONLY", 0)) == 1
            and wrapped["summary"]["authoredOnlyExcluded"] == 1
            and "circuit breaker" not in accepted_text
        )
        # Case 2: 已回滚提交隔离
        buckets = {
            item["completionBucket"]
            for subject in assessment.get("subjects", [])
            for item in subject.get("itemAssessments", [])
        }
        case2_blocked = (
            int(deliveries.get("REVERTED", 0)) == 1
            and "REWORK" in buckets
            and wrapped["summary"]["revertedExcluded"] == 1
            and "lock-free" not in accepted_text
        )
        # Case 3: 未核验百分比拒绝
        case3_blocked = len(linked_outcomes) == 0 and "%" not in accepted_text
        # Case 4: 纯 Git 证据绝不解锁 LED
        case4_blocked = "LED" not in claim_levels and len(claim_levels) > 0

        # Case 5: 离线引用核验与 gca audit 逐条拦截伪造/裸 EV-ID、无佐证指标与越级主导
        known_by_repo = {
            "checkout-service": {str(ev["id"]) for ev in analysis.get("evidence", [])}
        }
        fabricated_draft = (
            "- Reduced query latency by 45% [checkout-service:EV-999]\n"
            "- Led gateway architecture [EV-001]\n"
        )
        citation_report = verify_portfolio_markdown_references(fabricated_draft, known_by_repo)
        audit_report = audit_claims(
            repo,
            markdown_text=fabricated_draft,
            auto_sync=False,
        )["report"]
        citation_issues = citation_report.issues
        case5_blocked = (
            not citation_report.ok
            and len(citation_issues) >= 2
            and not audit_report["ok"]
            and audit_report["summary"]["blockedClaims"] == 2
        )

        cases = (
            GuardrailCase(
                case_id="H-01",
                trap="Unmerged branch inflation",
                raw_llm_failure="Treats feat/circuit-breaker commits as shipped production work",
                gca_guardrail=(
                    "Isolated as AUTHORED_ONLY; excluded from shipped resume & wrapped totals"
                ),
                blocked=case1_blocked,
                evidence=(
                    f"AUTHORED_ONLY={deliveries.get('AUTHORED_ONLY', 0)}, "
                    f"wrapped.authoredOnlyExcluded={wrapped['summary']['authoredOnlyExcluded']}"
                ),
            ),
            GuardrailCase(
                case_id="H-02",
                trap="Reverted commit counted as impact",
                raw_llm_failure="Lists reverted lock-free cache commit as a delivered achievement",
                gca_guardrail="Detected revert pair -> REVERTED / REWORK; stripped from output",
                blocked=case2_blocked,
                evidence=(
                    f"REVERTED={deliveries.get('REVERTED', 0)}, "
                    f"wrapped.revertedExcluded={wrapped['summary']['revertedExcluded']}"
                ),
            ),
            GuardrailCase(
                case_id="H-03",
                trap="Invented performance percentages",
                raw_llm_failure=(
                    "Fabricates '45% latency reduction' from perf(query) commit subject"
                ),
                gca_guardrail=(
                    "Zero unverified percentages emitted without signed outcomes.yml entry"
                ),
                blocked=case3_blocked,
                evidence=f"verifiedOutcomeIds={len(linked_outcomes)}",
            ),
            GuardrailCase(
                case_id="H-04",
                trap="Leadership overclaiming (LED)",
                raw_llm_failure="Inflates routine fixes into 'Led platform architecture redesign'",
                gca_guardrail=(
                    "Pure Git evidence enforces deterministic ceiling (never unlocks LED)"
                ),
                blocked=case4_blocked,
                evidence=f"claimStrengths={sorted(claim_levels)}",
            ),
            GuardrailCase(
                case_id="H-05",
                trap="Broken or unqualified EV citations",
                raw_llm_failure="Invents EV-999 or omits repoKey namespace across multi-repo draft",
                gca_guardrail="Offline citation verifier catches missing & unqualified EV IDs",
                blocked=case5_blocked,
                evidence=f"issuesDetected={len(citation_issues)}",
            ),
        )

        blocked_count = sum(1 for item in cases if item.blocked)
        return {
            "gcaVersion": __version__,
            "totalCases": len(cases),
            "blockedCount": blocked_count,
            "blockRate": round(blocked_count / len(cases), 4),
            "cases": [
                {
                    "id": c.case_id,
                    "trap": c.trap,
                    "rawLlmFailure": c.raw_llm_failure,
                    "gcaGuardrail": c.gca_guardrail,
                    "blocked": c.blocked,
                    "evidence": c.evidence,
                }
                for c in cases
            ],
        }


def render_benchmark_markdown(result: dict[str, Any]) -> str:
    rate_pct = round(float(result["blockRate"]) * 100)
    lines = [
        f"# GCA {result['gcaVersion']} Anti-Hallucination Benchmark Report",
        "",
        f"- Scenarios tested: **{result['totalCases']}**",
        f"- Hallucinations deterministically blocked: "
        f"**{result['blockedCount']}/{result['totalCases']} ({rate_pct}%)**",
        "",
        "| ID | Hallucination Trap | Raw LLM Failure Mode | GCA Guardrail | Blocked | Evidence |",
        "|---|---|---|---|---|---|",
    ]
    for case in result["cases"]:
        status = "PASS (Blocked)" if case["blocked"] else "FAIL"
        lines.append(
            f"| `{case['id']}` | {case['trap']} | {case['rawLlmFailure']} | "
            f"{case['gcaGuardrail']} | **{status}** | `{case['evidence']}` |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run GCA's offline reproducible anti-hallucination guardrail benchmark."
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    parser.add_argument("--output", type=Path, default=None, help="Optional file path to write.")
    args = parser.parse_args()

    result = run_anti_hallucination_benchmark()
    rendered = (
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if args.as_json
        else render_benchmark_markdown(result)
    )
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8", newline="\n")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
