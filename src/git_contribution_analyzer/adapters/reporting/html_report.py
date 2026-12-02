from __future__ import annotations

import html
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.reporting.spotlight_svg import render_spotlight_svg
from git_contribution_analyzer.adapters.reporting.wrapped_svg import render_wrapped_svg


@dataclass(frozen=True, slots=True)
class _KpiCard:
    label: str
    value: str
    subtext: str = ""
    tone: str = "neutral"


@dataclass(frozen=True, slots=True)
class _BarItem:
    label: str
    value: int
    secondary: int = 0
    detail: str = ""


_CSS = """
:root {
  --bg: #f8fafc;
  --surface: #ffffff;
  --surface-alt: #f1f5f9;
  --border: #e2e8f0;
  --text: #0f172a;
  --muted: #475569;
  --accent: #2563eb;
  --accent-soft: #dbeafe;
  --good: #15803d;
  --good-soft: #dcfce7;
  --warn: #b45309;
  --warn-soft: #fef3c7;
  --danger: #b91c1c;
  --danger-soft: #fee2e2;
  --shadow: 0 1px 3px rgba(15, 23, 42, 0.08);
}
[data-theme="dark"] {
  --bg: #0b1120;
  --surface: #111827;
  --surface-alt: #1e293b;
  --border: #334155;
  --text: #f1f5f9;
  --muted: #94a3b8;
  --accent: #60a5fa;
  --accent-soft: #1e3a5f;
  --good: #4ade80;
  --good-soft: #14532d;
  --warn: #fbbf24;
  --warn-soft: #451a03;
  --danger: #f87171;
  --danger-soft: #450a0a;
  --shadow: 0 1px 4px rgba(0, 0, 0, 0.35);
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC",
    "Microsoft YaHei", sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.55;
}
.container {
  max-width: 1120px;
  margin: 0 auto;
  padding: 24px 20px 64px;
}
.header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  padding-bottom: 18px;
  border-bottom: 1px solid var(--border);
  margin-bottom: 24px;
}
.title { margin: 0 0 6px; font-size: 1.65rem; font-weight: 700; }
.subtitle { margin: 0; color: var(--muted); font-size: 0.92rem; }
.meta-pills { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.pill {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 0.8rem;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  color: var(--muted);
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.btn {
  appearance: none;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 0.85rem;
  cursor: pointer;
}
.btn:hover { border-color: var(--accent); color: var(--accent); }
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
  gap: 14px;
  margin-bottom: 24px;
}
.kpi-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 14px 16px;
  box-shadow: var(--shadow);
}
.kpi-label { font-size: 0.8rem; color: var(--muted); margin-bottom: 6px; }
.kpi-value { font-size: 1.6rem; font-weight: 700; line-height: 1.2; }
.kpi-sub { font-size: 0.8rem; color: var(--muted); margin-top: 4px; }
.tone-good .kpi-value { color: var(--good); }
.tone-warn .kpi-value { color: var(--warn); }
.tone-danger .kpi-value { color: var(--danger); }
.section {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 18px 20px;
  margin-bottom: 20px;
  box-shadow: var(--shadow);
}
.share-card-frame svg {
  width: 100%;
  height: auto;
  display: block;
  border-radius: 14px;
}
.ack-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.ack-chip {
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 8px 12px;
  font-size: 0.88rem;
}
.ack-chip small {
  color: var(--muted);
  display: block;
  font-size: 0.76rem;
  margin-top: 2px;
}
.section h2 {
  margin: 0 0 14px;
  font-size: 1.12rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 16px;
}
.search-input, .group-select {
  padding: 8px 12px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  font-size: 0.9rem;
}
.search-input { flex: 1; min-width: 220px; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
th, td {
  text-align: left;
  padding: 9px 10px;
  border-bottom: 1px solid var(--border);
}
th { color: var(--muted); font-weight: 600; background: var(--surface-alt); }
th.num, td.num { text-align: right; font-variant-numeric: tabular-nums; }
.item-list { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; }
.item-card {
  border: 1px solid var(--border);
  background: var(--surface-alt);
  border-radius: 10px;
  padding: 12px 14px;
}
.item-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}
.item-title { font-weight: 600; }
.tag {
  display: inline-block;
  font-size: 0.75rem;
  padding: 2px 8px;
  border-radius: 6px;
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--muted);
}
.tag-high { background: var(--danger-soft); color: var(--danger); border-color: transparent; }
.tag-warn { background: var(--warn-soft); color: var(--warn); border-color: transparent; }
.tag-good { background: var(--good-soft); color: var(--good); border-color: transparent; }
.ev-list { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.ev-badge {
  appearance: none;
  border: 1px solid var(--accent);
  background: var(--accent-soft);
  color: var(--accent);
  border-radius: 6px;
  padding: 2px 8px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.78rem;
  cursor: pointer;
}
.ev-badge:hover { opacity: 0.85; }
.notice {
  padding: 10px 14px;
  border-radius: 8px;
  background: var(--surface-alt);
  border-left: 3px solid var(--accent);
  font-size: 0.88rem;
  color: var(--muted);
}
.chart-svg { width: 100%; height: auto; display: block; }
.drawer {
  position: fixed;
  right: 20px;
  bottom: 20px;
  width: min(460px, calc(100vw - 40px));
  max-height: 60vh;
  overflow: auto;
  background: var(--surface);
  border: 1px solid var(--accent);
  border-radius: 12px;
  padding: 16px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.25);
  z-index: 100;
}
.drawer[hidden] { display: none; }
.drawer-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}
.drawer-code {
  margin: 0;
  padding: 10px;
  border-radius: 8px;
  background: var(--surface-alt);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.8rem;
  white-space: pre-wrap;
  word-break: break-word;
}
.hidden-row { display: none !important; }
.footer-limits { font-size: 0.85rem; color: var(--muted); padding-left: 18px; margin: 0; }
@media print {
  body { background: #ffffff; color: #000000; }
  .toolbar, .filter-bar, .drawer { display: none !important; }
  .section, .kpi-card { box-shadow: none; break-inside: avoid; }
  tr { break-inside: avoid; }
}
"""

