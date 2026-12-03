from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from git_contribution_analyzer import __version__

SUPPORTED_PROTOCOL_VERSIONS = ("2025-03-26", "2024-11-05")

JSONRPC_PARSE_ERROR = -32700
JSONRPC_INVALID_REQUEST = -32600
JSONRPC_METHOD_NOT_FOUND = -32601
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_INTERNAL_ERROR = -32603

ToolHandler = Callable[[dict[str, Any]], dict[str, Any]]
PromptHandler = Callable[[dict[str, str]], list[dict[str, Any]]]
ResourceHandler = Callable[[], str]


DEFAULT_READONLY_TOOL_ANNOTATIONS: dict[str, Any] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}


@dataclass(frozen=True, slots=True)
class McpToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: ToolHandler
    annotations: dict[str, Any] | None = None

    def to_mcp_dict(self) -> dict[str, Any]:
        resolved_annotations = (
            dict(self.annotations)
            if self.annotations is not None
            else dict(DEFAULT_READONLY_TOOL_ANNOTATIONS)
        )
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": resolved_annotations,
        }


@dataclass(frozen=True, slots=True)
class McpPromptArgument:
    name: str
    description: str
    required: bool = False

    def to_mcp_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "required": self.required,
        }


@dataclass(frozen=True, slots=True)
class McpPromptDefinition:
    name: str
    description: str
    arguments: tuple[McpPromptArgument, ...]
    handler: PromptHandler

    def to_mcp_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "arguments": [arg.to_mcp_dict() for arg in self.arguments],
        }


@dataclass(frozen=True, slots=True)
class McpResourceDefinition:
    uri: str
    name: str
    description: str
    mime_type: str
    handler: ResourceHandler

    def to_mcp_dict(self) -> dict[str, Any]:
        return {
            "uri": self.uri,
            "name": self.name,
            "description": self.description,
            "mimeType": self.mime_type,
        }


def _jsonrpc_result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _jsonrpc_error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


