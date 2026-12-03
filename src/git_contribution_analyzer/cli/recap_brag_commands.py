from __future__ import annotations

import json
import re
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer

from git_contribution_analyzer.adapters.git.repository_discovery import discover_repository
from git_contribution_analyzer.adapters.reporting.brag_markdown import render_brag_markdown
from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.reporting.recap_markdown import render_recap_markdown
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.application.dto.results import CommandEnvelope
from git_contribution_analyzer.application.services.default_language import (
    resolve_output_language,
)
from git_contribution_analyzer.application.services.time_boundaries import parse_boundaries
from git_contribution_analyzer.application.use_cases.generate_brag import generate_brag
from git_contribution_analyzer.application.use_cases.generate_recap import generate_recap
from git_contribution_analyzer.cli.output import emit_human, emit_json
from git_contribution_analyzer.domain.errors import ConfigurationError

BOUNDARY_HELP = (
    "ISO date or datetime; naive values use local system timezone, "
    "explicit Z/offset takes priority."
)

_active_exit_for_error: Callable[[Exception], None] | None = None


def _exit_for_error(error: Exception) -> None:
    assert _active_exit_for_error is not None
    _active_exit_for_error(error)



def _slug_filename(label: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", label.strip()).strip("-")
    return cleaned or "report"



def recap_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    person: Annotated[
        str | None,
        typer.Option(
            "--person",
            help="Person selector (ID, email, or name). Defaults to local git user.email.",
        ),
    ] = None,
    me: Annotated[
        bool,
        typer.Option(
            "--me",
            help="Explicitly resolve identity from local git config user.email/user.name.",
        ),
    ] = False,
    window: Annotated[
        str | None,
        typer.Option(
            "--window",
            help="Shorthand window: today|yesterday|1d|day|7d|14d|30d|week|month|quarter.",
        ),
    ] = None,
    since: Annotated[str | None, typer.Option("--since", help=BOUNDARY_HELP)] = None,
    until: Annotated[str | None, typer.Option("--until", help=BOUNDARY_HELP)] = None,
    branch: Annotated[str | None, typer.Option("--branch", help="Optional branch filter.")] = None,
    auto_sync: Annotated[
        bool,
        typer.Option(
            "--auto-sync/--no-auto-sync",
            help="Automatically initialize or incrementally sync the local .gca index.",
        ),
    ] = True,
    language: Annotated[
        str | None,
        typer.Option(
            "--language",
            help="Markdown/HTML language: zh-CN|en-US (auto-detects system locale when omitted).",
        ),
    ] = None,
    report_format: Annotated[
        str | None,
        typer.Option("--format", help="Output format: markdown|json|html."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Optional path to write rendered recap."),
    ] = None,
    open_browser: Annotated[
        bool,
        typer.Option(
            "--open",
            help="Render self-contained HTML and open it in the default browser.",
        ),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Generate a deterministic daily/weekly/monthly/quarterly recap for one repository."""
    try:
        if me and person:
            raise ConfigurationError("Pass either --person or --me, not both")
        fmt = (report_format or ("html" if open_browser else "markdown")).lower()
        if fmt not in {"json", "markdown", "html"}:
            raise ConfigurationError(f"Unsupported format: {report_format}")
        if open_browser and fmt != "html":
            raise ConfigurationError("--open is only supported with --format html")
        since_dt, until_dt = parse_boundaries(since, until)
        data = generate_recap(
            path,
            person_selector=None if me else person,
            window=window,
            since=since_dt,
            until=until_dt,
            branch=branch,
            auto_sync=auto_sync,
        )
        resolved_language = resolve_output_language(language)
        if fmt == "json":
            rendered = json.dumps(data["report"], ensure_ascii=False, indent=2) + "\n"
        elif fmt == "markdown":
            rendered = render_recap_markdown(data["report"], language=resolved_language)
        else:
            rendered = render_html_report(data["report"], language=resolved_language)

        resolved_output = output
        if open_browser and resolved_output is None:
            repository = discover_repository(path)
            layout = WorkspaceLayout.for_repository(repository.root)
            layout.reports.mkdir(parents=True, exist_ok=True)
            label_slug = _slug_filename(str(data["report"]["window"]["label"]))
            resolved_output = layout.reports / f"recap-{label_slug}.html"

        if resolved_output is not None:
            resolved_output.parent.mkdir(parents=True, exist_ok=True)
            resolved_output.write_text(rendered, encoding="utf-8", newline="\n")
        if open_browser and resolved_output is not None:
            webbrowser.open(resolved_output.resolve().as_uri())
    except Exception as exc:
        _exit_for_error(exc)
        return

    if json_output:
        emit_json(CommandEnvelope(command="recap", data=data))
        return
    if resolved_output is not None:
        totals = data["report"]["totals"]
        emit_human(
            f"Recap ({data['report']['window']['label']}) written to {resolved_output}: "
            f"{totals['commits']} commits, {totals['completedItems']} completed, "
            f"{totals['pendingItems']} pending."
        )
        return
    typer.echo(rendered, nl=False)



def brag_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    person: Annotated[
        str | None,
        typer.Option(
            "--person",
            help="Person selector (defaults to local git user.email).",
        ),
    ] = None,
    me: Annotated[
        bool,
        typer.Option("--me", help="Explicitly resolve identity from local git config."),
    ] = False,
    year: Annotated[int | None, typer.Option("--year", help="Calendar year (e.g. 2026).")] = None,
    quarter: Annotated[
        str | None,
        typer.Option("--quarter", help="Calendar quarter (e.g. 2026-Q3)."),
    ] = None,
    since: Annotated[str | None, typer.Option("--since", help=BOUNDARY_HELP)] = None,
    until: Annotated[str | None, typer.Option("--until", help=BOUNDARY_HELP)] = None,
    branch: Annotated[str | None, typer.Option("--branch", help="Optional branch filter.")] = None,
    outcomes_file: Annotated[
        Path | None,
        typer.Option(
            "--outcomes",
            help="Optional outcomes YAML file (defaults to .gca/outcomes.yml).",
        ),
    ] = None,
    auto_sync: Annotated[
        bool,
        typer.Option(
            "--auto-sync/--no-auto-sync",
            help="Automatically initialize or incrementally sync the local .gca index.",
        ),
    ] = True,
    language: Annotated[
        str | None,
        typer.Option(
            "--language",
            help="Output language: zh-CN|en-US (auto-detects system locale when omitted).",
        ),
    ] = None,
    report_format: Annotated[
        str | None,
        typer.Option("--format", help="Output format: markdown|json|html."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Optional path to write rendered brag document."),
    ] = None,
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Render self-contained HTML and open it in the browser."),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Generate an evidence-backed annual/quarterly Brag Document for one repository."""
    try:
        if me and person:
            raise ConfigurationError("Pass either --person or --me, not both")
        fmt = (report_format or ("html" if open_browser else "markdown")).lower()
        if fmt not in {"json", "markdown", "html"}:
            raise ConfigurationError(f"Unsupported format: {report_format}")
        if open_browser and fmt != "html":
            raise ConfigurationError("--open is only supported with --format html")
        since_dt, until_dt = parse_boundaries(since, until)
        data = generate_brag(
            path,
            person_selector=None if me else person,
            year=year,
            quarter=quarter,
            since=since_dt,
            until=until_dt,
            branch=branch,
            outcomes_file=outcomes_file,
            auto_sync=auto_sync,
        )
        resolved_language = resolve_output_language(language)
        if fmt == "json":
            rendered = json.dumps(data["report"], ensure_ascii=False, indent=2) + "\n"
        elif fmt == "markdown":
            rendered = render_brag_markdown(data["report"], language=resolved_language)
        else:
            rendered = render_html_report(data["report"], language=resolved_language)

        resolved_output = output
        if open_browser and resolved_output is None:
            repository = discover_repository(path)
            layout = WorkspaceLayout.for_repository(repository.root)
            layout.reports.mkdir(parents=True, exist_ok=True)
            label_slug = _slug_filename(str(data["report"]["period"]["label"]))
            resolved_output = layout.reports / f"brag-{label_slug}.html"

        if resolved_output is not None:
            resolved_output.parent.mkdir(parents=True, exist_ok=True)
            resolved_output.write_text(rendered, encoding="utf-8", newline="\n")
        if open_browser and resolved_output is not None:
            webbrowser.open(resolved_output.resolve().as_uri())
    except Exception as exc:
        _exit_for_error(exc)
        return

    if json_output:
        emit_json(CommandEnvelope(command="brag", data=data))
        return
    if resolved_output is not None:
        summary = data["report"]["summary"]
        emit_human(
            f"Brag document ({data['report']['period']['label']}) written to {resolved_output}: "
            f"{summary['completedItems']} completed items, {summary['verifiedOutcomes']} outcomes."
        )
        return
    typer.echo(rendered, nl=False)




def register_recap_brag_commands(
    app: typer.Typer,
    *,
    _exit_for_error: Callable[[Exception], None],
) -> None:
    global _active_exit_for_error
    _active_exit_for_error = _exit_for_error
    app.command('recap')(recap_command)
    app.command('brag')(brag_command)
