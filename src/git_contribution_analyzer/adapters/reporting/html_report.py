from __future__ import annotations

from git_contribution_analyzer.adapters.reporting.html import render_html_report
from git_contribution_analyzer.adapters.reporting.html.common import (
    _CSS,
    _JS,
    _BarItem,
    _esc,
    _fmt_delta,
    _KpiCard,
    _render_ev_badges,
    _render_filter_bar,
    _render_kpi_grid,
    _render_limitations,
    _render_svg_bar_chart,
    _safe_json_for_script,
    _safe_repo_name,
)

__all__ = [
    '_CSS',
    '_JS',
    '_BarItem',
    '_KpiCard',
    '_esc',
    '_fmt_delta',
    '_render_ev_badges',
    '_render_filter_bar',
    '_render_kpi_grid',
    '_render_limitations',
    '_render_svg_bar_chart',
    '_safe_json_for_script',
    '_safe_repo_name',
    'render_html_report',
]
