from __future__ import annotations

import json
import re
import webbrowser
from datetime import date
from pathlib import Path
from typing import Annotated

import typer

from git_contribution_analyzer import __version__
from git_contribution_analyzer.adapters.git.repository_discovery import discover_repository
from git_contribution_analyzer.adapters.llm.registry import (
    build_provider,
)
from git_contribution_analyzer.adapters.mcp.installer import (
    SUPPORTED_AGENT_TARGETS,
    install_agent_mcp_config,
)
from git_contribution_analyzer.adapters.mcp.server import run_stdio_server
from git_contribution_analyzer.adapters.outcomes.yaml_loader import load_verified_outcomes
from git_contribution_analyzer.adapters.outcomes.yaml_store import (
    default_outcomes_path,
    load_outcomes_if_exists,
)
from git_contribution_analyzer.adapters.reporting.audit_markdown import render_audit_markdown
from git_contribution_analyzer.adapters.reporting.brag_markdown import render_brag_markdown
from git_contribution_analyzer.adapters.reporting.html_report import render_html_report
from git_contribution_analyzer.adapters.reporting.recap_markdown import render_recap_markdown
from git_contribution_analyzer.adapters.reporting.spotlight_markdown import (
    render_spotlight_markdown,
)
from git_contribution_analyzer.adapters.reporting.spotlight_svg import render_spotlight_svg
from git_contribution_analyzer.adapters.reporting.wrapped_markdown import render_wrapped_markdown
from git_contribution_analyzer.adapters.reporting.wrapped_svg import render_wrapped_svg
from git_contribution_analyzer.adapters.workspace.config import load_config
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.adapters.workspace.ranking_config import load_ranking_config
from git_contribution_analyzer.application.dto.results import CommandEnvelope
from git_contribution_analyzer.application.services.default_language import (
    resolve_output_language,
)
from git_contribution_analyzer.application.services.time_boundaries import (
    parse_boundaries,
    parse_boundary,
    uses_system_timezone,
)
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.analyze_project import analyze_project
from git_contribution_analyzer.application.use_cases.assess_work import assess_work
from git_contribution_analyzer.application.use_cases.assess_work_series import assess_work_series
from git_contribution_analyzer.application.use_cases.audit_claims import audit_claims
from git_contribution_analyzer.application.use_cases.compare_assessment_runs import (
    compare_assessment_runs,
)
from git_contribution_analyzer.application.use_cases.export_report import export_report
from git_contribution_analyzer.application.use_cases.generate_brag import generate_brag
from git_contribution_analyzer.application.use_cases.generate_recap import generate_recap
from git_contribution_analyzer.application.use_cases.generate_report import generate_report
from git_contribution_analyzer.application.use_cases.generate_resume import generate_resume
from git_contribution_analyzer.application.use_cases.generate_spotlight import generate_spotlight
from git_contribution_analyzer.application.use_cases.generate_wrapped import generate_wrapped
from git_contribution_analyzer.application.use_cases.get_run import get_run
from git_contribution_analyzer.application.use_cases.get_status import get_status
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.application.use_cases.list_identities import list_identities
from git_contribution_analyzer.application.use_cases.list_providers import (
    list_providers as list_provider_status,
)
from git_contribution_analyzer.application.use_cases.list_runs import list_runs
from git_contribution_analyzer.application.use_cases.manage_identity_merges import (
    list_identity_merges,
    merge_identities,
    preview_identity_merge,
    unmerge_identities,
)
from git_contribution_analyzer.application.use_cases.manage_outcomes import (
    add_outcome,
    list_outcomes,
    remove_outcome,
)
from git_contribution_analyzer.application.use_cases.manage_structural_baselines import (
    default_structural_cutoff,
    get_structural_status,
    prune_structural_baselines,
    rebuild_structural_baseline,
    show_structural_baseline,
)
from git_contribution_analyzer.application.use_cases.map_identity import map_identity
from git_contribution_analyzer.application.use_cases.run_doctor import run_doctor
from git_contribution_analyzer.application.use_cases.test_provider import test_provider
from git_contribution_analyzer.application.use_cases.uninit_project import uninit_project
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.cli.output import emit_human, emit_json
from git_contribution_analyzer.cli.portfolio_commands import portfolio_app
from git_contribution_analyzer.domain.errors import (
    ConfigurationError,
    IdentityResolutionError,
    LlmProviderError,
    NotARepositoryError,
    ReportError,
    WorkspaceError,
)
from git_contribution_analyzer.domain.models.analysis import AnalysisFilters
from git_contribution_analyzer.domain.models.structural_baseline import StructuralTimeStrategy
from git_contribution_analyzer.domain.services.ranking_rules import SUPPORTED_DIMENSIONS