_JS = """
(function () {
  var root = document.documentElement;
  if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
    root.setAttribute("data-theme", "dark");
  }
  var themeBtn = document.getElementById("gca-theme-toggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var cur = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", cur);
    });
  }
  var printBtn = document.getElementById("gca-print-btn");
  if (printBtn) {
    printBtn.addEventListener("click", function () { window.print(); });
  }

  var searchInput = document.getElementById("gca-search");
  var groupSelect = document.getElementById("gca-group-filter");
  function applyFilters() {
    var q = searchInput ? searchInput.value.trim().toLowerCase() : "";
    var g = groupSelect ? groupSelect.value : "";
    var nodes = document.querySelectorAll("[data-filterable]");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      var text = (el.getAttribute("data-search") || el.textContent || "").toLowerCase();
      var grp = el.getAttribute("data-group") || "";
      var matchQ = !q || text.indexOf(q) !== -1;
      var matchG = !g || grp === g;
      if (matchQ && matchG) {
        el.classList.remove("hidden-row");
      } else {
        el.classList.add("hidden-row");
      }
    }
  }
  if (searchInput) searchInput.addEventListener("input", applyFilters);
  if (groupSelect) groupSelect.addEventListener("change", applyFilters);

  var dataEl = document.getElementById("gca-evidence-data");
  var evidenceIndex = {};
  if (dataEl && dataEl.textContent) {
    try {
      evidenceIndex = JSON.parse(dataEl.textContent);
    } catch (_err) {
      evidenceIndex = {};
    }
  }
  var drawer = document.getElementById("gca-evidence-drawer");
  var drawerTitle = document.getElementById("gca-drawer-title");
  var drawerBody = document.getElementById("gca-drawer-body");
  var drawerClose = document.getElementById("gca-drawer-close");
  if (drawerClose && drawer) {
    drawerClose.addEventListener("click", function () {
      drawer.setAttribute("hidden", "");
    });
  }
  document.addEventListener("click", function (ev) {
    var target = ev.target;
    if (!target || !target.getAttribute) return;
    var evId = target.getAttribute("data-ev-id");
    if (!evId || !drawer || !drawerTitle || !drawerBody) return;
    drawerTitle.textContent = evId;
    var detail = evidenceIndex[evId];
    if (detail) {
      drawerBody.textContent = JSON.stringify(detail, null, 2);
    } else {
      drawerBody.textContent = "Evidence ID: " + evId;
    }
    drawer.removeAttribute("hidden");
  });
})();
"""


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _safe_json_for_script(payload: Any) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _safe_repo_name(raw: Any) -> str:
    text = str(raw or "repository").strip()
    if not text:
        return "repository"
    return Path(text).name or text


def _fmt_delta(value: int) -> str:
    return f"+{value}" if value > 0 else str(value)


