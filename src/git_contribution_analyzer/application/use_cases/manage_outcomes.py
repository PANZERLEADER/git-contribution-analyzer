from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from git_contribution_analyzer.adapters.outcomes.yaml_store import (
    default_outcomes_path,
    load_outcomes_if_exists,
    next_outcome_id,
    outcomes_lock_path,
    save_verified_outcomes,
)
from git_contribution_analyzer.adapters.storage.sqlite.analysis import SqliteAnalysisStore
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.domain.errors import ConfigurationError, ReportError
from git_contribution_analyzer.domain.models.resume import VerifiedOutcome
from git_contribution_analyzer.domain.services.outcome_import import (
    OutcomeDraft,
    parse_forge_snapshot,
    parse_outcomes_from_markdown,
    parse_outcomes_from_yaml,
)


def _is_portfolio(target_dir: Path) -> bool:
    return (target_dir.expanduser().resolve() / "portfolio.yml").is_file()


def _collect_known_evidence_ids(target_dir: Path) -> set[str]:
    resolved = target_dir.expanduser().resolve()
    known: set[str] = set()
    if _is_portfolio(resolved):
        store = FilePortfolioStore(resolved)
        manifest = store.load_manifest()
        for repo in manifest.repositories:
            repo_path = store.resolve_repo_path(repo)
            layout = WorkspaceLayout.for_repository(repo_path)
            if not layout.database.is_file():
                continue
            analysis_store = SqliteAnalysisStore(layout.database, str(repo_path.resolve()))
            for run in analysis_store.list_runs():
                try:
                    payload = analysis_store.get_report(str(run["id"]))
                except ReportError:
                    continue
                for entry in payload.get("evidence", []):
                    raw_id = str(entry.get("id") or "").strip()
                    if raw_id:
                        bare = raw_id.split(":")[-1]
                        known.add(f"{repo.repo_key}:{bare}")
                        known.add(bare)
        return known

    layout = WorkspaceLayout.for_repository(resolved)
    if not layout.database.is_file():
        return known
    analysis_store = SqliteAnalysisStore(layout.database, str(resolved))
    for run in analysis_store.list_runs():
        try:
            payload = analysis_store.get_report(str(run["id"]))
        except ReportError:
            continue
        for entry in payload.get("evidence", []):
            raw_id = str(entry.get("id") or "").strip()
            if raw_id:
                known.add(raw_id)
                known.add(raw_id.split(":")[-1])
    return known


def _outcome_to_dict(outcome: VerifiedOutcome) -> dict[str, Any]:
    return {
        "id": outcome.id,
        "text": outcome.text,
        "source": outcome.source,
        "verifiedBy": outcome.verified_by,
        "verifiedAt": outcome.verified_at.isoformat(),
        "kind": outcome.kind,
        "evidenceIds": list(outcome.evidence_ids),
        "tags": list(outcome.tags),
    }


def _resolve_outcomes_file(target_dir: Path, outcomes_file: Path | None) -> Path:
    if outcomes_file is not None:
        return outcomes_file.expanduser().resolve()
    return default_outcomes_path(target_dir)


def list_outcomes(
    target_dir: Path,
    *,
    outcomes_file: Path | None = None,
) -> dict[str, Any]:
    """列出本地仓库或 Portfolio 成果簿中的已核验 Outcomes."""
    path = _resolve_outcomes_file(target_dir, outcomes_file)
    outcomes = load_outcomes_if_exists(path)
    return {
        "file": str(path),
        "exists": path.is_file(),
        "count": len(outcomes),
        "outcomes": [_outcome_to_dict(item) for item in outcomes],
    }