app = typer.Typer(
    name="gca",
    help="Git contribution analysis with deterministic evidence and pluggable LLM providers.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)
identities_app = typer.Typer(help="Inspect and confirm Git author identities.")
runs_app = typer.Typer(help="Inspect persisted deterministic analysis runs.")
providers_app = typer.Typer(help="Inspect and test pluggable LLM providers.")
structural_app = typer.Typer(help="Build and inspect historical structural baselines.")
outcome_app = typer.Typer(
    help="Manage verified business and engineering outcomes (Brag Document ledger).",
    no_args_is_help=True,
)
app.add_typer(identities_app, name="identities")
app.add_typer(runs_app, name="runs")
app.add_typer(providers_app, name="providers")
app.add_typer(structural_app, name="structural")
app.add_typer(outcome_app, name="outcome")
app.add_typer(portfolio_app, name="portfolio")
BOUNDARY_HELP = "Inclusive ISO date/time; values without an offset use the system time zone."


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit(code=ExitCode.SUCCESS)


@app.callback()
def root(
    version: Annotated[
        bool | None,
        typer.Option("--version", callback=_version_callback, is_eager=True, help="Show version."),
    ] = None,
) -> None:
    """Git contribution analysis CLI."""


def _exit_for_error(error: Exception) -> None:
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
    if isinstance(error, LlmProviderError):
        emit_human(f"Error: {error}")
        raise typer.Exit(code=ExitCode.PROVIDER_ERROR) from error
    raise error


@app.command("init")
def init_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
) -> None:
    """Initialize a repository-local GCA workspace."""
    try:
        layout = init_project(path)
    except Exception as exc:
        _exit_for_error(exc)
        return
    emit_human(f"Initialized GCA workspace: {layout.root}")


@app.command("status")
def status_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Show repository and workspace status."""
    try:
        data = get_status(path)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(schemaVersion="2.0", command="status", data=data))
        return
    emit_human(f"Repository: {data['repository']}")
    emit_human(f"Workspace initialized: {str(data['workspaceInitialized']).lower()}")
    emit_human(f"Database healthy: {str(data['databaseHealthy']).lower()}")
    emit_human(f"Index status: {data['indexStatus']}")


def _run_index_command(path: Path, *, full_rebuild: bool, json_output: bool) -> None:
    try:
        data = index_repository(path, full_rebuild=full_rebuild)
    except Exception as exc:
        _exit_for_error(exc)
        return
    command_name = "index" if full_rebuild else "sync"
    if json_output:
        emit_json(CommandEnvelope(command=command_name, data=data))
        return
    emit_human(
        f"Indexed commits: {data['indexedCommits']} "
        f"(new: {data['newCommits']}, identities: {data['identities']})"
    )


@app.command("index")
def index_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Rebuild the Git history index from configured refs."""
    _run_index_command(path, full_rebuild=True, json_output=json_output)


@app.command("sync")
def sync_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Incrementally synchronize new commits and changed refs."""
    _run_index_command(path, full_rebuild=False, json_output=json_output)


@app.command("analyze")
def analyze_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    person: Annotated[str, typer.Option("--person", help="Confirmed person name or email.")] = "",
    all_people: Annotated[
        bool,
        typer.Option(
            "--all",
            help="Analyze every Git person, including unconfirmed identities.",
        ),
    ] = False,
    since: Annotated[str | None, typer.Option("--since", help=BOUNDARY_HELP)] = None,
    until: Annotated[str | None, typer.Option("--until", help=BOUNDARY_HELP)] = None,
    branch: Annotated[str | None, typer.Option("--branch", help="Reachable branch ref.")] = None,
    release: Annotated[str | None, typer.Option("--release", help="Release tag.")] = None,
    scope: Annotated[str | None, typer.Option("--scope", help="Repository path prefix.")] = None,
    delivery: Annotated[
        str | None,
        typer.Option(
            "--delivery",
            help="AUTHORED_ONLY, LANDED, RELEASED, REVERTED, or DELIVERED.",
        ),
    ] = None,
    no_llm: Annotated[
        bool, typer.Option("--no-llm", help="Disable semantic LLM analysis.")
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Analyze deterministic Git contribution evidence for one or all people."""
    if person and all_people:
        raise typer.BadParameter("--person and --all are mutually exclusive")
    if not person and not all_people:
        raise typer.BadParameter("Either --person or --all is required")
    if all_people and not no_llm:
        raise typer.BadParameter("--all currently requires --no-llm")
    try:
        repository = discover_repository(path)
        config = load_config(WorkspaceLayout.for_repository(repository.root).config)
        parsed_since, parsed_until = _parse_boundaries(since, until)
        filters = AnalysisFilters(
            since=parsed_since,
            until=parsed_until,
            branch=branch,
            release=release,
            scope=scope,
            delivery=delivery,
            system_timezone=_uses_system_timezone(since, until),
        )
        if all_people:
            report = analyze_project(path, filters=filters)
        else:
            provider = None
            if config.llm.enabled and not no_llm:
                provider = build_provider(config.llm)
            report = analyze_contributions(
                path,
                person_selector=person,
                filters=filters,
                llm_provider=provider,
                allow_llm_fallback=config.llm.allow_fallback_to_rules,
            )
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="analyze", data=report, warnings=report["warnings"]))
        return
    if report["reportType"] == "PROJECT":
        emit_human(
            f"Project analysis run {report['run']['id']}: "
            f"{report['summary']['people']} people, "
            f"{report['summary']['commits']} commits"
        )
    else:
        emit_human(
            f"Analysis run {report['run']['id']}: "
            f"{report['summary']['commits']} commits, "
            f"{len(report['contributionItems'])} contribution items"
        )