def _render_kpi_grid(cards: list[_KpiCard]) -> str:
    parts = ['<section class="kpi-grid">']
    for card in cards:
        tone_cls = f" tone-{_esc(card.tone)}" if card.tone != "neutral" else ""
        sub_html = f'<div class="kpi-sub">{_esc(card.subtext)}</div>' if card.subtext else ""
        parts.append(
            f'<div class="kpi-card{tone_cls}">'
            f'<div class="kpi-label">{_esc(card.label)}</div>'
            f'<div class="kpi-value">{_esc(card.value)}</div>'
            f"{sub_html}</div>"
        )
    parts.append("</section>")
    return "\n".join(parts)


def _render_svg_bar_chart(
    title: str,
    bars: list[_BarItem],
    *,
    primary_label: str = "Primary",
    secondary_label: str | None = None,
) -> str:
    if not bars:
        return ""
    max_val = max(max(item.value, item.secondary) for item in bars)
    max_val = max(max_val, 1)
    row_h = 34 if secondary_label is None else 42
    top_pad = 14
    svg_h = top_pad + len(bars) * row_h + 10
    label_w = 180
    bar_max_w = 420
    svg_w = 720

    svg_lines = [
        f'<div class="section"><h2>{_esc(title)}</h2>',
        f'<svg class="chart-svg" viewBox="0 0 {svg_w} {svg_h}" role="img" '
        f'aria-label="{_esc(title)}">',
    ]
    for idx, item in enumerate(bars):
        y = top_pad + idx * row_h
        w1 = max(2, int((item.value / max_val) * bar_max_w)) if item.value > 0 else 0
        svg_lines.append(
            f'<text x="4" y="{y + 15}" fill="currentColor" font-size="12">'
            f"{_esc(item.label[:24])}</text>"
        )
        svg_lines.append(
            f'<rect x="{label_w}" y="{y + 3}" width="{w1}" height="14" rx="4" '
            f'fill="var(--accent)"></rect>'
        )
        val_text = item.detail or str(item.value)
        svg_lines.append(
            f'<text x="{label_w + w1 + 8}" y="{y + 15}" fill="var(--muted)" font-size="11">'
            f"{_esc(val_text)}</text>"
        )
        if secondary_label is not None:
            w2 = max(2, int((item.secondary / max_val) * bar_max_w)) if item.secondary > 0 else 0
            svg_lines.append(
                f'<rect x="{label_w}" y="{y + 20}" width="{w2}" height="10" rx="3" '
                f'fill="var(--good)" opacity="0.8"></rect>'
            )
            svg_lines.append(
                f'<text x="{label_w + w2 + 8}" y="{y + 29}" fill="var(--muted)" font-size="10">'
                f"{_esc(secondary_label)}: {item.secondary}</text>"
            )
    svg_lines.append("</svg>")
    if secondary_label is not None:
        svg_lines.append(
            f'<div class="subtitle" style="margin-top:6px;">'
            f'{_esc(primary_label)} (blue) / {_esc(secondary_label)} (green)</div>'
        )
    svg_lines.append("</div>")
    return "\n".join(svg_lines)


def _render_ev_badges(evidence_ids: list[str] | tuple[str, ...]) -> str:
    if not evidence_ids:
        return ""
    buttons = [
        f'<button type="button" class="ev-badge" data-ev-id="{_esc(ev)}">{_esc(ev)}</button>'
        for ev in evidence_ids
    ]
    return f'<div class="ev-list">{"".join(buttons)}</div>'


def _render_filter_bar(groups: list[str], *, is_zh: bool) -> str:
    placeholder = "搜索标题、仓库、分组或证据编号..." if is_zh else "Search items, repos, EV IDs..."
    all_label = "全部分组" if is_zh else "All groups"
    parts = [
        '<div class="filter-bar">',
        f'<input id="gca-search" class="search-input" type="search" '
        f'placeholder="{_esc(placeholder)}" aria-label="{_esc(placeholder)}">',
    ]
    if groups:
        opts = [f'<option value="">{_esc(all_label)}</option>']
        opts.extend(f'<option value="{_esc(g)}">{_esc(g)}</option>' for g in sorted(set(groups)))
        parts.append(f'<select id="gca-group-filter" class="group-select">{"".join(opts)}</select>')
    parts.append("</div>")
    return "\n".join(parts)


