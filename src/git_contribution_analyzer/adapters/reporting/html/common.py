from __future__ import annotations

import html
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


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