@app.command("assess")
def assess_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    person: Annotated[
        list[str] | None,
        typer.Option("--person", help="Confirmed person ID, name, or email. Repeatable."),
    ] = None,
    all_people: Annotated[
        bool, typer.Option("--all", help="Assess every Git person independently.")
    ] = False,
    exclude_person: Annotated[
        list[str] | None,
        typer.Option(
            "--exclude-person",
            help="Exclude a person ID, name, or email from --all. Repeatable.",
        ),
    ] = None,
    rank_by: Annotated[
        list[str] | None,
        typer.Option(
            "--rank-by",
            help="Rank by workload, difficulty, or delivery. Repeatable.",
        ),
    ] = None,
    ranking_config: Annotated[
        Path | None,
        typer.Option(
            "--ranking-config",
            exists=True,
            file_okay=True,
            dir_okay=False,
            help="YAML weights for an optional composite score.",
        ),
    ] = None,
    since: Annotated[str | None, typer.Option("--since", help=BOUNDARY_HELP)] = None,
    until: Annotated[str | None, typer.Option("--until", help=BOUNDARY_HELP)] = None,
    branch: Annotated[str | None, typer.Option("--branch", help="Reachable branch ref.")] = None,
    release: Annotated[str | None, typer.Option("--release", help="Release tag.")] = None,
    scope: Annotated[str | None, typer.Option("--scope", help="Repository path prefix.")] = None,
    delivery: Annotated[
        str | None, typer.Option("--delivery", help="Delivery status filter.")
    ] = None,
    time_basis: Annotated[
        str,
        typer.Option(
            "--time-basis",
            help="Assessment time: authored, committed, merged, landed, or released.",
        ),
    ] = "authored",
    period: Annotated[
        str | None,
        typer.Option("--period", help="Split into calendar week, month, or quarter."),
    ] = None,
    no_llm: Annotated[
        bool, typer.Option("--no-llm", help="Disable optional explanations.")
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Assess completed workload and deterministic engineering difficulty."""
    person_selectors = tuple(person or ())
    exclude_selectors = tuple(exclude_person or ())
    ranking_dimensions = tuple(value.casefold() for value in (rank_by or ()))
    if person_selectors and all_people:
        raise typer.BadParameter("--person and --all are mutually exclusive")
    if not person_selectors and not all_people:
        raise typer.BadParameter("Either --person or --all is required")
    if exclude_selectors and not all_people:
        raise typer.BadParameter("--exclude-person requires --all")
    if len(ranking_dimensions) != len(set(ranking_dimensions)):
        raise typer.BadParameter("--rank-by dimensions must not be repeated")
    unsupported_dimensions = set(ranking_dimensions) - set(SUPPORTED_DIMENSIONS)
    if unsupported_dimensions:
        raise typer.BadParameter(
            "Unsupported --rank-by dimension: " + ", ".join(sorted(unsupported_dimensions))
        )
    normalized_time_basis = time_basis.upper()
    if normalized_time_basis not in {"AUTHORED", "COMMITTED", "MERGED", "LANDED", "RELEASED"}:
        raise typer.BadParameter("Unsupported --time-basis")
    normalized_period = period.casefold() if period else None
    if normalized_period not in {None, "week", "month", "quarter"}:
        raise typer.BadParameter("Unsupported --period")
    if normalized_period is not None and (since is None or until is None):
        raise typer.BadParameter("--period requires both --since and --until")
    try:
        repository = discover_repository(path)
        config = load_config(WorkspaceLayout.for_repository(repository.root).config)
        active_ranking_config = (
            load_ranking_config(ranking_config) if ranking_config is not None else None
        )
        provider = build_provider(config.llm) if config.llm.enabled and not no_llm else None
        parsed_since, parsed_until = _parse_boundaries(since, until)
        filters = AnalysisFilters(
            since=parsed_since,
            until=parsed_until,
            branch=branch,
            release=release,
            scope=scope,
            delivery=delivery,
            time_basis=normalized_time_basis,
            system_timezone=_uses_system_timezone(since, until),
        )
        if normalized_period is not None:
            report = assess_work_series(
                path,
                period=normalized_period,
                person_selectors=person_selectors,
                all_people=all_people,
                exclude_selectors=exclude_selectors,
                rank_by=ranking_dimensions,
                ranking_config=active_ranking_config,
                filters=filters,
                llm_provider=provider,
                allow_llm_fallback=config.llm.allow_fallback_to_rules,
            )
        else:
            report = assess_work(
                path,
                person_selectors=person_selectors,
                all_people=all_people,
                exclude_selectors=exclude_selectors,
                rank_by=ranking_dimensions,
                ranking_config=active_ranking_config,
                filters=filters,
                llm_provider=provider,
                allow_llm_fallback=config.llm.allow_fallback_to_rules,
            )
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="assess", data=report, warnings=report["warnings"]))
        return
    if report["reportType"] == "WORK_ASSESSMENT_SERIES":
        emit_human(f"Assessment series {report['run']['id']}: {len(report['periods'])} periods")
        return
    workload = report["workloadSummary"]
    emit_human(
        f"Assessment run {report['run']['id']}: {workload['completedItems']} completed, "
        f"{workload['pendingItems']} pending items"
    )


@app.command("resume")
def resume_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    person: Annotated[str, typer.Option("--person", help="Confirmed person name or email.")] = "",
    since: Annotated[str | None, typer.Option("--since", help=BOUNDARY_HELP)] = None,
    until: Annotated[str | None, typer.Option("--until", help=BOUNDARY_HELP)] = None,
    branch: Annotated[str | None, typer.Option("--branch", help="Reachable branch ref.")] = None,
    release: Annotated[str | None, typer.Option("--release", help="Release tag.")] = None,
    scope: Annotated[str | None, typer.Option("--scope", help="Repository path prefix.")] = None,
    target_role: Annotated[str, typer.Option("--target-role", help="Target role context.")] = "",
    language: Annotated[
        str | None,
        typer.Option(
            "--language",
            help="zh-CN or en-US (auto-detects system locale when omitted).",
        ),
    ] = None,
    style: Annotated[str, typer.Option("--style", help="concise, star, or xyz.")] = "concise",
    max_bullets: Annotated[int, typer.Option("--max-bullets", min=1, max=20)] = 6,
    include_pending: Annotated[
        bool, typer.Option("--include-pending", help="Include clearly marked pending work.")
    ] = False,
    verified_outcomes: Annotated[
        Path | None,
        typer.Option("--verified-outcomes", exists=True, dir_okay=False),
    ] = None,
    no_default_outcomes: Annotated[
        bool,
        typer.Option(
            "--no-default-outcomes",
            help="Skip auto-loading .gca/outcomes.yml when --verified-outcomes is omitted.",
        ),
    ] = False,
    no_llm: Annotated[bool, typer.Option("--no-llm", help="Use conservative templates.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Generate evidence-backed resume candidates for one confirmed person."""
    if not person:
        raise typer.BadParameter("--person is required")
    try:
        repository = discover_repository(path)
        config = load_config(WorkspaceLayout.for_repository(repository.root).config)
        provider = build_provider(config.llm) if config.llm.enabled and not no_llm else None
        if verified_outcomes is not None:
            outcomes = load_verified_outcomes(verified_outcomes)
        elif not no_default_outcomes:
            outcomes = load_outcomes_if_exists(default_outcomes_path(repository.root))
        else:
            outcomes = ()
        parsed_since, parsed_until = _parse_boundaries(since, until)
        report = generate_resume(
            path,
            person_selector=person,
            filters=AnalysisFilters(
                since=parsed_since,
                until=parsed_until,
                branch=branch,
                release=release,
                scope=scope,
                system_timezone=_uses_system_timezone(since, until),
            ),
            target_role=target_role,
            language=resolve_output_language(language),
            style=style,
            max_bullets=max_bullets,
            include_pending=include_pending,
            outcomes=outcomes,
            llm_provider=provider,
            allow_llm_fallback=config.llm.allow_fallback_to_rules,
        )
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="resume", data=report, warnings=report["warnings"]))
        return
    emit_human(f"Resume run {report['run']['id']}: {len(report['experienceBullets'])} candidates")


