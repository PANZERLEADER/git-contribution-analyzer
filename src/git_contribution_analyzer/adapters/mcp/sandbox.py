from __future__ import annotations

from pathlib import Path
from typing import Any

from git_contribution_analyzer.domain.errors import ConfigurationError


class WorkspaceAccessError(ConfigurationError):
    """MCP 工具访问路径超出白名单根目录时抛出的安全错误."""


class WorkspaceSandbox:
    """强制校验所有 MCP 目标路径均位于显式授权的本地工作区白名单内."""

    def __init__(self, allowed_roots: tuple[Path, ...]) -> None:
        self._roots = tuple(root.expanduser().resolve() for root in allowed_roots)

    @property
    def allowed_roots(self) -> tuple[Path, ...]:
        return self._roots

    def resolve_directory(self, raw_path: str | None) -> Path:
        if not self._roots:
            raise WorkspaceAccessError("MCP server has no configured workspace allowlist")
        if raw_path is None:
            resolved = self._roots[0]
            if not resolved.is_dir():
                raise WorkspaceAccessError("Default workspace root does not exist")
            return resolved
        text = raw_path.strip()
        if not text:
            raise WorkspaceAccessError("Directory path must be non-empty")

        candidate = Path(text).expanduser()
        if not candidate.is_absolute():
            candidate = self._roots[0] / candidate
        resolved = candidate.resolve()

        if not any(resolved.is_relative_to(root) for root in self._roots):
            raise WorkspaceAccessError(
                "Access denied: target directory is outside the allowed MCP workspace roots"
            )
        if not resolved.is_dir():
            raise WorkspaceAccessError("Target directory does not exist inside allowed workspace")
        return resolved


def require_str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing required string parameter: {key}")
    return value.strip()


def optional_str(args: dict[str, Any], key: str) -> str | None:
    value = args.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"Parameter {key} must be a string")
    stripped = value.strip()
    return stripped or None


def optional_int(
    args: dict[str, Any],
    key: str,
    *,
    minimum: int,
    maximum: int,
) -> int | None:
    value = args.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Parameter {key} must be an integer")
    if value < minimum or value > maximum:
        raise ValueError(f"Parameter {key} must be between {minimum} and {maximum}")
    return value
