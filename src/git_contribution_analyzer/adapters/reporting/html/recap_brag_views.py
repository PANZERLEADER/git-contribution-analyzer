from __future__ import annotations

from typing import Any

from git_contribution_analyzer.adapters.reporting.html.common import (
    _BarItem,
    _esc,
    _fmt_delta,
    _KpiCard,
    _render_ev_badges,
    _render_filter_bar,
    _render_kpi_grid,
    _render_limitations,
    _render_svg_bar_chart,
)


def _build_recap_body(
    report: dict[str, Any],
    *,
    is_zh: bool,
    evidence_index: dict[str, Any],
) -> tuple[str, str, list[str], str]:
    win = report["window"]
    scope = report["scope"]
    totals = report["totals"]
    prev = report["previousTotals"]
    delta = report["delta"]
    structural = report["structuralObservation"]
    gran = str(win.get("granularity", "custom"))

    zh_map = {
        "daily": "日报",
        "weekly": "周度复盘",
        "monthly": "月度复盘",
        "quarterly": "季度复盘",
        "custom": "周期复盘",
    }
    en_map = {
        "daily": "Daily Recap",
        "weekly": "Weekly Recap",
        "monthly": "Monthly Recap",
        "quarterly": "Quarterly Recap",
        "custom": "Period Recap",
    }
    kind = zh_map.get(gran, "周期复盘") if is_zh else en_map.get(gran, "Period Recap")
    title = f"{kind} - {report['person']['name']} ({scope['name']})"
    subtitle = (
        f"{win['since'][:10]} .. {win['until'][:10]} "
        f"(vs {win['previousSince'][:10]} .. {win['previousUntil'][:10]})"
    )
    pills = [
        f"Window: {win['label']}",
        f"Scope: {scope['mode']}",
        f"Matched: {scope['matchedRepositories']}/{scope['repositories']}",
    ]

    cards = [
        _KpiCard(
            "总提交数" if is_zh else "Total Commits",
            str(totals["commits"]),
            f"vs {prev['commits']} ({_fmt_delta(delta['commits'])})",
        ),
        _KpiCard(
            "已交付提交" if is_zh else "Delivered Commits",
            str(totals["deliveredCommits"]),
            f"vs {prev['deliveredCommits']} ({_fmt_delta(delta['deliveredCommits'])})",
            tone="good",
        ),
        _KpiCard(
            "未合并提交" if is_zh else "Authored-Only",
            str(totals["authoredOnlyCommits"]),
            f"vs {prev['authoredOnlyCommits']}",
            tone="warn" if totals["authoredOnlyCommits"] > 0 else "neutral",
        ),
        _KpiCard(
            "已完成工作项" if is_zh else "Completed Items",
            str(totals["completedItems"]),
            f"vs {prev['completedItems']} ({_fmt_delta(delta['completedItems'])})",
            tone="good",
        ),
        _KpiCard(
            "待跟进工作项" if is_zh else "Pending Follow-Ups",
            str(totals["pendingItems"]),
            f"vs {prev['pendingItems']} ({_fmt_delta(delta['pendingItems'])})",
            tone="warn" if totals["pendingItems"] > 0 else "neutral",
        ),
    ]

    compare_bars = [
        _BarItem(
            "Commits" if not is_zh else "总提交",
            int(totals["commits"]),
            int(prev["commits"]),
            f"Current {totals['commits']} / Prev {prev['commits']}",
        ),
        _BarItem(
            "Delivered" if not is_zh else "已交付",
            int(totals["deliveredCommits"]),
            int(prev["deliveredCommits"]),
            f"Current {totals['deliveredCommits']} / Prev {prev['deliveredCommits']}",
        ),
        _BarItem(
            "Completed Items" if not is_zh else "已完成项",
            int(totals["completedItems"]),
            int(prev["completedItems"]),
            f"Current {totals['completedItems']} / Prev {prev['completedItems']}",
        ),
    ]

    groups: list[str] = []
    highlight_cards: list[str] = []
    for item in report.get("deliveredHighlights", []):
        grp = str(item["group"])
        groups.append(grp)
        ev_ids = list(item.get("evidenceIds", []))
        for ev in ev_ids:
            evidence_index[ev] = {
                "evidenceId": ev,
                "status": "DELIVERED",
                "repoKey": item["repoKey"],
                "group": grp,
                "itemId": item["itemId"],
                "title": item["title"],
                "difficulty": item.get("difficulty"),
                "size": item.get("size"),
                "commits": item["commits"],
            }
        diff_tag = ""
        if item.get("difficulty"):
            cls = "tag-high" if item["difficulty"] == "HIGH_RISK" else "tag-good"
            diff_tag = f'<span class="tag {cls}">{_esc(item["difficulty"])}</span>'
        size_tag = f'<span class="tag">{_esc(item["size"])}</span>' if item.get("size") else ""
        search_blob = f"{item['repoKey']} {grp} {item['title']} {' '.join(ev_ids)}"
        highlight_cards.append(
            f'<li class="item-card" data-filterable="1" data-group="{_esc(grp)}" '
            f'data-search="{_esc(search_blob)}">'
            f'<div class="item-head">'
            f'<span class="item-title">{_esc(item["title"])}</span>'
            f'<div><span class="tag">{_esc(item["repoKey"])}</span> {diff_tag} {size_tag} '
            f'<span class="tag">{item["commits"]} commits</span></div>'
            f"</div>"
            f"{_render_ev_badges(ev_ids)}"
            "</li>"
        )

    pending_cards: list[str] = []
    for item in report.get("pendingFollowUps", []):
        grp = str(item["group"])
        groups.append(grp)
        ev_ids = list(item.get("evidenceIds", []))
        for ev in ev_ids:
            evidence_index[ev] = {
                "evidenceId": ev,
                "status": "PENDING_AUTHORED_ONLY",
                "repoKey": item["repoKey"],
                "group": grp,
                "itemId": item["itemId"],
                "title": item["title"],
                "commits": item["commits"],
            }
        search_blob = f"{item['repoKey']} {grp} {item['title']} {' '.join(ev_ids)}"
        pending_cards.append(
            f'<li class="item-card" data-filterable="1" data-group="{_esc(grp)}" '
            f'data-search="{_esc(search_blob)}">'
            f'<div class="item-head">'
            f'<span class="item-title">{_esc(item["title"])}</span>'
            f'<div><span class="tag tag-warn">AUTHORED_ONLY</span> '
            f'<span class="tag">{_esc(item["repoKey"])}</span> '
            f'<span class="tag">{item["commits"]} commits</span></div>'
            f"</div>"
            f"{_render_ev_badges(ev_ids)}"
            "</li>"
        )

    empty_hi = (
        '<p class="subtitle">本期暂无已合入默认分支的工作项。</p>'
        if is_zh
        else '<p class="subtitle">No delivered work items in this window.</p>'
    )
    empty_pend = (
        '<p class="subtitle">本期无待跟进的未合并工作项。</p>'
        if is_zh
        else '<p class="subtitle">No pending follow-up items in this window.</p>'
    )
    obs_note = (
        f"结构信号观察 (仅观察, 不影响评分): 热点仓库 {structural['hotspotSignalRepositories']}, "
        f"耦合仓库 {structural['couplingSignalRepositories']}."
        if is_zh
        else (
            f"Structural observation (observation-only, non-scoring): "
            f"{structural['hotspotSignalRepositories']} hotspot repos, "
            f"{structural['couplingSignalRepositories']} coupling repos."
        )
    )

    hi_list_html = (
        f'<ul class="item-list">{chr(10).join(highlight_cards)}</ul>'
        if highlight_cards
        else empty_hi
    )
    pend_list_html = (
        f'<ul class="item-list">{chr(10).join(pending_cards)}</ul>'
        if pending_cards
        else empty_pend
    )

    body = "\n".join(
        [
            _render_kpi_grid(cards),
            _render_svg_bar_chart(
                "本期与上期对比" if is_zh else "Current vs Previous Period",
                compare_bars,
                primary_label="Current" if not is_zh else "本期",
                secondary_label="Previous" if not is_zh else "上期",
            ),
            f'<section class="section"><div class="notice">{_esc(obs_note)}</div></section>',
            '<section class="section">'
            f'<h2>{"已交付亮点" if is_zh else "Delivered Highlights"}</h2>'
            f"{_render_filter_bar(groups, is_zh=is_zh)}"
            f"{hi_list_html}"
            "</section>",
            '<section class="section">'
            f'<h2>{"待跟进未合并项" if is_zh else "Pending Follow-Ups"}</h2>'
            f"{pend_list_html}"
            "</section>",
            _render_limitations(
                report.get("limitations", ()),
                report.get("warnings", ()),
                is_zh=is_zh,
            ),
        ]
    )
    return title, subtitle, pills, body



