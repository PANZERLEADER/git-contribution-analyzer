from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from git_contribution_analyzer.adapters.mcp.prompts_resources import (
    build_readonly_prompts,
    build_readonly_resources,
)
from git_contribution_analyzer.adapters.mcp.protocol import (
    JSONRPC_INVALID_PARAMS,
    JSONRPC_METHOD_NOT_FOUND,
    McpProtocolHandler,
)
from git_contribution_analyzer.adapters.mcp.tools import (
    WorkspaceSandbox,
    build_readonly_tools,
)
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.application.use_cases.map_identity import map_identity
from tests.helpers.git_repo_builder import GitRepoBuilder


def test_mcp_v2_single_repo_tools_prompts_and_resources(tmp_path: Path) -> None:
    repo_path = tmp_path / "single-service"
    repo = GitRepoBuilder.create(repo_path)
    subprocess.run(["git", "-C", str(repo_path), "config", "user.name", "Alice"], check=True)
    subprocess.run(
        ["git", "-C", str(repo_path), "config", "user.email", "alice@example.com"],
        check=True,
    )

    now = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
    repo.commit_text(
        "src/payments.py",
        "def charge(amount: int) -> bool:\n    return amount > 0\n",
        "feat(payments): add deterministic charge validation",
        name="Alice",
        email="alice@example.com",
        authored_at=now - timedelta(hours=3),
    )

    init_project(repo_path)
    index_repository(repo_path, full_rebuild=False)
    map_identity(
        repo_path,
        name="Alice",
        email="alice@example.com",
        person_name="Alice",
        person_email="alice@example.com",
    )
    analysis = analyze_contributions(
        repo_path,
        person_selector="alice@example.com",
        llm_provider=None,
    )
    ev_id = str(analysis["evidence"][0]["id"])

    sandbox = WorkspaceSandbox((repo_path,))
    handler = McpProtocolHandler(
        build_readonly_tools(sandbox),
        prompts=build_readonly_prompts(),
        resources=build_readonly_resources(sandbox),
    )

    # 1. Initialize exposes tools, prompts, and resources capabilities
    init_resp = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26"},
        }
    )
    assert init_resp is not None
    caps = init_resp["result"]["capabilities"]
    assert "tools" in caps and "prompts" in caps and "resources" in caps

    # 2. Single-repo gca_workspace_overview (default targetDir = first root, no host path)
    ov_resp = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "gca_workspace_overview", "arguments": {}},
        }
    )
    assert ov_resp is not None
    assert ov_resp["result"]["isError"] is False
    ov_data = ov_resp["result"]["structuredContent"]
    assert ov_data["mode"] == "REPOSITORY"
    assert ov_data["workspaceInitialized"] is True
    assert str(tmp_path) not in ov_resp["result"]["content"][0]["text"]

    # 3. Single-repo gca_portfolio_summary with omitted person (auto-inferred from git config)
    sum_resp = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "gca_portfolio_summary", "arguments": {}},
        }
    )
    assert sum_resp is not None
    assert sum_resp["result"]["isError"] is False
    assert sum_resp["result"]["structuredContent"]["scope"] == "REPOSITORY"
    assert "alice@example.com" not in sum_resp["result"]["content"][0]["text"]

    # 4. Single-repo gca_generate_portfolio_resume with omitted person
    resume_resp = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "gca_generate_portfolio_resume", "arguments": {}},
        }
    )
    assert resume_resp is not None
    assert resume_resp["result"]["isError"] is False
    assert resume_resp["result"]["structuredContent"]["scope"] == "REPOSITORY"
    assert "alice@example.com" not in resume_resp["result"]["content"][0]["text"]

    # 5. Single-repo gca_verify_citations accepts valid EV-xxx and rejects fake EV-999
    ok_verify = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "gca_verify_citations",
                "arguments": {"markdownText": f"- Implemented charge check [{ev_id}]"},
            },
        }
    )
    assert ok_verify is not None
    assert ok_verify["result"]["structuredContent"]["ok"] is True

    bad_verify = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "gca_verify_citations",
                "arguments": {"markdownText": "- Invented metric [EV-99999]"},
            },
        }
    )
    assert bad_verify is not None
    bad_data = bad_verify["result"]["structuredContent"]
    assert bad_data["ok"] is False
    assert bad_data["issues"][0]["code"] == "UNKNOWN_EVIDENCE_ID"

    # 6. Prompts get & error handling
    prompt_resp = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "prompts/get",
            "params": {"name": "standup-recap", "arguments": {"window": "today"}},
        }
    )
    assert prompt_resp is not None
    assert "gca_generate_recap" in prompt_resp["result"]["messages"][0]["content"]["text"]

    missing_req = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 8,
            "method": "prompts/get",
            "params": {"name": "audit-resume-claims", "arguments": {}},
        }
    )
    assert missing_req is not None
    assert missing_req["error"]["code"] == JSONRPC_INVALID_PARAMS

    unknown_prompt = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 9,
            "method": "prompts/get",
            "params": {"name": "nonexistent"},
        }
    )
    assert unknown_prompt is not None
    assert unknown_prompt["error"]["code"] == JSONRPC_METHOD_NOT_FOUND

    # 7. Resources read & privacy check
    res_ov = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "resources/read",
            "params": {"uri": "gca://workspace/overview"},
        }
    )
    assert res_ov is not None
    ov_text = res_ov["result"]["contents"][0]["text"]
    assert str(tmp_path) not in ov_text
    parsed_ov = json.loads(ov_text)
    assert parsed_ov["workspaces"][0]["mode"] == "REPOSITORY"

    res_tpl = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "resources/read",
            "params": {"uri": "gca://workspace/outcomes-template"},
        }
    )
    assert res_tpl is not None
    assert "outcomes:" in res_tpl["result"]["contents"][0]["text"]

    unknown_res = handler.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "resources/read",
            "params": {"uri": "gca://workspace/missing"},
        }
    )
    assert unknown_res is not None
    assert unknown_res["error"]["code"] == JSONRPC_METHOD_NOT_FOUND
