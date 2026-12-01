from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.workspace.portfolio_workspace import (
    FilePortfolioStore,
    discover_git_repositories,
)
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)

SANITIZE_KEY_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def _sanitize_repo_key(raw_name: str) -> str:
    cleaned = SANITIZE_KEY_RE.sub("-", raw_name.strip()).strip("-")
    return cleaned or "repo"


def _relative_or_posix(target: Path, base: Path) -> str:
    try:
        return Path(os.path.relpath(target.resolve(), base.resolve())).as_posix()
    except ValueError:
        return target.resolve().as_posix()


def init_portfolio(
    portfolio_dir: Path,
    *,
    name: str | None = None,
    scan_roots: tuple[Path, ...] = (),
    group_name: str = "default",
    identities: tuple[PortfolioIdentityRule, ...] = (),
    exclude_patterns: tuple[str, ...] = (),
) -> dict[str, Any]:
    """初始化 `.gca-portfolio/` 工作区与声明式 `portfolio.yml` 清单."""
    store = FilePortfolioStore(portfolio_dir)
    portfolio_name = name or store.portfolio_root.name or "portfolio"

    discovered_paths = discover_git_repositories(scan_roots, exclude_patterns=exclude_patterns)
    used_keys: set[str] = set()
    repo_specs: list[PortfolioRepoSpec] = []

    for repo_path in discovered_paths:
        base_key = _sanitize_repo_key(repo_path.name)
        repo_key = base_key
        if repo_key in used_keys:
            parent_key = _sanitize_repo_key(repo_path.parent.name)
            repo_key = f"{parent_key}--{base_key}"
        suffix = 2
        while repo_key in used_keys:
            repo_key = f"{base_key}-{suffix}"
            suffix += 1
        used_keys.add(repo_key)

        repo_specs.append(
            PortfolioRepoSpec(
                repo_key=repo_key,
                group=group_name,
                path=_relative_or_posix(repo_path, store.portfolio_root),
            )
        )

    manifest = PortfolioManifest(
        name=portfolio_name,
        repositories=tuple(repo_specs),
        identities=identities,
        discovery_roots=tuple(
            _relative_or_posix(root, store.portfolio_root) for root in scan_roots
        ),
        exclude_patterns=exclude_patterns,
    )
    store.initialize(manifest)

    return {
        "portfolioName": manifest.name,
        "manifest": str(store.layout.manifest),
        "workspace": str(store.layout.root),
        "discoveredRepositories": len(repo_specs),
        "repositories": [
            {"repoKey": r.repo_key, "group": r.group, "path": r.path} for r in repo_specs
        ],
    }