def _uses_system_timezone(*values: str | None) -> bool:
    return uses_system_timezone(*values)


def _parse_boundaries(since: str | None, until: str | None):  # type: ignore[no-untyped-def]
    try:
        return parse_boundaries(since, until)
    except ValueError as exc:
        message = str(exc)
        if message.startswith("since"):
            message = "--since must be earlier than or equal to --until"
        raise typer.BadParameter(message) from exc


@identities_app.command("list")
def identities_list_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    unresolved: Annotated[
        bool, typer.Option("--unresolved", help="Show only unresolved persons.")
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """List normalized persons and their Git aliases."""
    try:
        data = list_identities(path, unresolved_only=unresolved)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="identities.list", data=data))
        return
    for person in data["persons"]:
        if not person["active"]:
            marker = f"merged -> {person['mergedIntoPersonId']}"
        else:
            marker = "confirmed" if person["confirmed"] else "unresolved"
        emit_human(f"{person['name']} <{person['email']}> [{marker}]")
        for alias in person["aliases"]:
            emit_human(f"  - {alias['name']} <{alias['email']}> ({alias['source']})")


@identities_app.command("map")
def identities_map_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    name: Annotated[str, typer.Option("--name", help="Existing Git author name.")] = "",
    email: Annotated[str, typer.Option("--email", help="Existing Git author email.")] = "",
    person_name: Annotated[str, typer.Option("--person-name", help="Canonical person name.")] = "",
    person_email: Annotated[
        str, typer.Option("--person-email", help="Canonical person email.")
    ] = "",
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Confirm an alias mapping to a canonical person."""
    if not all((name, email, person_name, person_email)):
        raise typer.BadParameter("All identity mapping options are required")
    try:
        data = map_identity(
            path,
            name=name,
            email=email,
            person_name=person_name,
            person_email=person_email,
        )
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="identities.map", data=data))
        return
    person = data["person"]
    emit_human(f"Mapped to {person['name']} <{person['email']}>")


@identities_app.command("merge")
def identities_merge_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    source: Annotated[
        list[str] | None,
        typer.Option("--source", help="Source person selector. Repeatable."),
    ] = None,
    target: Annotated[str, typer.Option("--target", help="Target person selector.")] = "",
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview without changing identities.")
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm the merge operation.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Preview or execute a reversible identity merge."""
    sources = tuple(source or ())
    if not sources or not target:
        raise typer.BadParameter("--source and --target are required")
    if dry_run == yes:
        raise typer.BadParameter("Choose exactly one of --dry-run or --yes")
    try:
        data = (
            preview_identity_merge(path, sources, target)
            if dry_run
            else merge_identities(path, sources, target)
        )
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="identities.merge", data=data))
        return
    action = "preview" if dry_run else f"merge {data['mergeId']}"
    emit_human(
        f"Identity {action}: {len(data['sources'])} source person(s) -> {data['target']['name']}"
    )