def add_outcome(
    target_dir: Path,
    *,
    text: str,
    source: str,
    verified_by: str,
    verified_at: date | None = None,
    kind: str = "OUTCOME",
    outcome_id: str | None = None,
    evidence_ids: Sequence[str] = (),
    tags: Sequence[str] = (),
    verify_evidence: bool = True,
    outcomes_file: Path | None = None,
) -> dict[str, Any]:
    """向本地成果簿新增一条已核验 Outcome, 可选离线校验关联的 EV-xxx 证据存在性."""
    clean_text = text.strip()
    clean_source = source.strip()
    clean_verifier = verified_by.strip()
    if not clean_text or not clean_source or not clean_verifier:
        raise ConfigurationError("text, source, and verifiedBy must be non-empty")

    clean_evs = tuple(dict.fromkeys(ev.strip() for ev in evidence_ids if ev and ev.strip()))
    clean_tags = tuple(dict.fromkeys(tag.strip() for tag in tags if tag and tag.strip()))

    if verify_evidence and clean_evs:
        known = _collect_known_evidence_ids(target_dir)
        if not known:
            raise ConfigurationError(
                "No persisted evidence found to verify --evidence; run analyze/assess/recap first "
                "or pass --no-verify-evidence"
            )
        missing = [ev for ev in clean_evs if ev not in known]
        if missing:
            raise ConfigurationError(
                f"Unknown evidence ID(s) not found in persisted runs: {', '.join(missing)}"
            )

    path = _resolve_outcomes_file(target_dir, outcomes_file)
    existing = list(load_outcomes_if_exists(path))
    assigned_id = (
        outcome_id.strip() if outcome_id and outcome_id.strip() else next_outcome_id(existing)
    )
    if any(item.id.lower() == assigned_id.lower() for item in existing):
        raise ConfigurationError(f"Outcome ID already exists: {assigned_id}")

    entry = VerifiedOutcome(
        id=assigned_id,
        text=clean_text,
        source=clean_source,
        verified_by=clean_verifier,
        verified_at=verified_at or date.today(),
        kind=kind.strip().upper() or "OUTCOME",
        evidence_ids=clean_evs,
        tags=clean_tags,
    )
    existing.append(entry)
    lock_file = outcomes_lock_path(target_dir, path)
    save_verified_outcomes(path, existing, lock_file=lock_file)
    return {
        "file": str(path),
        "outcome": _outcome_to_dict(entry),
        "totalOutcomes": len(existing),
    }


def remove_outcome(
    target_dir: Path,
    *,
    outcome_id: str,
    outcomes_file: Path | None = None,
) -> dict[str, Any]:
    """按 ID 从成果簿移除指定 Outcome."""
    target_id = outcome_id.strip()
    if not target_id:
        raise ConfigurationError("outcome_id must be non-empty")
    path = _resolve_outcomes_file(target_dir, outcomes_file)
    existing = list(load_outcomes_if_exists(path))
    remaining = [item for item in existing if item.id.lower() != target_id.lower()]
    if len(remaining) == len(existing):
        raise ConfigurationError(f"Outcome ID not found: {target_id}")
    lock_file = outcomes_lock_path(target_dir, path)
    save_verified_outcomes(path, remaining, lock_file=lock_file)
    return {
        "file": str(path),
        "removedId": target_id,
        "remainingOutcomes": len(remaining),
    }


_OUTCOMES_TEMPLATE_YAML = """# GCA Verified Outcomes Ledger (outcomes.yml)
# Record verified business metrics, architecture reviews, or release milestones here
# and link them to deterministic Git Evidence IDs (EV-xxx or <repoKey>:EV-xxx).
outcomes:
  - id: OUT-001
    text: "Example: Reduced checkout P95 latency from 420ms to 180ms after retry refactor"
    source: "benchmark-report.md"
    verifiedBy: "tech-lead"
    verifiedAt: "2026-01-15"
    kind: "OUTCOME"
    evidenceIds:
      - "EV-001"
    tags:
      - "performance"
"""


