from __future__ import annotations

from typing import Any

from git_contribution_analyzer.adapters.reporting.html.common import (
    _BarItem,
    _esc,
    _KpiCard,
    _render_ev_badges,
    _render_filter_bar,
    _render_kpi_grid,
    _render_svg_bar_chart,
)
from git_contribution_analyzer.adapters.reporting.spotlight_svg import render_spotlight_svg
from git_contribution_analyzer.adapters.reporting.wrapped_svg import render_wrapped_svg


def _build_wrapped_body(
    report: dict[str, Any],
    *,
    is_zh: bool,
    evidence_index: dict[str, Any],
) -> tuple[str, str, list[str], str]:
    privacy = str(report.get("privacyMode") or "public")
    period = report.get("period") or {}
    period_label = str(period.get("label") or "")
    scope = report.get("scope") or {}
    scope_name = str(scope.get("name") or "")
    person_name = str((report.get("person") or {}).get("displayName") or "Engineer")
    summary = report.get("summary") or {}
    rate_pct = f"{round(float(summary.get('deliveryRate', 0.0)) * 100)}%"

    title = (
        f"{period_label} 反水分工程画像 - {person_name}"
        if is_zh
        else f"{period_label} Engineering Wrapped - {person_name}"
    )
    subtitle = (
        f"{scope_name} · {period.get('since', '')[:10]} ~ {period.get('until', '')[:10]}"
        if is_zh
        else f"{scope_name} · {period.get('since', '')[:10]} to {period.get('until', '')[:10]}"
    )
    pills = [
        f"privacy: {privacy}",
        f"{scope.get('mode', 'REPOSITORY')} "
        f"({scope.get('matchedRepositories', 0)}/{scope.get('repositories', 1)})",
        f"rule: {report.get('ruleVersion', 'wrapped-rules-v1')}",
    ]

    share_svg = render_wrapped_svg(
        report,
        language="zh-CN" if is_zh else "en-US",
        theme="dark",
    )
    cards = [
        _KpiCard(
            "已交付提交" if is_zh else "Delivered Commits",
            str(summary.get("deliveredCommits", 0)),
            (
                f"LANDED {summary.get('landedCommits', 0)} · "
                f"RELEASED {summary.get('releasedCommits', 0)}"
            ),
            tone="good",
        ),
        _KpiCard(
            "已剔除水分提交" if is_zh else "Excluded Noise",
            str(
                int(summary.get("authoredOnlyExcluded", 0))
                + int(summary.get("revertedExcluded", 0))
            ),
            (
                f"未合入 {summary.get('authoredOnlyExcluded', 0)} · "
                f"回滚 {summary.get('revertedExcluded', 0)}"
            )
            if is_zh
            else (
                f"unmerged {summary.get('authoredOnlyExcluded', 0)} · "
                f"reverted {summary.get('revertedExcluded', 0)}"
            ),
            tone="warn",
        ),
        _KpiCard(
            "完成工作簇" if is_zh else "Shipped Work Items",
            str(summary.get("completedItems", 0)),
            f"高难度 {summary.get('highDifficultyItems', 0)} · 交付率 {rate_pct}"
            if is_zh
            else f"Complex/High-Risk {summary.get('highDifficultyItems', 0)} · {rate_pct} landed",
            tone="good",
        ),
        _KpiCard(
            "已核验成果" if is_zh else "Verified Outcomes",
            str(summary.get("verifiedOutcomes", 0)),
            f"活跃 {summary.get('activeMonths', 0)} 个月"
            if is_zh
            else f"{summary.get('activeMonths', 0)} active months",
        ),
    ]

    rhythm_bars = [
        _BarItem(
            label=str(point.get("month", "")),
            value=int(point.get("deliveredCommits", 0)),
            detail=f"{point.get('completedItems', 0)} items",
        )
        for point in (report.get("monthlyRhythm") or [])
    ]
    diff_bars = [
        _BarItem(
            label=str(entry.get("label", "")),
            value=int(entry.get("count", 0)),
            detail=f"{entry.get('count', 0)}",
        )
        for entry in (report.get("difficultyBreakdown") or [])
    ]

    milestones = report.get("topMilestones") or []
    milestone_cards: list[str] = []
    for item in milestones:
        ev_ids = [str(ev) for ev in item.get("evidenceIds", [])]
        for ev in ev_ids:
            evidence_index[ev] = {
                "evidenceId": ev,
                "repoLabel": item.get("repoLabel"),
                "title": item.get("title"),
                "commits": item.get("commits"),
                "difficulty": item.get("difficulty"),
                "size": item.get("size"),
            }
        diff = str(item.get("difficulty") or "")
        diff_badge = f'<span class="tag">{_esc(diff)}</span> ' if diff else ""
        milestone_cards.append(
            '<li class="item-card">'
            '<div class="item-head">'
            f'<span class="item-title">{_esc(item.get("title", ""))}</span>'
            f'<div>{diff_badge}<span class="tag">{_esc(item.get("repoLabel", ""))}</span> '
            f'<span class="tag">{item.get("commits", 1)} commits</span></div>'
            "</div>"
            f"{_render_ev_badges(ev_ids)}"
            "</li>"
        )

    if milestone_cards:
        milestones_section = (
            '<section class="section">'
            f'<h2>{"代表性已交付里程碑" if is_zh else "Top Shipped Milestones"}</h2>'
            f'<ul class="item-list">{chr(10).join(milestone_cards)}</ul>'
            "</section>"
        )
    elif privacy == "strict":
        milestones_section = (
            '<section class="section">'
            f'<h2>{"严格匿名模式已启用" if is_zh else "Strict Anonymization Active"}</h2>'
            '<p class="subtitle">'
            + (
                (
                    "已自动隐藏仓库名、提交标题、原始 Evidence ID 与成果正文, "
                    "仅保留去重后的统计节奏与难度画像, 可直接公开分享。"
                )
                if is_zh
                else (
                    "Repository names, milestone titles, raw evidence IDs, and outcome text are "
                    "redacted so aggregate rhythms can be shared safely from private repositories."
                )
            )
            + "</p></section>"
        )
    else:
        milestones_section = ""

    embed_snippet = "![Engineering Wrapped](./wrapped.svg)"
    share_hint = (
        '<section class="section">'
        f'<h2>{"可分享 SVG 卡片预览" if is_zh else "Shareable SVG Card Preview"}</h2>'
        f'<div class="share-card-frame">{share_svg}</div>'
        '<p class="subtitle" style="margin-top:12px">'
        + (
            "导出 SVG 后可直接嵌入 GitHub Profile README、博客或社交动态:"
            if is_zh
            else "Export with <code>--format svg</code> to embed in your GitHub Profile README:"
        )
        + f" <code>{_esc(embed_snippet)}</code></p>"
        "</section>"
    )

    disclaimers = "".join(f"<li>{_esc(d)}</li>" for d in report.get("disclaimers", []))
    body = "\n".join(
        [
            share_hint,
            _render_kpi_grid(cards),
            _render_svg_bar_chart(
                "月度已交付节奏" if is_zh else "Monthly Delivery Rhythm",
                rhythm_bars,
                primary_label="已交付提交" if is_zh else "Delivered Commits",
            ),
            _render_svg_bar_chart(
                "工程难度构成" if is_zh else "Engineering Difficulty Profile",
                diff_bars,
                primary_label="工作簇" if is_zh else "Work Items",
            ),
            milestones_section,
            '<section class="section">'
            f'<h2>{"隐私与口径声明" if is_zh else "Privacy & Methodology Boundaries"}</h2>'
            f'<ul class="footer-limits">{disclaimers}</ul>'
            "</section>",
        ]
    )
    return title, subtitle, pills, body