def _render_limitations(
    limitations: list[str] | tuple[str, ...],
    warnings: list[str] | tuple[str, ...],
    *,
    is_zh: bool,
) -> str:
    chunks: list[str] = []
    if warnings:
        w_title = "警告" if is_zh else "Warnings"
        items = "".join(f"<li>{_esc(w)}</li>" for w in warnings)
        chunks.append(
            f'<section class="section"><h2>{w_title}</h2>'
            f'<ul class="footer-limits">{items}</ul></section>'
        )
    if limitations:
        l_title = "证据边界与限制" if is_zh else "Evidence Boundaries & Limitations"
        items = "".join(f"<li>{_esc(lim)}</li>" for lim in limitations)
        chunks.append(
            f'<section class="section"><h2>{l_title}</h2>'
            f'<ul class="footer-limits">{items}</ul></section>'
        )
    return "\n".join(chunks)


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


def render_html_report(
    report: dict[str, Any],
    *,
    language: str = "zh-CN",
    include_email: bool = False,
) -> str:
    """将 GCA 确定性报告渲染为单文件、零外链、防 XSS 的交互式 HTML 页面."""
    effective_lang = str(report.get("language") or language)
    is_zh = effective_lang.lower().startswith("zh")
    report_type = str(report.get("reportType") or "PERSON")
    evidence_index: dict[str, Any] = {}

    if report_type == "PORTFOLIO_SUMMARY":
        title, subtitle, pills, body = _build_portfolio_summary_body(
            report,
            is_zh=is_zh,
            evidence_index=evidence_index,
        )
    elif report_type in {"RECAP", "PORTFOLIO_RECAP"}:
        title, subtitle, pills, body = _build_recap_body(
            report,
            is_zh=is_zh,
            evidence_index=evidence_index,
        )
    elif report_type in {"BRAG_DOCUMENT", "PORTFOLIO_BRAG_DOCUMENT"}:
        title, subtitle, pills, body = _build_brag_body(
            report,
            is_zh=is_zh,
            evidence_index=evidence_index,
        )
    elif report_type in {"WRAPPED", "PORTFOLIO_WRAPPED"}:
        title, subtitle, pills, body = _build_wrapped_body(
            report,
            is_zh=is_zh,
            evidence_index=evidence_index,
        )
    elif report_type == "RELEASE_SPOTLIGHT":
        title, subtitle, pills, body = _build_spotlight_body(
            report,
            is_zh=is_zh,
            evidence_index=evidence_index,
        )
    elif report_type == "CLAIM_AUDIT":
        title, subtitle, pills, body = _build_claim_audit_body(
            report,
            is_zh=is_zh,
            evidence_index=evidence_index,
        )
    elif report_type == "PORTFOLIO_RESUME":
        title, subtitle, pills, body = _build_portfolio_resume_body(
            report,
            is_zh=is_zh,
            evidence_index=evidence_index,
        )
    else:
        title, subtitle, pills, body = _build_single_repo_body(
            report,
            is_zh=is_zh,
            include_email=include_email,
            evidence_index=evidence_index,
        )

    pills_html = "".join(f'<span class="pill">{_esc(p)}</span>' for p in pills if p)
    theme_label = "切换主题" if is_zh else "Toggle Theme"
    print_label = "打印 / 导出 PDF" if is_zh else "Print / PDF"
    close_label = "关闭" if is_zh else "Close"
    html_lang = "zh-CN" if is_zh else "en"

    return (
        "<!DOCTYPE html>\n"
        f'<html lang="{html_lang}">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(title)}</title>\n"
        f"<style>{_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        '<main class="container">\n'
        '<header class="header">\n'
        "<div>\n"
        f'<h1 class="title">{_esc(title)}</h1>\n'
        f'<p class="subtitle">{_esc(subtitle)}</p>\n'
        f'<div class="meta-pills">{pills_html}</div>\n'
        "</div>\n"
        '<div class="toolbar">\n'
        f'<button id="gca-theme-toggle" class="btn" type="button">{_esc(theme_label)}</button>\n'
        f'<button id="gca-print-btn" class="btn" type="button">{_esc(print_label)}</button>\n'
        "</div>\n"
        "</header>\n"
        f"{body}\n"
        "</main>\n"
        '<aside id="gca-evidence-drawer" class="drawer" hidden>\n'
        '<div class="drawer-head">\n'
        '<strong id="gca-drawer-title">Evidence</strong>\n'
        f'<button id="gca-drawer-close" class="btn" type="button">{_esc(close_label)}</button>\n'
        "</div>\n"
        '<pre id="gca-drawer-body" class="drawer-code"></pre>\n'
        "</aside>\n"
        '<script id="gca-evidence-data" type="application/json">'
        f"{_safe_json_for_script(evidence_index)}"
        "</script>\n"
        f"<script>{_JS}</script>\n"
        "</body>\n"
        "</html>\n"
    )
