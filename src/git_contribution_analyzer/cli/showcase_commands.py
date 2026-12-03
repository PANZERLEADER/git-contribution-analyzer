from __future__ import annotations

import json
import re
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer

from git_contribution_analyzer.adapters.git.repository_discovery import discover_repository
from git_contribution_analyzer.adapters.reporting.audit_markdown import render_audit_markdown
from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.reporting.insights_markdown import (
    render_insights_markdown,
)
from git_contribution_analyzer.adapters.reporting.spotlight_markdown import (
    render_spotlight_markdown,
)
from git_contribution_analyzer.adapters.reporting.spotlight_svg import render_spotlight_svg
from git_contribution_analyzer.adapters.reporting.wrapped_markdown import render_wrapped_markdown
from git_contribution_analyzer.adapters.reporting.wrapped_svg import render_wrapped_svg
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.application.dto.results import CommandEnvelope
from git_contribution_analyzer.application.services.default_language import (
    resolve_output_language,
)
from git_contribution_analyzer.application.services.time_boundaries import parse_boundaries
from git_contribution_analyzer.application.use_cases.audit_claims import audit_claims
from git_contribution_analyzer.application.use_cases.generate_insights import generate_insights
from git_contribution_analyzer.application.use_cases.generate_spotlight import generate_spotlight
from git_contribution_analyzer.application.use_cases.generate_wrapped import generate_wrapped
from git_contribution_analyzer.cli.exit_codes import ExitCode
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