def init_outcomes_template(
    target_dir: Path,
    *,
    outcomes_file: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """初始化标准 outcomes.yml 模板文件(默认不覆盖已有文件)."""
    path = _resolve_outcomes_file(target_dir, outcomes_file)
    if path.is_file() and not force:
        raise ConfigurationError(
            f"Outcomes file already exists: {path} (pass --force to overwrite)"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_OUTCOMES_TEMPLATE_YAML, encoding="utf-8", newline="\n")
    return {
        "file": str(path),
        "created": True,
        "overwritten": force,
    }


def _persist_imported_drafts(
    target_dir: Path,
    drafts: tuple[OutcomeDraft, ...],
    *,
    verify_evidence: bool,
    outcomes_file: Path | None,
) -> dict[str, Any]:
    path = _resolve_outcomes_file(target_dir, outcomes_file)
    existing = list(load_outcomes_if_exists(path))
    existing_keys = {(item.text.casefold(), item.source.casefold()) for item in existing}
    known_evidence = _collect_known_evidence_ids(target_dir) if verify_evidence else set()

    added: list[dict[str, Any]] = []
    skipped_duplicates = 0
    for draft in drafts:
        dedup_key = (draft.text.casefold(), draft.source.casefold())
        if dedup_key in existing_keys:
            skipped_duplicates += 1
            continue
        if verify_evidence and draft.evidence_ids:
            missing = [ev for ev in draft.evidence_ids if ev not in known_evidence]
            if missing:
                joined = ", ".join(missing)
                raise ConfigurationError(
                    f"Evidence ID(s) not found in indexed runs: {joined}. "
                    "Pass --no-verify-evidence to import without offline verification."
                )
        assigned_id = next_outcome_id(existing)
        entry = VerifiedOutcome(
            id=assigned_id,
            text=draft.text,
            source=draft.source,
            verified_by=draft.verified_by,
            verified_at=draft.verified_at,
            kind=draft.kind,
            evidence_ids=draft.evidence_ids,
            tags=draft.tags,
        )
        existing.append(entry)
        existing_keys.add(dedup_key)
        added.append(_outcome_to_dict(entry))

    if added:
        lock_file = outcomes_lock_path(target_dir, path)
        save_verified_outcomes(path, existing, lock_file=lock_file)

    return {
        "file": str(path),
        "importedCount": len(added),
        "skippedDuplicates": skipped_duplicates,
        "totalOutcomes": len(existing),
        "imported": added,
    }


def import_outcomes_file(
    target_dir: Path,
    *,
    input_file: Path,
    source: str | None = None,
    verified_by: str = "self",
    verified_at: date | None = None,
    verify_evidence: bool = True,
    outcomes_file: Path | None = None,
) -> dict[str, Any]:
    """从 Markdown 列表或 YAML 文件批量离线导入核验成果(幂等去重)."""
    resolved_input = input_file.expanduser().resolve()
    if not resolved_input.is_file():
        raise ConfigurationError(f"Import file does not exist: {input_file}")
    default_source = (source or resolved_input.name).strip() or resolved_input.name
    default_verifier = verified_by.strip() or "self"
    default_date = verified_at or date.today()
    raw_text = resolved_input.read_text(encoding="utf-8")

    suffix = resolved_input.suffix.lower()
    if suffix in {".yml", ".yaml"}:
        parsed_yaml = yaml.safe_load(raw_text)
        drafts = parse_outcomes_from_yaml(
            parsed_yaml,
            default_source=default_source,
            default_verified_by=default_verifier,
            default_verified_at=default_date,
        )
    else:
        drafts = parse_outcomes_from_markdown(
            raw_text,
            default_source=default_source,
            default_verified_by=default_verifier,
            default_verified_at=default_date,
        )
    return _persist_imported_drafts(
        target_dir,
        drafts,
        verify_evidence=verify_evidence,
        outcomes_file=outcomes_file,
    )


def import_forge_snapshot_file(
    target_dir: Path,
    *,
    snapshot_file: Path,
    verified_by: str = "forge-snapshot",
    verified_at: date | None = None,
    outcomes_file: Path | None = None,
) -> dict[str, Any]:
    """从本地导出的 GitHub/GitLab PR Review 或 Release JSON 快照离线导入成果(零联网)."""
    resolved_snapshot = snapshot_file.expanduser().resolve()
    if not resolved_snapshot.is_file():
        raise ConfigurationError(f"Forge snapshot file does not exist: {snapshot_file}")
    try:
        payload = json.loads(resolved_snapshot.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigurationError(f"Forge snapshot is not valid JSON: {exc.msg}") from exc
    drafts = parse_forge_snapshot(
        payload,
        source_name=resolved_snapshot.name,
        default_verified_by=verified_by.strip() or "forge-snapshot",
        default_verified_at=verified_at or date.today(),
    )
    return _persist_imported_drafts(
        target_dir,
        drafts,
        verify_evidence=False,
        outcomes_file=outcomes_file,
    )
