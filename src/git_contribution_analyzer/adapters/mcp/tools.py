from __future__ import annotations

from typing import Any

from git_contribution_analyzer.adapters.mcp.protocol import McpToolDefinition
from git_contribution_analyzer.adapters.mcp.sandbox import (
    WorkspaceAccessError,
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
    collect_repo_evidence as _collect_repo_evidence,
)
from git_contribution_analyzer.adapters.mcp.sanitizers import (
    is_portfolio_dir as _is_portfolio_dir,
)
from git_contribution_analyzer.adapters.mcp.sanitizers import (
    resolve_target_person as _resolve_target_person,
)
from git_contribution_analyzer.adapters.mcp.sanitizers import (
    sanitize_portfolio_summary as _sanitize_portfolio_summary,
)
from git_contribution_analyzer.adapters.mcp.sanitizers import (
    sanitize_single_repo_assessment as _sanitize_single_repo_assessment,
)
from git_contribution_analyzer.adapters.mcp.sanitizers import (
    sanitize_single_repo_status as _sanitize_single_repo_status,
)
from git_contribution_analyzer.adapters.mcp.sanitizers import (
    verify_single_repo_markdown as _verify_single_repo_markdown,
)
from git_contribution_analyzer.adapters.reporting.audit_markdown import render_audit_markdown
from git_contribution_analyzer.adapters.reporting.brag_markdown import render_brag_markdown
from git_contribution_analyzer.adapters.reporting.insights_markdown import (
    render_insights_markdown,
)
from git_contribution_analyzer.adapters.reporting.portfolio_markdown import (
    render_portfolio_resume_markdown,
)
from git_contribution_analyzer.adapters.reporting.recap_markdown import render_recap_markdown
from git_contribution_analyzer.adapters.reporting.resume_markdown import render_resume_markdown
from git_contribution_analyzer.adapters.reporting.spotlight_markdown import (
    render_spotlight_markdown,
)
from git_contribution_analyzer.adapters.reporting.spotlight_svg import render_spotlight_svg
from git_contribution_analyzer.adapters.reporting.wrapped_markdown import render_wrapped_markdown
from git_contribution_analyzer.adapters.reporting.wrapped_svg import render_wrapped_svg
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.services.default_language import (
    resolve_output_language,
)
from git_contribution_analyzer.application.services.time_boundaries import parse_boundaries
from git_contribution_analyzer.application.use_cases.assess_portfolio import assess_portfolio
from git_contribution_analyzer.application.use_cases.assess_work import assess_work
from git_contribution_analyzer.application.use_cases.audit_claims import audit_claims
from git_contribution_analyzer.application.use_cases.generate_brag import (
    generate_brag,
    generate_portfolio_brag,
)
from git_contribution_analyzer.application.use_cases.generate_insights import generate_insights
from git_contribution_analyzer.application.use_cases.generate_portfolio_recap import (
    generate_portfolio_recap,
)
from git_contribution_analyzer.application.use_cases.generate_portfolio_resume import (
    generate_portfolio_resume,
)
from git_contribution_analyzer.application.use_cases.generate_recap import generate_recap
from git_contribution_analyzer.application.use_cases.generate_resume import generate_resume
from git_contribution_analyzer.application.use_cases.generate_spotlight import generate_spotlight
from git_contribution_analyzer.application.use_cases.generate_wrapped import (
    generate_portfolio_wrapped,
    generate_wrapped,
)
from git_contribution_analyzer.application.use_cases.get_portfolio_status import (
    get_portfolio_status,
)
from git_contribution_analyzer.application.use_cases.manage_outcomes import list_outcomes
from git_contribution_analyzer.application.use_cases.verify_portfolio import (
    _collect_evidence_index,
    verify_portfolio,
)
from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.analysis import AnalysisFilters
from git_contribution_analyzer.domain.services.portfolio_verifier import (
    verify_portfolio_markdown_references,
)

__all__ = [
    "WorkspaceAccessError",
    "WorkspaceSandbox",
    "build_readonly_tools",
]


