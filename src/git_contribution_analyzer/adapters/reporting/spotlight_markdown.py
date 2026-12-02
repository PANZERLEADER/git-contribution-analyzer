from __future__ import annotations

from typing import Any


def render_spotlight_markdown(report: dict[str, Any], *, language: str = "zh-CN") -> str:
    """将 RELEASE_SPOTLIGHT 渲染为可直接嵌入 GitHub Release Notes / Step Summary 的双语 Markdown."""
    is_zh = language.lower().startswith("zh")
    repo_name = str(report.get("repositoryName") or "repository")
    rel_range = report.get("releaseRange") or {}
    range_label = str(rel_range.get("label") or "")
    summary = report.get("summary") or {}

    if is_zh:
        lines = [
            f"# {repo_name} 发版工程聚焦 (`{range_label}`)",
            "",
            f"> 本版本区间共交付 **{summary.get('deliveredCommits', 0)}** 次提交 "
            f"(其中已发布标记 **{summary.get('releasedCommits', 0)}** 次), "
            f"涵盖 **{summary.get('completedItems', 0)}** 个交付工作簇 "
            f"(高复杂度/高风险 **{summary.get('highDifficultyItems', 0)}** 项), "
            f"触及 **{summary.get('areasTouched', 0)}** 个模块, "
            f"感谢 **{summary.get('contributors', 0)}** 位贡献者共同推进。",
            "",
            "## 核心交付亮点",
            "",
        ]
    else:
        lines = [
            f"# {repo_name} Release Engineering Spotlight (`{range_label}`)",
            "",
            f"> This release window delivered **{summary.get('deliveredCommits', 0)}** commits "
            f"(**{summary.get('releasedCommits', 0)}** release-tagged) across "
            f"**{summary.get('completedItems', 0)}** shipped work items "
            f"(**{summary.get('highDifficultyItems', 0)}** complex/high-risk) spanning "
            f"**{summary.get('areasTouched', 0)}** areas, made possible by "
            f"**{summary.get('contributors', 0)}** contributors.",
            "",
            "## Engineering Highlights",
            "",
        ]

    highlights = report.get("highlights") or []
    if highlights:
        for item in highlights:
            evs = ", ".join(f"`{ev}`" for ev in item.get("evidenceIds", []))
            diff = f" · `{item['difficulty']}`" if item.get("difficulty") else ""
            size = f" · `{item['size']}`" if item.get("size") else ""
            lines.append(
                f"- **{item['title']}** (`{item['area']}`{diff}{size} · "
                f"{item['commits']} commits) — {evs}"
            )
    else:
        lines.append(
            "- 当前区间暂无已交付工作项。"
            if is_zh
            else "- No delivered work items in this release range."
        )

    lines.extend(["", "## 模块演进分布" if is_zh else "## Areas Touched", ""])
    areas = report.get("areaBreakdown") or []
    if areas:
        if is_zh:
            lines.extend(["| 模块 | 工作簇 | 提交数 |", "|---|---:|---:|"])
        else:
            lines.extend(["| Area | Shipped Items | Commits |", "|---|---:|---:|"])
        for entry in areas:
            lines.append(f"| `{entry['name']}` | {entry['items']} | {entry['commits']} |")
    else:
        lines.append("- 暂无模块变更记录。" if is_zh else "- No area breakdown available.")

    lines.extend(
        [
            "",
            "## 贡献者致谢 (按字母排序 · 无排名)"
            if is_zh
            else "## Contributor Acknowledgments (Alphabetical · Unranked)",
            "",
        ]
    )
    contributors = report.get("contributors") or []
    if contributors:
        for ack in contributors:
            c_areas = ", ".join(f"`{a}`" for a in ack.get("areas", []))
            suffix = f" — {c_areas}" if c_areas else ""
            lines.append(f"- **{ack['name']}**{suffix}")
    else:
        lines.append(
            "- 当前区间暂无贡献者记录。"
            if is_zh
            else "- No contributors recorded in this range."
        )

    warnings = report.get("warnings") or []
    if warnings:
        lines.extend(["", "## 说明与提示" if is_zh else "## Notes", ""])
        for warning in warnings:
            lines.append(f"- {warning}")

    lines.extend(["", "## 透明与隐私口径" if is_zh else "## Transparency Boundaries", ""])
    for disclaimer in report.get("disclaimers", []):
        lines.append(f"- {disclaimer}")

    lines.extend(
        [
            "",
            "---",
            "_Generated with **GCA** (Git Contribution Analyzer · Deterministic Git Evidence · "
            "No Contributor Rankings)_",
            "",
        ]
    )
    return "\n".join(lines)
