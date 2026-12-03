from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Annotated

import typer

from git_contribution_analyzer.adapters.mcp.http_server import (
    run_http_server,
    validate_loopback_host,
)
from git_contribution_analyzer.adapters.mcp.installer import (
    SUPPORTED_AGENT_TARGETS,
    install_agent_mcp_config,
)
from git_contribution_analyzer.adapters.mcp.server import run_stdio_server
from git_contribution_analyzer.application.dto.results import CommandEnvelope
from git_contribution_analyzer.application.use_cases.manage_outcomes import (
    add_outcome,
    import_forge_snapshot_file,
    import_outcomes_file,
    init_outcomes_template,
    list_outcomes,
    remove_outcome,
)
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



def serve_command(
    mcp: Annotated[
        bool,
        typer.Option("--mcp", help="Run the read-only MCP JSON-RPC 2.0 server."),
    ] = False,
    workspace: Annotated[
        list[Path] | None,
        typer.Option(
            "--workspace",
            help="Repeatable allowed workspace root directory for read-only MCP access.",
        ),
    ] = None,
    transport: Annotated[
        str,
        typer.Option("--transport", help="MCP transport mode: stdio|http (default: stdio)."),
    ] = "stdio",
    host: Annotated[
        str,
        typer.Option("--host", help="Loopback bind host for HTTP transport (127.0.0.1 only)."),
    ] = "127.0.0.1",
    port: Annotated[
        int,
        typer.Option("--port", min=1, max=65535, help="TCP port for loopback HTTP transport."),
    ] = 8765,
) -> None:
    """Start the local read-only MCP server (stdio or loopback HTTP) for AI coding agents."""
    try:
        if not mcp:
            raise ConfigurationError("Pass --mcp to start the read-only MCP server")
        normalized_transport = transport.strip().lower()
        if normalized_transport not in {"stdio", "http"}:
            raise ConfigurationError(
                f"Unsupported MCP transport {transport!r}; expected stdio or http"
            )
        if normalized_transport == "http":
            validate_loopback_host(host)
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
    if normalized_transport == "http":
        emit_human(
            f"GCA read-only MCP HTTP server listening on http://{host}:{port}/mcp "
            f"(workspaces: {len(resolved_roots)})"
        )
        exit_code = run_http_server(tuple(resolved_roots), host=host, port=port)
    else:
        exit_code = run_stdio_server(tuple(resolved_roots))
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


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



def outcome_init_command(
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    outcomes_file: Annotated[
        Path | None,
        typer.Option("--outcomes", help="Optional custom outcomes YAML file path."),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite an existing outcomes.yml template."),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Initialize a documented outcomes.yml template file."""
    try:
        data = init_outcomes_template(path, outcomes_file=outcomes_file, force=force)
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="outcome-init", data=data))
        return
    emit_human(f"Initialized outcomes template: {data['file']}")


def outcome_import_command(
    file: Annotated[Path, typer.Option("--file", help="Markdown or YAML file to import.")],
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    source: Annotated[
        str | None,
        typer.Option("--source", help="Default source label when omitted in entries."),
    ] = None,
    verified_by: Annotated[
        str,
        typer.Option("--verified-by", help="Default verifier name or role."),
    ] = "self",
    verified_at: Annotated[
        str | None,
        typer.Option("--verified-at", help="Default ISO date YYYY-MM-DD."),
    ] = None,
    verify_evidence: Annotated[
        bool,
        typer.Option(
            "--verify-evidence/--no-verify-evidence",
            help="Validate referenced EV-xxx IDs against indexed runs.",
        ),
    ] = True,
    outcomes_file: Annotated[
        Path | None,
        typer.Option("--outcomes", help="Optional custom outcomes YAML file path."),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Batch-import verified outcomes from a Markdown bullet list or YAML file."""
    try:
        parsed_date = date.fromisoformat(verified_at) if verified_at else None
        data = import_outcomes_file(
            path,
            input_file=file,
            source=source,
            verified_by=verified_by,
            verified_at=parsed_date,
            verify_evidence=verify_evidence,
            outcomes_file=outcomes_file,
        )
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="outcome-import", data=data))
        return
    emit_human(
        f"Imported {data['importedCount']} outcome(s) "
        f"(skipped {data['skippedDuplicates']} duplicate(s), total: {data['totalOutcomes']})."
    )


def outcome_import_forge_command(
    file: Annotated[
        Path,
        typer.Option("--file", help="Local exported GitHub/GitLab PR Review or Release JSON file."),
    ],
    path: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = Path("."),
    verified_by: Annotated[
        str,
        typer.Option("--verified-by", help="Verifier label for imported snapshot records."),
    ] = "forge-snapshot",
    verified_at: Annotated[
        str | None,
        typer.Option("--verified-at", help="Fallback ISO date YYYY-MM-DD."),
    ] = None,
    outcomes_file: Annotated[
        Path | None,
        typer.Option("--outcomes", help="Optional custom outcomes YAML file path."),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Output versioned JSON.")] = False,
) -> None:
    """Offline-import local GitHub/GitLab PR Review or Release JSON snapshots into outcomes.yml."""
    try:
        parsed_date = date.fromisoformat(verified_at) if verified_at else None
        data = import_forge_snapshot_file(
            path,
            snapshot_file=file,
            verified_by=verified_by,
            verified_at=parsed_date,
            outcomes_file=outcomes_file,
        )
    except Exception as exc:
        _exit_for_error(exc)
        return
    if json_output:
        emit_json(CommandEnvelope(command="outcome-import-forge", data=data))
        return
    emit_human(
        f"Imported {data['importedCount']} forge snapshot record(s) "
        f"(skipped {data['skippedDuplicates']} duplicate(s), total: {data['totalOutcomes']})."
    )




def register_mcp_and_outcome_commands(
    app: typer.Typer,
    outcome_app: typer.Typer,
    *,
    _exit_for_error: Callable[[Exception], None],
) -> None:
    global _active_exit_for_error
    _active_exit_for_error = _exit_for_error
    app.command('serve')(serve_command)
    app.command('install-agent')(install_agent_command)
    outcome_app.command('list')(outcome_list_command)
    outcome_app.command('add')(outcome_add_command)
    outcome_app.command('remove')(outcome_remove_command)
    outcome_app.command('init')(outcome_init_command)
    outcome_app.command('import')(outcome_import_command)
    outcome_app.command('import-forge')(outcome_import_forge_command)
