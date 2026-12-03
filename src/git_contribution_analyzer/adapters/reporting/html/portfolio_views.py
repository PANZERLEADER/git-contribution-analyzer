from __future__ import annotations

from typing import Any

from git_contribution_analyzer.adapters.reporting.html.common import (
    _BarItem,
    _esc,
    _KpiCard,
    _render_ev_badges,
    _render_filter_bar,
    _render_kpi_grid,
    _render_limitations,
    _render_svg_bar_chart,
    _safe_repo_name,
)


def _build_portfolio_summary_body(
    report: dict[str, Any],
    *,
    is_zh: bool,
    evidence_index: dict[str, Any],
) -> tuple[str, str, list[str], str]:
    identity = report["identity"]
    scope = report["scope"]
    totals = report["totals"]
    diff = totals["difficulty"]
    structural = report["structuralObservation"]

    title = (
        f"跨仓贡献汇总 - {report['portfolioName']}"
        if is_zh
        else f"Portfolio Summary - {report['portfolioName']}"
    )
    subtitle = (
        f"{identity['canonicalName']} | {scope.get('firstAuthoredAt') or 'N/A'} .. "
        f"{scope.get('lastAuthoredAt') or 'N/A'}"
    )
    pills = [
        f"GCA {report.get('gcaVersion', '')}",
        str(report.get("mode", "deterministic-no-llm")),
        f"Repos {scope['matchedRepositories']}/{scope['discoveredRepositories']}",
    ]

    cards = [
        _KpiCard(
            "总提交数" if is_zh else "Total Commits",
            str(totals["commits"]),
            f"Merge: {totals['mergeCommits']}",
        ),
        _KpiCard(
            "已交付提交" if is_zh else "Delivered",
            str(totals["deliveredCommits"]),
            f"LANDED {totals['landedCommits']} / RELEASED {totals['releasedCommits']}",
            tone="good",
        ),
        _KpiCard(
            "未合并提交" if is_zh else "Authored-Only",
            str(totals["authoredOnlyCommits"]),
            "Unmerged branches" if not is_zh else "未合入默认分支",
            tone="warn" if totals["authoredOnlyCommits"] > 0 else "neutral",
        ),
        _KpiCard(
            "已完成工作项" if is_zh else "Completed Items",
            str(totals["completedItems"]),
            f"HIGH_RISK {diff['HIGH_RISK']} / COMPLEX {diff['COMPLEX']}",
            tone="good",
        ),
        _KpiCard(
            "待跟进工作项" if is_zh else "Pending Items",
            str(totals["pendingItems"]),
            f"Rework {totals['reworkItems']} / Integration {totals['integrationItems']}",
            tone="warn" if totals["pendingItems"] > 0 else "neutral",
        ),
    ]

    group_bars = [
        _BarItem(
            label=str(g["name"]),
            value=int(g["commits"]),
            secondary=int(g["deliveredCommits"]),
            detail=f"{g['commits']} commits ({g['completedItems']} completed)",
        )
        for g in report.get("groups", [])
    ]
    diff_bars = [
        _BarItem("HIGH_RISK", int(diff["HIGH_RISK"])),
        _BarItem("COMPLEX", int(diff["COMPLEX"])),
        _BarItem("STANDARD", int(diff["STANDARD"])),
        _BarItem("ROUTINE", int(diff["ROUTINE"])),
    ]

    groups = [str(r["group"]) for r in report.get("repositories", [])]
    repo_rows: list[str] = []
    for repo in report.get("repositories", []):
        rk = str(repo["repoKey"])
        grp = str(repo["group"])
        evidence_index[rk] = {
            "repoKey": rk,
            "group": grp,
            "branch": repo.get("branch"),
            "commits": repo.get("commits"),
            "delivered": repo.get("delivered"),
            "authoredOnly": repo.get("authoredOnly"),
            "completedItems": repo.get("completedItems"),
            "pendingItems": repo.get("pendingItems"),
        }
        repo_rows.append(
            f'<tr data-filterable="1" data-group="{_esc(grp)}" '
            f'data-search="{_esc(rk)} {_esc(grp)} {_esc(repo.get("branch", ""))}">'
            f'<td><strong>{_esc(rk)}</strong></td>'
            f'<td><span class="tag">{_esc(grp)}</span></td>'
            f"<td>{_esc(repo.get('branch', ''))}</td>"
            f'<td class="num">{repo["commits"]}</td>'
            f'<td class="num">{repo["delivered"]}</td>'
            f'<td class="num">{repo["authoredOnly"]}</td>'
            f'<td class="num">{repo["completedItems"]}</td>'
            f'<td class="num">{repo["pendingItems"]}</td>'
            "</tr>"
        )

    obs_text = (
        f"结构信号观察 (仅观察, 不影响难度/排名/简历): "
        f"热点仓库 {structural['hotspotSignalRepositories']}, "
        f"耦合仓库 {structural['couplingSignalRepositories']}, "
        f"历史基线 {structural['historicalBaselineBuilds']}."
        if is_zh
        else (
            f"Structural observation (observation-only, non-scoring): "
            f"{structural['hotspotSignalRepositories']} hotspot repos, "
            f"{structural['couplingSignalRepositories']} coupling repos, "
            f"{structural['historicalBaselineBuilds']} historical baselines."
        )
    )

    body = "\n".join(
        [
            _render_kpi_grid(cards),
            _render_svg_bar_chart(
                "分组交付分布" if is_zh else "Commits by Group",
                group_bars,
                primary_label="Total Commits" if not is_zh else "总提交",
                secondary_label="Delivered" if not is_zh else "已交付",
            ),
            _render_svg_bar_chart(
                "难度分布" if is_zh else "Difficulty Distribution",
                diff_bars,
            ),
            f'<section class="section"><div class="notice">{_esc(obs_text)}</div></section>',
            '<section class="section">'
            f'<h2>{"仓库明细" if is_zh else "Repository Breakdown"}</h2>'
            f"{_render_filter_bar(groups, is_zh=is_zh)}"
            '<div class="table-wrap"><table><thead><tr>'
            f'<th>{"仓库" if is_zh else "Repo Key"}</th>'
            f'<th>{"分组" if is_zh else "Group"}</th>'
            f'<th>{"分支" if is_zh else "Branch"}</th>'
            f'<th class="num">{"提交" if is_zh else "Commits"}</th>'
            f'<th class="num">{"已交付" if is_zh else "Delivered"}</th>'
            f'<th class="num">{"未合并" if is_zh else "Authored-Only"}</th>'
            f'<th class="num">{"已完成" if is_zh else "Completed"}</th>'
            f'<th class="num">{"待跟进" if is_zh else "Pending"}</th>'
            "</tr></thead>"
            f'<tbody>{"".join(repo_rows)}</tbody></table></div></section>',
            _render_limitations(
                report.get("limitations", ()),
                report.get("warnings", ()),
                is_zh=is_zh,
            ),
        ]
    )
    return title, subtitle, pills, body



