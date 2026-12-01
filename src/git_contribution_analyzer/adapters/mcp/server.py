from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TextIO

from git_contribution_analyzer.adapters.mcp.protocol import McpProtocolHandler
from git_contribution_analyzer.adapters.mcp.tools import WorkspaceSandbox, build_readonly_tools


def run_stdio_server(
    allowed_roots: tuple[Path, ...],
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> int:
    """运行纯标准库 newline-delimited JSON-RPC 2.0 stdio MCP Server."""
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout

    sandbox = WorkspaceSandbox(allowed_roots)
    handler = McpProtocolHandler(build_readonly_tools(sandbox))

    try:
        for raw_line in in_stream:
            response = handler.handle_line(raw_line)
            if response is not None:
                out_stream.write(json.dumps(response, ensure_ascii=False) + "\n")
                out_stream.flush()
    except KeyboardInterrupt:
        return 0
    return 0
