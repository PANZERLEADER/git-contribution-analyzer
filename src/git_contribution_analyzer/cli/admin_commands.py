from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer

from git_contribution_analyzer.application.dto.results import CommandEnvelope
from git_contribution_analyzer.application.services.time_boundaries import (
    parse_boundary,
)
from git_contribution_analyzer.application.use_cases.compare_assessment_runs import (
    compare_assessment_runs,
)
from git_contribution_analyzer.application.use_cases.get_run import get_run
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
from git_contribution_analyzer.application.use_cases.manage_structural_baselines import (
    default_structural_cutoff,
    get_structural_status,
    prune_structural_baselines,
    rebuild_structural_baseline,
    show_structural_baseline,
)
from git_contribution_analyzer.application.use_cases.map_identity import map_identity
from git_contribution_analyzer.application.use_cases.test_provider import test_provider
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.cli.output import emit_human, emit_json
from git_contribution_analyzer.domain.models.structural_baseline import StructuralTimeStrategy

_active_exit_for_error: Callable[[Exception], None] | None = None


def _exit_for_error(error: Exception) -> None:
    assert _active_exit_for_error is not None
    _active_exit_for_error(error)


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



def register_admin_commands(
    identities_app: typer.Typer,
    runs_app: typer.Typer,
    providers_app: typer.Typer,
    structural_app: typer.Typer,
    *,
    _exit_for_error: Callable[[Exception], None],
) -> None:
    """向主 CLI 注册 identities、runs、providers 与 structural 子命令组."""
    global _active_exit_for_error
    _active_exit_for_error = _exit_for_error
    identities_app.command('list')(identities_list_command)
    identities_app.command('map')(identities_map_command)
    identities_app.command('merge')(identities_merge_command)
    identities_app.command('merges')(identities_merges_command)
    identities_app.command('unmerge')(identities_unmerge_command)
    runs_app.command('list')(runs_list_command)
    runs_app.command('compare')(runs_compare_command)
    runs_app.command('show')(runs_show_command)
    providers_app.command('list')(providers_list_command)
    providers_app.command('test')(providers_test_command)
    structural_app.command('status')(structural_status_command)
    structural_app.command('rebuild')(structural_rebuild_command)
    structural_app.command('show')(structural_show_command)
    structural_app.command('prune')(structural_prune_command)
