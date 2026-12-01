from __future__ import annotations

from typing import Any


def render_portfolio_summary_markdown(report: dict[str, Any]) -> str:
    """将 `portfolio-summary/v1` 渲染为可读 Markdown 汇总报告."""
    identity = report["identity"]
    scope = report["scope"]
    totals = report["totals"]
    difficulty = totals["difficulty"]
    structural = report["structuralObservation"]

    lines = [
        f"# Portfolio Contribution Summary: {report['portfolioName']}",
        "",
        "## Overview",
        "",
        f"- Canonical person: `{identity['canonicalName']}`",
        f"- GCA version / mode: `{report['gcaVersion']}` / `{report['mode']}`",
        f"- Snapshot ID: `{report['portfolioSnapshotId']}`",
        f"- Repositories: {scope['discoveredRepositories']} discovered, "
        f"{scope['matchedRepositories']} matched, {scope['failedRepositories']} failed",
        f"- Evidence span: {scope['firstAuthoredAt'] or 'N/A'} .. "
        f"{scope['lastAuthoredAt'] or 'N/A'}",
        "",
        "## Totals",
        "",
        f"- Commits: {totals['commits']} (delivered: {totals['deliveredCommits']}, "
        f"landed: {totals['landedCommits']}, released: {totals['releasedCommits']}, "
        f"authored-only: {totals['authoredOnlyCommits']}, merge: {totals['mergeCommits']})",
        f"- File changes: {totals['fileChangeRecords']} records "
        f"(+{totals['insertions']} / -{totals['deletions']})",
        f"- Work items: {totals['completedItems']} completed, {totals['pendingItems']} pending, "
        f"{totals['reworkItems']} rework, {totals['integrationItems']} integration",
        f"- Difficulty distribution: HIGH_RISK={difficulty['HIGH_RISK']}, "
        f"STANDARD={difficulty['STANDARD']}, ROUTINE={difficulty['ROUTINE']}, "
        f"COMPLEX={difficulty['COMPLEX']}",
        f"- Structural observation (non-scoring): "
        f"{structural['hotspotSignalRepositories']} hotspot repos, "
        f"{structural['couplingSignalRepositories']} coupling repos, "
        f"{structural['historicalBaselineBuilds']} historical baselines",
        "",
        "## Groups",
        "",
        "| Group | Repos | Commits | Delivered | Authored-Only | Completed | Pending | High Risk |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group in report["groups"]:
        lines.append(
            f"| {group['name']} | {group['repositories']} | {group['commits']} | "
            f"{group['deliveredCommits']} | {group['authoredOnlyCommits']} | "
            f"{group['completedItems']} | {group['pendingItems']} | {group['highRiskItems']} |"
        )

    lines.extend(
        [
            "",
            "## Repositories",
            "",
            "| Repo Key | Group | Branch | Commits | Delivered | Authored-Only | "
            "Completed | Pending |",
            "|---|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for repo in report["repositories"]:
        lines.append(
            f"| {repo['repoKey']} | {repo['group']} | {repo['branch']} | {repo['commits']} | "
            f"{repo['delivered']} | {repo['authoredOnly']} | {repo['completedItems']} | "
            f"{repo['pendingItems']} |"
        )

    capabilities = report.get("highConfidenceCapabilities", [])
    if capabilities:
        lines.extend(["", "## High-Confidence Capabilities", ""])
        for item in capabilities:
            lines.append(f"- `{item['capability']}`: {item['repositories']} repositories")

    if report.get("warnings"):
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in report["warnings"])

    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines) + "\n"


def render_portfolio_resume_markdown(report: dict[str, Any]) -> str:
    """将 `portfolio-resume/v1` 渲染为带 `<repoKey>:EV-xxx` 引用的人类可读简历."""
    is_zh = report.get("language") == "zh-CN"
    title = (
        f"# {report['person']['name']} 跨项目简历草稿"
        if is_zh
        else f"# Cross-Project Resume Draft: {report['person']['name']}"
    )
    role_heading = "## 求职方向" if is_zh else "## Target Role"
    summary_heading = "## 专业概述" if is_zh else "## Professional Summary"
    projects_heading = "## 项目经历" if is_zh else "## Project Experience"
    skills_heading = "## 代表性能力" if is_zh else "## Representative Capabilities"
    pending_heading = "## 待本人补充" if is_zh else "## Pending Self-Inputs"
    omitted_heading = "## 已省略声明" if is_zh else "## Omitted Claims"
    limits_heading = "## 证据限制" if is_zh else "## Limitations"

    lines = [
        title,
        "",
        role_heading,
        "",
        report["targetRole"] or ("未指定" if is_zh else "Not specified"),
        "",
        summary_heading,
        "",
        report["professionalSummary"],
        "",
        projects_heading,
        "",
    ]

    for group in report["projectGroups"]:
        lines.append(f"### {group['group']}")
        lines.append("")
        if is_zh:
            lines.append(
                f"覆盖 {group['repositories']} 个仓库, 共 {group['commits']} 条提交, "
                f"其中 {group['deliveredCommits']} 条已交付。"
            )
        else:
            lines.append(
                f"Covers {group['repositories']} repositories, {group['commits']} commits "
                f"({group['deliveredCommits']} delivered)."
            )
        lines.append("")
        for bullet in group["bullets"]:
            ev_text = "/".join(bullet["evidenceIds"]) if len(
                {ev.split(":", 1)[0] for ev in bullet["evidenceIds"]}
            ) == 1 else ", ".join(bullet["evidenceIds"])
            if "/" in ev_text:
                repo_prefix = bullet["evidenceIds"][0].split(":", 1)[0]
                ev_suffixes = "/".join(ev.split(":", 1)[1] for ev in bullet["evidenceIds"])
                ev_display = f"{repo_prefix}:{ev_suffixes}"
            else:
                ev_display = ", ".join(bullet["evidenceIds"])
            lines.append(
                f"- {bullet['text']} ({bullet['claimStrength']}) [Evidence: {ev_display}]"
            )
        lines.append("")

    if report.get("representativeSkills"):
        lines.extend([skills_heading, ""])
        for skill in report["representativeSkills"]:
            ev_list = ", ".join(skill["evidenceIds"][:6])
            lines.append(
                f"- `{skill['capability']}` ({skill['repositories']} repos) [Evidence: {ev_list}]"
            )
        lines.append("")

    if report.get("omittedClaims"):
        lines.extend([omitted_heading, ""])
        for omitted in report["omittedClaims"]:
            lines.append(f"- `{omitted['candidate']}`: {omitted['reasonCode']}")
        lines.append("")

    lines.extend([pending_heading, ""])
    lines.extend(f"- {item}" for item in report["pendingSelfInputs"])
    lines.extend(["", limits_heading, ""])
    lines.extend(f"- {item}" for item in report["limitations"])
    return "\n".join(lines) + "\n"
