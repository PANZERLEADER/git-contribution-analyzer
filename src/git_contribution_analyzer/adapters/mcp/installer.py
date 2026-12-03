from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from git_contribution_analyzer.domain.errors import ConfigurationError

SUPPORTED_AGENT_TARGETS = (
    "antigravity",
    "codex",
    "claude",
    "cursor",
    "vscode",
    "windsurf",
    "cline",
    "zed",
    "gemini-cli",
)


@dataclass(frozen=True, slots=True)
class AgentInstallResult:
    target: str
    config_path: Path
    config_format: str
    applied: bool
    backup_path: Path | None
    snippet: str
    workspaces: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "configPath": str(self.config_path),
            "configFormat": self.config_format,
            "applied": self.applied,
            "backupPath": str(self.backup_path) if self.backup_path is not None else None,
            "snippet": self.snippet,
            "workspaces": list(self.workspaces),
        }


def default_config_path(target: str, *, home_dir: Path | None = None) -> Path:
    home = (home_dir or Path.home()).expanduser().resolve()
    key = target.strip().lower()
    if key == "antigravity":
        return home / ".gemini" / "antigravity" / "mcp_config.json"
    if key == "claude":
        return home / ".claude.json"
    if key == "cursor":
        return home / ".cursor" / "mcp.json"
    if key == "codex":
        return home / ".codex" / "config.toml"
    if key == "vscode":
        return home / ".vscode" / "mcp.json"
    if key == "windsurf":
        return home / ".codeium" / "windsurf" / "mcp_config.json"
    if key == "cline":
        return home / ".cline" / "mcp_settings.json"
    if key == "zed":
        return home / ".config" / "zed" / "settings.json"
    if key == "gemini-cli":
        return home / ".gemini" / "settings.json"
    supported = ", ".join(SUPPORTED_AGENT_TARGETS)
    raise ConfigurationError(f"Unsupported agent target {target!r}; expected one of: {supported}")


def _is_uvx_command(command: str) -> bool:
    name = Path(command.strip()).name.lower()
    return name in {"uvx", "uvx.exe"}


def _build_args(command: str, workspaces: tuple[Path, ...]) -> list[str]:
    args: list[str] = (
        ["--from", "git-contribution-analyzer", "gca", "serve", "--mcp"]
        if _is_uvx_command(command)
        else ["serve", "--mcp"]
    )
    for ws in workspaces:
        args.extend(["--workspace", str(ws)])
    return args


def _json_section_and_entry(
    target: str, command: str, args: list[str]
) -> tuple[str, dict[str, Any]]:
    """根据不同 Agent 客户端规范返回 JSON 顶层节名及 gca 服务配置对象."""
    if target == "vscode":
        return "servers", {"type": "stdio", "command": command, "args": args}
    if target == "zed":
        return "context_servers", {"command": {"path": command, "args": args}}
    return "mcpServers", {"command": command, "args": args}


def _render_json_snippet(target: str, command: str, args: list[str]) -> str:
    section_key, entry = _json_section_and_entry(target, command, args)
    snippet_obj = {section_key: {"gca": entry}}
    return json.dumps(snippet_obj, ensure_ascii=False, indent=2) + "\n"


def _render_toml_snippet(command: str, args: list[str]) -> str:
    escaped_cmd = json.dumps(command, ensure_ascii=False)
    escaped_args = ", ".join(json.dumps(item, ensure_ascii=False) for item in args)
    return f"[mcp_servers.gca]\ncommand = {escaped_cmd}\nargs = [{escaped_args}]\n"


def _merge_json_config(existing_text: str, target: str, command: str, args: list[str]) -> str:
    if existing_text.strip():
        try:
            data = json.loads(existing_text)
        except json.JSONDecodeError as exc:
            raise ConfigurationError(
                f"Existing MCP config is not valid JSON: {exc.msg}"
            ) from exc
        if not isinstance(data, dict):
            raise ConfigurationError("Existing MCP JSON config root must be an object")
    else:
        data = {}

    section_key, entry = _json_section_and_entry(target, command, args)
    servers = data.get(section_key)
    if servers is None:
        servers = {}
        data[section_key] = servers
    elif not isinstance(servers, dict):
        raise ConfigurationError(f"Existing '{section_key}' entry must be a JSON object")

    servers["gca"] = entry
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _merge_toml_config(existing_text: str, snippet: str) -> str:
    section_re = re.compile(
        r"(?ms)^\[mcp_servers\.gca\]\s*\n.*?(?=^\[|\Z)",
    )
    if section_re.search(existing_text):
        updated = section_re.sub(snippet, existing_text, count=1)
        return updated if updated.endswith("\n") else updated + "\n"
    base = existing_text.rstrip()
    if not base:
        return snippet
    return f"{base}\n\n{snippet}"


def install_agent_mcp_config(
    *,
    target: str,
    workspaces: tuple[Path, ...],
    command: str = "gca",
    config_path: Path | None = None,
    apply: bool = False,
    home_dir: Path | None = None,
) -> AgentInstallResult:
    """生成或安全合并主流 AI Coding Agent 客户端的 GCA 只读 MCP 配置."""
    key = target.strip().lower()
    if key not in SUPPORTED_AGENT_TARGETS:
        supported = ", ".join(SUPPORTED_AGENT_TARGETS)
        raise ConfigurationError(
            f"Unsupported agent target {target!r}; expected one of: {supported}"
        )
    if not workspaces:
        raise ConfigurationError("At least one --workspace directory is required")

    resolved_workspaces = tuple(ws.expanduser().resolve() for ws in workspaces)
    resolved_target = (
        config_path.expanduser().resolve()
        if config_path is not None
        else default_config_path(key, home_dir=home_dir)
    )
    args = _build_args(command, resolved_workspaces)
    is_toml = key == "codex"
    snippet = (
        _render_toml_snippet(command, args)
        if is_toml
        else _render_json_snippet(key, command, args)
    )

    backup_path: Path | None = None
    if apply:
        resolved_target.parent.mkdir(parents=True, exist_ok=True)
        existing_text = ""
        if resolved_target.is_file():
            stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
            backup_path = resolved_target.with_name(
                f"{resolved_target.name}.gca-backup-{stamp}"
            )
            shutil.copy2(resolved_target, backup_path)
            existing_text = resolved_target.read_text(encoding="utf-8")

        merged = (
            _merge_toml_config(existing_text, snippet)
            if is_toml
            else _merge_json_config(existing_text, key, command, args)
        )
        resolved_target.write_text(merged, encoding="utf-8", newline="\n")

    return AgentInstallResult(
        target=key,
        config_path=resolved_target,
        config_format="toml" if is_toml else "json",
        applied=apply,
        backup_path=backup_path,
        snippet=snippet,
        workspaces=tuple(str(ws) for ws in resolved_workspaces),
    )