def _build_spotlight_body(
    report: dict[str, Any],
    *,
    is_zh: bool,
    evidence_index: dict[str, Any],
) -> tuple[str, str, list[str], str]:
    repo_name = str(report.get("repositoryName") or "repository")
    rel_range = report.get("releaseRange") or {}
    range_label = str(rel_range.get("label") or "")
    summary = report.get("summary") or {}

    title = (
        f"{repo_name} · 发版工程聚焦 ({range_label})"
        if is_zh
        else f"{repo_name} · Release Spotlight ({range_label})"
    )
    subtitle = (
        "确定性发版里程碑与字母序贡献致谢 (绝不包含个人排名与代码量对比)"
        if is_zh
        else (
            "Deterministic release milestones and alphabetical contributor acknowledgments "
            "(zero rankings or LOC leaderboards)"
        )
    )
    pills = [
        f"range: {range_label}",
        f"commits: {rel_range.get('commitsInRange', 0)}",
        f"rule: {report.get('ruleVersion', 'spotlight-rules-v1')}",
    ]

    card_svg = render_spotlight_svg(
        report,
        language="zh-CN" if is_zh else "en-US",
        theme="dark",
    )
    cards = [
        _KpiCard(
            "已交付提交" if is_zh else "Delivered Commits",
            str(summary.get("deliveredCommits", 0)),
            f"已发布标记 {summary.get('releasedCommits', 0)}"
            if is_zh
            else f"{summary.get('releasedCommits', 0)} release-tagged",
            tone="good",
        ),
        _KpiCard(
            "交付工作簇" if is_zh else "Shipped Work Items",
            str(summary.get("completedItems", 0)),
            f"高复杂度/高风险 {summary.get('highDifficultyItems', 0)}"
            if is_zh
            else f"{summary.get('highDifficultyItems', 0)} complex/high-risk",
            tone="good",
        ),
        _KpiCard(
            "触及模块" if is_zh else "Areas Touched",
            str(summary.get("areasTouched", 0)),
            "基于真实路径归属" if is_zh else "Deterministic path mapping",
        ),
        _KpiCard(
            "参与贡献者" if is_zh else "Contributors",
            str(summary.get("contributors", 0)),
            "按字母序致谢 · 零排名" if is_zh else "Alphabetical · Unranked",
        ),
    ]

    areas = report.get("areaBreakdown") or []
    area_bars = [
        _BarItem(
            label=str(entry.get("name", "")),
            value=int(entry.get("commits", 0)),
            detail=f"{entry.get('items', 0)} items",
        )
        for entry in areas
    ]

    highlights = report.get("highlights") or []
    filter_groups = sorted({str(item.get("area") or "root") for item in highlights})
    hl_cards: list[str] = []
    for item in highlights:
        area = str(item.get("area") or "root")
        ev_ids = [str(ev) for ev in item.get("evidenceIds", [])]
        for ev in ev_ids:
            evidence_index[ev] = {
                "evidenceId": ev,
                "itemId": item.get("itemId"),
                "area": area,
                "title": item.get("title"),
                "commits": item.get("commits"),
                "difficulty": item.get("difficulty"),
                "size": item.get("size"),
            }
        diff = str(item.get("difficulty") or "")
        size = str(item.get("size") or "")
        diff_badge = f'<span class="tag">{_esc(diff)}</span> ' if diff else ""
        size_badge = f'<span class="tag">{_esc(size)}</span> ' if size else ""
        search_blob = f"{area} {item.get('title', '')} {' '.join(ev_ids)}"
        hl_cards.append(
            f'<li class="item-card" data-filterable="1" data-group="{_esc(area)}" '
            f'data-search="{_esc(search_blob)}">'
            '<div class="item-head">'
            f'<span class="item-title">{_esc(item.get("title", ""))}</span>'
            f'<div>{diff_badge}{size_badge}<span class="tag">{_esc(area)}</span> '
            f'<span class="tag">{item.get("commits", 1)} commits</span></div>'
            "</div>"
            f"{_render_ev_badges(ev_ids)}"
            "</li>"
        )

    highlights_html = (
        f'<ul class="item-list">{chr(10).join(hl_cards)}</ul>'
        if hl_cards
        else (
            '<p class="subtitle">当前发版区间暂无已交付工作项。</p>'
            if is_zh
            else '<p class="subtitle">No delivered work items in this release window.</p>'
        )
    )

    contributors = report.get("contributors") or []
    ack_chips = "".join(
        '<div class="ack-chip">'
        f'<strong>{_esc(c.get("name", ""))}</strong>'
        f'<small>{_esc(", ".join(c.get("areas", [])))}</small>'
        "</div>"
        for c in contributors
    )
    ack_html = (
        f'<div class="ack-grid">{ack_chips}</div>'
        if ack_chips
        else (
            '<p class="subtitle">当前区间暂无贡献者记录。</p>'
            if is_zh
            else '<p class="subtitle">No contributors recorded in this release window.</p>'
        )
    )

    disclaimers = "".join(f"<li>{_esc(d)}</li>" for d in report.get("disclaimers", []))
    body = "\n".join(
        [
            '<section class="section">'
            f'<h2>{"发版摘要卡片" if is_zh else "Release Spotlight Card"}</h2>'
            f'<div class="share-card-frame">{card_svg}</div>'
            "</section>",
            _render_kpi_grid(cards),
            _render_svg_bar_chart(
                "模块演进分布" if is_zh else "Areas Touched",
                area_bars,
                primary_label="提交数" if is_zh else "Commits",
            ),
            '<section class="section">'
            f'<h2>{"核心交付亮点" if is_zh else "Engineering Highlights"}</h2>'
            f"{_render_filter_bar(filter_groups, is_zh=is_zh)}"
            f"{highlights_html}"
            "</section>",
            '<section class="section">'
            + (
                "<h2>贡献者致谢 (按字母排序 · 绝不排名)</h2>"
                if is_zh
                else "<h2>Contributor Acknowledgments (Alphabetical · Unranked)</h2>"
            )
            + f"{ack_html}"
            "</section>",
            '<section class="section">'
            f'<h2>{"透明与隐私口径" if is_zh else "Transparency & Privacy Boundaries"}</h2>'
            f'<ul class="footer-limits">{disclaimers}</ul>'
            "</section>",
        ]
    )
    return title, subtitle, pills, body


