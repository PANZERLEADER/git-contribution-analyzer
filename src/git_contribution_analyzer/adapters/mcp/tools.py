from __future__ import annotations

from git_contribution_analyzer.adapters.mcp.protocol import McpToolDefinition
from git_contribution_analyzer.adapters.mcp.sandbox import (
    WorkspaceAccessError,
    WorkspaceSandbox,
)
from git_contribution_analyzer.adapters.mcp.tools_core import build_core_readonly_tools
from git_contribution_analyzer.adapters.mcp.tools_experience import (
    build_experience_readonly_tools,
)

__all__ = [
    "WorkspaceAccessError",
    "WorkspaceSandbox",
    "build_readonly_tools",
]


def build_readonly_tools(sandbox: WorkspaceSandbox) -> tuple[McpToolDefinition, ...]:
    """构建全部 13 个只读、带注解、隐私脱敏且兼容单仓与多仓的 MCP 工具."""
    return build_core_readonly_tools(sandbox) + build_experience_readonly_tools(sandbox)
