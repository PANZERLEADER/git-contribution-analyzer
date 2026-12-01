from __future__ import annotations

from typing import Any

_ZH_TITLES = {
    "daily": "日报",
    "weekly": "周度复盘",
    "monthly": "月度复盘",
    "quarterly": "季度复盘",
    "custom": "周期复盘",
}

_EN_TITLES = {
    "daily": "Daily Recap",
    "weekly": "Weekly Recap",
    "monthly": "Monthly Recap",
    "quarterly": "Quarterly Recap",
    "custom": "Period Recap",
}


def _fmt_delta(value: int) -> str:
    if value > 0:
        return f"+{value}"
    return str(value)


def _date_label(iso_ts: str) -> str:
    return iso_ts[:10] if len(iso_ts) >= 10 else iso_ts


def render_recap_markdown(report: dict[str, Any], *, language: str = "zh-CN") -> str:
    """将 `recap/v1` 报告渲染为中英双语日报/周报/月报/季报 Markdown."""
    is_zh = language.lower().startswith("zh")
    window = report["window"]
    scope = report["scope"]
    person = report["person"]
    totals = report["totals"]
    prev = report["previousTotals"]
    delta = report["delta"]
    structural = report["structuralObservation"]
    granularity = str(window.get("granularity", "custom"))

    heading_kind = (
        _ZH_TITLES.get(granularity, "周期复盘")
        if is_zh
        else _EN_TITLES.get(granularity, "Period Recap")
    )
    period_str = (
        _date_label(window["since"])
        if granularity == "daily"
        else f"{_date_label(window['since'])} .. {_date_label(window['until'])}"
    )
    prev_str = (
        _date_label(window["previousSince"])
        if granularity == "daily"
        else f"{_date_label(window['previousSince'])} .. {_date_label(window['previousUntil'])}"
    )

    lines: list[str] = [
        f"# {heading_kind} - {person['name']} ({scope['name']})",
        "",
    ]

    if is_zh:
        lines.extend(
            [
                "## 复盘范围",
                "",
                f"- 统计窗口: `{window['label']}` ({period_str})",
                f"- 对照上期: {prev_str}",
                f"- 统计范围: `{scope['mode']}` / `{scope['name']}` "
                f"(命中仓库 {scope['matchedRepositories']}/{scope['repositories']})",
                "",
                "## 本期概览与上期对照",
                "",
                "| 指标 | 本期 | 上期 | 变化 |",
                "|---|---:|---:|---:|",
                f"| 总提交数 | {totals['commits']} | {prev['commits']} | "
                f"{_fmt_delta(delta['commits'])} |",
                f"| 已交付提交 (LANDED+RELEASED) | {totals['deliveredCommits']} | "
                f"{prev['deliveredCommits']} | {_fmt_delta(delta['deliveredCommits'])} |",
                f"| 未合并提交 (AUTHORED_ONLY) | {totals['authoredOnlyCommits']} | "
                f"{prev['authoredOnlyCommits']} | "
                f"{_fmt_delta(totals['authoredOnlyCommits'] - prev['authoredOnlyCommits'])} |",
                f"| 已完成工作项 | {totals['completedItems']} | {prev['completedItems']} | "
                f"{_fmt_delta(delta['completedItems'])} |",
                f"| 待跟进工作项 | {totals['pendingItems']} | {prev['pendingItems']} | "
                f"{_fmt_delta(delta['pendingItems'])} |",
                "",
                f"- 其他统计: 返工项 {totals['reworkItems']}, "
                f"集成合并项 {totals['integrationItems']}",
                f"- 结构信号观察 (仅观察, 不计入评分/排序): "
                f"热点仓库 {structural['hotspotSignalRepositories']}, "
                f"耦合仓库 {structural['couplingSignalRepositories']}",
            ]
        )
    else:
        lines.extend(
            [
                "## Window & Scope",
                "",
                f"- Window: `{window['label']}` ({period_str})",
                f"- Previous period: {prev_str}",
                f"- Scope: `{scope['mode']}` / `{scope['name']}` "
                f"(matched repositories {scope['matchedRepositories']}/{scope['repositories']})",
                "",
                "## Overview & Period Delta",
                "",
                "| Metric | Current | Previous | Delta |",
                "|---|---:|---:|---:|",
                f"| Total Commits | {totals['commits']} | {prev['commits']} | "
                f"{_fmt_delta(delta['commits'])} |",
                f"| Delivered Commits (LANDED+RELEASED) | {totals['deliveredCommits']} | "
                f"{prev['deliveredCommits']} | {_fmt_delta(delta['deliveredCommits'])} |",
                f"| Authored-Only Commits | {totals['authoredOnlyCommits']} | "
                f"{prev['authoredOnlyCommits']} | "
                f"{_fmt_delta(totals['authoredOnlyCommits'] - prev['authoredOnlyCommits'])} |",
                f"| Completed Items | {totals['completedItems']} | {prev['completedItems']} | "
                f"{_fmt_delta(delta['completedItems'])} |",
                f"| Pending Items | {totals['pendingItems']} | {prev['pendingItems']} | "
                f"{_fmt_delta(delta['pendingItems'])} |",
                "",
                f"- Additional counts: rework items {totals['reworkItems']}, "
                f"integration items {totals['integrationItems']}",
                f"- Structural observation (non-scoring): "
                f"{structural['hotspotSignalRepositories']} hotspot repos, "
                f"{structural['couplingSignalRepositories']} coupling repos",
            ]
        )

    highlights = report.get("deliveredHighlights", [])
    lines.extend(["", "## 已交付亮点" if is_zh else "## Delivered Highlights", ""])
    if highlights:
        for item in highlights:
            ev_text = ", ".join(f"`{ev}`" for ev in item["evidenceIds"])
            tags: list[str] = [item["repoKey"]]
            if item.get("difficulty"):
                tags.append(str(item["difficulty"]))
            if item.get("size"):
                tags.append(str(item["size"]))
            tag_str = " / ".join(tags)
            if is_zh:
                lines.append(
                    f"- [{tag_str}] {item['title']} "
                    f"({item['commits']} commits; 证据: {ev_text})"
                )
            else:
                lines.append(
                    f"- [{tag_str}] {item['title']} "
                    f"({item['commits']} commits; evidence: {ev_text})"
                )
    else:
        lines.append(
            "- 本期暂无已合入默认分支的工作项。"
            if is_zh
            else "- No delivered work items in this window."
        )

    pending_items = report.get("pendingFollowUps", [])
    lines.extend(["", "## 待跟进未合并项" if is_zh else "## Pending Follow-Ups", ""])
    if pending_items:
        for item in pending_items:
            ev_text = ", ".join(f"`{ev}`" for ev in item["evidenceIds"])
            if is_zh:
                lines.append(
                    f"- [{item['repoKey']}] {item['title']} "
                    f"({item['commits']} commits; 证据: {ev_text})"
                )
            else:
                lines.append(
                    f"- [{item['repoKey']}] {item['title']} "
                    f"({item['commits']} commits; evidence: {ev_text})"
                )
    else:
        lines.append(
            "- 本期无待跟进的未合并工作项。"
            if is_zh
            else "- No pending unmerged follow-up items in this window."
        )

    templates = report.get("outcomeTemplates", [])
    if templates:
        verified_date = _date_label(window["until"])
        lines.extend(
            [
                "",
                "## 可沉淀业务成果模板 (outcomes.yml)"
                if is_zh
                else "## Suggested Verified Outcome Templates (outcomes.yml)",
                "",
                "```yaml",
                "outcomes:",
            ]
        )
        for tpl in templates:
            ev_ref = ", ".join(tpl["suggestedEvidenceIds"])
            lines.append(f"  # item: {tpl['suggestedItemId']} | evidence: {ev_ref}")
            lines.append(f"  - id: {tpl['id']}")
            lines.append(f'    text: "{tpl["placeholderText"]}"')
            lines.append("    source: <monitoring-or-review-doc>")
            lines.append("    verifiedBy: <owner-or-tech-lead>")
            lines.append(f"    verifiedAt: {verified_date}")
        lines.append("```")

    if report.get("warnings"):
        lines.extend(["", "## 警告" if is_zh else "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in report["warnings"])

    lines.extend(["", "## 证据限制" if is_zh else "## Limitations", ""])
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines) + "\n"
