from __future__ import annotations

import json
from typing import Any

from git_contribution_analyzer.adapters.mcp.protocol import (
    McpPromptArgument,
    McpPromptDefinition,
    McpResourceDefinition,
)
from git_contribution_analyzer.adapters.mcp.tools import WorkspaceSandbox
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.services.default_language import (
    resolve_output_language,
)


def _user_message(text: str) -> list[dict[str, Any]]:
    return [{"role": "user", "content": {"type": "text", "text": text}}]


def build_readonly_prompts() -> tuple[McpPromptDefinition, ...]:
    """构建 4 个开箱即用的防幻觉工程记忆 MCP Prompts."""

    def standup_recap(args: dict[str, str]) -> list[dict[str, Any]]:
        target = args.get("targetDir") or "."
        window = args.get("window") or "today"
        lang = resolve_output_language(args.get("language"))
        person_hint = f" for `{args['person']}`" if args.get("person") else ""
        return _user_message(
            f"Use `gca_generate_recap` on `{target}` with window=`{window}` and "
            f"language=`{lang}`{person_hint}. Summarize delivered highlights (LANDED/RELEASED) "
            "separately from pending unmerged branches (AUTHORED_ONLY). Cite every bullet with "
            "its exact `EV-xxx` or `<repoKey>:EV-xxx` evidence ID and never invent metrics."
        )

    def weekly_report(args: dict[str, str]) -> list[dict[str, Any]]:
        target = args.get("targetDir") or "."
        lang = resolve_output_language(args.get("language"))
        person_hint = f" for `{args['person']}`" if args.get("person") else ""
        return _user_message(
            f"Call `gca_generate_recap` on `{target}` with window=`7d` and "
            f"language=`{lang}`{person_hint}. Inspect top delivered items with `gca_get_evidence` "
            "if more module detail is needed. Group completed work vs. unmerged follow-ups, "
            "keep structural observations marked as observation-only, and suggest 1-3 concrete "
            "entries to record in `outcomes.yml`."
        )

    def brag_doc(args: dict[str, str]) -> list[dict[str, Any]]:
        target = args.get("targetDir") or "."
        since = args.get("since") or ""
        until = args.get("until") or ""
        window_hint = (
            f" between `{since}` and `{until}`"
            if since or until
            else " for the current quarter (`window='quarter'`)"
        )
        return _user_message(
            f"Inspect `{target}` using `gca_workspace_overview` and `gca_portfolio_summary`"
            f"{window_hint}. Draft an evidence-backed Brag Document organized by impact themes. "
            "Respect GCA claim-strength ceilings (pure Git evidence never unlocks LED), omit "
            "raw emails and team rankings, and verify every citation via `gca_verify_citations`."
        )

    def audit_resume_claims(args: dict[str, str]) -> list[dict[str, Any]]:
        target = args.get("targetDir") or "."
        draft = args.get("markdownText") or "<paste resume markdown here>"
        return _user_message(
            f"Audit the following resume or performance draft against GCA deterministic evidence "
            f"in `{target}` by calling `gca_audit_claims` (and `gca_verify_citations` if needed). "
            "Flag any unmerged (AUTHORED_ONLY) or reverted (REVERTED) citations, bare `EV-xxx` "
            "IDs in portfolio mode, nonexistent evidence IDs, leadership (LED) overclaims without "
            "verified outcomes, or unverified business/latency numbers not backed by "
            f"`outcomes.yml`.\n\nDraft:\n{draft}"
        )

    return (
        McpPromptDefinition(
            name="standup-recap",
            description=(
                "Generate an evidence-backed daily standup recap separating "
                "delivered vs pending work."
            ),
            arguments=(
                McpPromptArgument(
                    "targetDir",
                    "Repository or portfolio directory inside allowed roots.",
                ),
                McpPromptArgument(
                    "window",
                    "Recap window (default: today; supports yesterday, 1d, 7d).",
                ),
                McpPromptArgument(
                    "person",
                    "Optional person selector (defaults to local git identity).",
                ),
                McpPromptArgument("language", "Output language: zh-CN or en-US."),
            ),
            handler=standup_recap,
        ),
        McpPromptDefinition(
            name="weekly-report",
            description=(
                "Draft a 7-day engineering weekly report with evidence IDs and outcome prompts."
            ),
            arguments=(
                McpPromptArgument(
                    "targetDir",
                    "Repository or portfolio directory inside allowed roots.",
                ),
                McpPromptArgument("person", "Optional person selector."),
                McpPromptArgument("language", "Output language: zh-CN or en-US."),
            ),
            handler=weekly_report,
        ),
        McpPromptDefinition(
            name="brag-doc",
            description=(
                "Assemble a quarterly or annual Brag Document grounded in verified GCA evidence."
            ),
            arguments=(
                McpPromptArgument(
                    "targetDir",
                    "Repository or portfolio directory inside allowed roots.",
                ),
                McpPromptArgument("since", "Optional inclusive start date (YYYY-MM-DD)."),
                McpPromptArgument("until", "Optional inclusive end date (YYYY-MM-DD)."),
            ),
            handler=brag_doc,
        ),
        McpPromptDefinition(
            name="audit-resume-claims",
            description=(
                "Verify resume or review markdown citations against persisted GCA evidence."
            ),
            arguments=(
                McpPromptArgument(
                    "targetDir",
                    "Repository or portfolio directory inside allowed roots.",
                ),
                McpPromptArgument("markdownText", "Draft markdown text to verify.", required=True),
            ),
            handler=audit_resume_claims,
        ),
    )