@identities_app.command("merges")
def identities_merges_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    status: Annotated[str, typer.Option("--status", help="ACTIVE, REVERTED, or ALL.")] = "ALL",
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """List reversible identity merge events."""
    normalized_status = status.upper()
    if normalized_status not in {"ACTIVE", "REVERTED", "ALL"}:
        raise typer.BadParameter("--status must be ACTIVE, REVERTED, or ALL")
    try:
        data = list_identity_merges(path, normalized_status)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="identities.merges", data=data))
        return
    for event in data["merges"]:
        emit_human(f"{event['mergeId']} [{event['status']}] -> {event['targetPersonId']}")


@identities_app.command("unmerge")
def identities_unmerge_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    merge_id: Annotated[str, typer.Option("--merge-id", help="Merge event ID.")] = "",
    yes: Annotated[bool, typer.Option("--yes", help="Confirm the unmerge operation.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Reverse an active identity merge event."""
    if not merge_id or not yes:
        raise typer.BadParameter("--merge-id and --yes are required")
    try:
        data = unmerge_identities(path, merge_id)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="identities.unmerge", data=data))
        return
    emit_human(f"Identity merge {merge_id} reverted")


@runs_app.command("list")
def runs_list_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """List persisted analysis runs."""
    try:
        data = list_runs(path)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="runs.list", data=data))
        return
    for run in data["runs"]:
        emit_human(f"{run['id']} [{run['runType']}/{run['status']}] {run['startedAt']}")


