from __future__ import annotations

from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.mcp.protocol import McpToolDefinition
from git_contribution_analyzer.adapters.reporting.portfolio_markdown import (
    render_portfolio_resume_markdown,
)
from git_contribution_analyzer.adapters.reporting.recap_markdown import render_recap_markdown
from git_contribution_analyzer.adapters.storage.sqlite.analysis import SqliteAnalysisStore
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.services.time_boundaries import parse_boundaries
from git_contribution_analyzer.application.use_cases.assess_portfolio import assess_portfolio
from git_contribution_analyzer.application.use_cases.generate_portfolio_recap import (
    generate_portfolio_recap,
)
from git_contribution_analyzer.application.use_cases.generate_portfolio_resume import (
    generate_portfolio_resume,
)
from git_contribution_analyzer.application.use_cases.generate_recap import generate_recap
from git_contribution_analyzer.application.use_cases.get_portfolio_status import (
    get_portfolio_status,
)
from git_contribution_analyzer.application.use_cases.verify_portfolio import (
    _collect_evidence_index,
    verify_portfolio,
)
from git_contribution_analyzer.domain.errors import ConfigurationError, ReportError
from git_contribution_analyzer.domain.models.analysis import AnalysisFilters
from git_contribution_analyzer.domain.services.portfolio_verifier import (
    verify_portfolio_markdown_references,
)


class WorkspaceAccessError(ConfigurationError):
    """MCP 工具访问路径超出白名单根目录时抛出的安全错误."""


class WorkspaceSandbox:
    """强制校验所有 MCP 目标路径均位于显式授权的本地工作区白名单内."""

    def __init__(self, allowed_roots: tuple[Path, ...]) -> None:
        self._roots = tuple(root.expanduser().resolve() for root in allowed_roots)

    @property
    def allowed_roots(self) -> tuple[Path, ...]:
        return self._roots

    def resolve_directory(self, raw_path: str) -> Path:
        if not self._roots:
            raise WorkspaceAccessError("MCP server has no configured workspace allowlist")
        text = raw_path.strip()
        if not text:
            raise WorkspaceAccessError("Directory path must be non-empty")

        candidate = Path(text).expanduser()
        if not candidate.is_absolute():
            candidate = self._roots[0] / candidate
        resolved = candidate.resolve()

        if not any(resolved.is_relative_to(root) for root in self._roots):
            raise WorkspaceAccessError(
                "Access denied: target directory is outside the allowed MCP workspace roots"
            )
        if not resolved.is_dir():
            raise WorkspaceAccessError("Target directory does not exist inside allowed workspace")
        return resolved


def _require_str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing required string parameter: {key}")
    return value.strip()


def _optional_str(args: dict[str, Any], key: str) -> str | None:
    value = args.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"Parameter {key} must be a string")
    stripped = value.strip()
    return stripped or None


def _sanitize_portfolio_summary(report: dict[str, Any]) -> dict[str, Any]:
    """移除原始邮箱与邮箱计数映射, 防止敏感身份信息外泄给外部模型."""
    sanitized = dict(report)
    raw_identity = report.get("identity")
    if isinstance(raw_identity, dict):
        sanitized["identity"] = {
            "canonicalName": raw_identity.get("canonicalName"),
            "notes": list(raw_identity.get("notes", [])),
        }
    return sanitized


def _collect_repo_evidence(
    repo_key: str,
    repo_path: Path,
    *,
    qualify: bool,
) -> list[dict[str, Any]]:
    layout = WorkspaceLayout.for_repository(repo_path)
    if not layout.database.is_file():
        return []
    store = SqliteAnalysisStore(layout.database, str(repo_path.resolve()))
    seen: dict[str, dict[str, Any]] = {}
    for run in store.list_runs():
        try:
            run_payload = store.get_report(str(run["id"]))
        except ReportError:
            continue
        for entry in run_payload.get("evidence", []):
            raw_id = str(entry.get("id") or "")
            if not raw_id:
                continue
            bare_id = raw_id.split(":")[-1]
            ev_id = f"{repo_key}:{bare_id}" if qualify else bare_id
            if ev_id in seen:
                continue
            seen[ev_id] = {
                "evidenceId": ev_id,
                "repoKey": repo_key,
                "type": entry.get("type"),
                "summary": entry.get("summary"),
                "commitHashes": list(entry.get("commitHashes", [])),
                "paths": list(entry.get("paths", [])),
                "metrics": dict(entry.get("metrics", {})),
            }
    return list(seen.values())


def _is_portfolio_dir(target: Path) -> bool:
    return (target / "portfolio.yml").is_file()


