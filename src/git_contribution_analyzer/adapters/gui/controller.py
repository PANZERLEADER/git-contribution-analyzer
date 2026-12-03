from __future__ import annotations

import json
import os
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from git_contribution_analyzer import __version__
from git_contribution_analyzer.adapters.gui.controller_helpers import (
    flatten_periods,
    flatten_work_items,
    format_portfolio_summary_text,
    optional_text,
    split_values,
)
from git_contribution_analyzer.adapters.gui.i18n import (
    normalize_ui_language,
    resolve_effective_ui_language,
    translate_ui,
)
from git_contribution_analyzer.adapters.gui.models.base_table import Column, DictTableModel
from git_contribution_analyzer.adapters.gui.settings import GuiSettings
from git_contribution_analyzer.adapters.gui.task_runner import RepositoryTaskRunner
from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.reporting.portfolio_markdown import (
    render_portfolio_resume_markdown,
)
from git_contribution_analyzer.application.dto.gui import (
    AssessmentRequest,
    ExportRequest,
    IdentityMapRequest,
    IdentityMergeRequest,
    ResumeRequest,
    StructuralBaselineRequest,
)
from git_contribution_analyzer.application.facades.gui import GuiApplicationFacade
from git_contribution_analyzer.application.ports.cancellation import CancellationToken
from git_contribution_analyzer.application.ports.progress import ProgressReporter

TaskCallable = Callable[[ProgressReporter, CancellationToken], Any]
SuccessCallback = Callable[[Any], None]


