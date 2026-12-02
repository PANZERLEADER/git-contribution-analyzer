from __future__ import annotations

import json
import re
import webbrowser
from pathlib import Path
from typing import Annotated, Any

import typer

from git_contribution_analyzer.adapters.outcomes.yaml_loader import load_verified_outcomes
from git_contribution_analyzer.adapters.outcomes.yaml_store import (
    default_outcomes_path,
    load_outcomes_if_exists,
)
from git_contribution_analyzer.adapters.reporting.brag_markdown import render_brag_markdown
from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.reporting.portfolio_markdown import (
    render_portfolio_resume_markdown,
    render_portfolio_summary_markdown,
)
from git_contribution_analyzer.adapters.reporting.recap_markdown import render_recap_markdown
from git_contribution_analyzer.adapters.reporting.wrapped_markdown import render_wrapped_markdown
from git_contribution_analyzer.adapters.reporting.wrapped_svg import render_wrapped_svg
from git_contribution_analyzer.application.dto.results import CommandEnvelope
from git_contribution_analyzer.application.services.default_language import (
    resolve_output_language,
)
from git_contribution_analyzer.application.services.time_boundaries import parse_boundaries
from git_contribution_analyzer.application.use_cases.assess_portfolio import assess_portfolio
from git_contribution_analyzer.application.use_cases.generate_brag import generate_portfolio_brag
from git_contribution_analyzer.application.use_cases.generate_portfolio_recap import (
    generate_portfolio_recap,
)
from git_contribution_analyzer.application.use_cases.generate_portfolio_resume import (
    generate_portfolio_resume,
)
from git_contribution_analyzer.application.use_cases.generate_wrapped import (
    generate_portfolio_wrapped,
)
from git_contribution_analyzer.application.use_cases.get_portfolio_status import (
    get_portfolio_status,
)
from git_contribution_analyzer.application.use_cases.init_portfolio import init_portfolio
from git_contribution_analyzer.application.use_cases.sync_portfolio import sync_portfolio
from git_contribution_analyzer.application.use_cases.verify_portfolio import verify_portfolio
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.cli.output import emit_human, emit_json
from git_contribution_analyzer.domain.errors import (
    ConfigurationError,
    GcaError,
    IdentityResolutionError,
    NotARepositoryError,
    ReportError,
    WorkspaceError,
)
from git_contribution_analyzer.domain.models.analysis import AnalysisFilters

portfolio_app = typer.Typer(
    help="Manage, aggregate, verify and summarize multi-repository GCA portfolios.",
    no_args_is_help=True,
)
BOUNDARY_HELP = "Inclusive ISO date/time; values without an offset use the system time zone."
JSON_HELP = "Emit versioned JSON output."


def _envelope(command: str, data: dict[str, Any], *, success: bool = True) -> CommandEnvelope:
    return CommandEnvelope(command=command, success=success, data=data)


def _exit_for_portfolio_error(error: Exception) -> None:
    if isinstance(error, NotARepositoryError):
        emit_human(f"Error: {error}")
        raise typer.Exit(code=ExitCode.NOT_A_REPOSITORY) from error
    if isinstance(error, (WorkspaceError, ConfigurationError)):
        emit_human(f"Error: {error}")
        raise typer.Exit(code=ExitCode.WORKSPACE_ERROR) from error
    if isinstance(error, IdentityResolutionError):
        emit_human(f"Error: {error}")
        raise typer.Exit(code=ExitCode.IDENTITY_AMBIGUOUS) from error
    if isinstance(error, ReportError):
        emit_human(f"Error: {error}")
        raise typer.Exit(code=ExitCode.REPORT_ERROR) from error
    emit_human(f"Error: {error}")
    raise typer.Exit(code=ExitCode.INTERNAL_ERROR) from error


