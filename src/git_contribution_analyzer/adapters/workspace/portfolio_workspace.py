from __future__ import annotations

import fnmatch
import json
import os
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from git_contribution_analyzer import __version__
from git_contribution_analyzer.adapters.workspace.locks import workspace_lock
from git_contribution_analyzer.domain.errors import ConfigurationError, ReportError
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)

DEFAULT_SKIP_DIR_NAMES = frozenset(
    {
        ".git",
        ".gca",
        ".gca-portfolio",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".idea",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "dist",
        "build",
    }
)


class _AliasModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3)
    name: str | None = None


class _CanonicalPersonModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    canonicalName: str = Field(min_length=1)
    canonicalEmail: str = Field(min_length=3)
    aliases: list[_AliasModel] = Field(default_factory=list)


class _IdentitiesModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    canonicalPersons: list[_CanonicalPersonModel] = Field(default_factory=list)


class _DiscoveryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    roots: list[str] = Field(default_factory=list)
    excludePatterns: list[str] = Field(default_factory=list)


class _RepoModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(min_length=1)
    path: str = Field(min_length=1)
    targetBranch: str | None = None


class _GroupModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    repositories: list[_RepoModel] = Field(default_factory=list)


class _ManifestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schemaVersion: str = "1.0"
    name: str = Field(min_length=1)
    discovery: _DiscoveryModel = Field(default_factory=_DiscoveryModel)
    groups: list[_GroupModel] = Field(default_factory=list)
    identities: _IdentitiesModel = Field(default_factory=_IdentitiesModel)


@dataclass(frozen=True, slots=True)
class PortfolioWorkspaceLayout:
    portfolio_root: Path
    manifest: Path
    root: Path
    metadata: Path
    runs: Path
    reports: Path
    locks: Path

    @classmethod
    def for_directory(cls, portfolio_root: Path) -> PortfolioWorkspaceLayout:
        resolved = portfolio_root.resolve()
        root = resolved / ".gca-portfolio"
        return cls(
            portfolio_root=resolved,
            manifest=resolved / "portfolio.yml",
            root=root,
            metadata=root / "meta.json",
            runs=root / "runs",
            reports=root / "reports",
            locks=root / "locks",
        )

    def create_directories(self) -> None:
        self.portfolio_root.mkdir(parents=True, exist_ok=True)
        self.root.mkdir(parents=True, exist_ok=True)
        for directory in (self.runs, self.reports, self.locks):
            directory.mkdir(parents=True, exist_ok=True)


def discover_git_repositories(
    roots: tuple[Path, ...],
    exclude_patterns: tuple[str, ...] = (),
) -> list[Path]:
    """扫描指定本地根目录下的独立 Git 仓库, 自动跳过缓存目录与排除模式."""
    discovered: list[Path] = []
    seen: set[Path] = set()

    for root in roots:
        resolved_root = root.resolve()
        if not resolved_root.is_dir():
            continue
        for current_root, dir_names, _ in os.walk(resolved_root):
            current = Path(current_root)
            rel_posix = current.relative_to(resolved_root).as_posix()
            if rel_posix != "." and any(
                fnmatch.fnmatch(rel_posix, pat) for pat in exclude_patterns
            ):
                dir_names[:] = []
                continue
            if (current / ".git").exists():
                if current not in seen:
                    seen.add(current)
                    discovered.append(current)
                dir_names[:] = []
                continue
            dir_names[:] = sorted(
                name
                for name in dir_names
                if name not in DEFAULT_SKIP_DIR_NAMES
                and not any(
                    fnmatch.fnmatch(f"{rel_posix}/{name}".lstrip("./"), pat)
                    for pat in exclude_patterns
                )
            )
    return sorted(discovered)


