from __future__ import annotations

from typing import Any

from git_contribution_analyzer.adapters.mcp.protocol import McpToolDefinition
from git_contribution_analyzer.adapters.mcp.sandbox import (
    WorkspaceSandbox,
)
from git_contribution_analyzer.adapters.mcp.sandbox import (
    optional_int as _optional_int,
)
from git_contribution_analyzer.adapters.mcp.sandbox import (
    optional_str as _optional_str,
)
from git_contribution_analyzer.adapters.mcp.sandbox import (
    require_str as _require_str,
)
from git_contribution_analyzer.adapters.mcp.sanitizers import (
    is_portfolio_dir as _is_portfolio_dir,
)
from git_contribution_analyzer.adapters.mcp.sanitizers import (
    resolve_target_person as _resolve_target_person,
)
from git_contribution_analyzer.adapters.reporting.audit_markdown import render_audit_markdown
from git_contribution_analyzer.adapters.reporting.brag_markdown import render_brag_markdown
from git_contribution_analyzer.adapters.reporting.insights_markdown import (
    render_insights_markdown,
)
from git_contribution_analyzer.adapters.reporting.spotlight_markdown import (
    render_spotlight_markdown,
)
from git_contribution_analyzer.adapters.reporting.spotlight_svg import render_spotlight_svg
from git_contribution_analyzer.adapters.reporting.wrapped_markdown import render_wrapped_markdown
from git_contribution_analyzer.adapters.reporting.wrapped_svg import render_wrapped_svg
from git_contribution_analyzer.application.services.default_language import (
    resolve_output_language,
)
from git_contribution_analyzer.application.services.time_boundaries import parse_boundaries
from git_contribution_analyzer.application.use_cases.audit_claims import audit_claims
from git_contribution_analyzer.application.use_cases.generate_brag import (
    generate_brag,
    generate_portfolio_brag,
)
from git_contribution_analyzer.application.use_cases.generate_insights import generate_insights
from git_contribution_analyzer.application.use_cases.generate_spotlight import generate_spotlight
from git_contribution_analyzer.application.use_cases.generate_wrapped import (
    generate_portfolio_wrapped,
    generate_wrapped,
)
from git_contribution_analyzer.application.use_cases.manage_outcomes import list_outcomes
from git_contribution_analyzer.domain.errors import ConfigurationError

__all__ = [
    "build_experience_readonly_tools",
]



