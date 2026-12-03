from __future__ import annotations

from typing import Any


def render_insights_markdown(report: dict[str, Any], *, language: str | None = None) -> str:
    """将 `schemas/insights/v1.json` 报告渲染为中英双语 Markdown(observation-only, 零排名)."""
    effective_lang = str(language or report.get("language") or "zh-CN")
    is_zh = effective_lang.lower().startswith("zh")
    repo_name = str(report.get("repositoryName") or "repository")
    collab = report.get("collaboration") or {}
    ownership = report.get("ownership") or {}
    window = report.get("window") or {}

    lines: list[str] = []
    if is_zh:
        lines.append(f"# 工程协作与知识分布观察报告 — {repo_name}")
    else:
        lines.append(f"# Collaboration & Knowledge Ownership Insights — {repo_name}")
    lines.append("")
    since_text = window.get("since") or ("起始" if is_zh else "beginning")
    until_text = window.get("until") or ("当前" if is_zh else "present")
    lines.append(
        f"- {'观察窗口' if is_zh else 'Window'}: `{since_text}` -> `{until_text}`"
    )
    lines.append(
        f"- {'边界声明' if is_zh else 'Boundary'}: `observationOnly=true`, "
        "`automaticDifficultyPromotion=false`"
    )
    lines.append("")

    # 1. Collaboration & AI Co-authorship
    lines.append(
        "## 1. 协同署名与 AI 协同轨迹 (`collaboration-signals-v1`)"
        if is_zh
        else "## 1. Collaboration & AI Co-Authorship (`collaboration-signals-v1`)"
    )
    lines.append("")
    evaluated = int(collab.get("evaluatedLandedCommits", 0))
    coauthored = int(collab.get("coauthoredCommits", 0))
    coauthored_pct = float(collab.get("coauthoredRatio", 0.0)) * 100.0
    ai_commits = int(collab.get("aiAssistedCommits", 0))
    ai_pct = float(collab.get("aiAssistedRatio", 0.0)) * 100.0
    human_coauthored = int(collab.get("humanCoauthoredCommits", 0))
    reviewed = int(collab.get("reviewedByCommits", 0))
    signed_off = int(collab.get("signedOffCommits", 0))

    if is_zh:
        lines.append(f"- 已落地非 merge 提交数: **{evaluated}**")
        lines.append(
            "- 含共同署名 (`Co-authored-by` / `Assisted-by`) 提交: "
            f"**{coauthored}** ({coauthored_pct:.1f}%)"
        )
        lines.append(f"- 含 AI Coding Agent 署名提交: **{ai_commits}** ({ai_pct:.1f}%)")
        lines.append(
            f"- 人类结对/协作署名提交: **{human_coauthored}** "
            f"(涉及 {int(collab.get('distinctHumanCoauthors', 0))} 位去重人类协作者)"
        )
        lines.append(f"- 含 `Reviewed-by`: **{reviewed}** · 含 `Signed-off-by`: **{signed_off}**")
    else:
        lines.append(f"- Evaluated landed non-merge commits: **{evaluated}**")
        lines.append(
            "- Co-authored commits (`Co-authored-by` / `Assisted-by`): "
            f"**{coauthored}** ({coauthored_pct:.1f}%)"
        )
        lines.append(f"- AI-assisted commits: **{ai_commits}** ({ai_pct:.1f}%)")
        lines.append(
            f"- Human co-authored commits: **{human_coauthored}** "
            f"({int(collab.get('distinctHumanCoauthors', 0))} distinct human co-authors)"
        )
        lines.append(
            f"- `Reviewed-by` commits: **{reviewed}** · `Signed-off-by` commits: **{signed_off}**"
        )

    ai_tools = collab.get("aiTools") or {}
    if ai_tools:
        lines.append("")
        lines.append("### AI 工具署名分布" if is_zh else "### Attributed AI Agents")
        lines.append("")
        for tool_name, count in sorted(ai_tools.items(), key=lambda kv: (-int(kv[1]), kv[0])):
            lines.append(f"- `{tool_name}`: {int(count)}")
    lines.append("")

    # 2. Bus Factor & Knowledge Silos
    lines.append(
        "## 2. Bus Factor 与知识孤岛观察 (`ownership-signals-v1`)"
        if is_zh
        else "## 2. Bus Factor & Knowledge Silos (`ownership-signals-v1`)"
    )
    lines.append("")
    repo_bf = int(ownership.get("repositoryBusFactor", 0))
    distinct_contribs = int(ownership.get("distinctContributors", 0))
    total_mods = int(ownership.get("totalModules", 0))
    silo_mods = int(ownership.get("knowledgeSiloModules", 0))
    silo_pct = float(ownership.get("siloRatio", 0.0)) * 100.0
    if is_zh:
        lines.append(
            f"- 仓库级 Bus Factor (50% 覆盖最小人数): **{repo_bf}** "
            f"(活跃贡献者 {distinct_contribs} 人)"
        )
        lines.append(
            f"- 模块总数: **{total_mods}** · "
            f"知识孤岛模块 (`busFactor=1` 且提交 ≥ 3): **{silo_mods}** ({silo_pct:.1f}%)"
        )
    else:
        lines.append(
            f"- Repository Bus Factor (50% coverage): **{repo_bf}** "
            f"({distinct_contribs} distinct contributors)"
        )
        lines.append(
            f"- Total modules: **{total_mods}** · "
            f"Knowledge silo modules (`busFactor=1`, commits >= 3): "
            f"**{silo_mods}** ({silo_pct:.1f}%)"
        )
    lines.append("")

    modules = ownership.get("modules") or []
    if modules:
        if is_zh:
            lines.append(
                "| 模块 | 已落地提交 | 贡献者数 | Bus Factor | 主占比 | 知识孤岛 | 风险级别 |"
            )
        else:
            lines.append(
                "| Module | Landed Commits | Contributors | Bus Factor | Top Share | Silo | Risk |"
            )
        lines.append("| --- | ---: | ---: | ---: | ---: | :---: | :---: |")
        for mod in modules:
            yes_lbl = "是" if is_zh else "Yes"
            no_lbl = "否" if is_zh else "No"
            silo_mark = yes_lbl if mod.get("isKnowledgeSilo") else no_lbl
            lines.append(
                f"| `{mod['module']}` | {int(mod['landedCommits'])} | "
                f"{int(mod['distinctContributors'])} | {int(mod['busFactor'])} | "
                f"{float(mod['topShareRatio']) * 100.0:.1f}% | {silo_mark} | `{mod['riskLevel']}` |"
            )
        lines.append("")

    churn = report.get("churn") or {}
    if churn:
        lines.append(
            "## 3. 代码短期返工与稳定交付率观察 (`churn-signals-v1`)"
            if is_zh
            else "## 3. Short-Term Code Churn & Stability (`churn-signals-v1`)"
        )
        lines.append("")
        w_days = int(churn.get("churnWindowDays", 14))
        touches = int(churn.get("evaluatedFileTouches", 0))
        churn_touches = int(churn.get("shortTermChurnTouches", 0))
        churn_pct = float(churn.get("churnRatio", 0.0)) * 100.0
        stable_pct = float(churn.get("stableDeliveryRatio", 1.0)) * 100.0
        if is_zh:
            lines.append(
                f"- 观察窗口: **{w_days} 天** · 文件改动总次数: **{touches}** · "
                f"短期返工次数: **{churn_touches}** ({churn_pct:.1f}%) · "
                f"稳定交付率: **{stable_pct:.1f}%**"
            )
        else:
            lines.append(
                f"- Window: **{w_days}d** · File touches: **{touches}** · "
                f"Short-term churn touches: **{churn_touches}** ({churn_pct:.1f}%) · "
                f"Stable delivery ratio: **{stable_pct:.1f}%**"
            )
        hot_paths = churn.get("hotChurnPaths") or []
        if hot_paths:
            lines.append("")
            for item in hot_paths[:10]:
                lines.append(
                    f"- `{item['path']}`: {int(item['shortTermChurnTouches'])}/"
                    f"{int(item['totalTouches'])} ({float(item['churnRatio']) * 100.0:.1f}%)"
                )
        lines.append("")

    gaps = report.get("gaps") or []
    if gaps:
        lines.append("## 观察局限 (Gaps)" if is_zh else "## Observation Gaps")
        lines.append("")
        for gap in gaps:
            lines.append(f"- {gap}")
        lines.append("")

    disclaimers = report.get("disclaimers") or []
    if disclaimers:
        lines.append("## 边界声明" if is_zh else "## Guardrails & Disclaimers")
        lines.append("")
        for note in disclaimers:
            lines.append(f"- {note}")
        lines.append("")

    return "\n".join(lines)
