from __future__ import annotations

import html
from typing import Any

from git_contribution_analyzer.adapters.reporting.wrapped_svg import normalize_svg_theme

_THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg_start": "#0b1120",
        "bg_end": "#131c31",
        "surface": "#162238",
        "surface_alt": "#1e2e4a",
        "border": "#2a3b5c",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "accent": "#38bdf8",
        "good": "#4ade80",
        "warn": "#fbbf24",
        "purple": "#a78bfa",
        "badge_bg": "#14532d",
        "badge_text": "#86efac",
    },
    "light": {
        "bg_start": "#f8fafc",
        "bg_end": "#ecfeff",
        "surface": "#ffffff",
        "surface_alt": "#f1f5f9",
        "border": "#cbd5e1",
        "text": "#0f172a",
        "muted": "#475569",
        "accent": "#0284c7",
        "good": "#15803d",
        "warn": "#b45309",
        "purple": "#6d28d9",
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


def render_spotlight_svg(
    report: dict[str, Any],
    *,
    language: str = "zh-CN",
    theme: str = "dark",
) -> str:
    """将 RELEASE_SPOTLIGHT 报告渲染为 1200x630 开源发版工程聚焦 SVG 卡片(绝不排名)."""
    palette = _THEMES[normalize_svg_theme(theme)]
    is_zh = language.lower().startswith("zh")

    repo_name = str(report.get("repositoryName") or "repository")
    rel_range = report.get("releaseRange") or {}
    range_label = str(rel_range.get("label") or "")
    summary = report.get("summary") or {}

    delivered = int(summary.get("deliveredCommits", 0))
    completed = int(summary.get("completedItems", 0))
    high_diff = int(summary.get("highDifficultyItems", 0))
    contributors_count = int(summary.get("contributors", 0))
    areas_count = int(summary.get("areasTouched", 0))

    title = (
        f"{repo_name} · 发版工程聚焦"
        if is_zh
        else f"{repo_name} · Release Spotlight"
    )
    subtitle = (
        f"版本区间: {range_label} · 覆盖 {areas_count} 个模块 · 零排名透明致谢"
        if is_zh
        else f"Range: {range_label} · {areas_count} areas touched · Transparent, zero rankings"
    )
    badge_text = "开源发版确定性摘要" if is_zh else "RELEASE EVIDENCE SPOTLIGHT"

    kpis = [
        ("已交付提交" if is_zh else "Delivered Commits", str(delivered), palette["good"]),
        ("核心工作簇" if is_zh else "Shipped Items", str(completed), palette["accent"]),
        ("高复杂度变更" if is_zh else "Complex / High-Risk", str(high_diff), palette["warn"]),
        ("参与贡献者" if is_zh else "Contributors", str(contributors_count), palette["purple"]),
    ]

    kpi_svg: list[str] = []
    for idx, (label, val, col) in enumerate(kpis):
        x = 48 + idx * 282
        kpi_svg.append(
            f'<rect x="{x}" y="128" width="262" height="96" rx="14" '
            f'fill="{palette["surface"]}" stroke="{palette["border"]}" stroke-width="1.2"/>'
            f'<rect x="{x}" y="128" width="262" height="4" rx="2" fill="{col}"/>'
            f'<text x="{x + 18}" y="158" font-size="13" font-weight="600" '
            f'fill="{palette["muted"]}">{_esc(label)}</text>'
            f'<text x="{x + 18}" y="204" font-size="34" font-weight="800" '
            f'fill="{col}">{_esc(val)}</text>'
        )

    # 左栏: Top 5 工程亮点
    left_x, left_y, left_w, left_h = 48, 248, 650, 314
    hl_title = "核心交付亮点 (带 Evidence 溯源)" if is_zh else "Key Engineering Highlights"
    highlights = list(report.get("highlights") or [])[:5]
    hl_svg: list[str] = []
    if highlights:
        for idx, item in enumerate(highlights):
            iy = left_y + 52 + idx * 48
            m_title = _truncate(str(item.get("title") or ""), 46)
            area = str(item.get("area") or "root")
            diff = str(item.get("difficulty") or "STANDARD")
            evs = item.get("evidenceIds") or []
            ev_label = str(evs[0]) if evs else ""
            hl_svg.append(
                f'<rect x="{left_x + 20}" y="{iy}" width="{left_w - 40}" height="38" rx="8" '
                f'fill="{palette["surface_alt"]}"/>'
                f'<text x="{left_x + 34}" y="{iy + 24}" font-size="12.5" font-weight="600" '
                f'fill="{palette["text"]}">{_esc(m_title)}</text>'
                f'<text x="{left_x + left_w - 32}" y="{iy + 24}" text-anchor="end" '
                f'font-size="11" fill="{palette["accent"]}">'
                f"{_esc(area)} · {_esc(diff)} · {_esc(ev_label)}</text>"
            )
    else:
        empty_hl = "当前区间暂无已交付工作项" if is_zh else "No delivered items in this range"
        hl_svg.append(
            f'<text x="{left_x + 24}" y="{left_y + 92}" font-size="14" '
            f'fill="{palette["muted"]}">{_esc(empty_hl)}</text>'
        )

    # 右栏: 模块演进 + 按字母序排列的贡献者致谢
    right_x, right_y, right_w, right_h = 720, 248, 432, 314
    area_title = "模块演进与贡献者致谢" if is_zh else "Areas & Contributor Thanks"
    areas = list(report.get("areaBreakdown") or [])[:4]
    right_svg: list[str] = []
    max_a = max(1, max((int(a.get("commits", 0)) for a in areas), default=1))
    for idx, entry in enumerate(areas):
        ay = right_y + 54 + idx * 30
        a_name = _truncate(str(entry.get("name") or "root"), 18)
        a_commits = int(entry.get("commits", 0))
        bw = max(14, int(195 * a_commits / max_a))
        right_svg.append(
            f'<text x="{right_x + 22}" y="{ay + 14}" font-size="12" '
            f'fill="{palette["text"]}">{_esc(a_name)}</text>'
            f'<rect x="{right_x + 170}" y="{ay + 3}" width="{bw}" height="13" rx="4" '
            f'fill="{palette["accent"]}"/>'
            f'<text x="{right_x + 178 + bw}" y="{ay + 14}" font-size="11.5" '
            f'fill="{palette["muted"]}">{a_commits}</text>'
        )

    thanks_hdr = (
        "贡献者致谢 (按字母排序 · 绝不排名)"
        if is_zh
        else "Contributors (Alphabetical · Unranked)"
    )
    right_svg.append(
        f'<text x="{right_x + 22}" y="{right_y + 196}" font-size="12.5" font-weight="700" '
        f'fill="{palette["text"]}">{_esc(thanks_hdr)}</text>'
    )
    contributors = list(report.get("contributors") or [])
    if contributors:
        names = [str(c.get("name") or "") for c in contributors[:8]]
        extra = len(contributors) - len(names)
        if extra > 0:
            names.append(f"+{extra} more")
        # 分 2 行展示徽章名称
        line1 = ", ".join(names[:4])
        line2 = ", ".join(names[4:])
        right_svg.append(
            f'<text x="{right_x + 22}" y="{right_y + 226}" font-size="13" font-weight="600" '
            f'fill="{palette["purple"]}">{_esc(_truncate(line1, 46))}</text>'
        )
        if line2:
            right_svg.append(
                f'<text x="{right_x + 22}" y="{right_y + 252}" font-size="13" font-weight="600" '
                f'fill="{palette["purple"]}">{_esc(_truncate(line2, 46))}</text>'
            )
    else:
        none_txt = "无已交付贡献者记录" if is_zh else "No contributors in range"
        right_svg.append(
            f'<text x="{right_x + 22}" y="{right_y + 226}" font-size="13" '
            f'fill="{palette["muted"]}">{_esc(none_txt)}</text>'
        )

    footer_left = (
        "Generated with GCA · 透明发版里程碑与贡献致谢 (绝不生成员工绩效排名)"
        if is_zh
        else "Generated with GCA · Transparent Release Milestones (Zero Contributor Leaderboards)"
    )
    footer_right = "github.com/PANZERLEADER/git-contribution-analyzer"

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630" '
        'width="1200" height="630" role="img" '
        f'aria-label="{_esc(title)}">\n'
        "<defs>\n"
        '  <linearGradient id="slBgGrad" x1="0" y1="0" x2="1" y2="1">\n'
        f'    <stop offset="0%" stop-color="{palette["bg_start"]}"/>\n'
        f'    <stop offset="100%" stop-color="{palette["bg_end"]}"/>\n'
        "  </linearGradient>\n"
        "</defs>\n"
        f'<g font-family="{_FONT_STACK}">\n'
        '  <rect width="1200" height="630" rx="22" fill="url(#slBgGrad)"/>\n'
        f'  <rect x="1" y="1" width="1198" height="628" rx="21" fill="none" '
        f'stroke="{palette["border"]}" stroke-width="2"/>\n'
        f'  <text x="48" y="62" font-size="30" font-weight="800" fill="{palette["text"]}">'
        f"{_esc(_truncate(title, 44))}</text>\n"
        f'  <text x="48" y="94" font-size="15" fill="{palette["muted"]}">'
        f"{_esc(_truncate(subtitle, 74))}</text>\n"
        f'  <rect x="920" y="40" width="232" height="32" rx="16" fill="{palette["badge_bg"]}"/>\n'
        f'  <text x="1036" y="60" text-anchor="middle" font-size="12" font-weight="700" '
        f'fill="{palette["badge_text"]}">{_esc(badge_text)}</text>\n'
        f"  {''.join(kpi_svg)}\n"
        f'  <rect x="{left_x}" y="{left_y}" width="{left_w}" height="{left_h}" rx="14" '
        f'fill="{palette["surface"]}" stroke="{palette["border"]}" stroke-width="1.2"/>\n'
        f'  <text x="{left_x + 22}" y="{left_y + 34}" font-size="15" font-weight="700" '
        f'fill="{palette["text"]}">{_esc(hl_title)}</text>\n'
        f"  {''.join(hl_svg)}\n"
        f'  <rect x="{right_x}" y="{right_y}" width="{right_w}" height="{right_h}" rx="14" '
        f'fill="{palette["surface"]}" stroke="{palette["border"]}" stroke-width="1.2"/>\n'
        f'  <text x="{right_x + 22}" y="{right_y + 34}" font-size="15" font-weight="700" '
        f'fill="{palette["text"]}">{_esc(area_title)}</text>\n'
        f"  {''.join(right_svg)}\n"
        f'  <text x="48" y="600" font-size="12" fill="{palette["muted"]}">'
        f"{_esc(footer_left)}</text>\n"
        f'  <text x="1152" y="600" text-anchor="end" font-size="12" font-weight="600" '
        f'fill="{palette["accent"]}">{_esc(footer_right)}</text>\n'
        "</g>\n"
        "</svg>\n"
    )