def _build_claim_audit_body(
    report: dict[str, Any],
    *,
    is_zh: bool,
    evidence_index: dict[str, Any],
) -> tuple[str, str, list[str], str]:
    scope = report.get("scope") or {}
    scope_name = str(scope.get("name") or "")
    summary = report.get("summary") or {}
    rate_pct = f"{round(float(summary.get('complianceRate', 0.0)) * 100)}%"

    title = (
        f"简历与周报防幻觉审计 - {scope_name}"
        if is_zh
        else f"Anti-Hallucination Claim Audit - {scope_name}"
    )
    subtitle = (
        "逐条核验 Git 交付状态、证据引用、量化指标与职责上限"
        if is_zh
        else (
            "Deterministic per-claim verification against Git delivery statuses, "
            "EV citations, outcomes.yml metrics, and leadership ceilings"
        )
    )
    pills = [
        f"scope: {scope.get('mode', 'REPOSITORY')}",
        f"status: {'PASS' if report.get('ok') else 'BLOCKED'}",
        f"rule: {report.get('ruleVersion', 'claim-audit-rules-v1')}",
    ]

    cards = [
        _KpiCard(
            "已核验声明" if is_zh else "Verified Claims",
            str(summary.get("verifiedClaims", 0)),
            f"合规率 {rate_pct}" if is_zh else f"{rate_pct} compliant",
            tone="good",
        ),
        _KpiCard(
            "已拦截幻觉风险" if is_zh else "Blocked Risks",
            str(summary.get("blockedClaims", 0)),
            "需补核验或降级表述" if is_zh else "Requires fix or verified outcome",
            tone="danger" if int(summary.get("blockedClaims", 0)) > 0 else "good",
        ),
        _KpiCard(
            "待补证据提醒" if is_zh else "Warnings",
            str(summary.get("warningClaims", 0)),
            "建议绑定 EV-xxx" if is_zh else "Missing EV-xxx citation",
            tone="warn" if int(summary.get("warningClaims", 0)) > 0 else "neutral",
        ),
        _KpiCard(
            "总扫描声明" if is_zh else "Total Scanned",
            str(summary.get("totalClaims", 0)),
            "100% 本地离线核验" if is_zh else "100% local deterministic audit",
        ),
    ]

    issues_by_code = summary.get("issuesByCode") or {}
    issue_bars = [
        _BarItem(label=str(code), value=int(cnt), detail=f"{cnt}")
        for code, cnt in sorted(issues_by_code.items(), key=lambda kv: (-int(kv[1]), kv[0]))
    ]

    claims = report.get("claims") or []
    claim_cards: list[str] = []
    for item in claims:
        status = str(item.get("status") or "VERIFIED")
        line_no = int(item.get("lineNumber", 1))
        ev_ids = [str(ev) for ev in item.get("evidenceIds", [])]
        for ev in ev_ids:
            evidence_index.setdefault(
                ev,
                {
                    "evidenceId": ev,
                    "lineNumber": line_no,
                    "auditStatus": status,
                    "claimText": item.get("text"),
                },
            )
        tag_cls = (
            "tag-good"
            if status == "VERIFIED"
            else ("tag-warn" if status == "WARNING" else "tag-danger")
        )
        finding_items = "".join(
            f"<li><code>{_esc(f.get('code', ''))}</code>: "
            f"{_esc(f.get('message', ''))}<br>"
            f'<span class="subtitle">{_esc("建议: " if is_zh else "Fix: ")}'
            f"{_esc(f.get('suggestion', ''))}</span></li>"
            for f in item.get("findings", [])
        )
        findings_html = f'<ul class="footer-limits">{finding_items}</ul>' if finding_items else ""
        search_blob = (
            f"{status} L{line_no} {item.get('text', '')} {' '.join(ev_ids)} "
            f"{' '.join(str(f.get('code', '')) for f in item.get('findings', []))}"
        )
        claim_cards.append(
            f'<li class="item-card" data-filterable="1" data-group="{_esc(status)}" '
            f'data-search="{_esc(search_blob)}">'
            '<div class="item-head">'
            f'<span class="item-title">L{line_no}: {_esc(item.get("text", ""))}</span>'
            f'<div><span class="tag {tag_cls}">{_esc(status)}</span></div>'
            "</div>"
            f"{_render_ev_badges(ev_ids) if ev_ids else ''}"
            f"{findings_html}"
            "</li>"
        )

    claims_html = (
        f'<ul class="item-list">{chr(10).join(claim_cards)}</ul>'
        if claim_cards
        else (
            '<p class="subtitle">草稿中未提取到可审计的声明条目。</p>'
            if is_zh
            else '<p class="subtitle">No auditable claims detected in this draft.</p>'
        )
    )
    disclaimers = "".join(f"<li>{_esc(d)}</li>" for d in report.get("disclaimers", []))
    body = "\n".join(
        [
            _render_kpi_grid(cards),
            _render_svg_bar_chart(
                "拦截与提醒问题分布" if is_zh else "Audit Findings by Rule",
                issue_bars,
                primary_label="命中次数" if is_zh else "Hits",
            ),
            '<section class="section">'
            f'<h2>{"逐条红绿灯审计清单" if is_zh else "Per-Claim Audit Results"}</h2>'
            f"{_render_filter_bar(['BLOCKED', 'WARNING', 'VERIFIED'], is_zh=is_zh)}"
            f"{claims_html}"
            "</section>",
            '<section class="section">'
            f'<h2>{"审计红线与隐私边界" if is_zh else "Audit Guardrails & Privacy"}</h2>'
            f'<ul class="footer-limits">{disclaimers}</ul>'
            "</section>",
        ]
    )
    return title, subtitle, pills, body


