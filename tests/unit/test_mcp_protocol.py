from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from git_contribution_analyzer.adapters.mcp.installer import (
    SUPPORTED_AGENT_TARGETS,
    default_config_path,
    install_agent_mcp_config,
)
from git_contribution_analyzer.adapters.mcp.protocol import (
    JSONRPC_INVALID_PARAMS,
    JSONRPC_INVALID_REQUEST,
    JSONRPC_METHOD_NOT_FOUND,
    JSONRPC_PARSE_ERROR,
    McpProtocolHandler,
)
from git_contribution_analyzer.adapters.mcp.server import run_stdio_server
from git_contribution_analyzer.adapters.mcp.tools import (
    WorkspaceAccessError,
    WorkspaceSandbox,
    build_readonly_tools,
)
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.use_cases.sync_portfolio import sync_portfolio
from git_contribution_analyzer.cli.app import app
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)
from tests.helpers.portfolio_fixture import build_golden_portfolio

runner = CliRunner()


def test_mcp_protocol_handshake_and_error_codes(tmp_path: Path) -> None:
    sandbox = WorkspaceSandbox((tmp_path,))
    handler = McpProtocolHandler(build_readonly_tools(sandbox))

    # Empty lines return None
    assert handler.handle_line("   \n") is None

    # Invalid JSON -> Parse error
    bad_json = handler.handle_line("{bad")
    assert bad_json is not None
    assert bad_json["error"]["code"] == JSONRPC_PARSE_ERROR

    # Non-object root -> Invalid request
    bad_root = handler.handle_line("[1, 2, 3]")
    assert bad_root is not None
    assert bad_root["error"]["code"] == JSONRPC_INVALID_REQUEST

    # Wrong jsonrpc version
    bad_ver = handler.handle_message({"jsonrpc": "1.0", "id": 1, "method": "ping"})
    assert bad_ver is not None
    assert bad_ver["error"]["code"] == JSONRPC_INVALID_REQUEST

    # Missing method
    bad_method = handler.handle_message({"jsonrpc": "2.0", "id": 1})
    assert bad_method is not None
    assert bad_method["error"]["code"] == JSONRPC_INVALID_REQUEST

    # Non-dict params
    bad_params = handler.handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": [1, 2]}
    )
    assert bad_params is not None
    assert bad_params["error"]["code"] == JSONRPC_INVALID_PARAMS

    # Protocol negotiation
    init_2024 = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05"},
        }
    )
    assert init_2024 is not None
    assert init_2024["result"]["protocolVersion"] == "2024-11-05"

    init_fallback = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "initialize",
            "params": {"protocolVersion": "1999-01-01"},
        }
    )
    assert init_fallback is not None
    assert init_fallback["result"]["protocolVersion"] == "2025-03-26"

    # Notifications emit no response
    assert (
        handler.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"})
        is None
    )

    # Ping
    pong = handler.handle_message({"jsonrpc": "2.0", "id": 3, "method": "ping"})
    assert pong == {"jsonrpc": "2.0", "id": 3, "result": {}}

    # tools/list exposes all 12 read-only tools with MCP 2025-03-26 read-only annotations
    listed = handler.handle_message({"jsonrpc": "2.0", "id": 4, "method": "tools/list"})
    assert listed is not None
    tools_payload = listed["result"]["tools"]
    tool_names = [tool["name"] for tool in tools_payload]
    assert tool_names == [
        "gca_workspace_overview",
        "gca_portfolio_status",
        "gca_portfolio_summary",
        "gca_get_evidence",
        "gca_generate_recap",
        "gca_generate_portfolio_resume",
        "gca_verify_citations",
        "gca_audit_claims",
        "gca_list_outcomes",
        "gca_generate_brag",
        "gca_generate_wrapped",
        "gca_generate_spotlight",
        "gca_get_insights",
    ]
    for tool in tools_payload:
        assert tool["annotations"] == {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        }

    # Unknown method / unknown tool / invalid arguments
    unk_method = handler.handle_message({"jsonrpc": "2.0", "id": 5, "method": "gca/unknown_method"})
    assert unk_method is not None
    assert unk_method["error"]["code"] == JSONRPC_METHOD_NOT_FOUND

    unk_tool = handler.handle_message(
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "gca_delete_all"}}
    )
    assert unk_tool is not None
    assert unk_tool["error"]["code"] == JSONRPC_METHOD_NOT_FOUND

    bad_args = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {"name": "gca_portfolio_status", "arguments": "not-an-object"},
        }
    )
    assert bad_args is not None
    assert bad_args["error"]["code"] == JSONRPC_INVALID_PARAMS


