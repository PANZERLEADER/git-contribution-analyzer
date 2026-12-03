from __future__ import annotations

from collections.abc import Callable

import typer

from git_contribution_analyzer.cli.mcp_commands import register_mcp_and_outcome_commands
from git_contribution_analyzer.cli.recap_brag_commands import register_recap_brag_commands
from git_contribution_analyzer.cli.showcase_commands import register_showcase_commands


def register_experience_commands(
    app: typer.Typer,
    outcome_app: typer.Typer,
    *,
    _exit_for_error: Callable[[Exception], None],
) -> None:
    """向主 CLI 注册复盘、Brag、Wrapped、Spotlight、Audit、Insights、Outcome 与 MCP 命令."""
    register_recap_brag_commands(app, _exit_for_error=_exit_for_error)
    register_mcp_and_outcome_commands(app, outcome_app, _exit_for_error=_exit_for_error)
    register_showcase_commands(app, _exit_for_error=_exit_for_error)
