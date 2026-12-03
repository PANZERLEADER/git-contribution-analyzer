from __future__ import annotations

from typing import Any


def render_audit_markdown(
    report: dict[str, Any],
    *,
    language: str = "zh-CN",
    revisions: list[dict[str, Any]] | None = None,
) -> str:
    """将 CLAIM_AUDIT 报告渲染为中英双语红绿灯防幻觉审计报告."""
    is_zh = language.lower().startswith("zh")
    scope = report.get("scope") or {}
    summary = report.get("summary") or {}
    rate_pct = round(float(summary.get("complianceRate", 0.0)) * 100)
    verdict = (
        ("通过 (0 项拦截)" if is_zh else "PASSED (0 blocked)")
        if report.get("ok")
        else (
            f"存在风险 ({summary.get('blockedClaims', 0)} 项已拦截)"
            if is_zh
            else f"ACTION REQUIRED ({summary.get('blockedClaims', 0)} blocked)"
        )
    )

    if is_zh:
        lines = [
            f"# 简历与周报防幻觉审计报告 - {scope.get('name', '')}",
            "",
            f"- 审计结论: **{verdict}** | 范围: `{scope.get('mode', 'REPOSITORY')}`",
            f"- 统计总览: 共扫描 **{summary.get('totalClaims', 0)}** 条声明 — "
            f"VERIFIED **{summary.get('verifiedClaims', 0)}** / "
            f"WARNING **{summary.get('warningClaims', 0)}** / "
            f"BLOCKED **{summary.get('blockedClaims', 0)}** (合规率 **{rate_pct}%**)",
            "",
            "## 逐条审计结果",
            "",
        ]
    else:
        lines = [
            f"# Anti-Hallucination Claim Audit Report - {scope.get('name', '')}",
            "",
            f"- Verdict: **{verdict}** | Scope: `{scope.get('mode', 'REPOSITORY')}`",
            f"- Totals: **{summary.get('totalClaims', 0)}** claims scanned — "
            f"VERIFIED **{summary.get('verifiedClaims', 0)}** / "
            f"WARNING **{summary.get('warningClaims', 0)}** / "
            f"BLOCKED **{summary.get('blockedClaims', 0)}** (**{rate_pct}%** compliant)",
            "",
            "## Per-Claim Audit Findings",
            "",
        ]

    claims = report.get("claims") or []
    if not claims:
        lines.append(
            "- 草稿中未提取到可审计的声明条目。"
            if is_zh
            else "- No auditable claim bullets found in the draft."
        )
    else:
        for item in claims:
            status = str(item.get("status") or "VERIFIED")
            line_no = item.get("lineNumber", 1)
            badge = f"[{status}]"
            lines.append(f"- **{badge} L{line_no}**: {item.get('text', '')}")
            for finding in item.get("findings", []):
                lines.append(
                    f"  - `{finding['code']}` ({finding['severity']}): {finding['message']}"
                )
                lines.append(
                    f"    - {'建议' if is_zh else 'Fix'}: {finding['suggestion']}"
                )

    if revisions:
        lines.extend(
            [
                "",
                "## 合规修订建议草稿" if is_zh else "## Safe Revision Suggestions",
                "",
            ]
        )
        for rev in revisions:
            lines.append(
                f"- **L{int(rev.get('lineNumber', 0))}** (`{rev.get('status', '')}`)"
            )
            lines.append(
                f"  - {'原文' if is_zh else 'Original'}: {rev.get('original', '')}"
            )
            lines.append(
                f"  - {'建议改写' if is_zh else 'Suggested'}: {rev.get('suggested', '')}"
            )
            for note in rev.get("notes", []):
                lines.append(f"  - {'说明' if is_zh else 'Note'}: {note}")

    warnings = report.get("warnings") or []
    if warnings:
        lines.extend(["", "## 提示" if is_zh else "## Warnings", ""])
        for warning in warnings:
            lines.append(f"- {warning}")

    lines.extend(["", "## 审计红线与隐私边界" if is_zh else "## Audit Guardrails", ""])
    for disclaimer in report.get("disclaimers", []):
        lines.append(f"- {disclaimer}")
    lines.append("")
    return "\n".join(lines)