def test_workspace_sandbox_blocks_traversal_and_outside_paths(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    sub = allowed / "portfolio"
    sub.mkdir()
    outside = tmp_path / "secret-outside"
    outside.mkdir()

    empty_sandbox = WorkspaceSandbox(())
    with pytest.raises(WorkspaceAccessError, match="no configured workspace allowlist"):
        empty_sandbox.resolve_directory(str(allowed))

    sandbox = WorkspaceSandbox((allowed,))
    assert sandbox.allowed_roots == (allowed.resolve(),)
    assert sandbox.resolve_directory("portfolio") == sub.resolve()
    assert sandbox.resolve_directory(str(sub)) == sub.resolve()

    with pytest.raises(WorkspaceAccessError, match="Access denied") as exc_out:
        sandbox.resolve_directory(str(outside))
    assert str(outside) not in str(exc_out.value)

    with pytest.raises(WorkspaceAccessError, match="Access denied") as exc_trav:
        sandbox.resolve_directory("../secret-outside")
    assert "secret-outside" not in str(exc_trav.value)

    with pytest.raises(WorkspaceAccessError, match="does not exist"):
        sandbox.resolve_directory("missing-subdir")

    # Verify protocol tool call surfaces sandbox refusal cleanly as isError=True
    handler = McpProtocolHandler(build_readonly_tools(sandbox))
    resp = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {
                "name": "gca_portfolio_status",
                "arguments": {"portfolioDir": str(outside)},
            },
        }
    )
    assert resp is not None
    assert resp["result"]["isError"] is True
    assert "Access denied" in resp["result"]["content"][0]["text"]
    assert str(outside) not in resp["result"]["content"][0]["text"]


