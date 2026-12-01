from __future__ import annotations

from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any, Protocol

from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioManifest,
    PortfolioRepoSpec,
)


class PortfolioStore(Protocol):
    portfolio_root: Path

    def exists(self) -> bool: ...

    def initialize(self, manifest: PortfolioManifest) -> None: ...

    def load_manifest(self) -> PortfolioManifest: ...

    def save_manifest(self, manifest: PortfolioManifest) -> None: ...

    def resolve_repo_path(self, repo: PortfolioRepoSpec) -> Path: ...

    def save_run(self, run_id: str, run_type: str, payload: dict[str, Any]) -> Path: ...

    def load_run(self, run_id: str) -> dict[str, Any]: ...

    def list_runs(self) -> list[dict[str, Any]]: ...

    def save_report(self, filename: str, content: str) -> Path: ...

    def lock(self) -> AbstractContextManager[None]: ...