def build_readonly_tools(sandbox: WorkspaceSandbox) -> tuple[McpToolDefinition, ...]:
    """构建 6 个只读、隐私脱敏、受路径白名单保护的 MCP 工具."""

    def handle_portfolio_status(args: dict[str, Any]) -> dict[str, Any]:
        portfolio_dir = sandbox.resolve_directory(_require_str(args, "portfolioDir"))
        return get_portfolio_status(portfolio_dir)

    def handle_portfolio_summary(args: dict[str, Any]) -> dict[str, Any]:
        portfolio_dir = sandbox.resolve_directory(_require_str(args, "portfolioDir"))
        person = _require_str(args, "person")
        since_dt, until_dt = parse_boundaries(
            _optional_str(args, "since"),
            _optional_str(args, "until"),
        )
        result = assess_portfolio(
            portfolio_dir,
            person_selector=person,
            filters=AnalysisFilters(since=since_dt, until=until_dt),
            refresh=False,
        )
        return {
            "runId": result["runId"],
            "status": result["status"],
            "failed": result["failed"],
            "report": _sanitize_portfolio_summary(result["report"]),
        }

    def handle_get_evidence(args: dict[str, Any]) -> dict[str, Any]:
        target_dir = sandbox.resolve_directory(_require_str(args, "targetDir"))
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
        target_dir = sandbox.resolve_directory(_require_str(args, "targetDir"))
        person = _require_str(args, "person")
        window = _optional_str(args, "window")
        since_dt, until_dt = parse_boundaries(
            _optional_str(args, "since"),
            _optional_str(args, "until"),
        )
        language = _optional_str(args, "language") or "zh-CN"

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
        portfolio_dir = sandbox.resolve_directory(_require_str(args, "portfolioDir"))
        person = _require_str(args, "person")
        target_role = _optional_str(args, "targetRole") or ""
        language = _optional_str(args, "language") or "zh-CN"
        style = _optional_str(args, "style") or "star"
        max_bullets = args.get("maxBulletsPerGroup", 6)
        if not isinstance(max_bullets, int) or max_bullets < 1 or max_bullets > 20:
            raise ValueError("Parameter maxBulletsPerGroup must be an integer between 1 and 20")
        include_pending = bool(args.get("includePending", False))
        since_dt, until_dt = parse_boundaries(
            _optional_str(args, "since"),
            _optional_str(args, "until"),
        )

        res = generate_portfolio_resume(
            portfolio_dir,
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
            "runId": res["runId"],
            "status": res["status"],
            "report": report,
            "markdown": render_portfolio_resume_markdown(report),
        }

    def handle_verify_citations(args: dict[str, Any]) -> dict[str, Any]:
        portfolio_dir = sandbox.resolve_directory(_require_str(args, "portfolioDir"))
        markdown_text = _require_str(args, "markdownText")
        run_id = _optional_str(args, "runId")

        evidence_index = _collect_evidence_index(portfolio_dir)
        md_check = verify_portfolio_markdown_references(markdown_text, evidence_index)
        issues: list[dict[str, Any]] = [
            {"code": i.code, "message": i.message, "location": i.location}
            for i in md_check.issues
        ]
        checked_refs = md_check.checked_evidence_references

        if run_id is not None:
            run_check = verify_portfolio(
                portfolio_dir,
                run_id=run_id,
                evidence_index_override=evidence_index,
            )
            checked_refs += int(run_check.get("checkedEvidenceReferences", 0))
            issues.extend(run_check.get("issues", []))

        return {
            "ok": not issues,
            "checkedEvidenceReferences": checked_refs,
            "issues": issues,
        }

    return (
        McpToolDefinition(
            name="gca_portfolio_status",
            description=(
                "Read-only inspection of a GCA portfolio workspace: member repositories, "
                "index health, and persisted runs without exposing host paths."
            ),
            input_schema={
                "type": "object",
                "required": ["portfolioDir"],
                "properties": {
                    "portfolioDir": {
                        "type": "string",
                        "description": "Path to portfolio workspace inside allowed roots.",
                    }
                },
                "additionalProperties": False,
            },
            handler=handle_portfolio_status,
        ),
        McpToolDefinition(
            name="gca_portfolio_summary",
            description=(
                "Generate a deterministic cross-repository portfolio summary (no raw emails, "
                "no source diffs). Delivered commits (LANDED+RELEASED) are separated from "
                "AUTHORED_ONLY commits."
            ),
            input_schema={
                "type": "object",
                "required": ["portfolioDir", "person"],
                "properties": {
                    "portfolioDir": {"type": "string"},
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
                "required": ["targetDir"],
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
                "required": ["targetDir", "person"],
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
                "Generate an evidence-backed cross-project resume with <repoKey>:EV-xxx "
                "citations, strict claim-strength ceilings, and no raw emails."
            ),
            input_schema={
                "type": "object",
                "required": ["portfolioDir", "person"],
                "properties": {
                    "portfolioDir": {"type": "string"},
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
                "Verify that all evidence references in a markdown draft use valid "
                "<repoKey>:EV-xxx citations matching persisted portfolio evidence."
            ),
            input_schema={
                "type": "object",
                "required": ["portfolioDir", "markdownText"],
                "properties": {
                    "portfolioDir": {"type": "string"},
                    "markdownText": {"type": "string"},
                    "runId": {"type": "string"},
                },
                "additionalProperties": False,
            },
            handler=handle_verify_citations,
        ),
    )