def test_stdio_server_in_memory_roundtrip(tmp_path: Path) -> None:
    requests = "\n".join(
        [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
        ]
    ) + "\n"
    stdin = io.StringIO(requests)
    stdout = io.StringIO()

    code = run_stdio_server((tmp_path,), stdin=stdin, stdout=stdout)
    assert code == 0
    lines = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
    assert len(lines) == 2
    assert lines[0]["id"] == 1
    assert lines[1] == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_install_agent_dry_run_and_apply_for_json_and_toml(tmp_path: Path) -> None:
    ws = tmp_path / "work"
    ws.mkdir()

    # Check default paths for all 4 clients
    for target in SUPPORTED_AGENT_TARGETS:
        path = default_config_path(target, home_dir=tmp_path)
        assert path.is_relative_to(tmp_path.resolve())

    with pytest.raises(ConfigurationError, match="Unsupported agent target"):
        default_config_path("unknown-agent", home_dir=tmp_path)
    with pytest.raises(ConfigurationError, match="At least one --workspace"):
        install_agent_mcp_config(target="antigravity", workspaces=())

    # 1. JSON target (antigravity): dry-run does not touch disk
    cfg_json = tmp_path / "antigravity" / "mcp_config.json"
    dry = install_agent_mcp_config(
        target="antigravity",
        workspaces=(ws,),
        config_path=cfg_json,
        apply=False,
    )
    assert dry.applied is False
    assert not cfg_json.exists()
    assert '"gca"' in dry.snippet

    # Apply with existing server config preserves sibling entries and creates backup
    cfg_json.parent.mkdir(parents=True, exist_ok=True)
    cfg_json.write_text(
        json.dumps({"mcpServers": {"other": {"command": "echo", "args": []}}}),
        encoding="utf-8",
    )
    applied = install_agent_mcp_config(
        target="antigravity",
        workspaces=(ws,),
        config_path=cfg_json,
        apply=True,
    )
    assert applied.applied is True
    assert applied.backup_path is not None and applied.backup_path.is_file()
    merged_json = json.loads(cfg_json.read_text(encoding="utf-8"))
    assert "other" in merged_json["mcpServers"]
    assert merged_json["mcpServers"]["gca"]["command"] == "gca"
    assert "--workspace" in merged_json["mcpServers"]["gca"]["args"]

    # 2. TOML target (codex): merge existing file and idempotent replace
    cfg_toml = tmp_path / "codex" / "config.toml"
    cfg_toml.parent.mkdir(parents=True, exist_ok=True)
    cfg_toml.write_text(
        'model = "gpt-5"\n\n[mcp_servers.other]\ncommand = "demo"\n',
        encoding="utf-8",
    )
    first_toml = install_agent_mcp_config(
        target="codex",
        workspaces=(ws,),
        config_path=cfg_toml,
        apply=True,
    )
    assert first_toml.config_format == "toml"
    content_1 = cfg_toml.read_text(encoding="utf-8")
    assert "[mcp_servers.other]" in content_1
    assert "[mcp_servers.gca]" in content_1

    # Re-apply replaces existing [mcp_servers.gca] section without duplication
    # and injects `--from git-contribution-analyzer gca` when command is uvx
    uvx_toml = install_agent_mcp_config(
        target="codex",
        workspaces=(ws,),
        command="uvx",
        config_path=cfg_toml,
        apply=True,
    )
    content_2 = cfg_toml.read_text(encoding="utf-8")
    assert content_2.count("[mcp_servers.gca]") == 1
    assert 'command = "uvx"' in content_2
    assert '"--from", "git-contribution-analyzer", "gca", "serve", "--mcp"' in content_2
    assert '"--from", "git-contribution-analyzer", "gca", "serve", "--mcp"' in uvx_toml.snippet

    uvx_json = install_agent_mcp_config(
        target="cursor",
        workspaces=(ws,),
        command="uvx.exe",
        config_path=tmp_path / "cursor-uvx.json",
        apply=False,
    )
    uvx_parsed = json.loads(uvx_json.snippet)
    assert uvx_parsed["mcpServers"]["gca"]["command"] == "uvx.exe"
    assert uvx_parsed["mcpServers"]["gca"]["args"][:5] == [
        "--from",
        "git-contribution-analyzer",
        "gca",
        "serve",
        "--mcp",
    ]

    # 2b. Extended client schemas: VS Code, Zed, Windsurf, Cline, Gemini CLI
    vscode_cfg = tmp_path / "vscode" / "mcp.json"
    install_agent_mcp_config(
        target="vscode",
        workspaces=(ws,),
        config_path=vscode_cfg,
        apply=True,
    )
    vscode_parsed = json.loads(vscode_cfg.read_text(encoding="utf-8"))
    assert vscode_parsed["servers"]["gca"]["type"] == "stdio"
    assert vscode_parsed["servers"]["gca"]["command"] == "gca"

    zed_cfg = tmp_path / "zed" / "settings.json"
    zed_cfg.parent.mkdir(parents=True, exist_ok=True)
    zed_cfg.write_text(json.dumps({"theme": "One Dark"}), encoding="utf-8")
    install_agent_mcp_config(
        target="zed",
        workspaces=(ws,),
        config_path=zed_cfg,
        apply=True,
    )
    zed_parsed = json.loads(zed_cfg.read_text(encoding="utf-8"))
    assert zed_parsed["theme"] == "One Dark"
    assert zed_parsed["context_servers"]["gca"]["command"]["path"] == "gca"

    for extra_target in ("windsurf", "cline", "gemini-cli"):
        extra_cfg = tmp_path / f"{extra_target}.json"
        res = install_agent_mcp_config(
            target=extra_target,
            workspaces=(ws,),
            config_path=extra_cfg,
            apply=True,
        )
        assert res.applied is True
        extra_parsed = json.loads(extra_cfg.read_text(encoding="utf-8"))
        assert extra_parsed["mcpServers"]["gca"]["command"] == "gca"

    # 3. CLI install-agent & serve validation
    res_dry = runner.invoke(
        app,
        [
            "install-agent",
            "--target",
            "cursor",
            "--workspace",
            str(ws),
            "--config-path",
            str(tmp_path / "cursor.json"),
            "--json",
        ],
    )
    assert res_dry.exit_code == ExitCode.SUCCESS, res_dry.output
    env = json.loads(res_dry.output)
    assert env["data"]["applied"] is False

    res_apply = runner.invoke(
        app,
        [
            "install-agent",
            "--target",
            "claude",
            "--workspace",
            str(ws),
            "--config-path",
            str(tmp_path / "claude.json"),
            "--apply",
        ],
    )
    assert res_apply.exit_code == ExitCode.SUCCESS, res_apply.output
    assert (tmp_path / "claude.json").is_file()

    assert runner.invoke(app, ["install-agent"]).exit_code == ExitCode.WORKSPACE_ERROR
    assert runner.invoke(app, ["serve"]).exit_code == ExitCode.WORKSPACE_ERROR
    assert (
        runner.invoke(app, ["serve", "--mcp", "--workspace", str(tmp_path / "nope")]).exit_code
        == ExitCode.WORKSPACE_ERROR
    )