@runs_app.command("compare")
def runs_compare_command(
    base_run_id: Annotated[str, typer.Argument(help="Baseline work assessment run ID.")],
    target_run_id: Annotated[str, typer.Argument(help="Target work assessment run ID.")],
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Compare two persisted work assessment runs."""
    try:
        data = compare_assessment_runs(path, base_run_id, target_run_id)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="runs.compare", data=data, warnings=data["warnings"]))
        return
    changes = data["changes"]
    emit_human(
        f"Assessment comparison {base_run_id} -> {target_run_id}: "
        f"completed items {changes['completedItems']['absolute']:+d}"
    )


@runs_app.command("show")
def runs_show_command(
    run_id: Annotated[str, typer.Argument(help="Analysis run ID or 'latest'.")],
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Show a persisted completed analysis run."""
    try:
        data = get_run(path, run_id)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="runs.show", data=data))
        return
    emit_human(f"Run: {data['run']['id']} [{data['run']['status']}]")
    report_type = data.get("reportType")
    if report_type in ("PERSON", "PROJECT"):
        emit_human(f"Commits: {data['summary']['commits']}")
    elif report_type == "WORK_ASSESSMENT":
        emit_human(f"Completed items: {data['workloadSummary']['completedItems']}")
    elif report_type == "WORK_ASSESSMENT_SERIES":
        emit_human(f"Assessment periods: {len(data['periods'])}")
    elif report_type == "RESUME":
        emit_human(f"Resume candidates: {len(data['experienceBullets'])}")


@providers_app.command("list")
def providers_list_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """List built-in providers and the repository's selected provider."""
    try:
        data = list_provider_status(path)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="providers.list", data=data))
        return
    for provider in data["providers"]:
        marker = "selected" if provider["selected"] else "available"
        locality = "local" if provider["localExecution"] else "remote"
        emit_human(f"{provider['id']} [{marker}, {locality}]")


@providers_app.command("test")
def providers_test_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Test the selected provider's configuration and health endpoint."""
    try:
        data = test_provider(path)
    except Exception as exc:
        _exit_for_error(exc)
        return
    healthy = bool(data["healthy"])
    if json_output:
        emit_json(CommandEnvelope(command="providers.test", data=data, success=healthy))
    else:
        emit_human(f"Provider {data['provider']}: {'healthy' if healthy else 'unhealthy'}")
    if not healthy:
        raise typer.Exit(code=ExitCode.PROVIDER_ERROR)


@app.command("report")
def report_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    run_id: Annotated[str, typer.Option("--run", help="Analysis run ID or 'latest'.")] = "latest",
    report_format: Annotated[
        str, typer.Option("--format", help="Report format: markdown, json, csv, or html.")
    ] = "markdown",
    output: Annotated[
        Path | None, typer.Option("--output", help="Write report to this file.")
    ] = None,
    include_email: Annotated[
        bool, typer.Option("--include-email", help="Include email in CSV output.")
    ] = False,
) -> None:
    """Rebuild a Markdown, JSON, or CSV report from a persisted analysis run."""
    try:
        if output is not None:
            exported = export_report(
                path,
                run_id,
                report_format,
                output,
                include_email=include_email,
                overwrite=True,
            )
            emit_human(f"Report written: {exported}")
            return
        rendered = generate_report(path, run_id, report_format, include_email=include_email)
    except Exception as exc:
        _exit_for_error(exc)
        return
    typer.echo(rendered, nl=False)


@app.command("doctor")
def doctor_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Diagnose Git, workspace, database, and lock health."""
    try:
        data = run_doctor(path)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="doctor", data=data, success=bool(data["healthy"])))
        if not data["healthy"]:
            raise typer.Exit(code=ExitCode.WORKSPACE_ERROR)
        return
    for check in data["checks"]:
        marker = "OK" if check["healthy"] else "FAIL"
        emit_human(f"[{marker}] {check['name']}: {check['detail']}")
    if not data["healthy"]:
        raise typer.Exit(code=ExitCode.WORKSPACE_ERROR)


@structural_app.command("status")
def structural_status_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Show historical structural cache status."""
    try:
        data = get_structural_status(path)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="structural status", data=data))
        return
    emit_human(
        f"Structural baselines: {data['baselineCount']} "
        f"(processed commits: {data['processedCommits']})"
    )


