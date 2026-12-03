from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from git_contribution_analyzer import __version__
from git_contribution_analyzer.adapters.mcp.prompts_resources import (
    build_readonly_prompts,
    build_readonly_resources,
)
from git_contribution_analyzer.adapters.mcp.protocol import McpProtocolHandler
from git_contribution_analyzer.adapters.mcp.sandbox import WorkspaceSandbox
from git_contribution_analyzer.adapters.mcp.tools import build_readonly_tools
from git_contribution_analyzer.domain.errors import ConfigurationError

ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_MAX_HTTP_BODY_BYTES = 1_048_576  # 1 MiB 请求体上限, 防止本地内存滥用


def validate_loopback_host(host: str) -> str:
    """强制 MCP HTTP 传输仅允许绑定回环地址, 禁止暴露至局域网或公网网卡."""
    normalized = host.strip().lower()
    if normalized not in ALLOWED_LOOPBACK_HOSTS:
        allowed = ", ".join(sorted(ALLOWED_LOOPBACK_HOSTS))
        raise ConfigurationError(
            f"MCP HTTP transport only supports loopback hosts ({allowed}); got {host!r}"
        )
    return normalized


def create_http_mcp_server(
    allowed_roots: tuple[Path, ...],
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> ThreadingHTTPServer:
    """构建纯 Python 标准库本地回环 Streamable HTTP 只读 MCP Server."""
    safe_host = validate_loopback_host(host)
    if port < 0 or port > 65535:
        raise ConfigurationError(f"Invalid TCP port: {port}")

    sandbox = WorkspaceSandbox(allowed_roots)
    protocol = McpProtocolHandler(
        build_readonly_tools(sandbox),
        prompts=build_readonly_prompts(),
        resources=build_readonly_resources(sandbox),
    )

    class _McpHttpRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            del format, args

        def _send_json(self, status: int, payload: dict[str, Any] | None) -> None:
            if payload is None:
                self.send_response(HTTPStatus.ACCEPTED)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:
            if self.path.rstrip("/") == "/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "server": "git-contribution-analyzer",
                        "version": __version__,
                        "transport": "streamable-http",
                        "readOnly": True,
                    },
                )
                return
            self._send_json(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "Use POST /mcp for JSON-RPC 2.0 requests or GET /health."},
            )

        def do_POST(self) -> None:
            if self.path.rstrip("/") not in {"", "/mcp"}:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found; use /mcp."})
                return
            raw_length = self.headers.get("Content-Length", "0")
            try:
                content_length = int(raw_length)
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length header."})
                return
            if content_length <= 0 or content_length > _MAX_HTTP_BODY_BYTES:
                self._send_json(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE
                    if content_length > _MAX_HTTP_BODY_BYTES
                    else HTTPStatus.BAD_REQUEST,
                    {"error": "Request body must be non-empty and <= 1 MiB."},
                )
                return
            raw_body = self.rfile.read(content_length).decode("utf-8", errors="replace")
            response = protocol.handle_line(raw_body)
            self._send_json(HTTPStatus.OK, response)

    return ThreadingHTTPServer((safe_host, port), _McpHttpRequestHandler)


def run_http_server(
    allowed_roots: tuple[Path, ...],
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> int:
    """启动本地回环只读 MCP Streamable HTTP 服务端并阻塞直到中断."""
    server = create_http_mcp_server(allowed_roots, host=host, port=port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0