def test_in_process_mcp_tools_full_coverage(tmp_path: Path) -> None:
    fixture = build_golden_portfolio(tmp_path)
    portfolio_dir = fixture.portfolio_dir
    store = FilePortfolioStore(portfolio_dir)
    store.save_manifest(
        PortfolioManifest(
            name="inproc-portfolio",
            repositories=(
                PortfolioRepoSpec("platform-api", "core-platform", "../repos/platform-api", "main"),
            ),
            identities=(
                PortfolioIdentityRule(
                    canonical_name="Alice",
                    canonical_email="alice@example.com",
                    aliases=(PortfolioIdentityAlias(email="alice-personal@example.org"),),
                ),
            ),
        )
    )
    sync_portfolio(portfolio_dir)

    handler = McpProtocolHandler(build_readonly_tools(WorkspaceSandbox((tmp_path,))))

    def call(name: str, arguments: dict[str, object]) -> dict[str, object]:
        resp = handler.handle_message(
            {
                "jsonrpc": "2.0",
                "id": name,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            }
        )
        assert resp is not None
        return resp["result"]  # type: ignore[no-any-return]

    assert call("gca_portfolio_status", {"portfolioDir": str(portfolio_dir)})["isError"] is False
    summary = call(
        "gca_portfolio_summary",
        {"portfolioDir": str(portfolio_dir), "person": "Alice"},
    )
    assert summary["isError"] is False

    ev = call(
        "gca_get_evidence",
        {"targetDir": str(portfolio_dir), "query": "platform-api", "limit": 10},
    )
    assert ev["isError"] is False
    ev_list = ev["structuredContent"]["evidence"]  # type: ignore[index]
    first_ev = ev_list[0]["evidenceId"]

    assert (
        call(
            "gca_get_evidence",
            {
                "targetDir": str(fixture.repos["platform-api"]),
                "evidenceId": first_ev.split(":")[-1],
            },
        )["isError"]
        is False
    )
    assert (
        call(
            "gca_generate_recap",
            {
                "targetDir": str(portfolio_dir),
                "person": "Alice",
                "since": "2026-02-01",
                "until": "2026-02-28",
            },
        )["isError"]
        is False
    )
    assert (
        call(
            "gca_generate_recap",
            {
                "targetDir": str(fixture.repos["platform-api"]),
                "person": "alice@example.com",
                "since": "2026-02-01",
                "until": "2026-02-28",
            },
        )["isError"]
        is False
    )
    resume = call(
        "gca_generate_portfolio_resume",
        {"portfolioDir": str(portfolio_dir), "person": "Alice"},
    )
    assert resume["isError"] is False
    run_id = resume["structuredContent"]["runId"]  # type: ignore[index]
    verify = call(
        "gca_verify_citations",
        {
            "portfolioDir": str(portfolio_dir),
            "markdownText": f"- Delivered [{first_ev}]",
            "runId": run_id,
        },
    )
    assert verify["isError"] is False
    assert verify["structuredContent"]["ok"] is True  # type: ignore[index]