def build_readonly_resources(sandbox: WorkspaceSandbox) -> tuple[McpResourceDefinition, ...]:
    """构建只读、脱敏(绝不暴露本机绝对路径)的 MCP Resources."""

    def read_workspace_overview() -> str:
        entries: list[dict[str, Any]] = []
        for idx, root in enumerate(sandbox.allowed_roots, start=1):
            alias = f"workspace-{idx}"
            if (root / "portfolio.yml").is_file():
                store = FilePortfolioStore(root)
                manifest = store.load_manifest()
                entries.append(
                    {
                        "workspaceAlias": alias,
                        "mode": "PORTFOLIO",
                        "name": manifest.name,
                        "repositories": [repo.repo_key for repo in manifest.repositories],
                    }
                )
            elif (root / ".git").exists():
                layout = WorkspaceLayout.for_repository(root)
                entries.append(
                    {
                        "workspaceAlias": alias,
                        "mode": "REPOSITORY",
                        "name": root.name,
                        "initialized": layout.database.is_file(),
                    }
                )
            else:
                entries.append(
                    {
                        "workspaceAlias": alias,
                        "mode": "DIRECTORY",
                        "name": root.name,
                    }
                )
        return json.dumps({"workspaces": entries}, ensure_ascii=False, indent=2) + "\n"

    def read_outcomes_template() -> str:
        return (
            "outcomes:\n"
            "  - id: OUT-001\n"
            "    text: API P95 latency reduced from 420ms to 180ms\n"
            "    source: benchmark-report-2026-04.md\n"
            "    verifiedBy: team-lead\n"
            "    verifiedAt: 2026-04-20\n"
            "    kind: OUTCOME\n"
            "    evidenceIds:\n"
            "      - EV-001\n"
            "    tags:\n"
            "      - performance\n"
        )

    return (
        McpResourceDefinition(
            uri="gca://workspace/overview",
            name="GCA Allowed Workspaces Overview",
            description=(
                "Sanitized read-only inventory of allowlisted GCA repositories and portfolios "
                "(host absolute paths omitted)."
            ),
            mime_type="application/json",
            handler=read_workspace_overview,
        ),
        McpResourceDefinition(
            uri="gca://workspace/outcomes-template",
            name="GCA Verified Outcomes YAML Template",
            description=(
                "Schema-compliant outcomes.yml template for recording verified business and "
                "performance metrics linked to EV-xxx evidence IDs."
            ),
            mime_type="application/yaml",
            handler=read_outcomes_template,
        ),
    )