@structural_app.command("rebuild")
def structural_rebuild_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    cutoff: Annotated[
        str | None,
        typer.Option("--cutoff", help="Exclusive ISO date/time baseline boundary."),
    ] = None,
    branch: Annotated[str | None, typer.Option("--branch", help="Target branch ref.")] = None,
    scope: Annotated[str | None, typer.Option("--scope", help="Repository path prefix.")] = None,
    time_strategy: Annotated[
        str | None,
        typer.Option(
            "--time-strategy",
            help="Override config: lifetime, rolling-window, or dual-window.",
        ),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Rebuild and persist an immutable structural baseline."""
    try:
        parsed_cutoff = (
            parse_boundary(cutoff, end_of_day=False) if cutoff else default_structural_cutoff()
        )
        if parsed_cutoff is None:
            raise ValueError("cutoff is required")
        strategy = (
            StructuralTimeStrategy(time_strategy.replace("-", "_").upper())
            if time_strategy is not None
            else None
        )
        data = rebuild_structural_baseline(
            path,
            cutoff=parsed_cutoff,
            branch=branch,
            scope=scope,
            time_strategy=strategy,
        )
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="structural rebuild", data=data))
        return
    emit_human(
        f"Structural baseline {data['baselineId']}: "
        f"{data['summary']['eligibleCommits']} commits, "
        f"{data['summary']['rawEdges']} raw edges"
    )


@structural_app.command("show")
def structural_show_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    baseline_id: Annotated[
        str,
        typer.Option("--baseline", help="Structural baseline ID."),
    ] = "",
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Show one persisted structural baseline."""
    try:
        if not baseline_id:
            raise ValueError("--baseline is required")
        data = show_structural_baseline(path, baseline_id)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="structural show", data=data))
        return
    emit_human(json.dumps(data, ensure_ascii=False, indent=2))


@structural_app.command("prune")
def structural_prune_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    keep: Annotated[int, typer.Option("--keep", min=0, help="Newest baselines to keep.")] = 8,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm cache deletion.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Delete old rebuildable structural baseline caches."""
    if not yes:
        emit_human("Error: structural prune requires --yes")
        raise typer.Exit(code=ExitCode.INVALID_USAGE)
    try:
        data = prune_structural_baselines(path, keep=keep)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="structural prune", data=data))
        return
    emit_human(
        f"Deleted structural baselines: {data['deletedBaselines']} "
        f"(remaining: {data['remainingBaselines']})"
    )


def _slug_filename(label: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", label.strip()).strip("-")
    return cleaned or "report"


@app.command("recap")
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


@app.command("serve")
def serve_command(
    mcp: Annotated[
        bool,
        typer.Option("--mcp", help="Run the read-only stdio MCP JSON-RPC 2.0 server."),
    ] = False,
    workspace: Annotated[
        list[Path] | None,
        typer.Option(
            "--workspace",
            help="Repeatable allowed workspace root directory for read-only MCP access.",
        ),
    ] = None,
) -> None:
    """Start the local read-only MCP stdio server for AI coding agents."""
    try:
        if not mcp:
            raise ConfigurationError("Pass --mcp to start the read-only MCP stdio server")
        roots = tuple(workspace) if workspace else (Path.cwd(),)
        resolved_roots: list[Path] = []
        for root in roots:
            resolved = root.expanduser().resolve()
            if not resolved.is_dir():
                raise ConfigurationError(f"Workspace root does not exist: {root}")
            resolved_roots.append(resolved)
    except Exception as exc:
        _exit_for_error(exc)
        return
    exit_code = run_stdio_server(tuple(resolved_roots))
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@app.command("install-agent")
def install_agent_command(
    target: Annotated[
        str | None,
        typer.Option(
            "--target",
            help=f"Target AI agent client: {'|'.join(SUPPORTED_AGENT_TARGETS)}.",
        ),
    ] = None,
    workspace: Annotated[
        list[Path] | None,
        typer.Option(
            "--workspace",
            help="Repeatable workspace directory to authorize for GCA MCP access.",
        ),
    ] = None,
    command: Annotated[
        str,
        typer.Option("--command", help="Executable name or path used to launch GCA."),
    ] = "gca",
    config_path: Annotated[
        Path | None,
        typer.Option("--config-path", help="Optional custom MCP config file path."),
    ] = None,
    apply: Annotated[
        bool,
        typer.Option(
            "--apply",
            help="Write and merge into the target config file (with automatic backup).",
        ),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Preview (dry-run by default) or apply GCA MCP config for AI coding agents."""
    try:
        if not target:
            raise ConfigurationError("--target is required")
        roots = tuple(workspace) if workspace else (Path.cwd(),)
        result = install_agent_mcp_config(
            target=target,
            workspaces=roots,
            command=command,
            config_path=config_path,
            apply=apply,
        )
    except Exception as exc:
        _exit_for_error(exc)
        return

    if json_output:
        emit_json(CommandEnvelope(command="install-agent", data=result.to_dict()))
        return
    if result.applied:
        backup_note = f" (backup: {result.backup_path})" if result.backup_path else ""
        emit_human(
            f"Applied GCA MCP config for '{result.target}' to {result.config_path}{backup_note}."
        )
        return
    emit_human(
        f"# Dry-run preview for '{result.target}' ({result.config_path})\n"
        f"# Re-run with --apply to write this configuration.\n\n"
        f"{result.snippet}"
    )