def _build_portfolio_resume_body(
    report: dict[str, Any],
    *,
    is_zh: bool,
    evidence_index: dict[str, Any],
) -> tuple[str, str, list[str], str]:
    person_name = str(report["person"]["name"])
    title = (
        f"{person_name} 跨项目简历草稿"
        if is_zh
        else f"Cross-Project Resume Draft - {person_name}"
    )
    default_role = "未指定目标岗位" if is_zh else "Target role not set"
    subtitle = str(report.get("targetRole") or default_role)
    groups_data = report.get("projectGroups", [])
    total_bullets = sum(len(g.get("bullets", [])) for g in groups_data)
    pills = [
        f"Style: {report.get('style', 'star')}",
        f"Groups: {len(groups_data)}",
        f"Bullets: {total_bullets}",
    ]

    cards = [
        _KpiCard("项目分组" if is_zh else "Project Groups", str(len(groups_data))),
        _KpiCard(
            "证据要点" if is_zh else "Evidence-Backed Bullets",
            str(total_bullets),
            tone="good",
        ),
        _KpiCard(
            "代表性能力" if is_zh else "Capabilities",
            str(len(report.get("skills", []))),
        ),
        _KpiCard(
            "待本人补充" if is_zh else "Pending Self-Inputs",
            str(len(report.get("pendingSelfInputs", []))),
            tone="warn" if report.get("pendingSelfInputs") else "neutral",
        ),
    ]

    group_names = [str(g["group"]) for g in groups_data]
    group_sections: list[str] = []
    for grp_obj in groups_data:
        grp = str(grp_obj["group"])
        bullet_html: list[str] = []
        for bullet in grp_obj.get("bullets", []):
            ev_ids = list(bullet.get("evidenceIds", []))
            for ev in ev_ids:
                evidence_index[ev] = {
                    "evidenceId": ev,
                    "group": grp,
                    "repoKeys": bullet.get("repoKeys", []),
                    "claimType": bullet.get("claimType"),
                    "text": bullet.get("text"),
                }
            search_blob = f"{grp} {bullet.get('text', '')} {' '.join(ev_ids)}"
            bullet_html.append(
                f'<li class="item-card" data-filterable="1" data-group="{_esc(grp)}" '
                f'data-search="{_esc(search_blob)}">'
                f'<div>{_esc(bullet.get("text", ""))}</div>'
                f"{_render_ev_badges(ev_ids)}"
                "</li>"
            )
        group_sections.append(
            f'<div style="margin-bottom:16px;"><h3>{_esc(grp)}</h3>'
            f'<ul class="item-list">{"".join(bullet_html)}</ul></div>'
        )

    exp_heading = (
        "项目经历 (点击证据标签可核验)" if is_zh else "Project Experience (Click EV Badges)"
    )
    body = "\n".join(
        [
            _render_kpi_grid(cards),
            '<section class="section">'
            f'<h2>{"专业概述" if is_zh else "Professional Summary"}</h2>'
            f'<p>{_esc(report.get("professionalSummary", ""))}</p></section>',
            '<section class="section">'
            f"<h2>{exp_heading}</h2>"
            f"{_render_filter_bar(group_names, is_zh=is_zh)}"
            f'{"".join(group_sections)}</section>',
            _render_limitations(
                report.get("limitations", ()),
                report.get("warnings", ()),
                is_zh=is_zh,
            ),
        ]
    )
    return title, subtitle, pills, body


