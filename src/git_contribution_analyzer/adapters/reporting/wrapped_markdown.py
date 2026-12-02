from __future__ import annotations

from typing import Any


def render_wrapped_markdown(report: dict[str, Any], *, language: str = "zh-CN") -> str:
    """将 WRAPPED / PORTFOLIO_WRAPPED 报告渲染为可公开分享的双语 Markdown 摘要."""
    is_zh = language.lower().startswith("zh")
    privacy = str(report.get("privacyMode") or "public")
    period = report.get("period") or {}
    period_label = str(period.get("label") or "")
    scope = report.get("scope") or {}
    scope_name = str(scope.get("name") or "")
    person_name = str((report.get("person") or {}).get("displayName") or "Engineer")
    summary = report.get("summary") or {}
    rate_pct = round(float(summary.get("deliveryRate", 0.0)) * 100)

    if is_zh:
        lines = [
            f"# {period_label} 反水分工程画像 - {person_name} ({scope_name})",
            "",
            f"- 隐私级别: `{privacy}` | 覆盖范围: `{scope.get('mode', 'REPOSITORY')}` "
            f"({scope.get('matchedRepositories', 0)}/{scope.get('repositories', 1)} 仓库)",
            f"- 已交付提交: **{summary.get('deliveredCommits', 0)}** "
            f"(`LANDED`: {summary.get('landedCommits', 0)}, "
            f"`RELEASED`: {summary.get('releasedCommits', 0)}, "
            f"已过滤未合入 {summary.get('authoredOnlyExcluded', 0)} / "
            f"回滚 {summary.get('revertedExcluded', 0)}, 有效交付率 **{rate_pct}%**)",
            f"- 已完成工作簇: **{summary.get('completedItems', 0)}** 项 "
            f"(高复杂度/高风险 **{summary.get('highDifficultyItems', 0)}** 项, "
            f"活跃 **{summary.get('activeMonths', 0)}** 个月)",
            f"- 已核验成果数: **{summary.get('verifiedOutcomes', 0)}** 条",
            "",
            "## 工程难度分布",
            "",
        ]
    else:
        lines = [
            f"# {period_label} Engineering Wrapped - {person_name} ({scope_name})",
            "",
            f"- Privacy Mode: `{privacy}` | Scope: `{scope.get('mode', 'REPOSITORY')}` "
            f"({scope.get('matchedRepositories', 0)}/{scope.get('repositories', 1)} repositories)",
            f"- Delivered Commits: **{summary.get('deliveredCommits', 0)}** "
            f"(`LANDED`: {summary.get('landedCommits', 0)}, "
            f"`RELEASED`: {summary.get('releasedCommits', 0)}, "
            f"excluded `{summary.get('authoredOnlyExcluded', 0)}` unmerged & "
            f"`{summary.get('revertedExcluded', 0)}` reverted, **{rate_pct}%** delivery rate)",
            f"- Shipped Work Items: **{summary.get('completedItems', 0)}** "
            f"(**{summary.get('highDifficultyItems', 0)}** complex/high-risk, "
            f"**{summary.get('activeMonths', 0)}** active months)",
            f"- Verified Outcomes: **{summary.get('verifiedOutcomes', 0)}**",
            "",
            "## Engineering Difficulty Profile",
            "",
        ]

    diffs = report.get("difficultyBreakdown") or []
    if diffs:
        for entry in diffs:
            lines.append(f"- `{entry['label']}`: **{entry['count']}**")
    else:
        lines.append(
            "- 暂无已交付工作项。"
            if is_zh
            else "- No delivered work items in this period."
        )

    lines.extend(["", "## 月度交付节奏" if is_zh else "## Monthly Delivery Rhythm", ""])
    rhythm = report.get("monthlyRhythm") or []
    if rhythm:
        lines.append("| Month | Delivered Commits | Shipped Items |")
        lines.append("|---|---:|---:|")
        for point in rhythm:
            lines.append(
                f"| `{point['month']}` | {point['deliveredCommits']} | {point['completedItems']} |"
            )
    else:
        lines.append("- 暂无月度数据。" if is_zh else "- No monthly activity recorded.")

    milestones = report.get("topMilestones") or []
    if milestones:
        lines.extend(["", "## 代表性里程碑" if is_zh else "## Top Shipped Milestones", ""])
        for item in milestones:
            evs = ", ".join(f"`{ev}`" for ev in item.get("evidenceIds", []))
            diff_str = f" · `{item['difficulty']}`" if item.get("difficulty") else ""
            lines.append(
                f"- **{item['title']}** (`{item['repoLabel']}` · {item['commits']} commits"
                f"{diff_str}) — {evs}"
            )

    outcomes = report.get("verifiedOutcomes") or []
    if outcomes:
        lines.extend(["", "## 已核验成果" if is_zh else "## Verified Outcomes", ""])
        for out in outcomes:
            lines.append(f"- **[{out['id']}]** {out['text']} ({out['verifiedAt']})")

    lines.extend(["", "## 隐私与口径声明" if is_zh else "## Privacy & Methodology Boundaries", ""])
    for disclaimer in report.get("disclaimers", []):
        lines.append(f"- {disclaimer}")

    lines.extend(
        [
            "",
            "---",
            "_Verified by **GCA** (Git Contribution Analyzer · Deterministic Git Evidence)_",
            "",
        ]
    )
    return "\n".join(lines)