@portfolio_app.command("init")
def portfolio_init_command(
    path: Annotated[Path, typer.Argument(help="Portfolio workspace directory.")] = Path("."),
    name: Annotated[str | None, typer.Option("--name", help="Portfolio name.")] = None,
    scan_root: Annotated[
        list[Path] | None,
        typer.Option("--scan-root", help="Repeatable local root directory to scan for Git repos."),
    ] = None,
    group: Annotated[
        str,
        typer.Option("--group", help="Default group name for discovered repositories."),
    ] = "default",
    exclude: Annotated[
        list[str] | None,
        typer.Option("--exclude", help="Repeatable glob patterns to exclude during discovery."),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help=JSON_HELP)] = False,
) -> None:
    """Initialize a `.gca-portfolio/` workspace and `portfolio.yml` manifest."""
    try:
        result = init_portfolio(
            path,
            name=name,
            scan_roots=tuple(scan_root or ()),
            group_name=group,
            exclude_patterns=tuple(exclude or ()),
        )
    except (GcaError, ValueError) as exc:
        _exit_for_portfolio_error(exc)
        return

    if json_output:
        emit_json(_envelope("portfolio init", result))
        return
    emit_human(
        f"Initialized portfolio '{result['portfolioName']}' with "
        f"{result['discoveredRepositories']} discovered repositories."
    )


@portfolio_app.command("status")
def portfolio_status_command(
    path: Annotated[Path, typer.Argument(help="Portfolio workspace directory.")] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help=JSON_HELP)] = False,
) -> None:
    """Inspect member repository initialization, index health, and persisted runs."""
    try:
        result = get_portfolio_status(path)
    except (GcaError, ValueError) as exc:
        _exit_for_portfolio_error(exc)
        return

    if json_output:
        emit_json(_envelope("portfolio status", result))
        return
    emit_human(
        f"Portfolio: {result['portfolioName']} | "
        f"Initialized: {result['initializedRepositories']}/{result['totalRepositories']} | "
        f"Missing: {result['missingRepositories']} | Runs: {result['runs']}"
    )


@portfolio_app.command("sync")
def portfolio_sync_command(
    path: Annotated[Path, typer.Argument(help="Portfolio workspace directory.")] = Path("."),
    full_rebuild: Annotated[
        bool,
        typer.Option("--full-rebuild", help="Rebuild each member repository index from scratch."),
    ] = False,
    fail_fast: Annotated[
        bool,
        typer.Option("--fail-fast", help="Stop immediately on the first failing repository."),
    ] = False,
    concurrency: Annotated[
        int,
        typer.Option("--concurrency", help="Number of repositories to sync concurrently (>=1)."),
    ] = 1,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", help="Print per-repository sync progress to stderr."),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help=JSON_HELP)] = False,
) -> None:
    """Initialize or sync all member repositories and apply portfolio identity rules."""
    progress_cb = (
        (
            lambda repo_key, current, total, detail: typer.echo(
                f"[{current}/{total}] {repo_key}: {detail}",
                err=True,
            )
        )
        if verbose
        else None
    )
    try:
        result = sync_portfolio(
            path,
            full_rebuild=full_rebuild,
            continue_on_error=not fail_fast,
            concurrency=concurrency,
            on_repo_progress=progress_cb,
        )
    except (GcaError, ValueError) as exc:
        _exit_for_portfolio_error(exc)
        return

    if json_output:
        emit_json(_envelope("portfolio sync", result))
        return
    emit_human(
        f"Portfolio sync {result['status']}: "
        f"{result['syncedRepositories']}/{result['totalRepositories']} synced, "
        f"{result['failedRepositories']} failed."
    )