def build_experience_readonly_tools(sandbox: WorkspaceSandbox) -> tuple[McpToolDefinition, ...]:
    """构建体验与洞察只读 MCP 工具(audit/outcomes/brag/wrapped/spotlight/insights)."""
    def handle_audit_claims(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(
            _optional_str(args, "portfolioDir") or _optional_str(args, "targetDir")
        )
        markdown_text = _require_str(args, "markdownText")
        person = _optional_str(args, "person")
        language = resolve_output_language(_optional_str(args, "language"))
        include_suggestions = bool(args.get("includeSuggestions", False))
        result = audit_claims(
            target_dir,
            markdown_text=markdown_text,
            person_selector=person,
            auto_sync=False,
            include_suggestions=include_suggestions,
            language=language,
        )
        report = result["report"]
        revisions = result.get("revisions")
        payload: dict[str, Any] = {
            "ok": bool(report["ok"]),
            "report": report,
            "markdown": render_audit_markdown(
                report,
                language=language,
                revisions=revisions,
            ),
        }
        if revisions is not None:
            payload["revisions"] = revisions
        return payload

    def handle_list_outcomes(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(
            _optional_str(args, "portfolioDir") or _optional_str(args, "targetDir")
        )
        scope = "PORTFOLIO" if _is_portfolio_dir(target_dir) else "REPOSITORY"
        listed = list_outcomes(target_dir)
        return {
            "scope": scope,
            "exists": bool(listed["exists"]),
            "count": int(listed["count"]),
            "outcomes": list(listed["outcomes"]),
        }

    def handle_generate_brag(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(
            _optional_str(args, "portfolioDir") or _optional_str(args, "targetDir")
        )
        person = _resolve_target_person(target_dir, _optional_str(args, "person"))
        year = _optional_int(args, "year", minimum=1970, maximum=2100)
        quarter = _optional_str(args, "quarter")
        since_dt, until_dt = parse_boundaries(
            _optional_str(args, "since"),
            _optional_str(args, "until"),
        )
        language = resolve_output_language(_optional_str(args, "language"))

        if _is_portfolio_dir(target_dir):
            res = generate_portfolio_brag(
                target_dir,
                person_selector=person,
                year=year,
                quarter=quarter,
                since=since_dt,
                until=until_dt,
                refresh=False,
            )
            report = res["report"]
            return {
                "scope": "PORTFOLIO",
                "runId": res["runId"],
                "status": res["status"],
                "report": report,
                "markdown": render_brag_markdown(report, language=language),
            }

        res = generate_brag(
            target_dir,
            person_selector=person,
            year=year,
            quarter=quarter,
            since=since_dt,
            until=until_dt,
            auto_sync=False,
        )
        report = res["report"]
        return {
            "scope": "REPOSITORY",
            "report": report,
            "markdown": render_brag_markdown(report, language=language),
        }

    def handle_generate_wrapped(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(
            _optional_str(args, "portfolioDir") or _optional_str(args, "targetDir")
        )
        person = _resolve_target_person(target_dir, _optional_str(args, "person"))
        year = _optional_int(args, "year", minimum=1970, maximum=2100)
        quarter = _optional_str(args, "quarter")
        since_dt, until_dt = parse_boundaries(
            _optional_str(args, "since"),
            _optional_str(args, "until"),
        )
        privacy = _optional_str(args, "privacy") or "public"
        language = resolve_output_language(_optional_str(args, "language"))
        theme = _optional_str(args, "theme") or "dark"
        include_svg = bool(args.get("includeSvg", False))

        if _is_portfolio_dir(target_dir):
            res = generate_portfolio_wrapped(
                target_dir,
                person_selector=person,
                year=year,
                quarter=quarter,
                since=since_dt,
                until=until_dt,
                privacy_mode=privacy,
                refresh=False,
            )
            report = res["report"]
            payload: dict[str, Any] = {
                "scope": "PORTFOLIO",
                "runId": res["runId"],
                "status": res["status"],
                "report": report,
                "markdown": render_wrapped_markdown(report, language=language),
            }
        else:
            res = generate_wrapped(
                target_dir,
                person_selector=person,
                year=year,
                quarter=quarter,
                since=since_dt,
                until=until_dt,
                privacy_mode=privacy,
                auto_sync=False,
            )
            report = res["report"]
            payload = {
                "scope": "REPOSITORY",
                "report": report,
                "markdown": render_wrapped_markdown(report, language=language),
            }

        if include_svg:
            payload["svg"] = render_wrapped_svg(report, language=language, theme=theme)
        return payload

    def handle_generate_spotlight(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(_optional_str(args, "targetDir"))
        if _is_portfolio_dir(target_dir):
            raise ConfigurationError(
                "gca_generate_spotlight operates on a single Git repository, not a portfolio"
            )
        since_dt, until_dt = parse_boundaries(
            _optional_str(args, "since"),
            _optional_str(args, "until"),
        )
        max_highlights = _optional_int(args, "maxHighlights", minimum=1, maximum=50) or 12
        language = resolve_output_language(_optional_str(args, "language"))
        theme = _optional_str(args, "theme") or "dark"
        include_svg = bool(args.get("includeSvg", False))

        res = generate_spotlight(
            target_dir,
            since_tag=_optional_str(args, "sinceTag"),
            until_tag=_optional_str(args, "untilTag"),
            since=since_dt,
            until=until_dt,
            branch=_optional_str(args, "branch"),
            max_highlights=max_highlights,
            auto_sync=False,
        )
        report = res["report"]
        payload: dict[str, Any] = {
            "scope": "REPOSITORY",
            "report": report,
            "markdown": render_spotlight_markdown(report, language=language),
        }
        if include_svg:
            payload["svg"] = render_spotlight_svg(report, language=language, theme=theme)
        return payload

    def handle_get_insights(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(_optional_str(args, "targetDir"))
        if _is_portfolio_dir(target_dir):
            raise ConfigurationError(
                "gca_get_insights operates on a single Git repository, not a portfolio"
            )
        since_dt, until_dt = parse_boundaries(
            _optional_str(args, "since"),
            _optional_str(args, "until"),
        )
        max_modules = _optional_int(args, "maxModules", minimum=1, maximum=100) or 30
        language = resolve_output_language(_optional_str(args, "language"))
        report = generate_insights(
            target_dir,
            since=since_dt,
            until=until_dt,
            auto_sync=False,
            language=language,
            max_modules=max_modules,
        )
        return {
            "scope": "REPOSITORY",
            "report": report,
            "markdown": render_insights_markdown(report, language=language),
        }


    return (
        McpToolDefinition(
            name="gca_audit_claims",
            description=(
                "Audit resume, Brag Document, or weekly update drafts line-by-line against "
                "indexed Git delivery statuses (LANDED/RELEASED vs AUTHORED_ONLY/REVERTED), "
                "verified outcomes.yml metrics, and leadership (LED) claim ceilings."
            ),
            input_schema={
                "type": "object",
                "required": ["markdownText"],
                "properties": {
                    "portfolioDir": {"type": "string"},
                    "targetDir": {"type": "string"},
                    "markdownText": {"type": "string"},
                    "person": {"type": "string"},
                    "language": {"type": "string"},
                    "includeSuggestions": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
            handler=handle_audit_claims,
        ),
        McpToolDefinition(
            name="gca_list_outcomes",
            description=(
                "Read-only listing of verified outcomes.yml records (OUT-xxx) linked to "
                "deterministic evidence IDs for a repository or portfolio (no host paths)."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "portfolioDir": {"type": "string"},
                    "targetDir": {"type": "string"},
                },
                "additionalProperties": False,
            },
            handler=handle_list_outcomes,
        ),
        McpToolDefinition(
            name="gca_generate_brag",
            description=(
                "Generate an evidence-backed annual or quarterly Brag Document for a single "
                "repository or portfolio combining landed Git evidence with outcomes.yml."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "portfolioDir": {"type": "string"},
                    "targetDir": {"type": "string"},
                    "person": {"type": "string"},
                    "year": {"type": "integer", "minimum": 1970, "maximum": 2100},
                    "quarter": {"type": "string"},
                    "since": {"type": "string"},
                    "until": {"type": "string"},
                    "language": {"type": "string"},
                },
                "additionalProperties": False,
            },
            handler=handle_generate_brag,
        ),
        McpToolDefinition(
            name="gca_generate_wrapped",
            description=(
                "Generate a shareable, anti-vanity Engineering Wrapped report (public or "
                "strict anonymized privacy mode) excluding AUTHORED_ONLY and REVERTED noise."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "portfolioDir": {"type": "string"},
                    "targetDir": {"type": "string"},
                    "person": {"type": "string"},
                    "year": {"type": "integer", "minimum": 1970, "maximum": 2100},
                    "quarter": {"type": "string"},
                    "since": {"type": "string"},
                    "until": {"type": "string"},
                    "privacy": {"type": "string", "enum": ["public", "strict"]},
                    "language": {"type": "string"},
                    "theme": {"type": "string", "enum": ["dark", "light"]},
                    "includeSvg": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
            handler=handle_generate_wrapped,
        ),
        McpToolDefinition(
            name="gca_generate_spotlight",
            description=(
                "Generate a transparent, unranked Open-Source Release Engineering Spotlight "
                "between two Git tags (or time range) with EV-xxx milestones and alphabetical "
                "contributor acknowledgments."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "targetDir": {"type": "string"},
                    "sinceTag": {"type": "string"},
                    "untilTag": {"type": "string"},
                    "since": {"type": "string"},
                    "until": {"type": "string"},
                    "branch": {"type": "string"},
                    "maxHighlights": {"type": "integer", "minimum": 1, "maximum": 50},
                    "language": {"type": "string"},
                    "theme": {"type": "string", "enum": ["dark", "light"]},
                    "includeSvg": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
            handler=handle_generate_spotlight,
        ),
        McpToolDefinition(
            name="gca_get_insights",
            description=(
                "Return observation-only deterministic collaboration trailers (Co-authored-by / "
                "AI co-authorship) and module-level Bus Factor / knowledge silo signals with "
                "zero individual rankings or raw emails."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "targetDir": {"type": "string"},
                    "since": {"type": "string"},
                    "until": {"type": "string"},
                    "maxModules": {"type": "integer", "minimum": 1, "maximum": 100},
                    "language": {"type": "string"},
                },
                "additionalProperties": False,
            },
            handler=handle_get_insights,
        ),
    )