def _build_brag_body(
    report: dict[str, Any],
    *,
    is_zh: bool,
    evidence_index: dict[str, Any],
) -> tuple[str, str, list[str], str]:
    person_name = str((report.get("person") or {}).get("name") or "Unknown")
    scope = report.get("scope") or {}
    scope_name = str(scope.get("name") or "")
    period = report.get("period") or {}
    period_label = str(period.get("label") or "")
    summary = report.get("summary") or {}

    title = (
        f"工程成果簿 (Brag Document) · {person_name}"
        if is_zh
        else f"Engineering Brag Document · {person_name}"
    )
    subtitle = (
        f"{scope_name} · 周期 {period_label} ({period.get('since', '')[:10]} ~ "
        f"{period.get('until', '')[:10]})"
        if is_zh
        else f"{scope_name} · Period {period_label} ({period.get('since', '')[:10]} to "
        f"{period.get('until', '')[:10]})"
    )
    pills = [
        f"Scope: {scope.get('mode', 'REPOSITORY')}",
        f"Repos: {scope.get('matchedRepositories', 0)}/{scope.get('repositories', 1)}",
        f"Rules: {report.get('ruleVersion', 'brag-rules-v1')}",
    ]

    cards = [
        _KpiCard(
            "总提交" if is_zh else "Total Commits",
            str(summary.get("commits", 0)),
            f"已交付 {summary.get('deliveredCommits', 0)}"
            if is_zh
            else f"Delivered {summary.get('deliveredCommits', 0)}",
        ),
        _KpiCard(
            "完成工作项" if is_zh else "Completed Items",
            str(summary.get("completedItems", 0)),
            f"高复杂度/高风险 {summary.get('highDifficultyItems', 0)}"
            if is_zh
            else f"Complex/High-Risk {summary.get('highDifficultyItems', 0)}",
            tone="good",
        ),
        _KpiCard(
            "已核验成果" if is_zh else "Verified Outcomes",
            str(summary.get("verifiedOutcomes", 0)),
            f"已绑定证据 {summary.get('linkedOutcomes', 0)}"
            if is_zh
            else f"Linked to EV {summary.get('linkedOutcomes', 0)}",
            tone="good" if int(summary.get("verifiedOutcomes", 0)) > 0 else "warn",
        ),
    ]

    outcomes = report.get("verifiedOutcomes") or []
    outcome_cards: list[str] = []
    for out in outcomes:
        out_id = str(out.get("id") or "")
        ev_ids = [str(ev) for ev in out.get("evidenceIds", [])]
        for ev in ev_ids:
            evidence_index.setdefault(
                ev,
                {
                    "evidenceId": ev,
                    "outcomeId": out_id,
                    "outcomeText": out.get("text"),
                    "source": out.get("source"),
                    "verifiedBy": out.get("verifiedBy"),
                    "verifiedAt": out.get("verifiedAt"),
                },
            )
        tags_html = "".join(f'<span class="tag">#{_esc(t)}</span> ' for t in out.get("tags", []))
        outcome_cards.append(
            '<li class="item-card">'
            '<div class="item-head">'
            f'<span class="item-title">[{_esc(out_id)}] {_esc(out.get("text", ""))}</span>'
            f'<div><span class="tag tag-good">{_esc(out.get("kind", "OUTCOME"))}</span> '
            f"{tags_html}</div>"
            "</div>"
            f'<p class="subtitle">Source: {_esc(out.get("source", ""))} · '
            f'Verified by {_esc(out.get("verifiedBy", ""))} ({_esc(out.get("verifiedAt", ""))})</p>'
            f"{_render_ev_badges(ev_ids) if ev_ids else ''}"
            "</li>"
        )

    outcomes_html = (
        f'<ul class="item-list">{chr(10).join(outcome_cards)}</ul>'
        if outcome_cards
        else (
            '<p class="subtitle">暂无已核验成果, 可使用 <code>gca outcome add</code> 补充.</p>'
            if is_zh
            else (
                '<p class="subtitle">No verified outcomes yet. '
                "Use <code>gca outcome add</code>.</p>"
            )
        )
    )

    sections = report.get("deliveredSections") or []
    groups = [str(sec.get("group") or "") for sec in sections]
    group_bars: list[_BarItem] = []
    delivered_cards: list[str] = []
    for sec in sections:
        grp = str(sec.get("group") or "default")
        sec_items = sec.get("items") or []
        group_bars.append(
            _BarItem(
                label=grp,
                value=len(sec_items),
                detail=f"{len(sec_items)} items",
            )
        )
        for item in sec_items:
            ev_ids = [str(ev) for ev in item.get("evidenceIds", [])]
            for ev in ev_ids:
                evidence_index[ev] = {
                    "evidenceId": ev,
                    "repoKey": item.get("repoKey"),
                    "group": grp,
                    "itemId": item.get("itemId"),
                    "title": item.get("title"),
                    "commits": item.get("commits"),
                    "difficulty": item.get("difficulty"),
                    "size": item.get("size"),
                    "outcomeIds": item.get("outcomeIds", []),
                }
            out_badges = "".join(
                f'<span class="tag tag-good">{_esc(oid)}</span> '
                for oid in item.get("outcomeIds", [])
            )
            diff = str(item.get("difficulty") or "")
            diff_badge = f'<span class="tag">{_esc(diff)}</span> ' if diff else ""
            search_blob = (
                f"{item.get('repoKey', '')} {grp} {item.get('title', '')} "
                f"{' '.join(ev_ids)} {' '.join(item.get('outcomeIds', []))}"
            )
            delivered_cards.append(
                f'<li class="item-card" data-filterable="1" data-group="{_esc(grp)}" '
                f'data-search="{_esc(search_blob)}">'
                '<div class="item-head">'
                f'<span class="item-title">{_esc(item.get("title", ""))}</span>'
                f'<div>{out_badges}{diff_badge}'
                f'<span class="tag">{_esc(item.get("repoKey", ""))}</span> '
                f'<span class="tag">{item.get("commits", 1)} commits</span></div>'
                "</div>"
                f"{_render_ev_badges(ev_ids)}"
                "</li>"
            )

    delivered_html = (
        f'<ul class="item-list">{chr(10).join(delivered_cards)}</ul>'
        if delivered_cards
        else (
            '<p class="subtitle">本周期暂无已合入默认分支的工作项。</p>'
            if is_zh
            else '<p class="subtitle">No delivered work items in this period.</p>'
        )
    )

    disclaimers = "".join(
        f"<li>{_esc(d)}</li>" for d in report.get("disclaimers", [])
    )
    body = "\n".join(
        [
            _render_kpi_grid(cards),
            _render_svg_bar_chart(
                "按领域分布的已交付工作项" if is_zh else "Delivered Items by Area",
                group_bars,
                primary_label="Items" if not is_zh else "工作项",
            ),
            '<section class="section">'
            f'<h2>{"已核验成果 (Verified Outcomes)" if is_zh else "Verified Outcomes"}</h2>'
            f"{outcomes_html}"
            "</section>",
            '<section class="section">'
            f'<h2>{"已交付核心工作项" if is_zh else "Delivered Highlights"}</h2>'
            f"{_render_filter_bar(groups, is_zh=is_zh)}"
            f"{delivered_html}"
            "</section>",
            '<section class="section">'
            f'<h2>{"口径与防幻觉声明" if is_zh else "Boundaries & Disclaimers"}</h2>'
            f'<ul class="footer-limits">{disclaimers}</ul>'
            "</section>",
        ]
    )
    return title, subtitle, pills, body