def wrapped_command(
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
    privacy: Annotated[
        str,
        typer.Option(
            "--privacy",
            help="Privacy redaction mode: public|strict (strict hides repo names & titles).",
        ),
    ] = "public",
    display_name: Annotated[
        str | None,
        typer.Option("--display-name", help="Optional display name override for public sharing."),
    ] = None,
    theme: Annotated[
        str,
        typer.Option("--theme", help="SVG card color theme: dark|light."),
    ] = "dark",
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
        typer.Option("--format", help="Output format: markdown|svg|html|json."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Optional path to write rendered wrapped card or report."),
    ] = None,
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Render HTML or SVG and open it in the browser."),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Generate a shareable, anti-vanity Engineering Wrapped card (SVG/HTML/Markdown)."""
    try:
        if me and person:
            raise ConfigurationError("Pass either --person or --me, not both")
        fmt = (report_format or ("html" if open_browser else "markdown")).lower()
        if fmt not in {"json", "markdown", "html", "svg"}:
            raise ConfigurationError(f"Unsupported format: {report_format}")
        if open_browser and fmt not in {"html", "svg"}:
            raise ConfigurationError("--open is only supported with --format html or --format svg")
        since_dt, until_dt = parse_boundaries(since, until)
        data = generate_wrapped(
            path,
            person_selector=None if me else person,
            year=year,
            quarter=quarter,
            since=since_dt,
            until=until_dt,
            branch=branch,
            privacy_mode=privacy,
            display_name=display_name,
            outcomes_file=outcomes_file,
            auto_sync=auto_sync,
        )
        resolved_language = resolve_output_language(language)
        if fmt == "json":
            rendered = json.dumps(data["report"], ensure_ascii=False, indent=2) + "\n"
        elif fmt == "markdown":
            rendered = render_wrapped_markdown(data["report"], language=resolved_language)
        elif fmt == "svg":
            rendered = render_wrapped_svg(
                data["report"],
                language=resolved_language,
                theme=theme,
            )
        else:
            rendered = render_html_report(data["report"], language=resolved_language)

        resolved_output = output
        if open_browser and resolved_output is None:
            repository = discover_repository(path)
            layout = WorkspaceLayout.for_repository(repository.root)
            layout.reports.mkdir(parents=True, exist_ok=True)
            label_slug = _slug_filename(str(data["report"]["period"]["label"]))
            ext = "svg" if fmt == "svg" else "html"
            resolved_output = layout.reports / f"wrapped-{label_slug}-{privacy.lower()}.{ext}"

        if resolved_output is not None:
            resolved_output.parent.mkdir(parents=True, exist_ok=True)
            resolved_output.write_text(rendered, encoding="utf-8", newline="\n")
        if open_browser and resolved_output is not None:
            webbrowser.open(resolved_output.resolve().as_uri())
    except Exception as exc:
        _exit_for_error(exc)
        return

    if json_output:
        emit_json(CommandEnvelope(command="wrapped", data=data))
        return
    if resolved_output is not None:
        summary = data["report"]["summary"]
        period_lbl = data["report"]["period"]["label"]
        privacy_lbl = data["report"]["privacyMode"]
        emit_human(
            f"Wrapped ({period_lbl}, privacy={privacy_lbl}) written to {resolved_output}: "
            f"{summary['deliveredCommits']} delivered commits, "
            f"{summary['completedItems']} shipped items."
        )
        return
    typer.echo(rendered, nl=False)


def spotlight_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    since_tag: Annotated[
        str | None,
        typer.Option("--since-tag", help="Exclusive lower release tag boundary (e.g. v0.8.0)."),
    ] = None,
    until_tag: Annotated[
        str | None,
        typer.Option("--until-tag", help="Inclusive upper release tag boundary (e.g. v0.9.0)."),
    ] = None,
    since: Annotated[str | None, typer.Option("--since", help=BOUNDARY_HELP)] = None,
    until: Annotated[str | None, typer.Option("--until", help=BOUNDARY_HELP)] = None,
    branch: Annotated[str | None, typer.Option("--branch", help="Optional branch filter.")] = None,
    max_highlights: Annotated[
        int,
        typer.Option("--max-highlights", min=1, max=50, help="Maximum engineering highlights."),
    ] = 12,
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
    theme: Annotated[
        str,
        typer.Option("--theme", help="SVG card color theme: dark|light."),
    ] = "dark",
    report_format: Annotated[
        str | None,
        typer.Option("--format", help="Output format: markdown|html|svg|json."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Optional path to write rendered spotlight artifact."),
    ] = None,
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Render HTML or SVG and open it in the browser."),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Generate a transparent, unranked Release Engineering Spotlight for open-source releases."""
    try:
        fmt = (report_format or ("html" if open_browser else "markdown")).lower()
        if fmt not in {"json", "markdown", "html", "svg"}:
            raise ConfigurationError(f"Unsupported format: {report_format}")
        if open_browser and fmt not in {"html", "svg"}:
            raise ConfigurationError("--open is only supported with --format html or --format svg")
        since_dt, until_dt = parse_boundaries(since, until)
        data = generate_spotlight(
            path,
            since_tag=since_tag,
            until_tag=until_tag,
            since=since_dt,
            until=until_dt,
            branch=branch,
            max_highlights=max_highlights,
            auto_sync=auto_sync,
        )
        resolved_language = resolve_output_language(language)
        if fmt == "json":
            rendered = json.dumps(data["report"], ensure_ascii=False, indent=2) + "\n"
        elif fmt == "markdown":
            rendered = render_spotlight_markdown(data["report"], language=resolved_language)
        elif fmt == "svg":
            rendered = render_spotlight_svg(
                data["report"],
                language=resolved_language,
                theme=theme,
            )
        else:
            rendered = render_html_report(data["report"], language=resolved_language)

        resolved_output = output
        if open_browser and resolved_output is None:
            repository = discover_repository(path)
            layout = WorkspaceLayout.for_repository(repository.root)
            layout.reports.mkdir(parents=True, exist_ok=True)
            label_slug = _slug_filename(str(data["report"]["releaseRange"]["label"]))
            ext = "svg" if fmt == "svg" else "html"
            resolved_output = layout.reports / f"spotlight-{label_slug}.{ext}"

        if resolved_output is not None:
            resolved_output.parent.mkdir(parents=True, exist_ok=True)
            resolved_output.write_text(rendered, encoding="utf-8", newline="\n")
        if open_browser and resolved_output is not None:
            webbrowser.open(resolved_output.resolve().as_uri())
    except Exception as exc:
        _exit_for_error(exc)
        return

    if json_output:
        emit_json(CommandEnvelope(command="spotlight", data=data))
        return
    if resolved_output is not None:
        summary = data["report"]["summary"]
        emit_human(
            f"Release spotlight ({data['report']['releaseRange']['label']}) written to "
            f"{resolved_output}: {summary['completedItems']} shipped items, "
            f"{summary['contributors']} contributors."
        )
        return
    typer.echo(rendered, nl=False)


def audit_command(
    path: Annotated[
        Path,
        typer.Argument(
            exists=True,
            file_okay=False,
            help="Repository or portfolio directory to audit against.",
        ),
    ] = Path("."),
    file: Annotated[
        Path | None,
        typer.Option("--file", help="Markdown/text draft file (resume, weekly recap, brag doc)."),
    ] = None,
    text: Annotated[
        str | None,
        typer.Option("--text", help="Inline claim text to audit (mutually exclusive with --file)."),
    ] = None,
    person: Annotated[
        str | None,
        typer.Option("--person", help="Optional person selector for auto-analysis."),
    ] = None,
    outcomes_file: Annotated[
        Path | None,
        typer.Option("--outcomes", help="Optional verified outcomes YAML file."),
    ] = None,
    auto_sync: Annotated[
        bool,
        typer.Option(
            "--auto-sync/--no-auto-sync",
            help="Automatically index/analyze a single repository when not yet initialized.",
        ),
    ] = True,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Exit with code 7 (REPORT_ERROR) when any claim is BLOCKED.",
        ),
    ] = False,
    suggest: Annotated[
        bool,
        typer.Option(
            "--suggest",
            help="Include deterministic compliant revision suggestions for blocked/warning claims.",
        ),
    ] = False,
    language: Annotated[
        str | None,
        typer.Option(
            "--language",
            help="Output language: zh-CN|en-US (auto-detects system locale when omitted).",
        ),
    ] = None,
    report_format: Annotated[
        str | None,
        typer.Option("--format", help="Output format: markdown|html|json."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Optional path to write rendered audit report."),
    ] = None,
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Render self-contained HTML and open it in the browser."),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Audit resume, Brag Document, or weekly drafts against deterministic Git evidence."""
    try:
        if file is not None and text is not None:
            raise ConfigurationError("Pass either --file or --text, not both")
        if file is None and text is None:
            raise ConfigurationError("Either --file <draft.md> or --text <claim> is required")
        if file is not None:
            resolved_draft = file.expanduser().resolve()
            if not resolved_draft.is_file():
                raise ConfigurationError(f"Draft file does not exist: {file}")
            draft_text = resolved_draft.read_text(encoding="utf-8")
        else:
            draft_text = text or ""

        fmt = (report_format or ("html" if open_browser else "markdown")).lower()
        if fmt not in {"json", "markdown", "html"}:
            raise ConfigurationError(f"Unsupported format: {report_format}")
        if open_browser and fmt != "html":
            raise ConfigurationError("--open is only supported with --format html")

        resolved_language = resolve_output_language(language)
        data = audit_claims(
            path,
            markdown_text=draft_text,
            person_selector=person,
            outcomes_file=outcomes_file,
            auto_sync=auto_sync,
            include_suggestions=suggest,
            language=resolved_language,
        )
        report = data["report"]
        revisions = data.get("revisions")
        if fmt == "json":
            rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        elif fmt == "markdown":
            rendered = render_audit_markdown(
                report,
                language=resolved_language,
                revisions=revisions,
            )
        else:
            rendered = render_html_report(report, language=resolved_language)

        resolved_output = output
        if open_browser and resolved_output is None:
            target_root = path.expanduser().resolve()
            if (target_root / "portfolio.yml").is_file():
                reports_dir = target_root / ".gca-portfolio" / "reports"
            else:
                repository = discover_repository(target_root)
                reports_dir = WorkspaceLayout.for_repository(repository.root).reports
            reports_dir.mkdir(parents=True, exist_ok=True)
            resolved_output = reports_dir / "claim-audit.html"

        if resolved_output is not None:
            resolved_output.parent.mkdir(parents=True, exist_ok=True)
            resolved_output.write_text(rendered, encoding="utf-8", newline="\n")
        if open_browser and resolved_output is not None:
            webbrowser.open(resolved_output.resolve().as_uri())
    except Exception as exc:
        _exit_for_error(exc)
        return

    ok = bool(data["report"]["ok"])
    if json_output:
        emit_json(CommandEnvelope(command="audit", success=ok or not strict, data=data))
    elif resolved_output is not None:
        summary = data["report"]["summary"]
        verdict = "PASS" if ok else "BLOCKED"
        emit_human(
            f"Claim audit {verdict} written to {resolved_output}: "
            f"{summary['verifiedClaims']} verified, {summary['warningClaims']} warnings, "
            f"{summary['blockedClaims']} blocked."
        )
    else:
        typer.echo(rendered, nl=False)

    if strict and not ok:
        raise typer.Exit(code=ExitCode.REPORT_ERROR)


def insights_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    since: Annotated[str | None, typer.Option("--since", help=BOUNDARY_HELP)] = None,
    until: Annotated[str | None, typer.Option("--until", help=BOUNDARY_HELP)] = None,
    auto_sync: Annotated[
        bool,
        typer.Option(
            "--auto-sync/--no-auto-sync",
            help="Auto-init/sync before computing insights.",
        ),
    ] = True,
    max_modules: Annotated[
        int,
        typer.Option("--max-modules", min=1, max=200, help="Maximum modules to display."),
    ] = 30,
    language: Annotated[
        str | None,
        typer.Option("--language", help="Output language: zh-CN|en-US."),
    ] = None,
    report_format: Annotated[
        str | None,
        typer.Option("--format", help="Output format: markdown|json|html."),
    ] = None,
    output: Annotated[Path | None, typer.Option("--output", help="Write report to file.")] = None,
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Open generated interactive HTML report in browser."),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Compute observation-only collaboration trailers (Co-authored-by/AI) and Bus Factor silos."""
    try:
        resolved_language = resolve_output_language(language)
        fmt = (report_format or ("html" if open_browser else "markdown")).lower()
        if fmt not in {"json", "markdown", "html"}:
            raise ConfigurationError(f"Unsupported format: {report_format}")
        if open_browser and fmt != "html":
            raise ConfigurationError("--open is only supported with --format html")
        parsed_since, parsed_until = parse_boundaries(since, until)
        report = generate_insights(
            path,
            since=parsed_since,
            until=parsed_until,
            auto_sync=auto_sync,
            language=resolved_language,
            max_modules=max_modules,
        )
        if fmt == "json":
            rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        elif fmt == "markdown":
            rendered = render_insights_markdown(report, language=resolved_language)
        else:
            rendered = render_html_report(report, language=resolved_language)

        resolved_output = output
        if open_browser and resolved_output is None:
            repository = discover_repository(path)
            reports_dir = WorkspaceLayout.for_repository(repository.root).reports
            reports_dir.mkdir(parents=True, exist_ok=True)
            resolved_output = reports_dir / "repository-insights.html"

        if resolved_output is not None:
            resolved_output.parent.mkdir(parents=True, exist_ok=True)
            resolved_output.write_text(rendered, encoding="utf-8", newline="\n")
        if open_browser and resolved_output is not None:
            webbrowser.open(resolved_output.resolve().as_uri())
    except Exception as exc:
        _exit_for_error(exc)
        return

    if json_output:
        emit_json(CommandEnvelope(command="insights", data=report))
        return
    if resolved_output is not None:
        collab = report["collaboration"]
        ownership = report["ownership"]
        emit_human(
            f"Repository insights written to {resolved_output}: "
            f"{collab['evaluatedLandedCommits']} commits, "
            f"{collab['aiAssistedCommits']} AI-assisted, "
            f"Bus Factor={ownership['repositoryBusFactor']}, "
            f"{ownership['knowledgeSiloModules']} silo module(s)."
        )
        return
    typer.echo(rendered, nl=False)




def register_showcase_commands(
    app: typer.Typer,
    *,
    _exit_for_error: Callable[[Exception], None],
) -> None:
    global _active_exit_for_error
    _active_exit_for_error = _exit_for_error
    app.command('wrapped')(wrapped_command)
    app.command('spotlight')(spotlight_command)
    app.command('audit')(audit_command)
    app.command('insights')(insights_command)