def _build_single_repo_body(
    report: dict[str, Any],
    *,
    is_zh: bool,
    include_email: bool,
    evidence_index: dict[str, Any],
) -> tuple[str, str, list[str], str]:
    report_type = str(report.get("reportType") or "PERSON")
    for entry in report.get("evidence", []):
        ev_id = str(entry.get("id") or "")
        if ev_id:
            evidence_index[ev_id] = {
                "id": ev_id,
                "type": entry.get("type"),
                "summary": entry.get("summary"),
                "commitHashes": entry.get("commitHashes", []),
                "paths": entry.get("paths", []),
            }

    if report_type == "WORK_ASSESSMENT":
        workload = report.get("workloadSummary") or {}
        diff = report.get("difficultyDistribution") or {}
        subjects = report.get("subjects") or []
        subject_name = (
            str(subjects[0]["person"]["name"])
            if len(subjects) == 1
            else f"{len(subjects)} contributors"
        )
        title = (
            f"工作量与难度评估 - {subject_name}"
            if is_zh
            else f"Work Assessment - {subject_name}"
        )
        subtitle = f"Scope: {report.get('scopeType', 'PERSON')}"
        pills = [f"Report: {report_type}", f"Schema: {report.get('schemaVersion', '2.0')}"]
        cards = [
            _KpiCard(
                "已完成项" if is_zh else "Completed Items",
                str(workload.get("completedItems", 0)),
                tone="good",
            ),
            _KpiCard(
                "待跟进项" if is_zh else "Pending Items",
                str(workload.get("pendingItems", 0)),
                tone="warn" if workload.get("pendingItems", 0) else "neutral",
            ),
            _KpiCard("返工项" if is_zh else "Rework Items", str(workload.get("reworkItems", 0))),
            _KpiCard(
                "集成合并项" if is_zh else "Integration Items",
                str(workload.get("integrationItems", 0)),
            ),
        ]
        diff_bars = [
            _BarItem(level, int(diff.get(level, 0)))
            for level in ("HIGH_RISK", "COMPLEX", "STANDARD", "ROUTINE")
        ]
        item_cards: list[str] = []
        for subj in subjects:
            pname = str(subj["person"]["name"])
            for ia in subj.get("itemAssessments", []):
                ev_ids = list(ia.get("evidenceIds", []))
                d_level = str((ia.get("difficulty") or {}).get("level") or "ROUTINE")
                s_band = str((ia.get("size") or {}).get("band") or "S")
                bucket = str(ia.get("completionBucket") or "")
                item_id = str(ia.get("contributionItemId") or "")
                search_blob = f"{pname} {item_id} {bucket} {d_level} {' '.join(ev_ids)}"
                item_cards.append(
                    f'<li class="item-card" data-filterable="1" data-group="{_esc(bucket)}" '
                    f'data-search="{_esc(search_blob)}">'
                    f'<div class="item-head"><span class="item-title">'
                    f"{_esc(item_id)} ({_esc(pname)})</span>"
                    f'<div><span class="tag">{_esc(bucket)}</span> '
                    f'<span class="tag">{_esc(d_level)}</span> '
                    f'<span class="tag">{_esc(s_band)}</span></div></div>'
                    f"{_render_ev_badges(ev_ids)}</li>"
                )
        diff_title = "难度分布" if is_zh else "Difficulty Distribution"
        body = "\n".join(
            [
                _render_kpi_grid(cards),
                _render_svg_bar_chart(diff_title, diff_bars),
                '<section class="section">'
                f'<h2>{"工作项评估明细" if is_zh else "Work Item Assessments"}</h2>'
                f"{_render_filter_bar(['COMPLETED', 'PENDING', 'REWORK'], is_zh=is_zh)}"
                f'<ul class="item-list">{"".join(item_cards)}</ul></section>',
                _render_limitations(
                    report.get("limitations", ()),
                    report.get("warnings", ()),
                    is_zh=is_zh,
                ),
            ]
        )
        return title, subtitle, pills, body

    if report_type == "RESUME":
        person = report.get("person") or {}
        pname = str(person.get("name") or "Candidate")
        title = f"{pname} 个人简历草稿" if is_zh else f"Resume Draft - {pname}"
        default_single_role = "未指定岗位" if is_zh else "Target role not set"
        subtitle = str(report.get("targetRole") or default_single_role)
        bullets = report.get("experienceBullets") or []
        pills = [f"Report: {report_type}", f"Bullets: {len(bullets)}"]
        bullet_cards: list[str] = []
        for b in bullets:
            ev_ids = list(b.get("evidenceIds", []))
            search_blob = f"{b.get('text', '')} {' '.join(ev_ids)}"
            bullet_cards.append(
                f'<li class="item-card" data-filterable="1" data-group="bullet" '
                f'data-search="{_esc(search_blob)}">'
                f'<div>{_esc(b.get("text", ""))}</div>'
                f"{_render_ev_badges(ev_ids)}</li>"
            )
        body = "\n".join(
            [
                '<section class="section">'
                f'<h2>{"专业概述" if is_zh else "Professional Summary"}</h2>'
                f'<p>{_esc(report.get("professionalSummary", ""))}</p></section>',
                '<section class="section">'
                f'<h2>{"经历要点" if is_zh else "Experience Bullets"}</h2>'
                f"{_render_filter_bar([], is_zh=is_zh)}"
                f'<ul class="item-list">{"".join(bullet_cards)}</ul></section>',
                _render_limitations(
                    report.get("limitations", ()),
                    report.get("warnings", ()),
                    is_zh=is_zh,
                ),
            ]
        )
        return title, subtitle, pills, body

    # Generic PERSON / PROJECT fallback
    summary = report.get("summary") or {}
    if report_type == "PROJECT":
        repo_name = _safe_repo_name(report.get("repository"))
        title = f"项目贡献报告 - {repo_name}" if is_zh else f"Project Report - {repo_name}"
        subtitle = f"Contributors: {summary.get('people', 0)}"
    else:
        person = report.get("person") or {}
        pname = str(person.get("name") or "Contributor")
        title = f"个人贡献报告 - {pname}" if is_zh else f"Contribution Report - {pname}"
        subtitle = str(person.get("email", "")) if include_email else "Deterministic Git Evidence"
    pills = [f"Report: {report_type}"]
    cards = [
        _KpiCard("提交数" if is_zh else "Commits", str(summary.get("commits", 0))),
        _KpiCard("变更文件" if is_zh else "Files Changed", str(summary.get("filesChanged", 0))),
        _KpiCard(
            "新增/删除行" if is_zh else "Insertions / Deletions",
            f"+{summary.get('insertions', 0)} / -{summary.get('deletions', 0)}",
        ),
    ]
    item_cards = []
    for item in report.get("contributionItems", []):
        ev_ids = list(item.get("evidenceIds", []))
        search_blob = f"{item.get('id', '')} {item.get('title', '')} {' '.join(ev_ids)}"
        item_cards.append(
            f'<li class="item-card" data-filterable="1" data-group="item" '
            f'data-search="{_esc(search_blob)}">'
            f'<div class="item-head"><span class="item-title">'
            f"{_esc(item.get('id', ''))} - {_esc(item.get('title', ''))}</span>"
            f'<span class="tag">{_esc(item.get("confidence", ""))}</span></div>'
            f"{_render_ev_badges(ev_ids)}</li>"
        )
    body = "\n".join(
        [
            _render_kpi_grid(cards),
            '<section class="section">'
            f'<h2>{"贡献工作项" if is_zh else "Contribution Items"}</h2>'
            f"{_render_filter_bar([], is_zh=is_zh)}"
            f'<ul class="item-list">{"".join(item_cards)}</ul></section>',
            _render_limitations(
                report.get("limitations", ()),
                report.get("warnings", ()),
                is_zh=is_zh,
            ),
        ]
    )
    return title, subtitle, pills, body


