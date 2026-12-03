from __future__ import annotations

from typing import Any

from git_contribution_analyzer.adapters.reporting.html.common import (
    _CSS,
    _JS,
    _esc,
    _safe_json_for_script,
)
from git_contribution_analyzer.adapters.reporting.html.portfolio_views import (
    _build_portfolio_resume_body,
    _build_portfolio_summary_body,
    _build_single_repo_body,
)
from git_contribution_analyzer.adapters.reporting.html.recap_brag_views import (
    _build_brag_body,
    _build_recap_body,
)
from git_contribution_analyzer.adapters.reporting.html.showcase_views import (
    _build_claim_audit_body,
    _build_insights_body,
    _build_spotlight_body,
    _build_wrapped_body,
)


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
    elif report_type == "REPOSITORY_INSIGHTS":
        title, subtitle, pills, body = _build_insights_body(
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