class GuiController(QObject):
    repositoryChanged = Signal()
    statusChanged = Signal()
    taskChanged = Signal()
    errorChanged = Signal()
    resultChanged = Signal()
    structuralChanged = Signal()
    recapChanged = Signal()
    outcomesChanged = Signal()
    auditChanged = Signal()
    shareablesChanged = Signal()
    portfolioChanged = Signal()
    languageChanged = Signal()
    recentChanged = Signal()
    notification = Signal(str)

    def __init__(
        self,
        *,
        facade: GuiApplicationFacade | None = None,
        task_runner: RepositoryTaskRunner | None = None,
        settings: GuiSettings | None = None,
    ) -> None:
        super().__init__()
        self._facade = facade or GuiApplicationFacade()
        self._runner = task_runner or RepositoryTaskRunner()
        self._settings = settings or GuiSettings()
        self._repository_path = ""
        self._status: dict[str, Any] = {}
        self._active_tasks: set[str] = set()
        self._task_stage = ""
        self._task_message = ""
        self._error_message = ""
        self._error_detail = ""
        self._current_run_id = ""
        self._completed_items = 0
        self._pending_items = 0
        self._current_report_json = ""
        self._recap_markdown = ""
        self._last_html_report_path = ""
        self._audit_markdown = ""
        self._audit_passed = True
        self._audit_summary = ""
        self._last_audit_html_path = ""
        self._shareable_markdown = ""
        self._last_shareable_html_path = ""
        self._last_svg_report_path = ""
        self._ui_language = self._settings.language()
        self._portfolio_path = ""
        self._portfolio_status: dict[str, Any] = {}
        self._portfolio_output = ""
        self._last_portfolio_html_path = ""
        self._callbacks: dict[str, SuccessCallback] = {}

        self._people_model = DictTableModel(
            columns=(
                Column("name", "Name"),
                Column("email", "Email"),
                Column("kind", "Kind"),
                Column("confirmed", "Confirmed"),
            )
        )
        self._work_items_model = DictTableModel(
            columns=(
                Column("id", "ID"),
                Column("title", "Work item"),
                Column("completion", "Completion"),
                Column("size", "Size"),
                Column("difficulty", "Difficulty"),
            )
        )
        self._evidence_model = DictTableModel(
            columns=(
                Column("id", "ID"),
                Column("type", "Type"),
                Column("summary", "Evidence"),
            )
        )
        self._runs_model = DictTableModel(
            columns=(
                Column("id", "Run ID"),
                Column("runType", "Type"),
                Column("status", "Status"),
                Column("startedAt", "Started"),
            )
        )
        self._trends_model = DictTableModel(
            columns=(
                Column("periodIndex", "Index"),
                Column("label", "Period"),
                Column("completedItems", "Completed"),
                Column("pendingItems", "Pending"),
                Column("commits", "Commits"),
            )
        )
        self._providers_model = DictTableModel(
            columns=(
                Column("id", "Provider"),
                Column("selected", "Selected"),
                Column("localExecution", "Local"),
                Column("requiresApiKey", "API key"),
            )
        )
        self._structural_hotspots_model = DictTableModel(
            columns=(
                Column("path", "Path"),
                Column("changeCount", "Changes"),
                Column("percentile", "Percentile"),
                Column("confidence", "Confidence"),
            )
        )
        self._structural_couplings_model = DictTableModel(
            columns=(
                Column("leftPath", "Left path"),
                Column("rightPath", "Right path"),
                Column("coChangeCount", "Co-changes"),
                Column("jaccard", "Jaccard"),
                Column("confidence", "Confidence"),
            )
        )
        self._outcomes_model = DictTableModel(
            columns=(
                Column("id", "ID"),
                Column("text", "Outcome"),
                Column("verifiedBy", "Verified by"),
                Column("verifiedAt", "Date"),
                Column("evidenceSummary", "Evidence"),
            )
        )
        self._portfolio_repos_model = DictTableModel(
            columns=(
                Column("repoKey", "Repo Key"),
                Column("group", "Group"),
                Column("workspaceInitialized", "Initialized"),
                Column("indexedCommits", "Commits"),
            )
        )

        self._runner.taskStarted.connect(self._task_started)
        self._runner.taskProgress.connect(self._task_progress)
        self._runner.taskSucceeded.connect(self._task_succeeded)
        self._runner.taskFailed.connect(self._task_failed)
        self._runner.taskCancelled.connect(self._task_cancelled)

    @Property(str, notify=repositoryChanged)
    def repositoryPath(self) -> str:
        return self._repository_path

    @Property(str, notify=repositoryChanged)
    def repositoryName(self) -> str:
        return Path(self._repository_path).name if self._repository_path else "No repository"

    @Property(str, constant=True)
    def appVersion(self) -> str:
        return __version__

    @Property(bool, constant=True)
    def chartsEnabled(self) -> bool:
        return os.environ.get("QT_QPA_PLATFORM", "").casefold() != "offscreen"

    @Property(bool, notify=statusChanged)
    def workspaceInitialized(self) -> bool:
        return bool(self._status.get("workspaceInitialized", False))

    @Property(bool, notify=statusChanged)
    def databaseHealthy(self) -> bool:
        return bool(self._status.get("databaseHealthy", False))

    @Property(str, notify=statusChanged)
    def indexStatus(self) -> str:
        return str(self._status.get("indexStatus", "not initialized"))

    @Property(int, notify=statusChanged)
    def indexedCommits(self) -> int:
        return int(self._status.get("indexedCommits", 0))

    @Property(int, notify=statusChanged)
    def identityCount(self) -> int:
        return int(self._status.get("identities", 0))

    @Property(int, notify=statusChanged)
    def unresolvedIdentityCount(self) -> int:
        return int(self._status.get("unresolvedIdentities", 0))

    @Property(int, notify=structuralChanged)
    def structuralBaselineCount(self) -> int:
        return int(self._structural_status().get("baselineCount", 0))

    @Property(str, notify=structuralChanged)
    def structuralLatestBaselineId(self) -> str:
        return str(self._structural_status().get("latestBaselineId") or "")

    @Property(int, notify=structuralChanged)
    def structuralProcessedCommits(self) -> int:
        return int(self._structural_status().get("processedCommits", 0))

    @Property(bool, notify=taskChanged)
    def busy(self) -> bool:
        return bool(self._active_tasks)

    @Property(str, notify=taskChanged)
    def taskStage(self) -> str:
        return self._task_stage

    @Property(str, notify=taskChanged)
    def taskMessage(self) -> str:
        return self._task_message

    @Property(str, notify=errorChanged)
    def errorMessage(self) -> str:
        return self._error_message

    @Property(str, notify=errorChanged)
    def errorDetail(self) -> str:
        return self._error_detail

    @Property(str, notify=resultChanged)
    def currentRunId(self) -> str:
        return self._current_run_id

    @Property(int, notify=resultChanged)
    def completedItems(self) -> int:
        return self._completed_items

    @Property(int, notify=resultChanged)
    def pendingItems(self) -> int:
        return self._pending_items

    @Property(str, notify=resultChanged)
    def currentReportJson(self) -> str:
        return self._current_report_json

    @Property(list, notify=recentChanged)
    def recentRepositories(self) -> list[str]:
        return self._settings.recent_repositories()

    @Property(QObject, constant=True)
    def peopleModel(self) -> QObject:
        return self._people_model

    @Property(QObject, constant=True)
    def workItemsModel(self) -> QObject:
        return self._work_items_model

    @Property(QObject, constant=True)
    def evidenceModel(self) -> QObject:
        return self._evidence_model

    @Property(QObject, constant=True)
    def runsModel(self) -> QObject:
        return self._runs_model

    @Property(QObject, constant=True)
    def trendsModel(self) -> QObject:
        return self._trends_model

    @Property(QObject, constant=True)
    def providersModel(self) -> QObject:
        return self._providers_model

    @Property(QObject, constant=True)
    def structuralHotspotsModel(self) -> QObject:
        return self._structural_hotspots_model

    @Property(QObject, constant=True)
    def structuralCouplingsModel(self) -> QObject:
        return self._structural_couplings_model

    @Property(QObject, constant=True)
    def outcomesModel(self) -> QObject:
        return self._outcomes_model

    @Property(str, notify=recapChanged)
    def recapMarkdown(self) -> str:
        return self._recap_markdown

    @Property(str, notify=recapChanged)
    def lastHtmlReportPath(self) -> str:
        return self._last_html_report_path

    @Property(str, notify=auditChanged)
    def auditMarkdown(self) -> str:
        return self._audit_markdown

    @Property(bool, notify=auditChanged)
    def auditPassed(self) -> bool:
        return self._audit_passed

    @Property(str, notify=auditChanged)
    def auditSummary(self) -> str:
        return self._audit_summary

    @Property(str, notify=auditChanged)
    def lastAuditHtmlPath(self) -> str:
        return self._last_audit_html_path

    @Property(str, notify=shareablesChanged)
    def shareableMarkdown(self) -> str:
        return self._shareable_markdown

    @Property(str, notify=shareablesChanged)
    def lastShareableHtmlPath(self) -> str:
        return self._last_shareable_html_path

    @Property(str, notify=shareablesChanged)
    def lastSvgReportPath(self) -> str:
        return self._last_svg_report_path

    @Property(str, notify=languageChanged)
    def uiLanguage(self) -> str:
        return self._ui_language

    @Property(str, notify=languageChanged)
    def effectiveUiLanguage(self) -> str:
        return resolve_effective_ui_language(self._ui_language)

    @Property(str, notify=portfolioChanged)
    def portfolioPath(self) -> str:
        return self._portfolio_path

    @Property(str, notify=portfolioChanged)
    def portfolioName(self) -> str:
        if not self._portfolio_path:
            return ""
        return str(
            self._portfolio_status.get("portfolioName")
            or self._portfolio_status.get("name")
            or Path(self._portfolio_path).name
        )

    @Property(str, notify=portfolioChanged)
    def portfolioSummary(self) -> str:
        if not self._portfolio_status:
            return ""
        return format_portfolio_summary_text(self._portfolio_status)

    @Property(str, notify=portfolioChanged)
    def portfolioOutput(self) -> str:
        return self._portfolio_output

    @Property(str, notify=portfolioChanged)
    def lastPortfolioHtmlPath(self) -> str:
        return self._last_portfolio_html_path

    @Property(list, notify=recentChanged)
    def recentPortfolios(self) -> list[str]:
        return self._settings.recent_portfolios()

    @Property(QObject, constant=True)
    def portfolioReposModel(self) -> QObject:
        return self._portfolio_repos_model

    @Slot(str, str, result=str)
    def translate(self, text: str, language: str = "") -> str:
        target = language or resolve_effective_ui_language(self._ui_language)
        return translate_ui(text, target)

    @Slot(str)
    def setUiLanguage(self, language: str) -> None:
        normalized = normalize_ui_language(language)
        self._settings.set_language(normalized)
        self._ui_language = normalized
        self.languageChanged.emit()
        effective = resolve_effective_ui_language(self._ui_language)
        self.notification.emit(f"Language updated: {effective}")

    @Slot(str)
    def openRepository(self, value: str) -> None:
        path = self._path_from_value(value)
        self._clear_error()
        self._submit(
            path,
            "open_repository",
            False,
            lambda reporter, token: self._facade.open_repository(path),
            lambda result: self._apply_open_repository(path, result),
        )

    @Slot()
    def initializeRepository(self) -> None:
        path = self._require_repository()
        if path is None:
            return
        self._submit(
            path,
            "initialize",
            True,
            lambda reporter, token: self._facade.initialize(
                path,
                progress=reporter,
                cancellation=token,
            ),
            lambda result: self._apply_status(result, "Workspace initialized"),
        )

    @Slot()
    def syncRepository(self) -> None:
        self._run_index(False)

    @Slot()
    def rebuildIndex(self) -> None:
        self._run_index(True)

    @Slot()
    def runDoctor(self) -> None:
        path = self._require_repository()
        if path is None:
            return
        self._submit(
            path,
            "doctor",
            False,
            lambda reporter, token: self._facade.doctor(path),
            lambda result: self._show_json_result(result, "Doctor completed"),
        )

    @Slot()
    def refreshStructural(self) -> None:
        path = self._require_repository()
        if path is None or not self.workspaceInitialized:
            return
        self._submit(
            path,
            "structural_status",
            False,
            lambda reporter, token: self._facade.structural_status(path),
            self._apply_structural_status,
        )

    @Slot("QVariantMap")
    def rebuildStructural(self, values: dict[str, Any]) -> None:
        path = self._require_repository()
        if path is None:
            return
        request = StructuralBaselineRequest(
            repository=path,
            cutoff_text=self._optional_text(values.get("cutoff")),
            branch=self._optional_text(values.get("branch")),
            scope=self._optional_text(values.get("scope")),
            time_strategy=str(values.get("timeStrategy", "lifetime")),
        )
        self._submit(
            path,
            "structural_rebuild",
            True,
            lambda reporter, token: self._facade.rebuild_structural(
                request,
                progress=reporter,
                cancellation=token,
            ),
            self._apply_structural_baseline,
        )

    @Slot(str)
    def showStructural(self, baseline_id: str) -> None:
        path = self._require_repository()
        if path is None:
            return
        target = baseline_id.strip() or str(
            self._structural_status().get("latestBaselineId") or ""
        )
        if not target:
            self.notification.emit("No structural baseline is available")
            return
        self._submit(
            path,
            "structural_show",
            False,
            lambda reporter, token: self._facade.show_structural(path, target),
            self._apply_structural_baseline,
        )

    @Slot(int)
    def pruneStructural(self, keep: int) -> None:
        path = self._require_repository()
        if path is None:
            return
        self._submit(
            path,
            "structural_prune",
            True,
            lambda reporter, token: self._facade.prune_structural(path, keep=keep),
            self._apply_structural_prune,
        )

    @Slot()
    def refreshIdentities(self) -> None:
        path = self._require_repository()
        if path is None or not self.workspaceInitialized:
            return
        self._submit(
            path,
            "identities",
            False,
            lambda reporter, token: self._facade.list_identities(path),
            self._apply_identities,
        )

    @Slot()
    def refreshRuns(self) -> None:
        path = self._require_repository()
        if path is None or not self.workspaceInitialized:
            return
        self._submit(
            path,
            "runs",
            False,
            lambda reporter, token: self._facade.list_runs(path),
            self._apply_runs,
        )

    @Slot()
    def refreshProviders(self) -> None:
        path = self._require_repository()
        if path is None or not self.workspaceInitialized:
            return
        self._submit(
            path,
            "providers",
            False,
            lambda reporter, token: self._facade.list_providers(path),
            self._apply_providers,
        )

    @Slot("QVariantMap")
    def runAssessment(self, values: dict[str, Any]) -> None:
        path = self._require_repository()
        if path is None:
            return
        request = AssessmentRequest(
            repository=path,
            person_selectors=tuple(str(item) for item in values.get("persons", [])),
            all_people=bool(values.get("allPeople", False)),
            exclude_selectors=tuple(str(item) for item in values.get("excludePersons", [])),
            rank_by=tuple(str(item) for item in values.get("rankBy", [])),
            since_text=self._optional_text(values.get("since")),
            until_text=self._optional_text(values.get("until")),
            period=self._optional_text(values.get("period")),
            branch=self._optional_text(values.get("branch")),
            release=self._optional_text(values.get("release")),
            scope=self._optional_text(values.get("scope")),
            delivery=self._optional_text(values.get("delivery")),
            time_basis=str(values.get("timeBasis", "authored")),
            use_llm=bool(values.get("useLlm", True)),
        )
        self._submit(
            path,
            "assess",
            True,
            lambda reporter, token: self._facade.assess(
                request,
                progress=reporter,
                cancellation=token,
            ),
            self._apply_report,
        )

    @Slot(str)
    def loadRun(self, run_id: str) -> None:
        path = self._require_repository()
        if path is None:
            return
        self._submit(
            path,
            "load_run",
            False,
            lambda reporter, token: self._facade.get_run(path, run_id),
            self._apply_report,
        )

    @Slot(str, str)
    def compareRuns(self, base_run_id: str, target_run_id: str) -> None:
        path = self._require_repository()
        if path is None:
            return
        self._submit(
            path,
            "compare_runs",
            False,
            lambda reporter, token: self._facade.compare_runs(path, base_run_id, target_run_id),
            lambda result: self._show_json_result(result, "Run comparison loaded"),
        )

    @Slot(str, str, str, bool, bool)
    def exportRun(
        self,
        run_id: str,
        report_format: str,
        target_value: str,
        include_email: bool,
        overwrite: bool,
    ) -> None:
        path = self._require_repository()
        if path is None:
            return
        request = ExportRequest(
            repository=path,
            run_id=run_id,
            report_format=report_format,
            target=self._path_from_value(target_value),
            include_email=include_email,
            overwrite=overwrite,
        )
        self._submit(
            path,
            "export",
            False,
            lambda reporter, token: self._facade.export_report(request),
            lambda result: self.notification.emit(f"Report written: {result}"),
        )

    @Slot(str, str, str, str)
    def mapIdentity(
        self,
        name: str,
        email: str,
        person_name: str,
        person_email: str,
    ) -> None:
        path = self._require_repository()
        if path is None:
            return
        request = IdentityMapRequest(
            repository=path,
            name=name,
            email=email,
            person_name=person_name,
            person_email=person_email,
        )
        self._submit(
            path,
            "map_identity",
            True,
            lambda reporter, token: self._facade.map_identity(request),
            lambda result: self._identity_changed("Identity mapped"),
        )

    @Slot(str, str, bool)
    def mergeIdentities(self, sources_text: str, target: str, preview_only: bool) -> None:
        path = self._require_repository()
        if path is None:
            return
        request = IdentityMergeRequest(
            repository=path,
            sources=self._split_values(sources_text),
            target=target.strip(),
        )
        operation_name = "preview_identity_merge" if preview_only else "merge_identities"

        def operation(reporter: ProgressReporter, token: CancellationToken) -> Any:
            del reporter, token
            if preview_only:
                return self._facade.preview_identity_merge(request)
            return self._facade.merge_identities(request)

        self._submit(
            path,
            operation_name,
            not preview_only,
            operation,
            lambda result: (
                self._show_json_result(result, "Merge preview loaded")
                if preview_only
                else self._identity_changed("Identities merged")
            ),
        )

    @Slot(str)
    def listIdentityMerges(self, status: str = "ALL") -> None:
        path = self._require_repository()
        if path is None:
            return
        self._submit(
            path,
            "list_identity_merges",
            False,
            lambda reporter, token: self._facade.list_identity_merges(path, status=status),
            lambda result: self._show_json_result(result, "Identity merge history loaded"),
        )

    @Slot(str)
    def unmergeIdentity(self, merge_id: str) -> None:
        path = self._require_repository()
        if path is None:
            return
        self._submit(
            path,
            "unmerge_identity",
            True,
            lambda reporter, token: self._facade.unmerge_identities(path, merge_id.strip()),
            lambda result: self._identity_changed("Identity merge reverted"),
        )

    @Slot("QVariantMap")
    def generateResume(self, values: dict[str, Any]) -> None:
        path = self._require_repository()
        if path is None:
            return
        request = ResumeRequest(
            repository=path,
            person_selector=str(values.get("person", "")),
            since_text=self._optional_text(values.get("since")),
            until_text=self._optional_text(values.get("until")),
            target_role=str(values.get("targetRole", "")),
            language=str(values.get("language", "zh-CN")),
            style=str(values.get("style", "concise")),
            max_bullets=int(values.get("maxBullets", 6)),
            include_pending=bool(values.get("includePending", False)),
            use_llm=bool(values.get("useLlm", True)),
        )
        self._submit(
            path,
            "resume",
            True,
            lambda reporter, token: self._facade.generate_resume(request),
            self._apply_report,
        )

    @Slot("QVariantMap")
    def generateRecap(self, values: dict[str, Any]) -> None:
        path = self._require_repository()
        if path is None:
            return
        person = self._optional_text(values.get("person"))
        window = self._optional_text(values.get("window")) or "7d"
        language = str(values.get("language", "zh-CN"))
        export_html = bool(values.get("exportHtml", False))
        open_html = bool(values.get("openHtml", False))

        def on_success(result: dict[str, Any]) -> None:
            self._recap_markdown = str(result.get("markdown") or "")
            html_path = str(result.get("htmlPath") or "")
            self._last_html_report_path = html_path
            self.recapChanged.emit()
            if open_html and html_path:
                webbrowser.open(Path(html_path).resolve().as_uri())
            self.notification.emit(
                f"Recap ready ({html_path})" if html_path else "Recap generated"
            )

        self._submit(
            path,
            "recap",
            False,
            lambda reporter, token: self._facade.generate_recap(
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

    @Slot("QVariantMap")
    def generateBrag(self, values: dict[str, Any]) -> None:
        path = self._require_repository()
        if path is None:
            return
        person = self._optional_text(values.get("person"))
        year_text = self._optional_text(values.get("year"))
        year = int(year_text) if year_text and year_text.isdigit() else None
        quarter = self._optional_text(values.get("quarter"))
        language = str(values.get("language", "zh-CN"))
        export_html = bool(values.get("exportHtml", False))
        open_html = bool(values.get("openHtml", False))

        def on_success(result: dict[str, Any]) -> None:
            self._recap_markdown = str(result.get("markdown") or "")
            html_path = str(result.get("htmlPath") or "")
            self._last_html_report_path = html_path
            self.recapChanged.emit()
            if open_html and html_path:
                webbrowser.open(Path(html_path).resolve().as_uri())
            self.notification.emit(
                f"Brag document ready ({html_path})"
                if html_path
                else "Brag document generated"
            )

        self._submit(
            path,
            "brag",
            False,
            lambda reporter, token: self._facade.generate_brag(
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

    @Slot()
    def refreshOutcomes(self) -> None:
        path = self._require_repository()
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
            self._outcomes_model.set_rows(rows)
            self.outcomesChanged.emit()

        self._submit(
            path,
            "list_outcomes",
            False,
            lambda reporter, token: self._facade.list_outcomes(path),
            on_success,
        )

    @Slot("QVariantMap")
    def addOutcome(self, values: dict[str, Any]) -> None:
        path = self._require_repository()
        if path is None:
            return
        evidence_ids = self._split_values(str(values.get("evidenceIds", "")))
        tags = self._split_values(str(values.get("tags", "")))
        verify_ev = bool(values.get("verifyEvidence", True))

        def on_success(result: dict[str, Any]) -> None:
            added_id = str((result.get("outcome") or {}).get("id") or "")
            self.notification.emit(f"Saved outcome {added_id}")
            self.refreshOutcomes()

        self._submit(
            path,
            "add_outcome",
            True,
            lambda reporter, token: self._facade.add_outcome(
                path,
                text=str(values.get("text", "")),
                source=str(values.get("source", "")),
                verified_by=str(values.get("verifiedBy", "")),
                verified_at=self._optional_text(values.get("verifiedAt")),
                evidence_ids=evidence_ids,
                tags=tags,
                verify_evidence=verify_ev,
            ),
            on_success,
        )

    @Slot(str)
    def removeOutcome(self, outcome_id: str) -> None:
        path = self._require_repository()
        if path is None:
            return

        def on_success(result: dict[str, Any]) -> None:
            self.notification.emit(f"Removed outcome {result.get('removedId', '')}")
            self.refreshOutcomes()

        self._submit(
            path,
            "remove_outcome",
            True,
            lambda reporter, token: self._facade.remove_outcome(path, outcome_id.strip()),
            on_success,
        )

    @Slot(str)
    def openLocalReport(self, file_path: str) -> None:
        cleaned = file_path.strip()
        if not cleaned:
            return
        target = Path(cleaned).expanduser().resolve()
        if target.is_file():
            webbrowser.open(target.as_uri())

    @Slot("QVariantMap")
    def auditClaims(self, values: dict[str, Any]) -> None:
        path = self._require_repository()
        if path is None:
            return
        markdown_text = str(values.get("markdownText", ""))
        person = self._optional_text(values.get("person"))
        language = str(values.get("language", "zh-CN"))
        export_html = bool(values.get("exportHtml", False))
        open_html = bool(values.get("openHtml", False))

        def on_success(result: dict[str, Any]) -> None:
            report = result.get("report") or {}
            summary = report.get("summary") or {}
            self._audit_passed = bool(result.get("ok", False))
            self._audit_markdown = str(result.get("markdown") or "")
            total = int(summary.get("totalClaims", 0))
            failed = int(summary.get("failedClaims", 0))
            warned = int(summary.get("warningClaims", 0))
            self._audit_summary = (
                f"PASS · {total} claims ({warned} warnings)"
                if self._audit_passed
                else f"ISSUES FOUND · {failed} failed / {warned} warnings ({total} claims)"
            )
            html_path = str(result.get("htmlPath") or "")
            self._last_audit_html_path = html_path
            self.auditChanged.emit()
            if open_html and html_path:
                webbrowser.open(Path(html_path).resolve().as_uri())
            self.notification.emit(
                "Claim audit passed" if self._audit_passed else "Claim audit found issues"
            )

        self._submit(
            path,
            "audit_claims",
            False,
            lambda reporter, token: self._facade.audit_claims(
                path,
                markdown_text=markdown_text,
                person_selector=person,
                language=language,
                export_html=export_html or open_html,
            ),
            on_success,
        )

    @Slot("QVariantMap")
    def generateWrapped(self, values: dict[str, Any]) -> None:
        path = self._require_repository()
        if path is None:
            return
        person = self._optional_text(values.get("person"))
        year_text = self._optional_text(values.get("year"))
        year = int(year_text) if year_text and year_text.isdigit() else None
        quarter = self._optional_text(values.get("quarter"))
        privacy = self._optional_text(values.get("privacy")) or "public"
        theme = self._optional_text(values.get("theme")) or "dark"
        language = str(values.get("language", "zh-CN"))
        export_html = bool(values.get("exportHtml", False))
        export_svg = bool(values.get("exportSvg", True))
        open_html = bool(values.get("openHtml", False))

        def on_success(result: dict[str, Any]) -> None:
            self._shareable_markdown = str(result.get("markdown") or "")
            html_path = str(result.get("htmlPath") or "")
            svg_path = str(result.get("svgPath") or "")
            self._last_shareable_html_path = html_path
            self._last_svg_report_path = svg_path
            self.shareablesChanged.emit()
            if open_html and html_path:
                webbrowser.open(Path(html_path).resolve().as_uri())
            self.notification.emit(
                f"Wrapped ready ({svg_path or html_path})"
                if (svg_path or html_path)
                else "Wrapped generated"
            )

        self._submit(
            path,
            "wrapped",
            False,
            lambda reporter, token: self._facade.generate_wrapped(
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

    @Slot("QVariantMap")
    def generateSpotlight(self, values: dict[str, Any]) -> None:
        path = self._require_repository()
        if path is None:
            return
        since_tag = self._optional_text(values.get("sinceTag"))
        until_tag = self._optional_text(values.get("untilTag"))
        branch = self._optional_text(values.get("branch"))
        theme = self._optional_text(values.get("theme")) or "dark"
        language = str(values.get("language", "zh-CN"))
        export_html = bool(values.get("exportHtml", False))
        export_svg = bool(values.get("exportSvg", True))
        open_html = bool(values.get("openHtml", False))

        def on_success(result: dict[str, Any]) -> None:
            self._shareable_markdown = str(result.get("markdown") or "")
            html_path = str(result.get("htmlPath") or "")
            svg_path = str(result.get("svgPath") or "")
            self._last_shareable_html_path = html_path
            self._last_svg_report_path = svg_path
            self.shareablesChanged.emit()
            if open_html and html_path:
                webbrowser.open(Path(html_path).resolve().as_uri())
            self.notification.emit(
                f"Spotlight ready ({svg_path or html_path})"
                if (svg_path or html_path)
                else "Spotlight generated"
            )

        self._submit(
            path,
            "spotlight",
            False,
            lambda reporter, token: self._facade.generate_spotlight(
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

    @Slot()
    def testProvider(self) -> None:
        path = self._require_repository()
        if path is None:
            return
        self._submit(
            path,
            "test_provider",
            False,
            lambda reporter, token: self._facade.test_provider(path),
            lambda result: self._show_json_result(result, "Provider check completed"),
        )

    @Slot(str)
    def openPortfolio(self, value: str) -> None:
        path = self._path_from_value(value)
        self._clear_error()

        def on_success(status: dict[str, Any]) -> None:
            self._portfolio_path = str(path.expanduser().resolve())
            self._portfolio_status = dict(status)
            repos = status.get("repositories") or []
            self._portfolio_repos_model.set_rows(
                [dict(item) for item in repos if isinstance(item, dict)]
            )
            self._portfolio_output = json.dumps(status, ensure_ascii=False, indent=2)
            self._settings.remember_portfolio(path)
            self.portfolioChanged.emit()
            self.recentChanged.emit()
            self.notification.emit(f"Opened portfolio: {self.portfolioName}")

        self._submit(
            path,
            "portfolio_status",
            False,
            lambda reporter, token: self._facade.portfolio_status(path),
            on_success,
        )

    @Slot(bool, int)
    def syncPortfolio(self, full_rebuild: bool = False, concurrency: int = 2) -> None:
        path = self._require_portfolio()
        if path is None:
            return

        def task(reporter: ProgressReporter, token: CancellationToken) -> dict[str, Any]:
            sync_result = self._facade.portfolio_sync(
                path,
                full_rebuild=full_rebuild,
                concurrency=max(1, int(concurrency)),
                progress=reporter,
                cancellation=token,
            )
            status = self._facade.portfolio_status(path)
            return {"sync": sync_result, "status": status}

        def on_success(payload: dict[str, Any]) -> None:
            status = payload.get("status")
            if isinstance(status, dict):
                self._portfolio_status = status
                repos = status.get("repositories") or []
                self._portfolio_repos_model.set_rows(
                    [dict(item) for item in repos if isinstance(item, dict)]
                )
            self._portfolio_output = json.dumps(payload.get("sync"), ensure_ascii=False, indent=2)
            self.portfolioChanged.emit()
            self.notification.emit("Portfolio sync completed")

        self._submit(path, "portfolio_sync", True, task, on_success)

    @Slot("QVariantMap")
    def assessPortfolio(self, values: dict[str, Any]) -> None:
        path = self._require_portfolio()
        if path is None:
            return
        person = self._optional_text(values.get("person"))
        if not person:
            self._error_message = "Enter a person name or email for portfolio assessment"
            self.errorChanged.emit()
            return
        refresh = bool(values.get("refresh", False))
        language = self._optional_text(values.get("language")) or resolve_effective_ui_language(
            self._ui_language
        )
        open_html = bool(values.get("openHtml", False))

        def task(reporter: ProgressReporter, token: CancellationToken) -> dict[str, Any]:
            envelope = self._facade.portfolio_assess(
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
            self._last_portfolio_html_path = html_path
            self._portfolio_output = json.dumps(report, ensure_ascii=False, indent=2)
            self.portfolioChanged.emit()
            if open_html and html_path:
                webbrowser.open(Path(html_path).resolve().as_uri())
            self.notification.emit("Portfolio assessment completed")

        self._submit(path, "portfolio_assess", False, task, on_success)

    @Slot("QVariantMap")
    def generatePortfolioResume(self, values: dict[str, Any]) -> None:
        path = self._require_portfolio()
        if path is None:
            return
        person = self._optional_text(values.get("person"))
        if not person:
            self._error_message = "Enter a person name or email for portfolio resume"
            self.errorChanged.emit()
            return
        target_role = self._optional_text(values.get("targetRole")) or ""
        language = self._optional_text(values.get("language")) or resolve_effective_ui_language(
            self._ui_language
        )
        style = self._optional_text(values.get("style")) or "star"
        open_html = bool(values.get("openHtml", False))

        def task(reporter: ProgressReporter, token: CancellationToken) -> dict[str, Any]:
            envelope = self._facade.portfolio_resume(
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
            self._last_portfolio_html_path = html_path
            self._portfolio_output = str(payload.get("markdown") or "")
            self.portfolioChanged.emit()
            if open_html and html_path:
                webbrowser.open(Path(html_path).resolve().as_uri())
            self.notification.emit("Portfolio resume generated")

        self._submit(path, "portfolio_resume", False, task, on_success)

    @Slot("QVariantMap")
    def verifyPortfolio(self, values: dict[str, Any]) -> None:
        path = self._require_portfolio()
        if path is None:
            return
        run_id = self._optional_text(values.get("runId")) or "latest"
        resume_file = self._optional_text(values.get("resumeFile"))
        resume_path = self._path_from_value(resume_file) if resume_file else None

        def on_success(result: dict[str, Any]) -> None:
            self._portfolio_output = json.dumps(result, ensure_ascii=False, indent=2)
            self.portfolioChanged.emit()
            status_word = "passed" if result.get("ok") else "found issues"
            self.notification.emit(f"Portfolio verification {status_word}")

        self._submit(
            path,
            "portfolio_verify",
            False,
            lambda reporter, token: self._facade.portfolio_verify(
                path,
                run_id=run_id,
                resume_markdown_path=resume_path,
            ),
            on_success,
        )

    def _require_portfolio(self) -> Path | None:
        if not self._portfolio_path:
            self._error_message = "Open a portfolio directory containing portfolio.yml first"
            self._error_detail = ""
            self.errorChanged.emit()
            return None
        return Path(self._portfolio_path)

    @Slot(str)
    def cancelTask(self, task_id: str = "") -> None:
        target = task_id or next(iter(self._active_tasks), "")
        if target and self._runner.cancel(target):
            self._task_stage = "cancelling"
            self._task_message = "Waiting for a safe cancellation point"
            self.taskChanged.emit()

    @Slot()
    def clearError(self) -> None:
        self._clear_error()

    @Slot()
    def clearRecentRepositories(self) -> None:
        self._settings.clear_recent_repositories()
        self.recentChanged.emit()

    @Slot()
    def shutdown(self) -> None:
        self._runner.cancel_all()
        self._runner.wait_for_done(-1)

    def _run_index(self, full_rebuild: bool) -> None:
        path = self._require_repository()
        if path is None:
            return
        self._submit(
            path,
            "index" if full_rebuild else "sync",
            True,
            lambda reporter, token: self._facade.index(
                path,
                full_rebuild=full_rebuild,
                progress=reporter,
                cancellation=token,
            ),
            lambda result: self._refresh_status("Repository index updated"),
        )

    def _submit(
        self,
        repository: Path,
        operation_name: str,
        mutates_workspace: bool,
        operation: TaskCallable,
        success: SuccessCallback,
    ) -> None:
        self._clear_error()
        task_id = self._runner.submit(
            repository,
            operation_name,
            mutates_workspace=mutates_workspace,
            operation=operation,
        )
        self._callbacks[task_id] = success

    @Slot(str, str)
    def _task_started(self, task_id: str, operation_name: str) -> None:
        self._active_tasks.add(task_id)
        self._task_stage = operation_name
        self._task_message = operation_name.replace("_", " ").title()
        self.taskChanged.emit()

    @Slot(str, dict)
    def _task_progress(self, task_id: str, event: dict[str, Any]) -> None:
        if task_id not in self._active_tasks:
            return
        self._task_stage = str(event.get("stage", ""))
        self._task_message = str(event.get("message", ""))
        self.taskChanged.emit()

    @Slot(str, object)
    def _task_succeeded(self, task_id: str, payload: object) -> None:
        self._active_tasks.discard(task_id)
        callback = self._callbacks.pop(task_id, None)
        if callback is not None:
            callback(payload)
        self._finish_task_state()

    @Slot(str, object)
    def _task_failed(self, task_id: str, payload: object) -> None:
        self._active_tasks.discard(task_id)
        self._callbacks.pop(task_id, None)
        error = payload if isinstance(payload, Exception) else RuntimeError(str(payload))
        mapped = self._facade.map_error(error)
        self._error_message = f"{mapped.title}: {mapped.message}"
        self._error_detail = mapped.detail
        self.errorChanged.emit()
        self._finish_task_state()

    @Slot(str)
    def _task_cancelled(self, task_id: str) -> None:
        self._active_tasks.discard(task_id)
        self._callbacks.pop(task_id, None)
        self.notification.emit("Operation cancelled")
        self._finish_task_state()

    def _finish_task_state(self) -> None:
        if not self._active_tasks:
            self._task_stage = ""
            self._task_message = ""
        self.taskChanged.emit()

    def _apply_open_repository(self, path: Path, result: Any) -> None:
        self._repository_path = str(path.resolve())
        self._settings.remember_repository(path)
        self._status = dict(result)
        self.repositoryChanged.emit()
        self.statusChanged.emit()
        self.structuralChanged.emit()
        self.recentChanged.emit()
        if self.workspaceInitialized:
            self.refreshIdentities()
            self.refreshRuns()
            self.refreshProviders()

    def _apply_status(self, result: Any, message: str) -> None:
        self._status = dict(result)
        self.statusChanged.emit()
        self.structuralChanged.emit()
        self.notification.emit(message)
        self.refreshIdentities()
        self.refreshRuns()
        self.refreshProviders()

    def _refresh_status(self, message: str) -> None:
        path = self._require_repository()
        if path is None:
            return
        self._status = self._facade.status(path)
        self.statusChanged.emit()
        self.structuralChanged.emit()
        self.notification.emit(message)
        self.refreshIdentities()

    def _apply_identities(self, result: Any) -> None:
        self._people_model.set_rows(list(result.get("persons", [])))
        self._status["identities"] = int(result.get("count", 0))
        self.statusChanged.emit()

    def _apply_runs(self, result: Any) -> None:
        self._runs_model.set_rows(list(result.get("runs", [])))

    def _apply_providers(self, result: Any) -> None:
        self._providers_model.set_rows(list(result.get("providers", [])))

    def _apply_structural_status(self, result: Any) -> None:
        self._status["structural"] = dict(result)
        self.structuralChanged.emit()

    def _apply_structural_baseline(self, result: Any) -> None:
        data = dict(result)
        materialization = data.get("materialization", {})
        self._structural_hotspots_model.set_rows(list(materialization.get("hotspots", [])))
        self._structural_couplings_model.set_rows(
            list(materialization.get("couplings", []))
        )
        self._current_report_json = json.dumps(data, ensure_ascii=False, indent=2)
        self.resultChanged.emit()
        self.structuralChanged.emit()
        self.notification.emit("Structural observation loaded")
        self.refreshStructural()

    def _apply_structural_prune(self, result: Any) -> None:
        self._show_json_result(result, "Structural baselines pruned")
        self.refreshStructural()

    def _apply_report(self, report: Any) -> None:
        data = dict(report)
        run = data.get("run", {})
        self._current_run_id = str(run.get("id", ""))
        workload = data.get("workloadSummary", {})
        self._completed_items = int(workload.get("completedItems", 0))
        self._pending_items = int(workload.get("pendingItems", 0))
        self._work_items_model.set_rows(self._flatten_work_items(data))
        self._evidence_model.set_rows(list(data.get("evidence", [])))
        self._trends_model.set_rows(self._flatten_periods(data))
        self._current_report_json = json.dumps(data, ensure_ascii=False, indent=2)
        self.resultChanged.emit()
        self.notification.emit("Result loaded")
        self.refreshRuns()

    def _show_json_result(self, result: Any, message: str) -> None:
        self._current_report_json = json.dumps(result, ensure_ascii=False, indent=2)
        self.resultChanged.emit()
        self.notification.emit(message)

    def _identity_changed(self, message: str) -> None:
        self.notification.emit(message)
        self.refreshIdentities()

    def _require_repository(self) -> Path | None:
        if self._repository_path:
            return Path(self._repository_path)
        self._error_message = "Open a Git repository first"
        self._error_detail = ""
        self.errorChanged.emit()
        return None

    def _clear_error(self) -> None:
        if self._error_message or self._error_detail:
            self._error_message = ""
            self._error_detail = ""
            self.errorChanged.emit()

    def _structural_status(self) -> dict[str, Any]:
        value = self._status.get("structural", {})
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _path_from_value(value: str) -> Path:
        url = QUrl(value)
        return Path(url.toLocalFile()) if url.isLocalFile() else Path(value)

    @staticmethod
    def _optional_text(value: Any) -> str | None:
        return optional_text(value)

    @staticmethod
    def _split_values(value: str) -> tuple[str, ...]:
        return split_values(value)

    @staticmethod
    def _flatten_work_items(report: dict[str, Any]) -> list[dict[str, Any]]:
        return flatten_work_items(report)

    @staticmethod
    def _flatten_periods(report: dict[str, Any]) -> list[dict[str, Any]]:
        return flatten_periods(report)
