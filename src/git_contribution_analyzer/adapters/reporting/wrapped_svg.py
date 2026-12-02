from __future__ import annotations

import html
from typing import Any

from git_contribution_analyzer.domain.errors import ConfigurationError

_THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg_start": "#0b1120",
        "bg_end": "#111c33",
        "surface": "#162238",
        "surface_alt": "#1d2c47",
        "border": "#2a3b5c",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "accent": "#38bdf8",
        "accent_2": "#818cf8",
        "good": "#4ade80",
        "warn": "#fbbf24",
        "danger": "#f87171",
        "pill_bg": "#1e3a5f",
        "pill_text": "#7dd3fc",
        "badge_bg": "#14532d",
        "badge_text": "#86efac",
    },
    "light": {
        "bg_start": "#f8fafc",
        "bg_end": "#eef2ff",
        "surface": "#ffffff",
        "surface_alt": "#f1f5f9",
        "border": "#cbd5e1",
        "text": "#0f172a",
        "muted": "#475569",
        "accent": "#2563eb",
        "accent_2": "#6366f1",
        "good": "#15803d",
        "warn": "#b45309",
        "danger": "#b91c1c",
        "pill_bg": "#dbeafe",
        "pill_text": "#1d4ed8",
        "badge_bg": "#dcfce7",
        "badge_text": "#166534",
    },
}

_FONT_STACK = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, "
    "'PingFang SC', 'Microsoft YaHei', sans-serif"
)


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _truncate(text: str, max_chars: int) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_chars:
        return cleaned
    return f"{cleaned[: max_chars - 1]}…"


def normalize_svg_theme(theme: str) -> str:
    normalized = theme.strip().lower()
    if normalized not in _THEMES:
        raise ConfigurationError(f"Unsupported SVG theme {theme!r}; expected 'dark' or 'light'")
    return normalized