class McpProtocolHandler:
    """纯标准库 MCP JSON-RPC 2.0 协议分发器(支持只读 tools、prompts、resources 与版本协商)."""

    def __init__(
        self,
        tools: tuple[McpToolDefinition, ...],
        *,
        prompts: tuple[McpPromptDefinition, ...] = (),
        resources: tuple[McpResourceDefinition, ...] = (),
        server_name: str = "git-contribution-analyzer",
        server_version: str = __version__,
    ) -> None:
        self._server_name = server_name
        self._server_version = server_version
        self._tools: dict[str, McpToolDefinition] = {tool.name: tool for tool in tools}
        self._ordered_tools = tools
        self._prompts: dict[str, McpPromptDefinition] = {prompt.name: prompt for prompt in prompts}
        self._ordered_prompts = prompts
        self._resources: dict[str, McpResourceDefinition] = {res.uri: res for res in resources}
        self._ordered_resources = resources

    def handle_line(self, raw_line: str) -> dict[str, Any] | None:
        text = raw_line.strip()
        if not text:
            return None
        try:
            message = json.loads(text)
        except json.JSONDecodeError:
            return _jsonrpc_error(None, JSONRPC_PARSE_ERROR, "Parse error: invalid JSON")
        if not isinstance(message, dict):
            return _jsonrpc_error(None, JSONRPC_INVALID_REQUEST, "Invalid Request: expected object")
        return self.handle_message(message)

    def handle_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        if message.get("jsonrpc") != "2.0":
            return _jsonrpc_error(
                message.get("id"),
                JSONRPC_INVALID_REQUEST,
                "Invalid Request: jsonrpc must be '2.0'",
            )

        method = message.get("method")
        if not isinstance(method, str) or not method:
            return _jsonrpc_error(
                message.get("id"),
                JSONRPC_INVALID_REQUEST,
                "Invalid Request: method must be a non-empty string",
            )

        has_id = "id" in message
        request_id = message.get("id")
        params = message.get("params")
        if params is None:
            params_dict: dict[str, Any] = {}
        elif isinstance(params, dict):
            params_dict = params
        else:
            if not has_id:
                return None
            return _jsonrpc_error(
                request_id,
                JSONRPC_INVALID_PARAMS,
                "Invalid params: expected JSON object",
            )

        # Notifications do not receive JSON-RPC responses
        if not has_id or method.startswith("notifications/"):
            return None

        if method == "initialize":
            return self._handle_initialize(request_id, params_dict)
        if method == "ping":
            return _jsonrpc_result(request_id, {})
        if method == "tools/list":
            return _jsonrpc_result(
                request_id,
                {"tools": [tool.to_mcp_dict() for tool in self._ordered_tools]},
            )
        if method == "tools/call":
            return self._handle_tool_call(request_id, params_dict)
        if method == "prompts/list":
            return _jsonrpc_result(
                request_id,
                {"prompts": [prompt.to_mcp_dict() for prompt in self._ordered_prompts]},
            )
        if method == "prompts/get":
            return self._handle_prompt_get(request_id, params_dict)
        if method == "resources/list":
            return _jsonrpc_result(
                request_id,
                {"resources": [res.to_mcp_dict() for res in self._ordered_resources]},
            )
        if method == "resources/read":
            return self._handle_resource_read(request_id, params_dict)

        return _jsonrpc_error(
            request_id,
            JSONRPC_METHOD_NOT_FOUND,
            f"Method not found: {method}",
        )

    def _handle_initialize(
        self,
        request_id: Any,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        requested = params.get("protocolVersion")
        if isinstance(requested, str) and requested in SUPPORTED_PROTOCOL_VERSIONS:
            negotiated = requested
        else:
            negotiated = SUPPORTED_PROTOCOL_VERSIONS[0]
        capabilities: dict[str, Any] = {"tools": {"listChanged": False}}
        if self._ordered_prompts:
            capabilities["prompts"] = {"listChanged": False}
        if self._ordered_resources:
            capabilities["resources"] = {"subscribe": False, "listChanged": False}
        return _jsonrpc_result(
            request_id,
            {
                "protocolVersion": negotiated,
                "capabilities": capabilities,
                "serverInfo": {
                    "name": self._server_name,
                    "version": self._server_version,
                },
            },
        )

    def _handle_tool_call(
        self,
        request_id: Any,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or not name:
            return _jsonrpc_error(
                request_id,
                JSONRPC_INVALID_PARAMS,
                "Invalid params: tool 'name' must be a non-empty string",
            )
        tool = self._tools.get(name)
        if tool is None:
            return _jsonrpc_error(
                request_id,
                JSONRPC_METHOD_NOT_FOUND,
                f"Unknown tool: {name}",
            )
        arguments = params.get("arguments", {})
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            return _jsonrpc_error(
                request_id,
                JSONRPC_INVALID_PARAMS,
                "Invalid params: tool 'arguments' must be an object",
            )

        try:
            payload = tool.handler(arguments)
        except Exception as exc:
            error_msg = str(exc) or exc.__class__.__name__
            return _jsonrpc_result(
                request_id,
                {
                    "content": [{"type": "text", "text": error_msg}],
                    "isError": True,
                },
            )

        rendered = json.dumps(payload, ensure_ascii=False, indent=2)
        return _jsonrpc_result(
            request_id,
            {
                "content": [{"type": "text", "text": rendered}],
                "structuredContent": payload,
                "isError": False,
            },
        )

    def _handle_prompt_get(
        self,
        request_id: Any,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or not name:
            return _jsonrpc_error(
                request_id,
                JSONRPC_INVALID_PARAMS,
                "Invalid params: prompt 'name' must be a non-empty string",
            )
        prompt = self._prompts.get(name)
        if prompt is None:
            return _jsonrpc_error(
                request_id,
                JSONRPC_METHOD_NOT_FOUND,
                f"Unknown prompt: {name}",
            )
        raw_args = params.get("arguments", {})
        if raw_args is None:
            raw_args = {}
        if not isinstance(raw_args, dict):
            return _jsonrpc_error(
                request_id,
                JSONRPC_INVALID_PARAMS,
                "Invalid params: prompt 'arguments' must be an object",
            )
        str_args: dict[str, str] = {}
        for key, value in raw_args.items():
            if not isinstance(key, str) or not isinstance(value, str):
                return _jsonrpc_error(
                    request_id,
                    JSONRPC_INVALID_PARAMS,
                    "Invalid params: prompt arguments must be string key/value pairs",
                )
            str_args[key] = value.strip()

        for arg_spec in prompt.arguments:
            if arg_spec.required and not str_args.get(arg_spec.name):
                return _jsonrpc_error(
                    request_id,
                    JSONRPC_INVALID_PARAMS,
                    f"Missing required prompt argument: {arg_spec.name}",
                )

        messages = prompt.handler(str_args)
        return _jsonrpc_result(
            request_id,
            {
                "description": prompt.description,
                "messages": messages,
            },
        )

    def _handle_resource_read(
        self,
        request_id: Any,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        uri = params.get("uri")
        if not isinstance(uri, str) or not uri:
            return _jsonrpc_error(
                request_id,
                JSONRPC_INVALID_PARAMS,
                "Invalid params: resource 'uri' must be a non-empty string",
            )
        resource = self._resources.get(uri)
        if resource is None:
            return _jsonrpc_error(
                request_id,
                JSONRPC_METHOD_NOT_FOUND,
                f"Unknown resource URI: {uri}",
            )
        text = resource.handler()
        return _jsonrpc_result(
            request_id,
            {
                "contents": [
                    {
                        "uri": resource.uri,
                        "mimeType": resource.mime_type,
                        "text": text,
                    }
                ]
            },
        )
