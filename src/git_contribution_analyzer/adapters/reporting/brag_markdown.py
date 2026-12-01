from __future__ import annotations

from typing import Any


def render_brag_markdown(report: dict[str, Any], *, language: str = "zh-CN") -> str:
    """将 BRAG_DOCUMENT / PORTFOLIO_BRAG_DOCUMENT 渲染为中英双语 Markdown 成果簿."""
    is_zh = language.lower().startswith("zh")
    person = str((report.get("person") or {}).get("name") or "Unknown")
    scope = report.get("scope") or {}
    scope_name = str(scope.get("name") or "")
    period = report.get("period") or {}
    period_label = str(period.get("label") or "")
    summary = report.get("summary") or {}

    since_str = str(period.get("since", ""))
    until_str = str(period.get("until", ""))
    matched_repos = scope.get("matchedRepositories", 0)
    total_repos = scope.get("repositories", 1)

    if is_zh:
        lines: list[str] = [
            f"# 个人工程成果簿 (Brag Document) - {person} ({scope_name})",
            "",
            f"- 统计周期: `{period_label}` (`{since_str}` ~ `{until_str}`)",
            f"- 覆盖范围: `{scope.get('mode', 'REPOSITORY')}` "
            f"({matched_repos}/{total_repos} 个仓库命中)",
            f"- 提交概览: 总计 **{summary.get('commits', 0)}** 次提交, "
            f"已合入/发布 **{summary.get('deliveredCommits', 0)}** 次, "
            f"完成工作簇 **{summary.get('completedItems', 0)}** 项"
            f" (高复杂度/高风险 **{summary.get('highDifficultyItems', 0)}** 项)",
            f"- 已核验成果: **{summary.get('verifiedOutcomes', 0)}** 条 "
            f"(已关联 Git 证据 **{summary.get('linkedOutcomes', 0)}** 条)",
            "",
            "## 已核验业务与工程成果 (Verified Outcomes)",
            "",
        ]
    else:
        lines = [
            f"# Engineering Brag Document - {person} ({scope_name})",
            "",
            f"- Period: `{period_label}` (`{since_str}` to `{until_str}`)",
            f"- Scope: `{scope.get('mode', 'REPOSITORY')}` "
            f"({matched_repos}/{total_repos} repositories matched)",
            f"- Delivery: **{summary.get('commits', 0)}** commits "
            f"(**{summary.get('deliveredCommits', 0)}** delivered), "
            f"**{summary.get('completedItems', 0)}** completed items "
            f"(**{summary.get('highDifficultyItems', 0)}** complex/high-risk)",
            f"- Verified Outcomes: **{summary.get('verifiedOutcomes', 0)}** "
            f"(**{summary.get('linkedOutcomes', 0)}** linked to Git evidence)",
            "",
            "## Verified Outcomes",
            "",
        ]

    outcomes = report.get("verifiedOutcomes") or []
    if not outcomes:
        lines.append(
            "- 暂无已核验成果记录。可使用 `gca outcome add` 将线上指标或收益绑定至 `EV-xxx`。"
            if is_zh
            else (
                "- No verified outcomes recorded yet. "
                "Use `gca outcome add` to link verified metrics to `EV-xxx`."
            )
        )
    else:
        for out in outcomes:
            evs = ", ".join(f"`{ev}`" for ev in out.get("evidenceIds", []))
            ev_suffix = f" | Evidence: {evs}" if evs else ""
            tags = ", ".join(f"`#{t}`" for t in out.get("tags", []))
            tag_suffix = f" {tags}" if tags else ""
            lines.append(
                f"- **[{out['id']}]** {out['text']} "
                f"_(source: `{out['source']}`, verified by `{out['verifiedBy']}` "
                f"on {out['verifiedAt']})_"
                f"{ev_suffix}{tag_suffix}"
            )

    lines.extend(["", "## 已交付核心工作项" if is_zh else "## Delivered Highlights by Area", ""])
    sections = report.get("deliveredSections") or []
    if not sections:
        lines.append(
            "- 本周期暂无已合入默认分支的工作项。"
            if is_zh
            else "- No delivered work items found in this period."
        )
    else:
        for section in sections:
            lines.extend([f"### {section['group']}", ""])
            for item in section.get("items", []):
                meta_parts = [f"{item['repoKey']}", f"{item['commits']} commits"]
                if item.get("difficulty"):
                    meta_parts.append(str(item["difficulty"]))
                if item.get("size"):
                    meta_parts.append(str(item["size"]))
                evs = ", ".join(f"`{ev}`" for ev in item.get("evidenceIds", []))
                outs = ", ".join(f"**{oid}**" for oid in item.get("outcomeIds", []))
                out_part = f" | Outcomes: {outs}" if outs else ""
                lines.append(
                    f"- **{item['title']}** ({' / '.join(meta_parts)}) — {evs}{out_part}"
                )
            lines.append("")

    warnings = report.get("warnings") or []
    if warnings:
        lines.extend(["## 警告" if is_zh else "## Warnings", ""])
        for warning in warnings:
            lines.append(f"- {warning}")
        lines.append("")

    lines.extend(["## 口径与防幻觉声明" if is_zh else "## Boundaries & Disclaimers", ""])
    for disclaimer in report.get("disclaimers", []):
        lines.append(f"- {disclaimer}")
    lines.append("")
    return "\n".join(lines)
