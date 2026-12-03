from __future__ import annotations

import webbrowser
from pathlib import Path
from typing import Any


def run_generate_recap(ctrl: Any, values: dict[str, Any]) -> None:
    path = ctrl._require_repository()
    if path is None:
        return
    person = ctrl._optional_text(values.get("person"))
    window = ctrl._optional_text(values.get("window")) or "7d"
    language = str(values.get("language", "zh-CN"))
    export_html = bool(values.get("exportHtml", False))
    open_html = bool(values.get("openHtml", False))

    def on_success(result: dict[str, Any]) -> None:
        ctrl._recap_markdown = str(result.get("markdown") or "")
        html_path = str(result.get("htmlPath") or "")
        ctrl._last_html_report_path = html_path
        ctrl.recapChanged.emit()
        if open_html and html_path:
            webbrowser.open(Path(html_path).resolve().as_uri())
        ctrl.notification.emit(f"Recap ready ({html_path})" if html_path else "Recap generated")

    ctrl._submit(
        path,
        "recap",
        False,
        lambda reporter, token: ctrl._facade.generate_recap(
            path,
            person_selector=person,
            window=window,
            language=language,
            export_html=export_html or open_html,
            progress=reporter,
            cancellation=token,
        ),
        on_success,
    )


def run_generate_brag(ctrl: Any, values: dict[str, Any]) -> None:
    path = ctrl._require_repository()
    if path is None:
        return
    person = ctrl._optional_text(values.get("person"))
    year_text = ctrl._optional_text(values.get("year"))
    year = int(year_text) if year_text and year_text.isdigit() else None
    quarter = ctrl._optional_text(values.get("quarter"))
    language = str(values.get("language", "zh-CN"))
    export_html = bool(values.get("exportHtml", False))
    open_html = bool(values.get("openHtml", False))

    def on_success(result: dict[str, Any]) -> None:
        ctrl._recap_markdown = str(result.get("markdown") or "")
        html_path = str(result.get("htmlPath") or "")
        ctrl._last_html_report_path = html_path
        ctrl.recapChanged.emit()
        if open_html and html_path:
            webbrowser.open(Path(html_path).resolve().as_uri())
        ctrl.notification.emit(
            f"Brag document ready ({html_path})" if html_path else "Brag document generated"
        )

    ctrl._submit(
        path,
        "brag",
        False,
        lambda reporter, token: ctrl._facade.generate_brag(
            path,
            person_selector=person,
            year=year,
            quarter=quarter,
            language=language,
            export_html=export_html or open_html,
            progress=reporter,
            cancellation=token,
        ),
        on_success,
    )


def run_refresh_outcomes(ctrl: Any) -> None:
    path = ctrl._require_repository()
    if path is None:
        return

    def on_success(result: dict[str, Any]) -> None:
        rows = [
            {
                **item,
                "evidenceSummary": ", ".join(item.get("evidenceIds", [])),
            }
            for item in result.get("outcomes", [])
        ]
        ctrl._outcomes_model.set_rows(rows)
        ctrl.outcomesChanged.emit()

    ctrl._submit(
        path,
        "list_outcomes",
        False,
        lambda reporter, token: ctrl._facade.list_outcomes(path),
        on_success,
    )


def run_add_outcome(ctrl: Any, values: dict[str, Any]) -> None:
    path = ctrl._require_repository()
    if path is None:
        return
    evidence_ids = ctrl._split_values(str(values.get("evidenceIds", "")))
    tags = ctrl._split_values(str(values.get("tags", "")))
    verify_ev = bool(values.get("verifyEvidence", True))

    def on_success(result: dict[str, Any]) -> None:
        added_id = str((result.get("outcome") or {}).get("id") or "")
        ctrl.notification.emit(f"Saved outcome {added_id}")
        ctrl.refreshOutcomes()

    ctrl._submit(
        path,
        "add_outcome",
        True,
        lambda reporter, token: ctrl._facade.add_outcome(
            path,
            text=str(values.get("text", "")),
            source=str(values.get("source", "")),
            verified_by=str(values.get("verifiedBy", "")),
            verified_at=ctrl._optional_text(values.get("verifiedAt")),
            evidence_ids=evidence_ids,
            tags=tags,
            verify_evidence=verify_ev,
        ),
        on_success,
    )


def run_remove_outcome(ctrl: Any, outcome_id: str) -> None:
    path = ctrl._require_repository()
    if path is None:
        return

    def on_success(result: dict[str, Any]) -> None:
        ctrl.notification.emit(f"Removed outcome {result.get('removedId', '')}")
        ctrl.refreshOutcomes()

    ctrl._submit(
        path,
        "remove_outcome",
        True,
        lambda reporter, token: ctrl._facade.remove_outcome(path, outcome_id.strip()),
        on_success,
    )