def _build_insights_body(
    report: dict[str, Any],
    *,
    is_zh: bool,
    evidence_index: dict[str, Any],
) -> tuple[str, str, list[str], str]:
    del evidence_index
    repo_name = str(report.get("repositoryName") or "repository")
    collab = report.get("collaboration") or {}
    ownership = report.get("ownership") or {}

    title = (
        f"工程协作与知识分布观察 — {repo_name}"
        if is_zh
        else f"Collaboration & Ownership Insights — {repo_name}"
    )
    subtitle = (
        "纯确定性 observation-only 观察视图(不改变工作量、难度、排名或简历上限)"
        if is_zh
        else (
            "Deterministic observation-only signals "
            "(never alters workload, difficulty, or ranking)"
        )
    )
    pills = [
        "OBSERVATION ONLY",
        "collaboration-signals-v1",
        "ownership-signals-v1",
        "churn-signals-v1",
    ]
    churn = report.get("churn") or {}
    stable_pct = float(churn.get("stableDeliveryRatio", 1.0)) * 100.0
    cards = [
        _KpiCard(
            "已落地提交" if is_zh else "Landed Commits",
            str(int(collab.get("evaluatedLandedCommits", 0))),
            f"Co-authored: {int(collab.get('coauthoredCommits', 0))}",
        ),
        _KpiCard(
            "AI 协同提交" if is_zh else "AI-Assisted Commits",
            str(int(collab.get("aiAssistedCommits", 0))),
            f"{float(collab.get('aiAssistedRatio', 0.0)) * 100.0:.1f}%",
            tone="good" if int(collab.get("aiAssistedCommits", 0)) > 0 else "neutral",
        ),
        _KpiCard(
            "仓库 Bus Factor" if is_zh else "Repo Bus Factor",
            str(int(ownership.get("repositoryBusFactor", 0))),
            f"{int(ownership.get('distinctContributors', 0))} "
            + ("贡献者" if is_zh else "contributors"),
            tone="warn" if int(ownership.get("repositoryBusFactor", 0)) <= 1 else "good",
        ),
        _KpiCard(
            "知识孤岛模块" if is_zh else "Knowledge Silos",
            str(int(ownership.get("knowledgeSiloModules", 0))),
            f"{int(ownership.get('totalModules', 0))} " + ("模块" if is_zh else "modules"),
            tone="warn" if int(ownership.get("knowledgeSiloModules", 0)) > 0 else "good",
        ),
        _KpiCard(
            "14天稳定交付率" if is_zh else "14d Stable Delivery",
            f"{stable_pct:.1f}%",
            f"Churn: {int(churn.get('shortTermChurnTouches', 0))}",
            tone="warn" if stable_pct < 70.0 else "good",
        ),
    ]

    modules = ownership.get("modules") or []
    bars = [
        _BarItem(
            label=str(item.get("module") or ""),
            value=int(item.get("landedCommits", 0)),
            detail=(
                f"BF={int(item.get('busFactor', 0))}, "
                f"top={float(item.get('topShareRatio', 0.0)) * 100.0:.0f}%, "
                f"{item.get('riskLevel', 'LOW')}"
            ),
        )
        for item in modules[:12]
    ]

    rows_html = []
    for item in modules:
        risk = str(item.get("riskLevel") or "LOW")
        commits_lbl = "提交" if is_zh else "Commits"
        contribs_lbl = "贡献者" if is_zh else "Contributors"
        share_lbl = "主占比" if is_zh else "Top Share"
        top_pct = float(item.get("topShareRatio", 0.0)) * 100.0
        rows_html.append(
            f'<div class="item-card" data-group="{_esc(risk)}">'
            f'<div class="item-head"><strong>{_esc(item.get("module"))}</strong>'
            f'<span class="pill">{_esc(risk)}</span></div>'
            f'<p class="muted">'
            f"{commits_lbl}: {int(item.get('landedCommits', 0))} · "
            f"{contribs_lbl}: {int(item.get('distinctContributors', 0))} · "
            f"Bus Factor: {int(item.get('busFactor', 0))} · "
            f"{share_lbl}: {top_pct:.1f}%"
            "</p></div>"
        )
    modules_html = (
        "\n".join(rows_html)
        if rows_html
        else (
            '<p class="subtitle">暂无模块级落地提交数据。</p>'
            if is_zh
            else '<p class="subtitle">No module-level landed commit data available.</p>'
        )
    )
    disclaimers = "".join(f"<li>{_esc(d)}</li>" for d in report.get("disclaimers", []))
    body = "\n".join(
        [
            _render_kpi_grid(cards),
            _render_svg_bar_chart(
                "模块提交集中度与风险" if is_zh else "Module Concentration & Risk",
                bars,
                primary_label="已落地提交" if is_zh else "Landed Commits",
            ),
            '<section class="section">'
            f'<h2>{"模块 Bus Factor 与知识孤岛清单" if is_zh else "Module Bus Factor & Silos"}</h2>'
            f"{_render_filter_bar(['HIGH', 'MODERATE', 'LOW'], is_zh=is_zh)}"
            f"{modules_html}"
            "</section>",
            '<section class="section">'
            f'<h2>{"边界声明" if is_zh else "Guardrails & Disclaimers"}</h2>'
            f'<ul class="footer-limits">{disclaimers}</ul>'
            "</section>",
        ]
    )
    return title, subtitle, pills, body