@outcome_app.command("list")
def outcome_list_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    file: Annotated[
        Path | None,
        typer.Option("--file", help="Optional custom outcomes YAML file path."),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """List verified outcomes stored in the local repository or portfolio ledger."""
    try:
        data = list_outcomes(path, outcomes_file=file)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="outcome list", data=data))
        return
    if not data["outcomes"]:
        emit_human(f"No verified outcomes recorded ({data['file']}).")
        return
    for item in data["outcomes"]:
        evs = f" [{', '.join(item['evidenceIds'])}]" if item["evidenceIds"] else ""
        emit_human(
            f"{item['id']} ({item['verifiedAt']}, {item['verifiedBy']}): {item['text']}{evs}"
        )


@outcome_app.command("add")
def outcome_add_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    text: Annotated[str, typer.Option("--text", help="Verified outcome description.")] = "",
    source: Annotated[str, typer.Option("--source", help="Supporting document/link/report.")] = "",
    verified_by: Annotated[
        str,
        typer.Option("--verified-by", help="Reviewer/system who verified the metric."),
    ] = "",
    verified_at: Annotated[
        str | None,
        typer.Option("--verified-at", help="ISO date YYYY-MM-DD (defaults to today)."),
    ] = None,
    kind: Annotated[
        str,
        typer.Option("--kind", help="Outcome kind (default: OUTCOME)."),
    ] = "OUTCOME",
    outcome_id: Annotated[
        str | None,
        typer.Option("--id", help="Optional explicit ID (defaults to next OUT-xxx)."),
    ] = None,
    evidence: Annotated[
        list[str] | None,
        typer.Option("--evidence", help="Repeatable EV-xxx or <repoKey>:EV-xxx ID to link."),
    ] = None,
    tag: Annotated[
        list[str] | None,
        typer.Option("--tag", help="Repeatable category tag (e.g. performance, reliability)."),
    ] = None,
    verify_evidence: Annotated[
        bool,
        typer.Option(
            "--verify-evidence/--no-verify-evidence",
            help="Verify linked evidence IDs exist in persisted GCA runs.",
        ),
    ] = True,
    file: Annotated[
        Path | None,
        typer.Option("--file", help="Optional custom outcomes YAML file path."),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Record a verified business or engineering outcome linked to GCA evidence."""
    try:
        parsed_date = date.fromisoformat(verified_at) if verified_at else None
        data = add_outcome(
            path,
            text=text,
            source=source,
            verified_by=verified_by,
            verified_at=parsed_date,
            kind=kind,
            outcome_id=outcome_id,
            evidence_ids=tuple(evidence or ()),
            tags=tuple(tag or ()),
            verify_evidence=verify_evidence,
            outcomes_file=file,
        )
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="outcome add", data=data))
        return
    added = data["outcome"]
    emit_human(
        f"Saved outcome {added['id']} to {data['file']} (total: {data['totalOutcomes']})."
    )


@outcome_app.command("remove")
def outcome_remove_command(
    outcome_id: Annotated[str, typer.Argument(help="Outcome ID to remove (e.g. OUT-001).")],
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    file: Annotated[
        Path | None,
        typer.Option("--file", help="Optional custom outcomes YAML file path."),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Remove a verified outcome by ID from the local ledger."""
    try:
        data = remove_outcome(path, outcome_id=outcome_id, outcomes_file=file)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="outcome remove", data=data))
        return
    emit_human(
        f"Removed outcome {data['removedId']} from {data['file']} "
        f"(remaining: {data['remainingOutcomes']})."
    )


@app.command("brag")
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


@app.command("wrapped")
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


@app.command("spotlight")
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


@app.command("audit")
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

        data = audit_claims(
            path,
            markdown_text=draft_text,
            person_selector=person,
            outcomes_file=outcomes_file,
            auto_sync=auto_sync,
        )
        report = data["report"]
        resolved_language = resolve_output_language(language)
        if fmt == "json":
            rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        elif fmt == "markdown":
            rendered = render_audit_markdown(report, language=resolved_language)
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


@app.command("uninit")
def uninit_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    yes: Annotated[
        bool, typer.Option("--yes", help="Delete without interactive confirmation.")
    ] = False,
) -> None:
    """Remove the repository-local GCA workspace."""
    if not yes and not typer.confirm("Remove the .gca workspace?"):
        raise typer.Abort()
    try:
        removed = uninit_project(path)
    except Exception as exc:
        _exit_for_error(exc)
        return
    emit_human("Removed GCA workspace." if removed else "GCA workspace was not initialized.")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