@portfolio_app.command("assess")
def portfolio_assess_command(
    path: Annotated[Path, typer.Argument(help="Portfolio workspace directory.")] = Path("."),
    person: Annotated[
        str | None,
        typer.Option("--person", help="Target person name or email configured in the portfolio."),
    ] = None,
    since: Annotated[str | None, typer.Option("--since", help=BOUNDARY_HELP)] = None,
    until: Annotated[str | None, typer.Option("--until", help=BOUNDARY_HELP)] = None,
    refresh: Annotated[
        bool,
        typer.Option("--refresh", help="Sync member repositories before aggregating."),
    ] = False,
    fail_fast: Annotated[
        bool,
        typer.Option("--fail-fast", help="Stop immediately on the first failing repository."),
    ] = False,
    no_llm: Annotated[
        bool,
        typer.Option("--no-llm", help="Run strictly offline deterministic aggregation."),
    ] = True,
    report_format: Annotated[
        str,
        typer.Option(
            "--format",
            help="Output file format when --output is given: json|markdown|html.",
        ),
    ] = "json",
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Optional path to write rendered summary report."),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help=JSON_HELP)] = False,
) -> None:
    """Aggregate deterministic contribution and assessment summaries across repositories."""
    _ = no_llm
    try:
        if not person:
            raise ConfigurationError("--person is required")
        since_dt, until_dt = parse_boundaries(since, until)
        filters = AnalysisFilters(since=since_dt, until=until_dt)
        result = assess_portfolio(
            path,
            person_selector=person,
            filters=filters,
            refresh=refresh,
            continue_on_error=not fail_fast,
        )
        if output is not None:
            fmt = report_format.lower()
            if fmt == "json":
                rendered = json.dumps(result["report"], ensure_ascii=False, indent=2) + "\n"
            elif fmt == "markdown":
                rendered = render_portfolio_summary_markdown(result["report"])
            elif fmt == "html":
                rendered = render_html_report(result["report"])
            else:
                raise ConfigurationError(f"Unsupported format: {report_format}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered, encoding="utf-8", newline="\n")
    except (GcaError, ValueError) as exc:
        _exit_for_portfolio_error(exc)
        return

    if json_output:
        emit_json(_envelope("portfolio assess", result))
        return
    totals = result["report"]["totals"]
    scope = result["report"]["scope"]
    emit_human(
        f"Portfolio assess {result['status']} (run {result['runId']}): "
        f"{scope['matchedRepositories']}/{scope['discoveredRepositories']} repos matched, "
        f"{totals['commits']} commits ({totals['deliveredCommits']} delivered)."
    )


@portfolio_app.command("resume")
def portfolio_resume_command(
    path: Annotated[Path, typer.Argument(help="Portfolio workspace directory.")] = Path("."),
    person: Annotated[
        str | None,
        typer.Option("--person", help="Target person name or email configured in the portfolio."),
    ] = None,
    target_role: Annotated[str, typer.Option("--target-role", help="Target role title.")] = "",
    language: Annotated[
        str | None,
        typer.Option(
            "--language",
            help="Resume language: zh-CN|en-US (auto-detects system locale when omitted).",
        ),
    ] = None,
    style: Annotated[
        str,
        typer.Option("--style", help="Resume style: concise|star|xyz."),
    ] = "star",
    max_bullets_per_group: Annotated[
        int,
        typer.Option("--max-bullets-per-group", help="Maximum bullets per project group (1-20)."),
    ] = 6,
    include_pending: Annotated[
        bool,
        typer.Option("--include-pending", help="Include AUTHORED_ONLY pending bullets."),
    ] = False,
    outcomes_file: Annotated[
        Path | None,
        typer.Option("--outcomes", help="Optional verified outcomes YAML file."),
    ] = None,
    no_default_outcomes: Annotated[
        bool,
        typer.Option(
            "--no-default-outcomes",
            help="Skip auto-loading .gca-portfolio/outcomes.yml when --outcomes is omitted.",
        ),
    ] = False,
    since: Annotated[str | None, typer.Option("--since", help=BOUNDARY_HELP)] = None,
    until: Annotated[str | None, typer.Option("--until", help=BOUNDARY_HELP)] = None,
    refresh: Annotated[
        bool,
        typer.Option("--refresh", help="Sync member repositories before generating resume."),
    ] = False,
    no_llm: Annotated[
        bool,
        typer.Option("--no-llm", help="Run strictly offline deterministic resume template."),
    ] = True,
    report_format: Annotated[
        str,
        typer.Option(
            "--format",
            help="Output file format when --output is given: json|markdown|html.",
        ),
    ] = "markdown",
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Optional path to write rendered portfolio resume."),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help=JSON_HELP)] = False,
) -> None:
    """Generate a deterministic cross-project resume with `<repoKey>:EV-xxx` citations."""
    _ = no_llm
    try:
        if not person:
            raise ConfigurationError("--person is required")
        since_dt, until_dt = parse_boundaries(since, until)
        filters = AnalysisFilters(since=since_dt, until=until_dt)
        if outcomes_file is not None:
            outcomes = load_verified_outcomes(outcomes_file)
        elif not no_default_outcomes:
            outcomes = load_outcomes_if_exists(default_outcomes_path(path))
        else:
            outcomes = ()
        resolved_language = resolve_output_language(language)
        result = generate_portfolio_resume(
            path,
            person_selector=person,
            filters=filters,
            target_role=target_role,
            language=resolved_language,
            style=style,
            max_bullets_per_group=max_bullets_per_group,
            include_pending=include_pending,
            outcomes=outcomes,
            refresh=refresh,
        )
        if output is not None:
            fmt = report_format.lower()
            if fmt == "json":
                rendered = json.dumps(result["report"], ensure_ascii=False, indent=2) + "\n"
            elif fmt == "markdown":
                rendered = render_portfolio_resume_markdown(result["report"])
            elif fmt == "html":
                rendered = render_html_report(result["report"], language=resolved_language)
            else:
                raise ConfigurationError(f"Unsupported format: {report_format}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered, encoding="utf-8", newline="\n")
    except (GcaError, ValueError) as exc:
        _exit_for_portfolio_error(exc)
        return

    if json_output:
        emit_json(_envelope("portfolio resume", result))
        return
    groups = result["report"]["projectGroups"]
    bullet_count = sum(len(g["bullets"]) for g in groups)
    emit_human(
        f"Portfolio resume {result['status']} (run {result['runId']}): "
        f"{len(groups)} groups, {bullet_count} evidence-backed bullets."
    )


def _slug_filename(label: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", label.strip()).strip("-")
    return cleaned or "report"


@portfolio_app.command("recap")
def portfolio_recap_command(
    path: Annotated[Path, typer.Argument(help="Portfolio workspace directory.")] = Path("."),
    person: Annotated[
        str | None,
        typer.Option(
            "--person",
            help="Canonical person name, email, or alias selector. Auto-inferred when unique.",
        ),
    ] = None,
    me: Annotated[
        bool,
        typer.Option(
            "--me",
            help="Explicitly infer target identity from portfolio manifest or local git config.",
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
    refresh: Annotated[
        bool,
        typer.Option("--refresh", help="Sync member repositories before generating recap."),
    ] = False,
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
        typer.Option("--output", help="Optional path to write rendered portfolio recap."),
    ] = None,
    open_browser: Annotated[
        bool,
        typer.Option(
            "--open",
            help="Render self-contained HTML and open it in the default browser.",
        ),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help=JSON_HELP)] = False,
) -> None:
    """Generate a deterministic daily/weekly/monthly/quarterly recap across portfolio repos."""
    try:
        if me and person:
            raise ConfigurationError("Pass either --person or --me, not both")
        fmt = (report_format or ("html" if open_browser else "markdown")).lower()
        if fmt not in {"json", "markdown", "html"}:
            raise ConfigurationError(f"Unsupported format: {report_format}")
        if open_browser and fmt != "html":
            raise ConfigurationError("--open is only supported with --format html")
        since_dt, until_dt = parse_boundaries(since, until)
        result = generate_portfolio_recap(
            path,
            person_selector=None if me else person,
            window=window,
            since=since_dt,
            until=until_dt,
            refresh=refresh,
        )
        resolved_language = resolve_output_language(language)
        if fmt == "json":
            rendered = json.dumps(result["report"], ensure_ascii=False, indent=2) + "\n"
        elif fmt == "markdown":
            rendered = render_recap_markdown(result["report"], language=resolved_language)
        else:
            rendered = render_html_report(result["report"], language=resolved_language)

        resolved_output = output
        if open_browser and resolved_output is None:
            reports_dir = path.expanduser().resolve() / ".gca-portfolio" / "reports"
            reports_dir.mkdir(parents=True, exist_ok=True)
            label_slug = _slug_filename(str(result["report"]["window"]["label"]))
            resolved_output = reports_dir / f"portfolio-recap-{label_slug}.html"

        if resolved_output is not None:
            resolved_output.parent.mkdir(parents=True, exist_ok=True)
            resolved_output.write_text(rendered, encoding="utf-8", newline="\n")
        if open_browser and resolved_output is not None:
            webbrowser.open(resolved_output.resolve().as_uri())
    except (GcaError, ValueError) as exc:
        _exit_for_portfolio_error(exc)
        return

    if json_output:
        emit_json(_envelope("portfolio recap", result))
        return
    if resolved_output is not None:
        totals = result["report"]["totals"]
        emit_human(
            f"Portfolio recap {result['status']} (run {result['runId']}) "
            f"written to {resolved_output}: "
            f"{totals['commits']} commits, {totals['completedItems']} completed, "
            f"{totals['pendingItems']} pending."
        )
        return
    typer.echo(rendered, nl=False)


@portfolio_app.command("brag")
def portfolio_brag_command(
    path: Annotated[Path, typer.Argument(help="Portfolio workspace directory.")] = Path("."),
    person: Annotated[
        str | None,
        typer.Option("--person", help="Canonical person selector (auto-inferred when unique)."),
    ] = None,
    me: Annotated[
        bool,
        typer.Option("--me", help="Explicitly infer identity from portfolio or local git config."),
    ] = False,
    year: Annotated[int | None, typer.Option("--year", help="Calendar year (e.g. 2026).")] = None,
    quarter: Annotated[
        str | None,
        typer.Option("--quarter", help="Calendar quarter (e.g. 2026-Q3)."),
    ] = None,
    since: Annotated[str | None, typer.Option("--since", help=BOUNDARY_HELP)] = None,
    until: Annotated[str | None, typer.Option("--until", help=BOUNDARY_HELP)] = None,
    outcomes_file: Annotated[
        Path | None,
        typer.Option("--outcomes", help="Optional outcomes YAML file."),
    ] = None,
    refresh: Annotated[
        bool,
        typer.Option("--refresh", help="Sync member repositories before generating brag doc."),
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
        typer.Option("--format", help="Output format: markdown|json|html."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Optional path to write rendered portfolio brag document."),
    ] = None,
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Render self-contained HTML and open it in the browser."),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help=JSON_HELP)] = False,
) -> None:
    """Generate a cross-repository annual/quarterly Brag Document with verified outcomes."""
    try:
        if me and person:
            raise ConfigurationError("Pass either --person or --me, not both")
        fmt = (report_format or ("html" if open_browser else "markdown")).lower()
        if fmt not in {"json", "markdown", "html"}:
            raise ConfigurationError(f"Unsupported format: {report_format}")
        if open_browser and fmt != "html":
            raise ConfigurationError("--open is only supported with --format html")
        since_dt, until_dt = parse_boundaries(since, until)
        result = generate_portfolio_brag(
            path,
            person_selector=None if me else person,
            year=year,
            quarter=quarter,
            since=since_dt,
            until=until_dt,
            outcomes_file=outcomes_file,
            refresh=refresh,
        )
        resolved_language = resolve_output_language(language)
        if fmt == "json":
            rendered = json.dumps(result["report"], ensure_ascii=False, indent=2) + "\n"
        elif fmt == "markdown":
            rendered = render_brag_markdown(result["report"], language=resolved_language)
        else:
            rendered = render_html_report(result["report"], language=resolved_language)

        resolved_output = output
        if open_browser and resolved_output is None:
            reports_dir = path.expanduser().resolve() / ".gca-portfolio" / "reports"
            reports_dir.mkdir(parents=True, exist_ok=True)
            label_slug = _slug_filename(str(result["report"]["period"]["label"]))
            resolved_output = reports_dir / f"portfolio-brag-{label_slug}.html"

        if resolved_output is not None:
            resolved_output.parent.mkdir(parents=True, exist_ok=True)
            resolved_output.write_text(rendered, encoding="utf-8", newline="\n")
        if open_browser and resolved_output is not None:
            webbrowser.open(resolved_output.resolve().as_uri())
    except (GcaError, ValueError) as exc:
        _exit_for_portfolio_error(exc)
        return

    if json_output:
        emit_json(_envelope("portfolio brag", result))
        return
    if resolved_output is not None:
        summary = result["report"]["summary"]
        emit_human(
            f"Portfolio brag {result['status']} (run {result['runId']}) written to "
            f"{resolved_output}: {summary['completedItems']} completed items, "
            f"{summary['verifiedOutcomes']} outcomes."
        )
        return
    typer.echo(rendered, nl=False)


@portfolio_app.command("wrapped")
def portfolio_wrapped_command(
    path: Annotated[Path, typer.Argument(help="Portfolio workspace directory.")] = Path("."),
    person: Annotated[
        str | None,
        typer.Option(
            "--person",
            help="Person selector (defaults to local git user.email or sole manifest identity).",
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
            help="Optional outcomes YAML file (defaults to .gca-portfolio/outcomes.yml).",
        ),
    ] = None,
    refresh: Annotated[
        bool,
        typer.Option("--refresh", help="Sync member repositories before generating wrapped."),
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
        typer.Option("--format", help="Output format: markdown|svg|html|json."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Optional path to write rendered portfolio wrapped card."),
    ] = None,
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Render HTML or SVG and open it in the browser."),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help=JSON_HELP)] = False,
) -> None:
    """Generate a cross-repository shareable Engineering Wrapped card (SVG/HTML/Markdown)."""
    try:
        if me and person:
            raise ConfigurationError("Pass either --person or --me, not both")
        fmt = (report_format or ("html" if open_browser else "markdown")).lower()
        if fmt not in {"json", "markdown", "html", "svg"}:
            raise ConfigurationError(f"Unsupported format: {report_format}")
        if open_browser and fmt not in {"html", "svg"}:
            raise ConfigurationError("--open is only supported with --format html or --format svg")
        since_dt, until_dt = parse_boundaries(since, until)
        result = generate_portfolio_wrapped(
            path,
            person_selector=None if me else person,
            year=year,
            quarter=quarter,
            since=since_dt,
            until=until_dt,
            privacy_mode=privacy,
            display_name=display_name,
            outcomes_file=outcomes_file,
            refresh=refresh,
        )
        resolved_language = resolve_output_language(language)
        if fmt == "json":
            rendered = json.dumps(result["report"], ensure_ascii=False, indent=2) + "\n"
        elif fmt == "markdown":
            rendered = render_wrapped_markdown(result["report"], language=resolved_language)
        elif fmt == "svg":
            rendered = render_wrapped_svg(
                result["report"],
                language=resolved_language,
                theme=theme,
            )
        else:
            rendered = render_html_report(result["report"], language=resolved_language)

        resolved_output = output
        if open_browser and resolved_output is None:
            reports_dir = path.expanduser().resolve() / ".gca-portfolio" / "reports"
            reports_dir.mkdir(parents=True, exist_ok=True)
            label_slug = _slug_filename(str(result["report"]["period"]["label"]))
            ext = "svg" if fmt == "svg" else "html"
            resolved_output = (
                reports_dir / f"portfolio-wrapped-{label_slug}-{privacy.lower()}.{ext}"
            )

        if resolved_output is not None:
            resolved_output.parent.mkdir(parents=True, exist_ok=True)
            resolved_output.write_text(rendered, encoding="utf-8", newline="\n")
        if open_browser and resolved_output is not None:
            webbrowser.open(resolved_output.resolve().as_uri())
    except (GcaError, ValueError) as exc:
        _exit_for_portfolio_error(exc)
        return

    if json_output:
        emit_json(_envelope("portfolio wrapped", result))
        return
    if resolved_output is not None:
        summary = result["report"]["summary"]
        emit_human(
            f"Portfolio wrapped (run {result['runId']}, privacy={result['report']['privacyMode']}) "
            f"written to {resolved_output}: {summary['deliveredCommits']} delivered commits, "
            f"{summary['completedItems']} shipped items."
        )
        return
    typer.echo(rendered, nl=False)


@portfolio_app.command("verify")
def portfolio_verify_command(
    path: Annotated[Path, typer.Argument(help="Portfolio workspace directory.")] = Path("."),
    run: Annotated[
        str,
        typer.Option("--run", help="Persisted portfolio run ID or 'latest'."),
    ] = "latest",
    resume_file: Annotated[
        Path | None,
        typer.Option("--resume-file", help="Markdown resume file to verify EV references."),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help=JSON_HELP)] = False,
) -> None:
    """Verify persisted portfolio accounting invariants and `<repoKey>:EV-xxx` citations."""
    try:
        result = verify_portfolio(
            path,
            run_id=run,
            resume_markdown_path=resume_file,
        )
    except (GcaError, ValueError) as exc:
        _exit_for_portfolio_error(exc)
        return

    if json_output:
        emit_json(_envelope("portfolio verify", result, success=bool(result["ok"])))
    else:
        verdict = "OK" if result["ok"] else "FAILED"
        emit_human(
            f"Portfolio verify {verdict}: checked {result['checkedRepositories']} repos, "
            f"{result['checkedEvidenceReferences']} evidence refs, "
            f"{len(result['issues'])} issues."
        )
    if not result["ok"]:
        raise typer.Exit(code=ExitCode.REPORT_ERROR)