class FilePortfolioStore:
    """基于文件系统与 portalocker 的 Portfolio 工作区持久化实现."""

    def __init__(self, portfolio_root: Path) -> None:
        self.layout = PortfolioWorkspaceLayout.for_directory(portfolio_root)
        self.portfolio_root = self.layout.portfolio_root

    def exists(self) -> bool:
        return self.layout.root.is_dir() and self.layout.manifest.is_file()

    def lock(self) -> AbstractContextManager[None]:
        return workspace_lock(self.layout.locks / "portfolio.lock")

    def initialize(self, manifest: PortfolioManifest) -> None:
        self.layout.create_directories()
        with self.lock():
            self._write_manifest_unlocked(manifest)
            now = datetime.now(UTC).isoformat()
            created_at = now
            runs_index: list[dict[str, Any]] = []
            if self.layout.metadata.is_file():
                try:
                    existing = json.loads(self.layout.metadata.read_text(encoding="utf-8"))
                    created_at = str(existing.get("createdAt", now))
                    if isinstance(existing.get("runs"), list):
                        runs_index = list(existing["runs"])
                except (OSError, ValueError, TypeError):
                    pass
            metadata = {
                "schemaVersion": "1.0",
                "toolVersion": __version__,
                "portfolioName": manifest.name,
                "createdAt": created_at,
                "updatedAt": now,
                "runs": runs_index,
            }
            self.layout.metadata.write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )

    def save_manifest(self, manifest: PortfolioManifest) -> None:
        self.layout.create_directories()
        with self.lock():
            self._write_manifest_unlocked(manifest)

    def _write_manifest_unlocked(self, manifest: PortfolioManifest) -> None:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for repo in manifest.repositories:
            entry: dict[str, Any] = {"key": repo.repo_key, "path": repo.path}
            if repo.target_branch:
                entry["targetBranch"] = repo.target_branch
            grouped.setdefault(repo.group, []).append(entry)

        payload: dict[str, Any] = {
            "schemaVersion": manifest.schema_version,
            "name": manifest.name,
            "discovery": {
                "roots": list(manifest.discovery_roots),
                "excludePatterns": list(manifest.exclude_patterns),
            },
            "groups": [
                {"name": group_name, "repositories": entries}
                for group_name, entries in grouped.items()
            ],
            "identities": {
                "canonicalPersons": [
                    {
                        "canonicalName": rule.canonical_name,
                        "canonicalEmail": rule.canonical_email,
                        "aliases": [
                            (
                                {"email": alias.email, "name": alias.name}
                                if alias.name
                                else {"email": alias.email}
                            )
                            for alias in rule.aliases
                        ],
                    }
                    for rule in manifest.identities
                ]
            },
        }
        rendered = yaml.safe_dump(payload, sort_keys=False, allow_unicode=True)
        self.layout.manifest.write_text(rendered, encoding="utf-8", newline="\n")

    def load_manifest(self) -> PortfolioManifest:
        if not self.layout.manifest.is_file():
            raise ConfigurationError(f"Portfolio manifest not found: {self.layout.manifest}")
        try:
            raw = yaml.safe_load(self.layout.manifest.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise ConfigurationError(f"Failed to read portfolio manifest: {exc}") from exc
        if not isinstance(raw, dict):
            raise ConfigurationError("Portfolio manifest must be a YAML mapping")
        try:
            parsed = _ManifestModel.model_validate(raw)
        except ValidationError as exc:
            raise ConfigurationError(f"Invalid portfolio manifest: {exc}") from exc

        repos: list[PortfolioRepoSpec] = []
        for group in parsed.groups:
            for item in group.repositories:
                try:
                    repos.append(
                        PortfolioRepoSpec(
                            repo_key=item.key,
                            group=group.name,
                            path=item.path,
                            target_branch=item.targetBranch,
                        )
                    )
                except ValueError as exc:
                    raise ConfigurationError(str(exc)) from exc

        identities: list[PortfolioIdentityRule] = []
        for person in parsed.identities.canonicalPersons:
            try:
                aliases = tuple(
                    PortfolioIdentityAlias(email=alias.email, name=alias.name)
                    for alias in person.aliases
                )
                identities.append(
                    PortfolioIdentityRule(
                        canonical_name=person.canonicalName,
                        canonical_email=person.canonicalEmail,
                        aliases=aliases,
                    )
                )
            except ValueError as exc:
                raise ConfigurationError(str(exc)) from exc

        try:
            return PortfolioManifest(
                name=parsed.name,
                repositories=tuple(repos),
                identities=tuple(identities),
                discovery_roots=tuple(parsed.discovery.roots),
                exclude_patterns=tuple(parsed.discovery.excludePatterns),
                schema_version=parsed.schemaVersion,
            )
        except ValueError as exc:
            raise ConfigurationError(str(exc)) from exc

    def resolve_repo_path(self, repo: PortfolioRepoSpec) -> Path:
        raw_path = Path(repo.path)
        if raw_path.is_absolute():
            return raw_path.resolve()
        return (self.portfolio_root / raw_path).resolve()

    def save_run(self, run_id: str, run_type: str, payload: dict[str, Any]) -> Path:
        self.layout.create_directories()
        target = self.layout.runs / f"{run_id}.json"
        now = datetime.now(UTC).isoformat()
        with self.lock():
            target.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            metadata = self._load_metadata_unlocked()
            runs: list[dict[str, Any]] = list(metadata.get("runs", []))
            runs = [entry for entry in runs if entry.get("runId") != run_id]
            runs.append(
                {
                    "runId": run_id,
                    "runType": run_type,
                    "createdAt": now,
                    "snapshotId": payload.get("portfolioSnapshotId"),
                }
            )
            metadata["runs"] = runs
            metadata["updatedAt"] = now
            self.layout.metadata.write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )
        return target

    def load_run(self, run_id: str) -> dict[str, Any]:
        resolved_id = run_id
        if run_id == "latest":
            runs = self.list_runs()
            if not runs:
                raise ReportError("No persisted portfolio runs found")
            resolved_id = str(runs[-1]["runId"])
        target = self.layout.runs / f"{resolved_id}.json"
        if not target.is_file():
            raise ReportError(f"Portfolio run not found: {resolved_id}")
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ReportError(f"Failed to read portfolio run {resolved_id}: {exc}") from exc
        if not isinstance(data, dict):
            raise ReportError(f"Portfolio run payload is invalid: {resolved_id}")
        return data

    def list_runs(self) -> list[dict[str, Any]]:
        if not self.layout.metadata.is_file():
            return []
        metadata = self._load_metadata_unlocked()
        raw_runs = metadata.get("runs", [])
        return list(raw_runs) if isinstance(raw_runs, list) else []

    def save_report(self, filename: str, content: str) -> Path:
        self.layout.create_directories()
        safe_name = Path(filename).name
        target = self.layout.reports / safe_name
        with self.lock():
            target.write_text(content, encoding="utf-8", newline="\n")
        return target

    def _load_metadata_unlocked(self) -> dict[str, Any]:
        if not self.layout.metadata.is_file():
            return {"schemaVersion": "1.0", "toolVersion": __version__, "runs": []}
        try:
            loaded = json.loads(self.layout.metadata.read_text(encoding="utf-8"))
            return loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            return {"schemaVersion": "1.0", "toolVersion": __version__, "runs": []}
