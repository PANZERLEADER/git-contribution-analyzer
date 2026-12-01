from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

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