def build_readonly_tools(sandbox: WorkspaceSandbox) -> tuple[McpToolDefinition, ...]:
    """构建只读、隐私脱敏、同时兼容单仓与多仓的 MCP 工具."""

    def handle_workspace_overview(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(_optional_str(args, "targetDir"))
        if _is_portfolio_dir(target_dir):
            status = get_portfolio_status(target_dir)
            return {"mode": "PORTFOLIO", **status}
        return _sanitize_single_repo_status(target_dir)

    def handle_portfolio_status(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(
            _optional_str(args, "portfolioDir") or _optional_str(args, "targetDir")
        )
        if _is_portfolio_dir(target_dir):
            return get_portfolio_status(target_dir)
        return _sanitize_single_repo_status(target_dir)

    def handle_portfolio_summary(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(
            _optional_str(args, "portfolioDir") or _optional_str(args, "targetDir")
        )
        person = _resolve_target_person(target_dir, _optional_str(args, "person"))
        since_dt, until_dt = parse_boundaries(
            _optional_str(args, "since"),
            _optional_str(args, "until"),
        )
        if _is_portfolio_dir(target_dir):
            result = assess_portfolio(
                target_dir,
                person_selector=person,
                filters=AnalysisFilters(since=since_dt, until=until_dt),
                refresh=False,
            )
            return {
                "scope": "PORTFOLIO",
                "runId": result["runId"],
                "status": result["status"],
                "failed": result["failed"],
                "report": _sanitize_portfolio_summary(result["report"]),
            }
        assessment = assess_work(
            target_dir,
            person_selectors=(person,),
            filters=AnalysisFilters(since=since_dt, until=until_dt),
            llm_provider=None,
        )
        return {
            "scope": "REPOSITORY",
            "runId": assessment.get("runId"),
            "status": "COMPLETED",
            "failed": [],
            "report": _sanitize_single_repo_assessment(assessment),
        }

    def handle_get_evidence(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(_optional_str(args, "targetDir"))
        evidence_id = _optional_str(args, "evidenceId")
        query = _optional_str(args, "query")
        raw_limit = args.get("limit", 25)
        if not isinstance(raw_limit, int) or raw_limit < 1 or raw_limit > 200:
            raise ValueError("Parameter limit must be an integer between 1 and 200")

        records: list[dict[str, Any]] = []
        scope = "REPOSITORY"
        if _is_portfolio_dir(target_dir):
            scope = "PORTFOLIO"
            store = FilePortfolioStore(target_dir)
            manifest = store.load_manifest()
            for repo in manifest.repositories:
                repo_path = store.resolve_repo_path(repo)
                if repo_path.is_dir():
                    records.extend(
                        _collect_repo_evidence(repo.repo_key, repo_path, qualify=True)
                    )
        else:
            records.extend(
                _collect_repo_evidence(target_dir.name, target_dir, qualify=False)
            )

        filtered = records
        if evidence_id is not None:
            target_low = evidence_id.lower()
            filtered = [
                item
                for item in filtered
                if str(item["evidenceId"]).lower() == target_low
                or str(item["evidenceId"]).lower().endswith(f":{target_low}")
            ]
        if query is not None:
            q_low = query.lower()
            filtered = [
                item
                for item in filtered
                if q_low in str(item.get("summary") or "").lower()
                or q_low in str(item.get("repoKey") or "").lower()
                or any(q_low in str(p).lower() for p in item.get("paths", []))
            ]

        return {
            "scope": scope,
            "totalMatched": len(filtered),
            "evidence": filtered[:raw_limit],
        }

    def handle_generate_recap(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(_optional_str(args, "targetDir"))
        person = _resolve_target_person(target_dir, _optional_str(args, "person"))
        window = _optional_str(args, "window")
        since_dt, until_dt = parse_boundaries(
            _optional_str(args, "since"),
            _optional_str(args, "until"),
        )
        language = resolve_output_language(_optional_str(args, "language"))

        if _is_portfolio_dir(target_dir):
            res = generate_portfolio_recap(
                target_dir,
                person_selector=person,
                window=window,
                since=since_dt,
                until=until_dt,
                refresh=False,
            )
            report = res["report"]
            return {
                "runId": res["runId"],
                "status": res["status"],
                "report": report,
                "markdown": render_recap_markdown(report, language=language),
            }

        res = generate_recap(
            target_dir,
            person_selector=person,
            window=window,
            since=since_dt,
            until=until_dt,
        )
        report = res["report"]
        return {
            "report": report,
            "markdown": render_recap_markdown(report, language=language),
        }

    def handle_generate_portfolio_resume(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(
            _optional_str(args, "portfolioDir") or _optional_str(args, "targetDir")
        )
        person = _resolve_target_person(target_dir, _optional_str(args, "person"))
        target_role = _optional_str(args, "targetRole") or ""
        language = resolve_output_language(_optional_str(args, "language"))
        style = _optional_str(args, "style") or "star"
        max_bullets = args.get("maxBulletsPerGroup", 6)
        if not isinstance(max_bullets, int) or max_bullets < 1 or max_bullets > 20:
            raise ValueError("Parameter maxBulletsPerGroup must be an integer between 1 and 20")
        include_pending = bool(args.get("includePending", False))
        since_dt, until_dt = parse_boundaries(
            _optional_str(args, "since"),
            _optional_str(args, "until"),
        )

        if _is_portfolio_dir(target_dir):
            res = generate_portfolio_resume(
                target_dir,
                person_selector=person,
                filters=AnalysisFilters(since=since_dt, until=until_dt),
                target_role=target_role,
                language=language,
                style=style,
                max_bullets_per_group=max_bullets,
                include_pending=include_pending,
                refresh=False,
            )
            report = res["report"]
            return {
                "scope": "PORTFOLIO",
                "runId": res["runId"],
                "status": res["status"],
                "report": report,
                "markdown": render_portfolio_resume_markdown(report),
            }

        single_report = generate_resume(
            target_dir,
            person_selector=person,
            filters=AnalysisFilters(since=since_dt, until=until_dt),
            target_role=target_role,
            language=language,
            style=style,
            max_bullets=max_bullets,
            include_pending=include_pending,
            llm_provider=None,
        )
        sanitized_single = dict(single_report)
        sanitized_single.pop("repository", None)
        return {
            "scope": "REPOSITORY",
            "runId": single_report.get("runId"),
            "status": "COMPLETED",
            "report": sanitized_single,
            "markdown": render_resume_markdown(single_report),
        }

    def handle_verify_citations(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(
            _optional_str(args, "portfolioDir") or _optional_str(args, "targetDir")
        )
        markdown_text = _require_str(args, "markdownText")
        run_id = _optional_str(args, "runId")

        if not _is_portfolio_dir(target_dir):
            return _verify_single_repo_markdown(target_dir, markdown_text)

        evidence_index = _collect_evidence_index(target_dir)
        md_check = verify_portfolio_markdown_references(markdown_text, evidence_index)
        issues: list[dict[str, Any]] = [
            {"code": i.code, "message": i.message, "location": i.location}
            for i in md_check.issues
        ]
        checked_refs = md_check.checked_evidence_references

        if run_id is not None:
            run_check = verify_portfolio(
                target_dir,
                run_id=run_id,
                evidence_index_override=evidence_index,
            )
            checked_refs += int(run_check.get("checkedEvidenceReferences", 0))
            issues.extend(run_check.get("issues", []))

        return {
            "ok": not issues,
            "scope": "PORTFOLIO",
            "checkedEvidenceReferences": checked_refs,
            "issues": issues,
        }

    def handle_audit_claims(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(
            _optional_str(args, "portfolioDir") or _optional_str(args, "targetDir")
        )
        markdown_text = _require_str(args, "markdownText")
        person = _optional_str(args, "person")
        language = resolve_output_language(_optional_str(args, "language"))
        result = audit_claims(
            target_dir,
            markdown_text=markdown_text,
            person_selector=person,
            auto_sync=False,
        )
        report = result["report"]
        return {
            "ok": bool(report["ok"]),
            "report": report,
            "markdown": render_audit_markdown(report, language=language),
        }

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
            name="gca_workspace_overview",
            description=(
                "Read-only inspection of either a single Git repository or a GCA portfolio "
                "inside allowed roots (auto-detects mode, omits host absolute paths)."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "targetDir": {
                        "type": "string",
                        "description": (
                            "Optional repository or portfolio directory "
                            "(defaults to first allowed root)."
                        ),
                    }
                },
                "additionalProperties": False,
            },
            handler=handle_workspace_overview,
        ),
        McpToolDefinition(
            name="gca_portfolio_status",
            description=(
                "Read-only inspection of a GCA portfolio or single repository workspace: "
                "index health and persisted runs without exposing host paths."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "portfolioDir": {
                        "type": "string",
                        "description": (
                            "Path to portfolio or repository workspace inside allowed roots."
                        ),
                    },
                    "targetDir": {
                        "type": "string",
                        "description": (
                            "Alias for portfolioDir when inspecting a single repository."
                        ),
                    },
                },
                "additionalProperties": False,
            },
            handler=handle_portfolio_status,
        ),
        McpToolDefinition(
            name="gca_portfolio_summary",
            description=(
                "Generate a deterministic contribution summary for a portfolio or single "
                "repository (no raw emails, no source diffs; person defaults to local git user)."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "portfolioDir": {"type": "string"},
                    "targetDir": {"type": "string"},
                    "person": {"type": "string"},
                    "since": {"type": "string"},
                    "until": {"type": "string"},
                },
                "additionalProperties": False,
            },
            handler=handle_portfolio_summary,
        ),
        McpToolDefinition(
            name="gca_get_evidence",
            description=(
                "Look up deterministic evidence records (EV-xxx or <repoKey>:EV-xxx) from "
                "indexed repository or portfolio runs without exposing source code diffs."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "targetDir": {"type": "string"},
                    "evidenceId": {"type": "string"},
                    "query": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 200},
                },
                "additionalProperties": False,
            },
            handler=handle_get_evidence,
        ),
        McpToolDefinition(
            name="gca_generate_recap",
            description=(
                "Generate a daily/weekly/monthly/quarterly recap (today, yesterday, 1d, 7d, "
                "14d, 30d, week, month, quarter) for a repository or portfolio with period deltas."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "targetDir": {"type": "string"},
                    "person": {"type": "string"},
                    "window": {"type": "string"},
                    "since": {"type": "string"},
                    "until": {"type": "string"},
                    "language": {"type": "string"},
                },
                "additionalProperties": False,
            },
            handler=handle_generate_recap,
        ),
        McpToolDefinition(
            name="gca_generate_portfolio_resume",
            description=(
                "Generate an evidence-backed resume for a portfolio or single repository "
                "with strict claim-strength ceilings and no raw emails."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "portfolioDir": {"type": "string"},
                    "targetDir": {"type": "string"},
                    "person": {"type": "string"},
                    "targetRole": {"type": "string"},
                    "language": {"type": "string"},
                    "style": {"type": "string"},
                    "maxBulletsPerGroup": {"type": "integer", "minimum": 1, "maximum": 20},
                    "includePending": {"type": "boolean"},
                    "since": {"type": "string"},
                    "until": {"type": "string"},
                },
                "additionalProperties": False,
            },
            handler=handle_generate_portfolio_resume,
        ),
        McpToolDefinition(
            name="gca_verify_citations",
            description=(
                "Verify that all evidence references in a markdown draft match persisted "
                "portfolio (<repoKey>:EV-xxx) or single-repository (EV-xxx) evidence."
            ),
            input_schema={
                "type": "object",
                "required": ["markdownText"],
                "properties": {
                    "portfolioDir": {"type": "string"},
                    "targetDir": {"type": "string"},
                    "markdownText": {"type": "string"},
                    "runId": {"type": "string"},
                },
                "additionalProperties": False,
            },
            handler=handle_verify_citations,
        ),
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