def run_audit_claims(ctrl: Any, values: dict[str, Any]) -> None:
    path = ctrl._require_repository()
    if path is None:
        return
    markdown_text = str(values.get("markdownText", ""))
    person = ctrl._optional_text(values.get("person"))
    language = str(values.get("language", "zh-CN"))
    export_html = bool(values.get("exportHtml", False))
    open_html = bool(values.get("openHtml", False))

    def on_success(result: dict[str, Any]) -> None:
        report = result.get("report") or {}
        summary = report.get("summary") or {}
        ctrl._audit_passed = bool(result.get("ok", False))
        ctrl._audit_markdown = str(result.get("markdown") or "")
        total = int(summary.get("totalClaims", 0))
        failed = int(summary.get("failedClaims", 0))
        warned = int(summary.get("warningClaims", 0))
        ctrl._audit_summary = (
            f"PASS · {total} claims ({warned} warnings)"
            if ctrl._audit_passed
            else f"ISSUES FOUND · {failed} failed / {warned} warnings ({total} claims)"
        )
        html_path = str(result.get("htmlPath") or "")
        ctrl._last_audit_html_path = html_path
        ctrl.auditChanged.emit()
        if open_html and html_path:
            webbrowser.open(Path(html_path).resolve().as_uri())
        ctrl.notification.emit(
            "Claim audit passed" if ctrl._audit_passed else "Claim audit found issues"
        )

    ctrl._submit(
        path,
        "audit_claims",
        False,
        lambda reporter, token: ctrl._facade.audit_claims(
            path,
            markdown_text=markdown_text,
            person_selector=person,
            language=language,
            export_html=export_html or open_html,
        ),
        on_success,
    )


def run_generate_wrapped(ctrl: Any, values: dict[str, Any]) -> None:
    path = ctrl._require_repository()
    if path is None:
        return
    person = ctrl._optional_text(values.get("person"))
    year_text = ctrl._optional_text(values.get("year"))
    year = int(year_text) if year_text and year_text.isdigit() else None
    quarter = ctrl._optional_text(values.get("quarter"))
    privacy = ctrl._optional_text(values.get("privacy")) or "public"
    theme = ctrl._optional_text(values.get("theme")) or "dark"
    language = str(values.get("language", "zh-CN"))
    export_html = bool(values.get("exportHtml", False))
    export_svg = bool(values.get("exportSvg", True))
    open_html = bool(values.get("openHtml", False))

    def on_success(result: dict[str, Any]) -> None:
        ctrl._shareable_markdown = str(result.get("markdown") or "")
        html_path = str(result.get("htmlPath") or "")
        svg_path = str(result.get("svgPath") or "")
        ctrl._last_shareable_html_path = html_path
        ctrl._last_svg_report_path = svg_path
        ctrl.shareablesChanged.emit()
        if open_html and html_path:
            webbrowser.open(Path(html_path).resolve().as_uri())
        ctrl.notification.emit(
            f"Wrapped ready ({svg_path or html_path})"
            if (svg_path or html_path)
            else "Wrapped generated"
        )

    ctrl._submit(
        path,
        "wrapped",
        False,
        lambda reporter, token: ctrl._facade.generate_wrapped(
            path,
            person_selector=person,
            year=year,
            quarter=quarter,
            privacy_mode=privacy,
            theme=theme,
            language=language,
            export_html=export_html or open_html,
            export_svg=export_svg,
            progress=reporter,
            cancellation=token,
        ),
        on_success,
    )


def run_generate_spotlight(ctrl: Any, values: dict[str, Any]) -> None:
    path = ctrl._require_repository()
    if path is None:
        return
    since_tag = ctrl._optional_text(values.get("sinceTag"))
    until_tag = ctrl._optional_text(values.get("untilTag"))
    branch = ctrl._optional_text(values.get("branch"))
    theme = ctrl._optional_text(values.get("theme")) or "dark"
    language = str(values.get("language", "zh-CN"))
    export_html = bool(values.get("exportHtml", False))
    export_svg = bool(values.get("exportSvg", True))
    open_html = bool(values.get("openHtml", False))

    def on_success(result: dict[str, Any]) -> None:
        ctrl._shareable_markdown = str(result.get("markdown") or "")
        html_path = str(result.get("htmlPath") or "")
        svg_path = str(result.get("svgPath") or "")
        ctrl._last_shareable_html_path = html_path
        ctrl._last_svg_report_path = svg_path
        ctrl.shareablesChanged.emit()
        if open_html and html_path:
            webbrowser.open(Path(html_path).resolve().as_uri())
        ctrl.notification.emit(
            f"Spotlight ready ({svg_path or html_path})"
            if (svg_path or html_path)
            else "Spotlight generated"
        )

    ctrl._submit(
        path,
        "spotlight",
        False,
        lambda reporter, token: ctrl._facade.generate_spotlight(
            path,
            since_tag=since_tag,
            until_tag=until_tag,
            branch=branch,
            theme=theme,
            language=language,
            export_html=export_html or open_html,
            export_svg=export_svg,
            progress=reporter,
            cancellation=token,
        ),
        on_success,
    )