def render_wrapped_svg(
    report: dict[str, Any],
    *,
    language: str = "zh-CN",
    theme: str = "dark",
) -> str:
    """将 WRAPPED / PORTFOLIO_WRAPPED 报告渲染为 1200x630 零外链高颜值 SVG 分享卡片."""
    palette = _THEMES[normalize_svg_theme(theme)]
    is_zh = language.lower().startswith("zh")

    privacy_mode = str(report.get("privacyMode") or "public")
    period = report.get("period") or {}
    period_label = str(period.get("label") or "")
    scope = report.get("scope") or {}
    scope_name = str(scope.get("name") or "")
    matched_repos = int(scope.get("matchedRepositories", 0))
    total_repos = int(scope.get("repositories", 1))
    person_name = str((report.get("person") or {}).get("displayName") or "Engineer")
    summary = report.get("summary") or {}

    delivered_commits = int(summary.get("deliveredCommits", 0))
    released_commits = int(summary.get("releasedCommits", 0))
    authored_excluded = int(summary.get("authoredOnlyExcluded", 0))
    reverted_excluded = int(summary.get("revertedExcluded", 0))
    completed_items = int(summary.get("completedItems", 0))
    high_diff = int(summary.get("highDifficultyItems", 0))
    verified_outcomes = int(summary.get("verifiedOutcomes", 0))
    delivery_rate = float(summary.get("deliveryRate", 0.0))
    active_months = int(summary.get("activeMonths", 0))

    title = (
        f"{period_label} 反水分工程画像"
        if is_zh
        else f"{period_label} Engineering Wrapped"
    )
    subtitle = (
        f"{person_name} · {scope_name} ({matched_repos}/{total_repos} 仓库)"
        if is_zh
        else f"{person_name} · {scope_name} ({matched_repos}/{total_repos} repos)"
    )
    privacy_badge = (
        ("严格匿名脱敏" if is_zh else "STRICT ANONYMIZED")
        if privacy_mode == "strict"
        else ("公开脱敏版" if is_zh else "PUBLIC VERIFIED")
    )
    verified_badge = "已剔除未合入与回滚" if is_zh else "LANDED & RELEASED ONLY"

    # 4 个核心 KPI 卡片
    rate_pct = f"{round(delivery_rate * 100)}%"
    kpis = [
        (
            "已交付提交" if is_zh else "Delivered Commits",
            str(delivered_commits),
            (
                f"含 {released_commits} 次发布 · 过滤 {authored_excluded + reverted_excluded} 水分"
                if is_zh
                else (
                    f"{released_commits} released · "
                    f"{authored_excluded + reverted_excluded} excluded"
                )
            ),
            palette["good"],
        ),
        (
            "交付工作簇" if is_zh else "Shipped Work Items",
            str(completed_items),
            (
                f"活跃 {active_months} 个月 · 交付率 {rate_pct}"
                if is_zh
                else f"{active_months} active months · {rate_pct} landed"
            ),
            palette["accent"],
        ),
        (
            "高复杂度攻关" if is_zh else "Complex / High-Risk",
            str(high_diff),
            "确定性规则评定 · 非代码行数" if is_zh else "Deterministic rules · No LOC",
            palette["warn"],
        ),
        (
            "已核验成果" if is_zh else "Verified Outcomes",
            str(verified_outcomes),
            "绑定 EV-xxx 证据链" if is_zh else "Linked to EV-xxx evidence",
            palette["accent_2"],
        ),
    ]

    kpi_svg: list[str] = []
    for idx, (label, val, sub, color) in enumerate(kpis):
        x = 48 + idx * 282
        kpi_svg.append(
            f'<rect x="{x}" y="132" width="262" height="112" rx="14" '
            f'fill="{palette["surface"]}" stroke="{palette["border"]}" stroke-width="1.2"/>'
            f'<rect x="{x}" y="132" width="262" height="4" rx="2" fill="{color}"/>'
            f'<text x="{x + 18}" y="162" font-size="13" font-weight="600" '
            f'fill="{palette["muted"]}">{_esc(label)}</text>'
            f'<text x="{x + 18}" y="206" font-size="34" font-weight="800" '
            f'fill="{color}">{_esc(val)}</text>'
            f'<text x="{x + 18}" y="230" font-size="12" fill="{palette["muted"]}">'
            f"{_esc(_truncate(sub, 34))}</text>"
        )

    # 左栏: 月度交付节奏柱状图
    rhythm = list(report.get("monthlyRhythm") or [])[-12:]
    chart_x, chart_y, chart_w, chart_h = 48, 268, 560, 294
    rhythm_title = "月度已交付节奏" if is_zh else "Monthly Delivery Rhythm"
    rhythm_bars: list[str] = []
    if rhythm:
        max_val = max(1, max(int(p.get("deliveredCommits", 0)) for p in rhythm))
        count = len(rhythm)
        inner_w = chart_w - 56
        step = inner_w / max(1, count)
        bar_w = min(30, max(12, int(step * 0.58)))
        base_y = chart_y + chart_h - 46
        usable_h = 178
        for i, point in enumerate(rhythm):
            bar_val = int(point.get("deliveredCommits", 0))
            month_str = str(point.get("month", ""))[-2:]
            bx = chart_x + 28 + int(i * step + (step - bar_w) / 2)
            bh = max(4, int((bar_val / max_val) * usable_h)) if bar_val > 0 else 4
            by = base_y - bh
            fill = "url(#gcaBarGrad)" if bar_val > 0 else palette["surface_alt"]
            rhythm_bars.append(
                f'<rect x="{bx}" y="{by}" width="{bar_w}" height="{bh}" rx="5" fill="{fill}"/>'
            )
            if bar_val > 0:
                rhythm_bars.append(
                    f'<text x="{bx + bar_w / 2:.1f}" y="{by - 6}" text-anchor="middle" '
                    f'font-size="11" font-weight="600" fill="{palette["text"]}">{bar_val}</text>'
                )
            rhythm_bars.append(
                f'<text x="{bx + bar_w / 2:.1f}" y="{base_y + 18}" text-anchor="middle" '
                f'font-size="11" fill="{palette["muted"]}">{_esc(month_str)}</text>'
            )
    else:
        empty_msg = "本周期暂无已交付记录" if is_zh else "No delivered commits in this period"
        rhythm_bars.append(
            f'<text x="{chart_x + chart_w / 2:.1f}" y="{chart_y + 160}" text-anchor="middle" '
            f'font-size="14" fill="{palette["muted"]}">{_esc(empty_msg)}</text>'
        )

    # 右栏: 工程难度构成 + 代表性里程碑 / 严格匿名领域概览
    right_x, right_y, right_w, right_h = 632, 268, 520, 294
    diff_title = "工程难度构成 & 核心焦点" if is_zh else "Difficulty Profile & Focus"
    diff_entries = list(report.get("difficultyBreakdown") or [])
    diff_colors = {
        "HIGH_RISK": palette["danger"],
        "COMPLEX": palette["warn"],
        "STANDARD": palette["accent"],
        "ROUTINE": palette["muted"],
    }
    diff_total = max(1, sum(int(e.get("count", 0)) for e in diff_entries))
    right_parts: list[str] = []

    if diff_entries:
        seg_x = right_x + 24
        seg_w_total = right_w - 48
        for entry in diff_entries:
            lbl = str(entry.get("label", "ROUTINE"))
            cnt = int(entry.get("count", 0))
            sw = max(8, int(seg_w_total * cnt / diff_total))
            right_parts.append(
                f'<rect x="{seg_x}" y="{right_y + 58}" width="{sw}" height="14" rx="4" '
                f'fill="{diff_colors.get(lbl, palette["accent"])}"/>'
            )
            seg_x += sw + 4
        # 图例
        leg_x = right_x + 24
        for entry in diff_entries:
            lbl = str(entry.get("label", "ROUTINE"))
            cnt = int(entry.get("count", 0))
            col = diff_colors.get(lbl, palette["accent"])
            right_parts.append(
                f'<circle cx="{leg_x + 5}" cy="{right_y + 92}" r="4.5" fill="{col}"/>'
                f'<text x="{leg_x + 15}" y="{right_y + 96}" font-size="11.5" '
                f'fill="{palette["muted"]}">{_esc(lbl)} ({cnt})</text>'
            )
            leg_x += 120
    else:
        no_diff = "暂无工作项难度样本" if is_zh else "No completed items scored"
        right_parts.append(
            f'<text x="{right_x + 24}" y="{right_y + 74}" font-size="13" '
            f'fill="{palette["muted"]}">{_esc(no_diff)}</text>'
        )

    # 下半部分: public 显示 Top 3 里程碑, strict 显示匿名领域分布 + 隐私保护提示
    milestones = list(report.get("topMilestones") or [])[:3]
    areas = list(report.get("areaBreakdown") or [])[:4]
    if privacy_mode == "public" and milestones:
        sec_hdr = "代表性已交付里程碑" if is_zh else "Top Shipped Milestones"
        right_parts.append(
            f'<text x="{right_x + 24}" y="{right_y + 134}" font-size="13" font-weight="700" '
            f'fill="{palette["text"]}">{_esc(sec_hdr)}</text>'
        )
        for idx, item in enumerate(milestones):
            iy = right_y + 148 + idx * 44
            diff_tag = str(item.get("difficulty") or "LANDED")
            m_title = _truncate(str(item.get("title") or ""), 42)
            ev_list = item.get("evidenceIds") or []
            ev_tag = str(ev_list[0]) if ev_list else ""
            right_parts.append(
                f'<rect x="{right_x + 24}" y="{iy}" width="{right_w - 48}" height="36" rx="8" '
                f'fill="{palette["surface_alt"]}"/>'
                f'<text x="{right_x + 36}" y="{iy + 23}" font-size="12.5" font-weight="600" '
                f'fill="{palette["text"]}">{_esc(m_title)}</text>'
                f'<text x="{right_x + right_w - 36}" y="{iy + 23}" text-anchor="end" '
                f'font-size="11" fill="{palette["accent"]}">'
                f"{_esc(diff_tag)} · {_esc(ev_tag)}</text>"
            )
    else:
        sec_hdr = (
            "匿名技术领域分布 (已隐藏仓库与提交标题)"
            if (is_zh and privacy_mode == "strict")
            else (
                "Anonymized Domain Focus (Titles & Repos Hidden)"
                if privacy_mode == "strict"
                else ("主要技术领域分布" if is_zh else "Top Engineering Areas")
            )
        )
        right_parts.append(
            f'<text x="{right_x + 24}" y="{right_y + 134}" font-size="13" font-weight="700" '
            f'fill="{palette["text"]}">{_esc(sec_hdr)}</text>'
        )
        max_area = max(1, max((int(a.get("count", 0)) for a in areas), default=1))
        for idx, area in enumerate(areas):
            ay = right_y + 150 + idx * 32
            a_lbl = _truncate(str(area.get("label") or ""), 22)
            a_cnt = int(area.get("count", 0))
            aw = max(16, int(250 * a_cnt / max_area))
            right_parts.append(
                f'<text x="{right_x + 24}" y="{ay + 15}" font-size="12" '
                f'fill="{palette["text"]}">{_esc(a_lbl)}</text>'
                f'<rect x="{right_x + 190}" y="{ay + 4}" width="{aw}" height="14" rx="4" '
                f'fill="{palette["accent"]}"/>'
                f'<text x="{right_x + 198 + aw}" y="{ay + 15}" font-size="11.5" '
                f'fill="{palette["muted"]}">{a_cnt}</text>'
            )

    footer_left = (
        "Verified by GCA · 确定性 Git 证据引擎 (不以提交数/LOC 评判个人价值)"
        if is_zh
        else "Verified by GCA · Deterministic Git Evidence (No Vanity LOC / Commit Rankings)"
    )
    footer_right = "github.com/PANZERLEADER/git-contribution-analyzer"

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630" '
        'width="1200" height="630" role="img" '
        f'aria-label="{_esc(title)}">\n'
        "<defs>\n"
        '  <linearGradient id="gcaBgGrad" x1="0" y1="0" x2="1" y2="1">\n'
        f'    <stop offset="0%" stop-color="{palette["bg_start"]}"/>\n'
        f'    <stop offset="100%" stop-color="{palette["bg_end"]}"/>\n'
        "  </linearGradient>\n"
        '  <linearGradient id="gcaBarGrad" x1="0" y1="0" x2="0" y2="1">\n'
        f'    <stop offset="0%" stop-color="{palette["accent"]}"/>\n'
        f'    <stop offset="100%" stop-color="{palette["accent_2"]}"/>\n'
        "  </linearGradient>\n"
        "</defs>\n"
        f'<g font-family="{_FONT_STACK}">\n'
        '  <rect width="1200" height="630" rx="22" fill="url(#gcaBgGrad)"/>\n'
        f'  <rect x="1" y="1" width="1198" height="628" rx="21" fill="none" '
        f'stroke="{palette["border"]}" stroke-width="2"/>\n'
        # Header
        f'  <text x="48" y="64" font-size="30" font-weight="800" fill="{palette["text"]}">'
        f"{_esc(title)}</text>\n"
        f'  <text x="48" y="96" font-size="15" fill="{palette["muted"]}">'
        f"{_esc(_truncate(subtitle, 70))}</text>\n"
        # Top-right pills
        f'  <rect x="820" y="42" width="166" height="32" rx="16" fill="{palette["badge_bg"]}"/>\n'
        f'  <text x="903" y="62" text-anchor="middle" font-size="12" font-weight="700" '
        f'fill="{palette["badge_text"]}">{_esc(verified_badge)}</text>\n'
        f'  <rect x="998" y="42" width="154" height="32" rx="16" fill="{palette["pill_bg"]}"/>\n'
        f'  <text x="1075" y="62" text-anchor="middle" font-size="12" font-weight="700" '
        f'fill="{palette["pill_text"]}">{_esc(privacy_badge)}</text>\n'
        # KPI Cards
        f"  {''.join(kpi_svg)}\n"
        # Left panel: Monthly rhythm
        f'  <rect x="{chart_x}" y="{chart_y}" width="{chart_w}" height="{chart_h}" rx="14" '
        f'fill="{palette["surface"]}" stroke="{palette["border"]}" stroke-width="1.2"/>\n'
        f'  <text x="{chart_x + 24}" y="{chart_y + 34}" font-size="15" font-weight="700" '
        f'fill="{palette["text"]}">{_esc(rhythm_title)}</text>\n'
        f"  {''.join(rhythm_bars)}\n"
        # Right panel: Difficulty + Highlights/Areas
        f'  <rect x="{right_x}" y="{right_y}" width="{right_w}" height="{right_h}" rx="14" '
        f'fill="{palette["surface"]}" stroke="{palette["border"]}" stroke-width="1.2"/>\n'
        f'  <text x="{right_x + 24}" y="{right_y + 34}" font-size="15" font-weight="700" '
        f'fill="{palette["text"]}">{_esc(diff_title)}</text>\n'
        f"  {''.join(right_parts)}\n"
        # Footer
        f'  <text x="48" y="600" font-size="12" fill="{palette["muted"]}">'
        f"{_esc(footer_left)}</text>\n"
        f'  <text x="1152" y="600" text-anchor="end" font-size="12" font-weight="600" '
        f'fill="{palette["accent"]}">{_esc(footer_right)}</text>\n'
        "</g>\n"
        "</svg>\n"
    )
