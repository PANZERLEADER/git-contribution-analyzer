from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import TextIO

from git_contribution_analyzer.adapters.mcp.prompts_resources import (
    build_readonly_prompts,
    build_readonly_resources,
)
from git_contribution_analyzer.adapters.mcp.protocol import McpProtocolHandler
from git_contribution_analyzer.adapters.mcp.tools import WorkspaceSandbox, build_readonly_tools


def _configure_utf8_stdio(in_stream: TextIO, out_stream: TextIO) -> None:
    """MCP stdio 协议要求 UTF-8 与 LF 分隔, 避免非 UTF-8 宿主机代码页 (如 cp1252) 崩溃."""
    if isinstance(in_stream, io.TextIOWrapper):
        in_stream.reconfigure(encoding="utf-8")
    if isinstance(out_stream, io.TextIOWrapper):
        out_stream.reconfigure(encoding="utf-8", newline="\n")


def run_stdio_server(
    allowed_roots: tuple[Path, ...],
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> int:
    """运行纯标准库 newline-delimited JSON-RPC 2.0 stdio MCP Server."""
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    if stdin is None or stdout is None:
        _configure_utf8_stdio(in_stream, out_stream)

    sandbox = WorkspaceSandbox(allowed_roots)
    handler = McpProtocolHandler(
        build_readonly_tools(sandbox),
        prompts=build_readonly_prompts(),
        resources=build_readonly_resources(sandbox),
    )

    try:
        for raw_line in in_stream:
            response = handler.handle_line(raw_line)
            if response is not None:
                out_stream.write(json.dumps(response, ensure_ascii=False) + "\n")
                out_stream.flush()
    except KeyboardInterrupt:
        return 0
    return 0
