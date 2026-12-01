from __future__ import annotations

import re
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml

from git_contribution_analyzer.adapters.outcomes.yaml_loader import load_verified_outcomes
from git_contribution_analyzer.adapters.workspace.layout import WorkspaceLayout
from git_contribution_analyzer.adapters.workspace.locks import workspace_lock
from git_contribution_analyzer.domain.models.resume import VerifiedOutcome

_OUTCOME_ID_RE = re.compile(r"^OUT-(\d+)$", re.IGNORECASE)


def default_outcomes_path(target_dir: Path) -> Path:
    """解析单仓(.gca/outcomes.yml)或多仓(.gca-portfolio/outcomes.yml)默认成果簿路径."""
    resolved = target_dir.expanduser().resolve()
    if (resolved / "portfolio.yml").is_file():
        return resolved / ".gca-portfolio" / "outcomes.yml"
    return WorkspaceLayout.for_repository(resolved).root / "outcomes.yml"


def outcomes_lock_path(target_dir: Path, outcomes_file: Path) -> Path:
    resolved = target_dir.expanduser().resolve()
    if (resolved / "portfolio.yml").is_file():
        locks_dir = resolved / ".gca-portfolio" / "locks"
    else:
        locks_dir = WorkspaceLayout.for_repository(resolved).locks
    locks_dir.mkdir(parents=True, exist_ok=True)
    return locks_dir / f"outcomes-{outcomes_file.stem}.lock"


def load_outcomes_if_exists(path: Path) -> tuple[VerifiedOutcome, ...]:
    if not path.is_file():
        return ()
    return load_verified_outcomes(path)


def next_outcome_id(existing: Sequence[VerifiedOutcome]) -> str:
    max_num = 0
    for item in existing:
        match = _OUTCOME_ID_RE.match(item.id.strip())
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"OUT-{max_num + 1:03d}"


def _serialize_outcome(outcome: VerifiedOutcome) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": outcome.id,
        "text": outcome.text,
        "source": outcome.source,
        "verifiedBy": outcome.verified_by,
        "verifiedAt": outcome.verified_at.isoformat(),
        "kind": outcome.kind.upper(),
    }
    if outcome.evidence_ids:
        entry["evidenceIds"] = list(outcome.evidence_ids)
    if outcome.tags:
        entry["tags"] = list(outcome.tags)
    return entry


def save_verified_outcomes(
    path: Path,
    outcomes: Sequence[VerifiedOutcome],
    *,
    lock_file: Path | None = None,
) -> Path:
    """原子写入严格符合 yaml_loader 契约的 outcomes.yml 文件."""
    resolved = path.expanduser().resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    payload = {"outcomes": [_serialize_outcome(item) for item in outcomes]}
    rendered = yaml.safe_dump(
        payload,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )

    def _write_atomic() -> None:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=resolved.parent,
            prefix=f".{resolved.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            handle.write(rendered)
        temp_path.replace(resolved)

    if lock_file is not None:
        with workspace_lock(lock_file):
            _write_atomic()
    else:
        _write_atomic()
    return resolved
