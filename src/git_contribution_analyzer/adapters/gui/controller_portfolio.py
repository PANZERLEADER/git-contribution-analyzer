from __future__ import annotations

import json
import webbrowser
from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.gui.i18n import resolve_effective_ui_language
from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.reporting.portfolio_markdown import (
    render_portfolio_resume_markdown,
)
from git_contribution_analyzer.application.ports.cancellation import CancellationToken
from git_contribution_analyzer.application.ports.progress import ProgressReporter


def run_open_portfolio(ctrl: Any, value: str) -> None:
    path = ctrl._path_from_value(value)
    ctrl._clear_error()

    def on_success(status: dict[str, Any]) -> None:
        ctrl._portfolio_path = str(path.expanduser().resolve())
        ctrl._portfolio_status = dict(status)
        repos = status.get("repositories") or []
        ctrl._portfolio_repos_model.set_rows(
            [dict(item) for item in repos if isinstance(item, dict)]
        )
        ctrl._portfolio_output = json.dumps(status, ensure_ascii=False, indent=2)
        ctrl._settings.remember_portfolio(path)
        ctrl.portfolioChanged.emit()
        ctrl.recentChanged.emit()
        ctrl.notification.emit(f"Opened portfolio: {ctrl.portfolioName}")

    ctrl._submit(
        path,
        "portfolio_status",
        False,
        lambda reporter, token: ctrl._facade.portfolio_status(path),
        on_success,
    )


def run_sync_portfolio(ctrl: Any, full_rebuild: bool = False, concurrency: int = 2) -> None:
    path = ctrl._require_portfolio()
    if path is None:
        return

    def task(reporter: ProgressReporter, token: CancellationToken) -> dict[str, Any]:
        sync_result = ctrl._facade.portfolio_sync(
            path,
            full_rebuild=full_rebuild,
            concurrency=max(1, int(concurrency)),
            progress=reporter,
            cancellation=token,
        )
        status = ctrl._facade.portfolio_status(path)
        return {"sync": sync_result, "status": status}

    def on_success(payload: dict[str, Any]) -> None:
        status = payload.get("status")
        if isinstance(status, dict):
            ctrl._portfolio_status = status
            repos = status.get("repositories") or []
            ctrl._portfolio_repos_model.set_rows(
                [dict(item) for item in repos if isinstance(item, dict)]
            )
        ctrl._portfolio_output = json.dumps(payload.get("sync"), ensure_ascii=False, indent=2)
        ctrl.portfolioChanged.emit()
        ctrl.notification.emit("Portfolio sync completed")

    ctrl._submit(path, "portfolio_sync", True, task, on_success)


def run_assess_portfolio(ctrl: Any, values: dict[str, Any]) -> None:
    path = ctrl._require_portfolio()
    if path is None:
        return
    person = ctrl._optional_text(values.get("person"))
    if not person:
        ctrl._error_message = "Enter a person name or email for portfolio assessment"
        ctrl.errorChanged.emit()
        return
    refresh = bool(values.get("refresh", False))
    language = ctrl._optional_text(values.get("language")) or resolve_effective_ui_language(
        ctrl._ui_language
    )
    open_html = bool(values.get("openHtml", False))

    def task(reporter: ProgressReporter, token: CancellationToken) -> dict[str, Any]:
        envelope = ctrl._facade.portfolio_assess(
            path,
            person_selector=person,
            refresh=refresh,
            progress=reporter,
            cancellation=token,
        )
        report = envelope.get("report", envelope)
        reports_dir = path / ".gca-portfolio" / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        html_file = reports_dir / "gui-portfolio-summary.html"
        html_file.write_text(
            render_html_report(report, language=language),
            encoding="utf-8",
            newline="\n",
        )
        return {"report": report, "htmlPath": str(html_file)}

    def on_success(payload: dict[str, Any]) -> None:
        report = payload["report"]
        html_path = str(payload.get("htmlPath") or "")
        ctrl._last_portfolio_html_path = html_path
        ctrl._portfolio_output = json.dumps(report, ensure_ascii=False, indent=2)
        ctrl.portfolioChanged.emit()
        if open_html and html_path:
            webbrowser.open(Path(html_path).resolve().as_uri())
        ctrl.notification.emit("Portfolio assessment completed")

    ctrl._submit(path, "portfolio_assess", False, task, on_success)


def run_generate_portfolio_resume(ctrl: Any, values: dict[str, Any]) -> None:
    path = ctrl._require_portfolio()
    if path is None:
        return
    person = ctrl._optional_text(values.get("person"))
    if not person:
        ctrl._error_message = "Enter a person name or email for portfolio resume"
        ctrl.errorChanged.emit()
        return
    target_role = ctrl._optional_text(values.get("targetRole")) or ""
    language = ctrl._optional_text(values.get("language")) or resolve_effective_ui_language(
        ctrl._ui_language
    )
    style = ctrl._optional_text(values.get("style")) or "star"
    open_html = bool(values.get("openHtml", False))

    def task(reporter: ProgressReporter, token: CancellationToken) -> dict[str, Any]:
        envelope = ctrl._facade.portfolio_resume(
            path,
            person_selector=person,
            target_role=target_role,
            language=language,
            style=style,
            progress=reporter,
            cancellation=token,
        )
        report = envelope.get("report", envelope)
        markdown = render_portfolio_resume_markdown(report)
        reports_dir = path / ".gca-portfolio" / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        html_file = reports_dir / "gui-portfolio-resume.html"
        html_file.write_text(
            render_html_report(report, language=language),
            encoding="utf-8",
            newline="\n",
        )
        return {"report": report, "markdown": markdown, "htmlPath": str(html_file)}

    def on_success(payload: dict[str, Any]) -> None:
        html_path = str(payload.get("htmlPath") or "")
        ctrl._last_portfolio_html_path = html_path
        ctrl._portfolio_output = str(payload.get("markdown") or "")
        ctrl.portfolioChanged.emit()
        if open_html and html_path:
            webbrowser.open(Path(html_path).resolve().as_uri())
        ctrl.notification.emit("Portfolio resume generated")

    ctrl._submit(path, "portfolio_resume", False, task, on_success)


def run_verify_portfolio(ctrl: Any, values: dict[str, Any]) -> None:
    path = ctrl._require_portfolio()
    if path is None:
        return
    run_id = ctrl._optional_text(values.get("runId")) or "latest"
    resume_file = ctrl._optional_text(values.get("resumeFile"))
    resume_path = ctrl._path_from_value(resume_file) if resume_file else None

    def on_success(result: dict[str, Any]) -> None:
        ctrl._portfolio_output = json.dumps(result, ensure_ascii=False, indent=2)
        ctrl.portfolioChanged.emit()
        status_word = "passed" if result.get("ok") else "found issues"
        ctrl.notification.emit(f"Portfolio verification {status_word}")

    ctrl._submit(
        path,
        "portfolio_verify",
        False,
        lambda reporter, token: ctrl._facade.portfolio_verify(
            path,
            run_id=run_id,
            resume_markdown_path=resume_path,
        ),
        on_success,
    )
